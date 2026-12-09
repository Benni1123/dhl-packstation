"""Run the actual bundled web components in Chromium with HA state fixtures."""

import asyncio
import json
import os
import threading
from datetime import UTC, datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[2]


class QuietHandler(SimpleHTTPRequestHandler):
    """Serve only the repository fixture without noisy access logs."""

    def log_message(self, format, *args):
        pass


async def check_feature_cards(page, artifact_dir):
    """Check favorites, compact status and saved alarm templates in the real cards."""
    await page.set_viewport_size({"width": 420, "height": 1250})
    await page.clock.set_fixed_time(datetime(2026, 11, 13, 15, tzinfo=UTC))
    await page.evaluate("""() => {
        const hass = makeHass();
        hass.user = {id:"mock-admin", is_admin:true};
        window.savedTemplates = [];
        hass.callWS = async ({type,save,delete:remove}) => {
            if(type !== "dhl_packstation/alarm_templates") throw new Error(type);
            if(save) {
                const {s,m,l,xl,...rest} = save;
                const template = {allow_larger:false,require_access:false,expires:"",...rest,sizes:{s,m,l,xl}};
                window.savedTemplates = [...window.savedTemplates.filter(t=>t.name!==template.name), template];
            }
            if(remove) window.savedTemplates = window.savedTemplates.filter(t=>t.name!==remove);
            return structuredClone(window.savedTemplates);
        };
        for (const [id, state] of Object.entries(hass.states)) {
            if (id.includes("_189_")) state.attributes.location_type = "POSTSTATION";
            if (id.endsWith("_source_timestamp")) state.state = "2026-11-13T14:58:00+00:00";
        }
        const stamp = hass.states["sensor.renamed_189_source_timestamp"].attributes;
        stamp.collection_times = {fri:["17:00"],sat:["12:30"]};
        const config = {type:"custom:dhl-packstation-overview-card",
            stations:["1-67141189","1-33104182","1-35460101"],
            station_names:{"1-67141189":"Postbank"}};
        multi.setConfig(config);
        multi.hass = hass;
        window.featureHass = hass;
        window.featureEditor = document.createElement('dhl-packstation-card-editor');
        featureEditor.setConfig(config);
        featureEditor.hass = hass;
        featureEditor.addEventListener('config-changed', e => multi.setConfig(e.detail.config));
        document.querySelector('#editor').replaceChildren(featureEditor);
    }""")
    multi = page.locator("dhl-packstation-overview-card")
    editor = page.locator("#editor dhl-packstation-card-editor")
    favorite = editor.get_by_role(
        "checkbox", name="Favorit: Packstation 182", exact=False
    )
    await favorite.check()
    assert await favorite.is_checked()
    await editor.get_by_role("switch", name="Kurzstatus anzeigen").check()
    assert (
        await multi.locator(".station").first.get_attribute("aria-label")
        == "Poststation 189 · Postbank"
    )
    post = multi.get_by_role(
        "region", name="Poststation 189 · Postbank", include_hidden=True
    )
    assert (
        "Nächste reguläre Leerung heute 17:00"
        in await post.locator(".station-quick").inner_text()
    )
    await multi.screenshot(path=str(artifact_dir / "quick-status.png"))
    tools = multi.locator("dhl-packstation-tools")
    await tools.get_by_role("button", name="Paketalarm").click()
    await tools.locator('input[name="s"]').fill("1")
    await tools.locator('input[name="m"]').fill("2")
    await tools.locator('select[name="notifier"]').select_option(
        "mobile_app_test_phone"
    )
    await tools.locator('select[name="expiry_mode"]').select_option("custom")
    await tools.locator('input[name="expiry_time"]').fill("21:00")
    alternatives = multi.locator(".alternatives-button")
    assert not await alternatives.is_visible()
    await multi.get_by_role("button", name="Nur Favoriten").click()
    assert await alternatives.is_visible()
    assert not await post.is_visible()
    unavailable = multi.locator(
        ".station", has=page.locator('.station-toggle[data-entity="1-35460101"]')
    )
    assert await unavailable.is_visible()
    assert await unavailable.locator(".compare-label").inner_text() == "Daten fehlen"
    await alternatives.click()
    assert await alternatives.get_attribute("aria-expanded") == "true"
    assert await post.is_visible()
    await multi.locator(".compare").screenshot(
        path=str(artifact_dir / "alternatives.png")
    )
    await tools.locator('input[name="xl"]').fill("2")
    assert await alternatives.is_hidden()
    assert await post.is_visible()
    assert await post.locator(".compare-label").inner_text() == "1× XL fehlt"
    await tools.locator('input[name="xl"]').fill("0")
    await tools.get_by_role("button", name="Neue Vorlage").click()
    await tools.get_by_role("textbox", name="Vorlagenname").fill("Retouren <West>")
    await tools.get_by_role("button", name="Vorlage speichern").click()
    preset = tools.get_by_role("button", name="Retouren <West>")
    await preset.wait_for()
    await tools.get_by_role("button", name="Suche anpassen").click()
    await tools.locator('input[name="m"]').fill("5")
    await tools.locator('select[name="expiry_mode"]').select_option("1h")
    await preset.click()
    assert await tools.locator(".template-summary").is_visible()
    assert await tools.locator('input[name="m"]').input_value() == "2"
    assert await tools.locator('input[name="expiry_time"]').input_value() == "21:00"
    await tools.locator("#alarm").screenshot(
        path=str(artifact_dir / "alarm-templates.png")
    )
    await tools.get_by_role("button", name="Suche starten").click()
    assert await page.evaluate("window.lastCall.data.expires") == "21:00"
    assert (
        await page.evaluate("window.lastCall.data.notifier") == "mobile_app_test_phone"
    )
    await tools.get_by_role("button", name="Vorlage löschen").click()
    await preset.wait_for(state="detached")
    await page.evaluate("""() => {
        featureHass.states["sensor.renamed_189_source_timestamp"].attributes.alarm = { status:"expired" };
        multi.hass = featureHass;
    }""")
    assert await tools.get_by_text("Suchzeit abgelaufen").is_visible()
    assert await tools.get_by_role("button", name="Suche starten").is_visible()
    await page.set_viewport_size({"width": 320, "height": 1300})
    assert await multi.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    assert await tools.locator("#alarm").evaluate(
        "el => el.scrollWidth <= el.clientWidth + 1"
    )
    if axe_path := os.environ.get("AXE_CORE_PATH"):
        await page.add_script_tag(path=axe_path)
        violations = await page.evaluate(
            """async () => (await axe.run(document, {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}}))
            .violations.map(v=>({id:v.id,nodes:v.nodes.map(n=>n.target)}))"""
        )
        assert not violations, json.dumps(violations)


