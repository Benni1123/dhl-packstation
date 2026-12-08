"""Serve and load bundled cards without modifying the user's dashboards."""

from hashlib import sha256
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

STATIC_URL = "/dhl_packstation"


def _asset_revision(directory: Path) -> str:
    """Fingerprint the entry module and all of its relative imports."""
    digest = sha256()
    for module in sorted(directory.glob("*.js")):
        digest.update(module.name.encode())
        digest.update(sha256(module.read_bytes()).digest())
    return digest.hexdigest()[:16]


async def async_setup_cards(hass: HomeAssistant) -> None:
    """Register public code only; station data stays in authenticated HA states."""
    directory = Path(__file__).parent / "www"
    revision = await hass.async_add_executor_job(_asset_revision, directory)
    # A query string on cards.js does not change the URLs of its relative imports.
    module_url = f"{STATIC_URL}/{revision}"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(module_url, str(directory), False),
            StaticPathConfig(STATIC_URL, str(directory), False),
        ]
    )
    add_extra_js_url(hass, f"{module_url}/cards.js")
