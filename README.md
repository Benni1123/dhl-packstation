# DHL Packstation

[English README](README.en.md) · [Aktueller stabiler Release](https://github.com/TimMixedIt/dhl-packstation/releases/latest) · [Installationsanleitung](docs/INSTALLATION_DE.md)

Diese Home-Assistant-Integration zeigt freie Fächer in den Größen **S, M, L und XL** an DHL-Packstationen, DHL-Poststationen und von DHL gelisteten DeinFach-Automaten in Deutschland. Du kannst mehrere Standorte vergleichen, Zugangszeiten nachsehen und dich benachrichtigen lassen, sobald deine Pakete an einer Station Platz haben.

Die Integration ist ein unabhängiges Community-Projekt.

<!-- ha-marketplace:exclude-start -->
[![DHL Packstation im eigenen Home Assistant öffnen](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=TimMixedIt&repository=dhl-packstation&category=integration)
<!-- ha-marketplace:exclude-end -->

## Installation

1. Öffne **DHL Packstation** über den Button oder über **Einstellungen → Marketplace**. Bei Home Assistant vor 2026.11 findest du die Integration in **HACS**. Wähle **Installieren** im Marketplace bzw. **Herunterladen** in HACS.
2. Starte Home Assistant neu und öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen → DHL Packstation**.
3. Gib die **PLZ der Station** und die Stationsnummer ein. Lässt du die Nummer leer, kannst du Packstationen, Poststationen und DeinFach-Automaten in der Umgebung suchen. Die Umgebungssuche lässt sich nach **Stationstyp** und **Nur Stationen mit Display** filtern. Die Treffer zeigen die Bedienungsart, sofern DHL sie liefert. Bereits eingerichtete Stationen werden ausgeblendet. Für weitere Stationen fügst du die Integration erneut hinzu.

Voraussetzung ist **Home Assistant 2026.10.4 oder neuer**. Für eine selbst verwaltete Core-Installation brauchst du Python ab 3.14.2. Home Assistant muss `www.dhl.de` per HTTPS erreichen können. Die Einrichtung nutzt den öffentlichen DHL-Standortfinder. Ein DHL-Konto oder Entwicklerschlüssel ist dafür entbehrlich.

Zum Update von einer Beta oder einer älteren Version wählst du bei Bedarf **0.6.0** in der Versionsauswahl. Nach dem Update Home Assistant neu starten und das Dashboard neu laden. Die Integration übernimmt vorhandene Stationen, Entitäts-IDs und Karteneinstellungen.

Für die manuelle Installation entpackst du das Installations-ZIP des Releases und kopierst `custom_components/dhl_packstation` in den Home-Assistant-Konfigurationsordner. Die Datei `manifest.json` muss direkt in `custom_components/dhl_packstation` liegen. Danach folgst du ab Schritt 2 der Einrichtung. [Ausführliche Installationsanleitung](docs/INSTALLATION_DE.md)

## Sensoren und Datenstand

Pro Station legt die Integration ein Gerät mit sieben Entitäten an.

| Entität | Inhalt |
| --- | --- |
| Freie Fächer S, M, L und XL | Je Größe ein Sensor mit der exakten von DHL gemeldeten Anzahl |
| Freie Fächer gesamt | Summe bei vollständigen Fachzahlen sowie Standortkoordinaten und lokaler Wochentrend |
| DHL-Datenstand | Zeitpunkt der DHL-Messung sowie, soweit verfügbar, Zugangszeiten, Bedienung, Briefkastenleerung und DHL-Wochenauslastung |
| DHL-Daten veraltet oder fehlend | Diagnose für fehlende, zu alte oder unplausible Zeitstempel |

Home Assistant fragt pro Station alle 15 Minuten ab. Standardmäßig gelten Fachzahlen nach 60 Minuten als veraltet. Die Grenze lässt sich in den Integrationsoptionen auf 30 bis 1440 Minuten einstellen. Fehlende oder veraltete Fachzahlen erscheinen als **nicht verfügbar**. Eine gemeldete Null bedeutet **keine freien Fächer**. Die vier Fachsensoren und der Gesamtsensor unterstützen die Langzeitstatistik von Home Assistant.

<a name="dashboard-cards"></a>

## Dashboard-Karten

Die Integration lädt beide Karten automatisch. Wenn du die Integration gerade eingerichtet hast, lade das Dashboard neu. Wähle dann **Dashboard bearbeiten → Karte hinzufügen**.

- **DHL Packstation · Freie Fächer** zeigt eine Station mit Fachgrößen, Datenstand, Bedienung und Zugangszeiten.
- **DHL Packstation · Mehrere Stationen** vergleicht mehrere Standorte und bietet Paketalarm und Standortkarte. Ein Tipp auf den Stationsnamen öffnet Adresse, Zugangszeiten und Routenlinks.

Bei Poststationen zeigen die Stationsdetails unter **Zugangszeiten** auch die **Briefkastenleerung**, sofern DHL Leerungszeiten meldet.

Im Karteneditor legst du die Stationen und ihre Reihenfolge fest. Ohne Auswahl sortiert die Karte alle eingerichteten Stationen nach PLZ und Nummer. Unter **Anzeige** kannst du in beiden Karten genaue Fachzahlen einschalten und den Hinweis zu freien Fächern ausblenden. In der Mehrstationskarte kannst du außerdem Paketalarm und Standortkarte separat ein- oder ausblenden. Ein laufender Alarm läuft beim Ausblenden weiter. Der optionale **Kurzstatus** zeigt direkt an der Stationszeile regulären Zugang, den DHL-Datenstand oder die nächste reguläre Briefkastenleerung.

| Einzelkarte | Mehrstationskarte |
| --- | --- |
| ![Einzelkarte mit Beispieldaten](docs/images/single-dark.png) | ![Mehrstationskarte mit Beispieldaten](docs/images/overview-dark.png) |

Der visuelle Editor reicht für die Einrichtung aus. Alternativ kannst du die Mehrstationskarte so in YAML konfigurieren:

```yaml
type: custom:dhl-packstation-overview-card
stations:
  - "1-67141189"
  - "1-33104182"
show_station_map: false
show_package_alarm: true
```

Für die Einzelkarte nutzt du `type: custom:dhl-packstation-card` und `station` mit einer Stationskennung. Die Kennung findest du im Entitätsattribut `dhl_packstation_id`.

Im Editor der Mehrstationskarte kannst du unter **Stationen auswählen** über das Stiftsymbol eigene Anzeigenamen eintragen. Sie gelten nur für diese Karte. Leere Felder verwenden weiterhin den DHL-Standortnamen oder den Ort.

Im Karteneditor markierst du über den Stern deine **Favoriten**. Wenn keiner für den eingegebenen Bedarf passt, kannst du passende Alternativen aus der Stationsauswahl der Karte einblenden. Die Stationsauswahl im Alarm entscheidet, welche Stationen überwacht werden.

## Paketalarm und Stationsvergleich

1. Öffne als Home-Assistant-Administrator den **Paketalarm** und gib deine Pakete ein, zum Beispiel **1× S und 2× M**. Die Übersicht zeigt sofort, welche ausgewählten Stationen alle Pakete aufnehmen können. Passende Stationen mit Zugang laut DHL-Wochenplan stehen zuerst. Ohne Paketeingabe gilt die gespeicherte Reihenfolge.
2. Optional kannst du **Größere Fächer erlauben**. Für jedes Paket wird höchstens ein freies Fach zugeordnet. Mit **Nur während der Zugangszeit melden** wartet die Suche zusätzlich auf ein bekanntes Zugangsfenster laut Wochenplan. Beide Optionen sind standardmäßig aus.
3. Wähle die Stationen und das Benachrichtigungsziel. **HA-Glocke (ohne Push)** legt eine Meldung in Home Assistant ab. Für Push wählst du ein Gerät mit der Home-Assistant-App.
4. Drücke **Suche starten**. Sobald eine ausgewählte Station passende und frische Fachzahlen meldet, bekommst du einmal eine Meldung. Ein Treffer kann sofort vorliegen. Die Suche übersteht einen Neustart. Mit **Suche stoppen** brichst du sie ab.
5. Der Treffer nennt die zugeordneten Fächer. Bei vorhandenen Koordinaten führen die Routenbuttons in der Push-Nachricht direkt zu **Apple Karten** oder **Google Maps**.

Über **Neue Vorlage** speicherst du Paketgrößen, Stationen, Empfänger und Suchoptionen für dein Home-Assistant-Konto. Die Vorlage lässt sich per Tipp laden und über **Suche anpassen** ändern. Unter **Suche endet** kannst du eine Dauer, das Tagesende oder eine Uhrzeit für heute in Deutschland wählen. Der Alarm endet dann auch ohne neue DHL-Daten und nach einem Neustart.

Automationen können den Paketalarm mit `dhl_packstation.start_alarm` und `dhl_packstation.stop_alarm` steuern. [Vorschau der Paketsuche mit Beispieldaten](docs/images/package-trip.png)

## Zugangszeiten, Standortkarte und Auslastung

Unter **Bedienung** steht, ob der Automat ein Display hat, per App bedient wird oder beides unterstützt. **Zugangszeiten** zeigt die regulären Zeiten am Standort. Liefert DHL nur Geschäftsöffnungszeiten, stehen sie separat unter **Öffnungszeiten**. Fehlende Angaben bleiben als unbekannt sichtbar. Feiertagsabweichungen sind im Wochenplan nicht enthalten.

Die **Standortkarte** lädt beim Öffnen. Für ausgewählte Stationen mit Koordinaten zeigt sie die Positionen auf einer gemeinsamen Karte. Die Routenlinks stehen auch in den Stationsdetails.

Die **DHL-Auslastung nach Wochentag** erscheint in beiden Karten, sofern DHL Werte meldet. Bei Stationen ohne DHL-Schätzung zeigt die Einzelkarte einen **Wochentrend** aus bis zu acht Wochen eigener Messungen. Pro Wochentag erscheint ein Wert, sobald mindestens zwei beobachtete Tage vorliegen.

## Fehlersuche und Datenquellen

- **Keine Fachzahlen:** Prüfe den DHL-Datenstand, den Diagnosesensor und bei Bedarf das Home-Assistant-Protokoll.
- **Station nicht gefunden:** Verwende die PLZ am Automaten. Die Integration prüft PLZ, Stationsnummer und Standorttyp gemeinsam.
- **Anfrage begrenzt:** Bei HTTP 429 pausiert die Integration mindestens 15 Minuten und berücksichtigt eine von DHL gemeldete längere Wartezeit.
- **Fach auf dem Weg belegt:** Die Zahlen zeigen den letzten gemeldeten Stand. Freie Fächer können sich bis zur Ankunft ändern.

Die Integration verwendet die öffentliche Schnittstelle der DHL-Webseite. Änderungen auf DHL-Seite können die Daten beeinflussen. [Quellen und Schnittstellendetails](docs/SOURCES.md)

Eine Station kannst du unter **Geräte & Dienste** entfernen. Für ein manuelles Update sicherst du den vorhandenen Integrationsordner, ersetzt ihn und startest Home Assistant neu. Zum Zurückwechseln auf den vorherigen Stand stellst du den gesicherten Ordner wieder her und startest erneut. [Anleitung zur manuellen Installation](docs/INSTALLATION_DE.md)

## Datenschutz

Bei der Einrichtung gehen PLZ und gegebenenfalls Stationsnummer an DHL. Danach fragt Home Assistant mit der öffentlichen Stationskennung ab. DHL sieht die IP-Adresse des anfragenden Systems. Wochenwerte und Paketalarm liegen auf deinem Home-Assistant-System. Geöffnete Karten können externe Kartendaten laden. Push-Nachrichten laufen über die Home-Assistant-App. Die Abfragen verwenden weder DHL-Zugangsdaten noch Sendungsnummern oder eine persönliche Postnummer.

## Entwicklung und Tests

Der GitHub-Prüflauf testet die Integration mit Home Assistant 2026.10.4 und 2026.11.1 sowie die Karten in Chromium und WebKit. Die Tests verwenden Home-Assistant-Testinstanzen und nachgebildete DHL-Antworten.

```sh
uv venv --python 3.14
uv pip install --python .venv/bin/python --group dev
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -c 'import homeassistant; import pytest; raise SystemExit(pytest.main(["-q", "--cov"]))'
node --test tests/frontend/*.test.mjs
```

[Praxistestplan](docs/TESTPLAN_DE.md) · [Release-Checkliste](docs/RELEASE_CHECKLIST.md)

## Lizenz

[MIT](LICENSE). DHL und Packstation sind Namen ihrer jeweiligen Rechteinhaber.
