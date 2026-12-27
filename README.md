# PyST

**Open-Source-Software für Rollenprüfstände.** PyST misst Leistung und Drehmoment, speichert jeden Lauf und vergleicht
Setups. Läuft auf Mac, Linux (auch Raspberry Pi) und Windows.

**Aktuelle Version: 1.5.2** · [Download](https://github.com/chili023/PyST/releases) · [Installation](INSTALL.md) ·
[Wiki](https://github.com/chili023/PyST/wiki) · [Änderungen](CHANGELOG.md)

![PyST: Messen während eines Laufs](docs/bilder/v142_messen_lauf.png)

> ⚠️ **PyST steuert den Motor nicht.** „GAS WEG“ ist nur ein Hinweis, Gas wegnehmen muss der Fahrer.
> Die Funk-Zange **nie am laufenden Motor per USB anschließen**, sie ist dann galvanisch mit dem PC verbunden.

## Neu in 1.5.2

- **Übersetzung aus Reifen und Gang:** PyST rechnet die Übersetzung aus Reifenumfang, Primär-, Gang- und
  Sekundärübersetzung.
- **Reifenliste** für Vespa, Yamaha R6 und Simson, dazu eigene Reifen.
- **Zahlenfelder** nehmen Punkt und Komma.

Alle Versionen: [CHANGELOG.md](CHANGELOG.md)

## Funktionen

| Bereich | Was PyST kann |
|---|---|
| **Messen** | Live-Kurve, große Anweisungen für den Fahrer, Pmax und Mmax direkt nach dem Lauf |
| **Übersetzung** | eintragen, aus Reifen und Gang rechnen, einmessen oder live am Drehzahlmesser abgleichen |
| **Fahrzeuge und Setups** | Datenbank mit Düsen, Zündung, Antrieb, Auspuff und mehr, zu jedem Lauf gespeichert |
| **Auswertung** | Läufe überlagern, Setups vergleichen, Mittelwerte bilden, PDF- und CSV-Export |
| **Verluste** | Ausrollversuch: Motorleistung neben der Radleistung |
| **Sensoren** | Klima, Lambda, Abgastemperatur, Analogeingänge, rusEFI-Steuergerät |
| **Fehlersuche** | Oszi und Dauermessung für Zündung und Rolle |
| **Weitergeben** | als `.pyst`-Datei oder als HTML-Datei für jeden Browser |
| **Firmware** | Messelektronik direkt aus PyST aktualisieren |

PyST rechnet wie LabVIEW 3.2.1, geprüft an sechs echten Läufen (gleiche Pmax auf 0,1 PS). LabVIEW-Läufe lassen sich
importieren.

| Auswertung | Übersetzung live abgleichen |
|---|---|
| ![Auswertung](docs/bilder/v141_auswertung.png) | ![Übersetzung live abgleichen](docs/bilder/v141_abgleich.png) |
| **Nacht-Thema** | **Oszi / Dauermessung** |
| ![Messen im Nacht-Thema](docs/bilder/v142_messen_cursor_nacht.png) | ![Oszi](docs/bilder/v141_oszi.png) |

## Schnellstart

Voraussetzung: Python 3.9 oder neuer. Beim ersten Start richtet sich PyST selbst ein (Internet nötig).

```bash
git clone https://github.com/chili023/PyST.git
cd PyST/PyST
./start_mac.command          # Linux: ./start_linux.sh   Windows: start_windows.bat
./start_mac.command --sim    # ohne Hardware: Simulator
```

**Update:** `git pull`, dann wie gewohnt starten. Datenbank, Läufe und Einstellungen in `~/PyST` bleiben erhalten.

## Unterstützte Messelektronik

| Gerät | Aktuelle Firmware | Verbindung |
|---|---|---|
| **PyST-Basis** mit Funk-Zündzange | Basis 0.4.1, Zange 0.4.0 | USB oder WLAN |
| **STM32 F446** (Nucleo-64) | PST-STM32 1.2.0 | USB |
| **Arduino Mega** | Sketch 3.2.0 | USB |

Die Firmware holt PyST selbst: **Einstellungen › Software & Firmware**. STM32 und Mega laufen auch mit LabVIEW, Details
unter [Kompatibilität](docs/05_Kompatibilitaet.md).

## Dokumentation

| Thema | Wo |
|---|---|
| Bedienung mit Bildern | [Wiki](https://github.com/chili023/PyST/wiki) |
| Installation und Flashen | [INSTALL.md](INSTALL.md) |
| Änderungen je Version | [CHANGELOG.md](CHANGELOG.md) |
| Programm im Detail, Kommandozeile, Aufbau des Codes | [PyST/README.md](PyST/README.md) |
| STM32-Firmware: Protokoll, Belegung, Einstellungen | [firmware/stm32/README.md](firmware/stm32/README.md) |
| Oszi- und Diagnosemodus PST-Diag 1 | [docs/04_PST_Diag_1.md](docs/04_PST_Diag_1.md) |
| Vergleichstest alt/neu | [PyST/TESTPLAN.md](PyST/TESTPLAN.md) |
| Geplante Weiterentwicklung | [docs/ROADMAP.md](docs/ROADMAP.md) |

**Ordner:** `PyST/` PC-Software · `firmware/` STM32 und Arduino Mega · `docs/` Technik und Wiki-Kopie

## Mitmachen

Fehler und Wünsche bitte als [Issue](https://github.com/chili023/PyST/issues). Bei Problemen hilft das Protokoll aus
**Einstellungen › Verbindung › Prüfen › Alles prüfen**.

## Herkunft und Lizenz

PyST ist aus dem Open-Source-Projekt [WildBugChilGru](https://github.com/gruaGit/WildBugChilGru) (Arduino Mega + LabVIEW)
hervorgegangen; Rechenweg und Mega-Protokoll sind daraus übernommen.

GNU General Public License v3, siehe [LICENSE](LICENSE).