async def main():
    """Check layouts, state changes, keyboard controls, editor and accessibility."""
    artifact_dir = Path(os.environ.get("CARD_ARTIFACT_DIR", "/tmp/dhl-card-check"))
    artifact_dir.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(QuietHandler, directory=ROOT)
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    errors, checks = [], []
    try:
        async with async_playwright() as playwright:
            engine = os.environ.get("BROWSER_ENGINE", "chromium")
            assert engine in {"chromium", "webkit"}
            options = {"headless": True}
            if (channel := os.environ.get("BROWSER_CHANNEL")) and engine == "chromium":
                options["channel"] = channel
            browser = await getattr(playwright, engine).launch(**options)
            page = await browser.new_page(viewport={"width": 768, "height": 1400})
            page.on("pageerror", lambda error: errors.append(str(error)))
            await page.goto(
                f"http://127.0.0.1:{server.server_port}/tests/frontend/preview.html"
            )
            await page.evaluate("window.ready")
            single = page.locator("dhl-packstation-card")
            multi = page.locator("dhl-packstation-overview-card")
            assert await single.locator(".tile").count() == 4
            assert await multi.locator(".station").count() == 3
            assert await multi.locator(".station").evaluate_all(
                "items => items.map(item => item.getAttribute('aria-label'))"
            ) == ["Packstation 182", "Packstation 101", "Packstation 189"]
            assert await single.locator(".count").all_text_contents() == [
                "viele frei",
                "4 frei",
                "viele frei",
                "1 frei",
            ]
            assert "Daten veraltet" in await multi.locator("ha-card").inner_text()
            for theme in ["dark", "light"]:
                await page.evaluate(
                    "theme => document.body.classList.toggle('light', theme === 'light')",
                    theme,
                )
                for width in [320, 768, 1024, 1440]:
                    await page.set_viewport_size({"width": width, "height": 1600})
                    assert await page.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth"
                    )
                    for card in [single, multi]:
                        assert await card.evaluate(
                            "element => [...element.shadowRoot.querySelectorAll('.grid,.tile,.metric,.compare-row')].every(el => el.scrollWidth <= el.clientWidth + 1)"
                        )
                    checks.append(f"layout {theme} {width}px")
                await page.set_viewport_size({"width": 768, "height": 1600})
                await single.screenshot(path=str(artifact_dir / f"single-{theme}.png"))
                await multi.screenshot(path=str(artifact_dir / f"overview-{theme}.png"))
            await page.evaluate("document.body.classList.remove('light')")
            dimensions = {}
            for viewport in [400, 1920]:
                await page.set_viewport_size({"width": viewport, "height": 1600})
                for card_width in [280, 320, 360]:
                    await page.locator("main").evaluate(
                        "(el, width) => el.style.maxWidth = `${width}px`", card_width
                    )
                    geometry = await single.evaluate("""element => {
                        const root = element.shadowRoot;
                        const shapes = [...root.querySelectorAll('.shape')];
                        return {
                            contained: shapes.every(el => {
                                const shape = el.getBoundingClientRect();
                                const range = document.createRange();
                                range.selectNodeContents(el);
                                const label = range.getBoundingClientRect();
                                return label.top >= shape.top - 1 && label.bottom <= shape.bottom + 1
                                    && label.left >= shape.left - 1 && label.right <= shape.right + 1;
                            }),
                            tileHeight: root.querySelector('.tile').getBoundingClientRect().height,
                            shapeFont: getComputedStyle(shapes[0]).fontSize,
                            bodyPadding: getComputedStyle(root.querySelector('.body')).paddingLeft,
                        };
                    }""")
                    assert geometry["contained"], (
                        engine,
                        viewport,
                        card_width,
                        geometry,
                    )
                    if viewport == 400:
                        dimensions[card_width] = geometry
                    else:
                        assert geometry == dimensions[card_width], (
                            card_width,
                            geometry,
                            dimensions[card_width],
                        )
                checks.append(f"narrow cards 280/320/360px in {viewport}px viewport")
            await page.locator("main").evaluate("el => el.style.maxWidth = '360px'")
            await single.screenshot(path=str(artifact_dir / "single-narrow.png"))
            await page.locator("main").evaluate("el => el.style.maxWidth = '600px'")
            await single.locator("summary").focus()
            await page.keyboard.press("Enter")
            assert not await single.locator("details").get_attribute("open") == ""
            await page.evaluate("single.hass = {...demoHass}")
            assert await single.locator("summary").evaluate(
                "el => el === el.getRootNode().activeElement"
            )
            await page.keyboard.press("Enter")
            assert await single.locator("details").get_attribute("open") == ""
            await single.locator('[data-action="info"]').click()
            assert await single.locator("dialog").evaluate("el => el.open")
            await page.keyboard.press("Escape")
            assert not await single.locator("dialog").evaluate("el => el.open")
            checks.append("keyboard accordion and modal")
            await page.evaluate(
                "single.addEventListener('hass-more-info', e => window.moreInfo = e.detail.entityId)"
            )
            await single.locator(".tile").first.click()
            assert await page.evaluate("window.moreInfo") == "sensor.renamed_189_free_s"
            await page.evaluate(
                "single.setConfig({type:'custom:dhl-packstation-card',station:'1-67141189',show_exact:true})"
            )
            assert await single.locator(".count").first.inner_text() == "17 frei"
            await page.evaluate(
                "demoHass.states.sensor_ignored = {state:'0',attributes:{}}; single.hass={...demoHass}"
            )
            assert await single.locator(".tile").count() == 4
            await page.evaluate(
                "demoHass.states.sensor_ignored = undefined; delete demoHass.states.sensor_ignored; demoHass.states['sensor.renamed_189_stale_data'].state='on'; single.hass={...demoHass}"
            )
            assert await single.locator(".tile.unknown").count() == 4
            await page.evaluate(
                "demoHass.states['sensor.renamed_189_stale_data'].state='off'; single.hass={...demoHass}"
            )
            assert await single.locator(".tile.available").count() == 4
            await page.evaluate(
                "single.setConfig({type:'custom:dhl-packstation-card',station:'1-missing'})"
            )
            assert "nicht verfügbar" in await single.locator("ha-card").inner_text()
            await page.evaluate(
                "single.setConfig({type:'custom:dhl-packstation-card',title:'<img src=x onerror=alert(1)>'}); single.hass={states:{},locale:{language:'de'}}"
            )
            assert await single.locator("img").count() == 0
            assert "keine Packstation" in await single.locator("ha-card").inner_text()
            await page.evaluate(
                "single.hass=makeHass(); single.setConfig({type:'custom:dhl-packstation-card',station:'1-67141189'})"
            )
            await page.evaluate(
                "multi.setConfig({type:'custom:dhl-packstation-overview-card',stations:['1-67141189']})"
            )
            assert await multi.locator(".station").count() == 1
            await page.evaluate(
                "multi.setConfig({type:'custom:dhl-packstation-overview-card',stations:['1-67141189','1-missing','1-33104182','1-67141189']})"
            )
            assert await multi.locator(".station").evaluate_all(
                "items => items.map(item => item.getAttribute('aria-label'))"
            ) == ["Packstation 189", "Packstation 182"]
            checks.append(
                "selection, exact counts, stale, recovery, empty, escaped title and more-info"
            )
            await page.evaluate(
                "window.editor = document.createElement('dhl-packstation-card-editor'); editor.setConfig({type:'custom:dhl-packstation-card',station:'1-67141189'}); editor.hass=makeHass(); editor.addEventListener('config-changed',e=>window.edited=e.detail.config); document.querySelector('#editor').replaceChildren(editor)"
            )
            editor = page.locator("dhl-packstation-card-editor")
            assert await editor.locator('input[name="show_station_map"]').count() == 0
            await editor.locator('input[name="show_exact"]').check()
            assert await page.evaluate("window.edited.show_exact") is True
            notice = editor.locator('input[name="show_disclaimer"]')
            assert await notice.is_checked()
            await notice.uncheck()
            assert await page.evaluate("window.edited.show_disclaimer") is False
            await editor.locator('select[name="station"]').select_option("1-33104182")
            assert await page.evaluate("window.edited.station") == "1-33104182"
            await page.evaluate(
                """() => {
                    editor.setConfig({type:'custom:dhl-packstation-overview-card'});
                    editor.addEventListener('config-changed', e => multi.setConfig(e.detail.config));
                }"""
            )
            await editor.locator('input[name="stations"]').first.check()
            assert len(await page.evaluate("window.edited.stations")) == 1
            await editor.locator('input[name="stations"][value="1-67141189"]').check()
            name_field = editor.get_by_role(
                "textbox", name="Anzeigename: Packstation 189", exact=False
            )
            rename = editor.get_by_role(
                "button", name="Name ändern: Packstation 189", exact=False
            )
            assert await name_field.count() == 0
            await rename.click()
            assert await name_field.evaluate(
                "el => el === el.getRootNode().activeElement"
            )
            assert await name_field.get_attribute("placeholder") == "ALDI-Markt"
            await name_field.fill("  Markt <West>  ")
            assert await page.evaluate("window.edited.station_names") == {
                "1-67141189": "Markt <West>"
            }
            assert await multi.locator(".station-name").all_text_contents() == [
                "182 · Lidl Markt",
                "189 · Markt <West>",
            ]
            await rename.click()
            assert await name_field.count() == 0
            assert await multi.locator(".note").count() == 1
            await notice.uncheck()
            assert await multi.locator(".note").count() == 0
            await notice.check()
            assert await multi.locator(".note").count() == 1
            columns = multi.locator(".compare-head span")
            assert await columns.all_text_contents() == ["Station", "S", "M", "L", "XL"]
            await editor.locator('input[name="show_size_s"]').uncheck()
            await editor.locator('input[name="show_total"]').check()
            assert await columns.all_text_contents() == [
                "Station",
                "M",
                "L",
                "XL",
                "Gesamt",
            ]
            assert await multi.locator(".total-metric").all_text_contents() == [
                "3",
                "29",
            ]
            total_up = editor.get_by_role(
                "button", name="Nach oben verschieben: Gesamt", exact=True
            )
            for _ in range(4):
                await total_up.click()
            assert await columns.all_text_contents() == [
                "Station",
                "Gesamt",
                "M",
                "L",
                "XL",
            ]
            assert (
                await multi.locator(".station")
                .last.locator(".metric")
                .first.inner_text()
                == "29"
            )
            assert await page.evaluate("window.edited.column_order") == [
                "total",
                "s",
                "m",
                "l",
                "xl",
            ]
            await page.evaluate("editor.setConfig(structuredClone(window.edited))")
            assert await total_up.get_attribute("aria-disabled") == "true"
            assert await multi.locator(".station-toggle").last.evaluate("""button => {
                const center = el => {
                    const rect = el.getBoundingClientRect();
                    return rect.top + rect.height / 2;
                };
                return Math.abs(center(button) - center(button.querySelector(".station-name"))) < 1;
            }""")
            await page.evaluate("""() => {
                const hass = makeHass();
                for (const [id, state] of Object.entries(hass.states)) {
                    if (id.startsWith("sensor.renamed_189_")) state.attributes.location_type = "POSTSTATION";
                }
                hass.states["sensor.renamed_189_source_timestamp"].attributes.collection_times = {mon: ["08:00"]};
                multi.hass = hass;
            }""")
            assert not await multi.locator(".overview-schedule").count()
            await editor.locator('input[name="show_access_hours"]').check()
            await editor.locator('input[name="show_collection_times"]').check()
            update_display = editor.locator('select[name="update_display"]')
            await update_display.select_option("absolute")
            await page.evaluate(
                "multi._updateSchedules(new Date('2026-11-16T07:30:00+01:00'))"
            )
            schedule = await multi.locator(".station-toggle").last.inner_text()
            assert "Jetzt zugänglich · bis 21:00" in schedule
            assert "Briefkastenleerung: heute, 08:00" in schedule
            assert "Zuletzt aktualisiert:" in schedule
            assert await multi.locator(".overview-schedule").count() == 5
            assert await multi.evaluate("""card => {
                const button = card.shadowRoot.querySelector(".station:last-child .station-toggle");
                button.click();
                card._updateSchedules(new Date("2026-11-15T10:00:00+01:00"));
                return button.isConnected && button.getAttribute("aria-expanded") === "true"
                    && button.querySelector(".overview-collection").textContent === "Briefkastenleerung: morgen, 08:00";
            }""")
            await multi.locator(".station-toggle").last.click()
            await editor.locator('input[name="show_access_hours"]').uncheck()
            await editor.locator('input[name="show_collection_times"]').uncheck()
            await update_display.select_option("relative")
            await page.evaluate("""() => {
                const hass = makeHass();
                hass.states["sensor.renamed_189_source_timestamp"].state = "2026-11-16T07:12:00+01:00";
                multi.hass = hass;
                multi._updateSchedules(new Date("2026-11-16T07:30:00+01:00"));
            }""")
            assert (
                "vor 18" in await multi.locator(".overview-relative").last.inner_text()
            )
            assert await multi.locator(
                ".overview-relative .update-clock"
            ).last.is_visible()
            await page.evaluate("""() => {
                const hass = makeHass();
                hass.states["sensor.renamed_189_stale_data"].state = "on";
                multi.hass = hass;
            }""")
            assert (
                await multi.locator(".overview-relative").last.inner_text()
                == "Daten veraltet"
            )
            await update_display.select_option("off")
            await page.evaluate("multi.hass = makeHass()")
            favorite = editor.locator('input[name="favorites"][value="1-67141189"]')
            await favorite.check()
            filter_button = multi.locator(".station-column-head").get_by_role(
                "button", name="Nur Favoriten"
            )
            await filter_button.click()
            assert await multi.locator(".station:visible").count() == 1
            await page.evaluate("multi.hass = makeHass()")
            assert await filter_button.get_attribute("aria-pressed") == "true"
            favorite_state_after_recreate = """() => {
                const card = document.createElement("dhl-packstation-overview-card");
                card.setConfig(structuredClone(window.edited));
                card.hass = makeHass();
                return {
                    pressed: card.shadowRoot.querySelector(".favorite-filter").getAttribute("aria-pressed"),
                    visible: card.shadowRoot.querySelectorAll(".station:not([hidden])").length,
                };
            }"""
            assert await page.evaluate(favorite_state_after_recreate) == {
                "pressed": "true",
                "visible": 1,
            }
            await multi.locator(".station:visible .station-toggle").click()
            google = editor.get_by_role("checkbox", name="Google Maps")
            apple = editor.get_by_role("checkbox", name="Apple Karten")
            osm_option = editor.get_by_role("checkbox", name="OpenStreetMap")
            await apple.uncheck()
            assert await multi.locator(
                ".station:visible .directions a"
            ).all_text_contents() == ["Google Maps"]
            await osm_option.check()
            assert await multi.locator(
                ".station:visible .directions a"
            ).all_text_contents() == ["Google Maps", "OpenStreetMap"]
            osm = multi.locator(".station:visible").get_by_role(
                "link", name="OpenStreetMap", exact=False
            )
            assert (await osm.get_attribute("href")).startswith(
                "https://www.openstreetmap.org/directions?to="
            )
            await google.uncheck()
            await osm_option.uncheck()
            assert await multi.locator(".station-detail .directions").count() == 0
            await apple.check()
            await google.check()
            await multi.locator(".station:visible .station-toggle").click()
            await filter_button.click()
            assert await multi.locator(".station:visible").count() == 2
            assert await page.evaluate(favorite_state_after_recreate) == {
                "pressed": "false",
                "visible": 2,
            }
            await favorite.uncheck()
            assert await filter_button.count() == 0

            title_toggle = editor.locator('input[name="show_title"]')
            collapse_toggle = editor.locator('input[name="collapsible"]')
            await title_toggle.uncheck()
            await multi.locator("summary.icon-only").click()
            assert not await multi.locator(".compare").is_visible()
            await collapse_toggle.uncheck()
            assert await multi.locator("summary,.card-heading").count() == 0
            assert await multi.locator(".compare").is_visible()
            await title_toggle.check()
            assert await multi.locator(".card-heading").is_visible()
            await collapse_toggle.check()
            await multi.locator("summary").click()
            assert await multi.locator(".compare").is_visible()
            assert (
                await multi.locator(".station-toggle").last.get_attribute(
                    "aria-expanded"
                )
                == "false"
            )
            await editor.locator('input[name="show_total"]').uncheck()
            await editor.locator('input[name="show_size_s"]').check()
            up = editor.get_by_role(
                "button", name="Nach oben verschieben: Packstation 189", exact=False
            )
            assert await up.evaluate("""button => {
                const buttons = [...button.closest('.station-option').querySelectorAll('button')];
                const reference = button.getBoundingClientRect();
                return buttons.length === 3 && buttons.every(control => {
                    const box = control.getBoundingClientRect();
                    const icon = control.querySelector('svg')?.getBoundingClientRect() ?? box;
                    return box.width === reference.width && box.height === reference.height
                        && Math.abs(box.left + box.right - icon.left - icon.right) < 1
                        && Math.abs(box.top + box.bottom - icon.top - icon.bottom) < 1;
                });
            }""")
            await up.focus()
            await page.keyboard.press("Enter")
            assert await page.evaluate("window.edited.stations") == [
                "1-67141189",
                "1-33104182",
            ]
            assert await multi.locator(".station").evaluate_all(
                "items => items.map(item => item.getAttribute('aria-label'))"
            ) == ["Packstation 189 · Markt <West>", "Packstation 182"]
            assert await up.evaluate("el => el === el.getRootNode().activeElement")
            assert await up.is_disabled()
            await page.keyboard.press("Enter")
            assert await page.evaluate("window.edited.stations") == [
                "1-67141189",
                "1-33104182",
            ]
            down = editor.get_by_role(
                "button", name="Nach unten verschieben: Packstation 189", exact=False
            )
            await down.click()
            assert await page.evaluate("window.edited.stations") == [
                "1-33104182",
                "1-67141189",
            ]
            await up.click()
            await page.evaluate(
                """() => {
                    const saved = JSON.parse(JSON.stringify(window.edited));
                    editor.setConfig(saved);
                    multi.setConfig(saved);
                    const hass = makeHass();
                    for (const entity of Object.keys(hass.states)) {
                        if (hass.states[entity].attributes.dhl_packstation_id === '1-67141189') delete hass.states[entity];
                    }
                    editor.hass = hass;
                    multi.hass = hass;
                }"""
            )
            assert await multi.locator(".station").count() == 1
            missing = editor.get_by_role(
                "checkbox", name="Station nicht verfügbar · 1-67141189"
            )
            assert await missing.is_checked()
            await editor.locator('input[name="stations"][value="1-35460101"]').check()
            assert await page.evaluate("window.edited.stations") == [
                "1-67141189",
                "1-33104182",
                "1-35460101",
            ]
            await missing.click()
            assert await page.evaluate("window.edited.stations") == [
                "1-33104182",
                "1-35460101",
            ]
            assert await missing.count() == 0
            await page.evaluate(
                """() => {
                    const config={...window.edited,stations:['1-67141189', ...window.edited.stations]};
                    editor.setConfig(config);
                    multi.setConfig(config);
                }"""
            )
            await page.evaluate("editor.hass=makeHass(); multi.hass=makeHass()")
            await rename.click()
            assert await name_field.input_value() == "Markt <West>"
            assert await multi.locator(".station-name").first.inner_text() == (
                "189 · Markt <West>"
            )
            await name_field.fill("")
            assert await page.evaluate("!Object.hasOwn(window.edited, 'station_names')")
            assert await multi.locator(".station-name").first.inner_text() == (
                "189 · ALDI-Markt"
            )
            assert await multi.locator(".station").evaluate_all(
                "items => items.map(item => item.getAttribute('aria-label'))"
            ) == ["Packstation 189", "Packstation 182", "Packstation 101"]
            for station_id in ["1-67141189", "1-33104182", "1-35460101"]:
                await editor.locator(
                    f'input[name="stations"][value="{station_id}"]'
                ).uncheck()
            assert await page.evaluate("window.edited.stations") == []
            assert await multi.locator(".station").evaluate_all(
                "items => items.map(item => item.getAttribute('aria-label'))"
            ) == ["Packstation 182", "Packstation 101", "Packstation 189"]
            checks.append(
                "visual editor names and order, keyboard focus, reload, missing station recovery and reset"
            )
            await page.evaluate(
                """() => {
                    const config={type:'custom:dhl-packstation-overview-card',stations:['1-67141189','1-33104182','1-35460101']};
                    editor.setConfig(config);
                    multi.setConfig(config);
                }"""
            )
            await page.set_viewport_size({"width": 320, "height": 1400})
            assert await editor.locator("fieldset").evaluate_all(
                "groups => groups.every(el => el.scrollWidth <= el.clientWidth + 1)"
            )
            await page.evaluate("single.hass=makeHass(); multi.hass=makeHass()")
            assert await single.locator(".week li").count() == 7
            assert await single.locator(".week li.missing").count() == 2
            assert await single.locator(".week li.none").count() == 1
            assert await single.locator(".station-summary strong").inner_text() == "29"
            assert await single.locator(".station-profile dd").all_text_contents() == [
                "Mit Display",
                "Mo–Sa07:00–21:00SoKeine Angabe",
            ]
            await single.locator(".week").screenshot(
                path=str(artifact_dir / "weekday-trend.png")
            )

            station_row = multi.get_by_role(
                "region", name="Packstation 189", exact=True
            )
            details = station_row.locator(".station-toggle")
            chevron_centered = """button => {
                const row = button.parentElement.getBoundingClientRect();
                const icon = button.querySelector('svg').getBoundingClientRect();
                return Math.abs(row.top + row.bottom - icon.top - icon.bottom) < 1;
            }"""
            assert await details.evaluate(chevron_centered)
            assert await details.get_attribute("aria-expanded") == "false"
            await details.click()
            assert await details.get_attribute("aria-expanded") == "true"
            assert await details.evaluate(chevron_centered)
            assert await multi.evaluate("""card => {
                const toggle = card.shadowRoot.querySelector('.station-toggle[aria-expanded="true"]');
                const detail = card.shadowRoot.getElementById(toggle.getAttribute("aria-controls"));
                card.hass = { ...card._hass };
                return toggle.isConnected && detail.isConnected && !detail.hidden;
            }""")
            await multi.evaluate("""card => {
                card.setConfig({ ...card._config, title: "Test", type: "custom:dhl-packstation-overview-card" });
            }""")
            assert await details.get_attribute("aria-expanded") == "true"
            assert await station_row.locator(".station-detail").is_visible()
            await multi.evaluate(
                """card => card.setConfig({ ...card._config, title: "" })"""
            )
            assert "Mo–Sa" in await station_row.locator(".station-profile").inner_text()
            await station_row.locator(".station-detail").screenshot(
                path=str(artifact_dir / "station-access.png")
            )
            for service, host in [
                ("Apple Karten", "maps.apple.com"),
                ("Google Maps", "www.google.com"),
            ]:
                route = urlparse(
                    await station_row.get_by_role(
                        "link", name=f"{service} · Packstation 189"
                    ).get_attribute("href")
                )
                assert route.hostname == host
                assert parse_qs(route.query)["destination"] == ["49.42,8.41"]
            await details.click()

            app_row = multi.get_by_role("region", name="Packstation 182", exact=True)
            await app_row.locator(".station-toggle").click()
            assert await app_row.locator(".station-profile dd").all_text_contents() == [
                "Ohne Display · per App",
                "Rund um die Uhr",
            ]
            await app_row.locator(".station-toggle").click()

            tools = multi.locator("dhl-packstation-tools")
            alarm_button = tools.locator('[data-panel="alarm"]')
            map_button = tools.locator('[data-panel="map"]')
            alarm_switch = editor.get_by_role("switch", name="Paketalarm anzeigen")
            map_switch = editor.get_by_role("switch", name="Standortkarte anzeigen")
            assert await alarm_switch.is_checked() and await map_switch.is_checked()
            await map_switch.focus()
            await page.keyboard.press("Space")
            assert await page.evaluate("window.edited.show_station_map") is False
            assert await map_button.count() == 0 and await alarm_button.count() == 1
            await alarm_switch.uncheck()
            assert await page.evaluate("window.edited.show_package_alarm") is False
            assert not await tools.is_visible()
            assert await multi.locator(".station").count() == 3
            await alarm_switch.check()
            assert await alarm_button.count() == 1 and await map_button.count() == 0
            await map_switch.check()
            await page.evaluate("editor.setConfig(structuredClone(window.edited))")
            assert await alarm_switch.is_checked() and await map_switch.is_checked()
            assert await map_button.count() == 1
            assert not await page.evaluate("Boolean(window.mapConfig)")
            await alarm_button.focus()
            await page.keyboard.press("Enter")
            assert await alarm_button.get_attribute("aria-expanded") == "true"
            await tools.locator('input[name="s"]').fill("1")
            await tools.locator('input[name="m"]').fill("2")
            assert (
                await multi.locator(".compare-result").inner_text()
                == "1 von 3 Stationen passen"
            )
            compare_labels = await multi.locator(".compare-label").all_text_contents()
            assert compare_labels[0].startswith("Passt · Zugang")
            assert compare_labels[1:] == ["1× S fehlt", "Daten fehlen"]
            assert await tools.locator('input[name="m"]').evaluate(
                "el => el === el.getRootNode().activeElement"
            )
            access_switch = editor.locator('input[name="show_access_hours"]')
            await access_switch.check()
            assert await multi.locator(".compare-label").first.inner_text() == "Passt"
            assert (
                await multi.locator(".overview-access.positive").first.inner_text()
                == "Zugang rund um die Uhr"
            )
            await access_switch.uncheck()
            assert await tools.locator(".station-fit").all_text_contents() == [
                "Passt",
                "Fehlt 1× S",
                "Daten fehlen",
            ]
            skipped_station = tools.locator('input[name="station"]').nth(1)
            await skipped_station.uncheck()
            assert (
                await multi.locator(".compare-label").nth(1).inner_text()
                == "Daten fehlen"
            )
            await skipped_station.check()
            assert (
                await tools.locator('option[value="none"]').inner_text()
                == "HA-Glocke (ohne Push)"
            )
            assert await tools.locator('select[name="notifier"]').evaluate(
                "el => el.getBoundingClientRect().height >= 44"
            )
            for width in (320, 1024):
                await page.set_viewport_size({"width": width, "height": 1400})
                assert await tools.locator(".alarm").evaluate(
                    "el => el.scrollWidth <= el.clientWidth + 1"
                )
            await page.set_viewport_size({"width": 320, "height": 1400})
            assert "Eigene Messungen" in await single.locator(".week").inner_text()
            await page.evaluate(
                """() => {
                    const hass=makeHass();
                    delete hass.states["sensor.renamed_189_free_total"];
                    const entity=hass.states["sensor.renamed_189_source_timestamp"];
                    entity.state="unknown";
                    entity.attributes.dhl_weekday_utilization={sun:2,mon:1,fri:3,sat:4};
                    single.hass=hass;
                }"""
            )
            forecast = single.locator(".forecast")
            assert await forecast.locator(".trend-value").all_text_contents() == [
                "1",
                "–",
                "–",
                "–",
                "3",
                "–",
                "2",
            ]
            assert (
                await forecast.locator("li.level-3").get_attribute("aria-label")
                == "Fr, Hohe Auslastung"
            )
            await forecast.screenshot(path=str(artifact_dir / "dhl-forecast.png"))
            await page.evaluate("single.hass=makeHass()")
            assert await single.locator(".forecast").count() == 0
            await multi.locator(".compare").screenshot(
                path=str(artifact_dir / "comparison.png")
            )
            await tools.locator('select[name="notifier"]').select_option(
                "mobile_app_test_phone"
            )
            await tools.screenshot(path=str(artifact_dir / "package-alarm.png"))
            await tools.get_by_role("button", name="Suche starten").click()
            call = await page.evaluate("window.lastCall")
            assert call == {
                "domain": "dhl_packstation",
                "action": "start_alarm",
                "data": {
                    "s": 1,
                    "m": 2,
                    "l": 0,
                    "xl": 0,
                    "stations": ["1-67141189", "1-33104182", "1-35460101"],
                    "notifier": "mobile_app_test_phone",
                    "navigation": ["apple", "google"],
                },
            }, call
            await page.evaluate("""() => {
                const hass = makeHass();
                hass.states["sensor.renamed_189_free_total"].attributes.alarm = {
                    status: "waiting", sizes: {s:1,m:2}, stations: ["1-67141189"]
                };
                multi.hass = hass;
            }""")
            await tools.get_by_role("button", name="Suche stoppen").click()
            assert await page.evaluate("window.lastCall.action") == "stop_alarm"
            assert (
                await alarm_button.locator(".tool-state").inner_text() == "Suche läuft"
            )
            await page.clock.set_fixed_time(datetime(2026, 11, 30, 21, tzinfo=UTC))
            await page.evaluate("multi.hass = makeHass()")
            await tools.locator('input[name="s"]').fill("1")
            await tools.locator('input[name="m"]').fill("2")
            await tools.get_by_role("checkbox", name="Größere Fächer erlauben").check()
            await tools.get_by_role(
                "checkbox", name="Nur während der Zugangszeit melden"
            ).check()
            assert (
                await multi.locator(".station").first.get_attribute("aria-label")
                == "Packstation 182"
            )
            assert (
                await multi.locator(".compare-label").first.inner_text()
                == "Passt · Zugang rund um die Uhr"
            )
            assert (
                await multi.locator(".compare-result").inner_text()
                == "1 von 3 Stationen passen"
            )
            assert (
                "Fächer passen · Zugang ab"
                in await station_row.locator(".compare-label").inner_text()
            )
            assert await station_row.locator(".closed-access").is_visible()
            await access_switch.check()
            assert await station_row.locator(".overview-access.closed").is_visible()
            assert await station_row.locator(".closed-access").count() == 0
            await access_switch.uncheck()
            await app_row.locator(".station-toggle").click()
            assert (
                await app_row.locator(".trip-assignment").inner_text()
                == "1× S im Fach XL"
            )
            await multi.screenshot(path=str(artifact_dir / "trip-overview.png"))
            await tools.get_by_role("button", name="Suche starten").click()
            assert await page.evaluate("window.lastCall.data.allow_larger")
            assert await page.evaluate("window.lastCall.data.require_access")
            await page.evaluate("""() => {
                const hass = makeHass();
                for (const key of Object.keys(hass.states)) {
                    if (key.endsWith("free_total")) delete hass.states[key];
                }
                hass.states["sensor.renamed_182_source_timestamp"].attributes.alarm = {
                    status: "waiting", sizes: {s: 1, m: 2}, stations: ["1-33104182"],
                    allow_larger: true, require_access: true,
                };
                multi.hass = hass;
            }""")
            assert await tools.get_by_role("button", name="Suche stoppen").is_visible()
            assert (
                await multi.locator(".compare-result").inner_text()
                == "1 von 1 Stationen passen"
            )
            await page.evaluate("multi.hass = makeHass()")
            await map_button.click()
            assert await alarm_button.get_attribute("aria-expanded") == "false"
            assert await map_button.get_attribute("aria-expanded") == "true"
            await tools.locator(".map-content ha-card").wait_for()
            assert await page.evaluate("window.mapConfig.type") == "map"
            assert (
                await page.evaluate("window.mapConfig.entities[0].label_mode")
                == "state"
            )
            assert (
                await page.evaluate("window.mapConfig.entities[0].entity")
                == "sensor.renamed_189_free_total"
            )
            assert await tools.locator(".map").get_by_role("link").count() == 2
            await alarm_button.click()
            assert not await tools.locator(".map").is_visible()
            await map_button.click()
            await tools.locator(".map-content ha-card").wait_for()
            assert await tools.locator(".map-content ha-card").count() == 1
            await map_switch.uncheck()
            assert await tools.locator(".map-content").count() == 0
            assert (
                await multi.get_by_role("region", name="Packstation 189", exact=True)
                .locator(".directions a")
                .count()
                == 2
            )
            await map_switch.check()
            checks.append(
                "independent switches, keyboard toolbar, alarm actions, DHL weekday outlook and lazy HA map"
            )
            axe_path = os.environ.get("AXE_CORE_PATH")
            if axe_path:
                await page.evaluate("""() => {
                    const hass = makeHass();
                    hass.states["sensor.renamed_189_source_timestamp"].attributes.dhl_weekday_utilization = {mon:1,tue:2,sun:3};
                    single.hass = hass;
                    multi.hass = hass;
                }""")
                await (
                    multi.get_by_role("region", name="Packstation 189", exact=True)
                    .locator(".station-toggle")
                    .click()
                )
                assert await multi.locator(".forecast").is_visible()
                await page.add_script_tag(path=axe_path)
                for panel in (alarm_button, map_button):
                    await panel.click()
                    violations = await page.evaluate(
                        "async () => (await axe.run(document, {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(v=>({id:v.id,impact:v.impact,nodes:v.nodes.map(n=>n.target)}))"
                    )
                    assert not violations, json.dumps(violations)
                checks.append("axe WCAG 2.1 A/AA")
            await page.set_viewport_size({"width": 520, "height": 1800})
            await editor.screenshot(
                path=str(artifact_dir / "overview-order-editor.png")
            )
            feature_page = await browser.new_page()
            feature_page.on("pageerror", lambda error: errors.append(str(error)))
            await feature_page.goto(
                f"http://127.0.0.1:{server.server_port}/tests/frontend/preview.html"
            )
            await feature_page.evaluate("window.ready")
            await check_feature_cards(feature_page, artifact_dir)
            checks.append(
                "favorite editor, alternatives, status, saved templates and alarm expiry"
            )
            assert not errors, errors
            await browser.close()
    finally:
        server.shutdown()
        server.server_close()
    result = {
        "engine": engine,
        "checks": checks,
        "console_errors": errors,
        "fixtures": True,
    }
    (artifact_dir / "browser-results.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
