# PyST-Wiki

PyST ist die PC-Software zum Rollenprüfstand für **Mac**, **Linux** (auch Raspberry Pi) und **Windows**. Sie misst
Leistung und Drehmoment, speichert jeden Lauf und hilft beim Vergleichen von Setups.

Stand: **PyST 1.5.2** · [Download](https://github.com/chili023/PyST/releases) · [Änderungen](https://github.com/chili023/PyST/blob/main/CHANGELOG.md)

![PyST: Messen während eines Laufs](https://raw.githubusercontent.com/chili023/PyST/main/docs/bilder/v142_messen_lauf.png)

> ⚠️ **PyST steuert den Motor nicht.** Erreicht der Motor *n Stop*, zeigt PyST nur **GAS WEG** – Gas wegnehmen
> muss der Fahrer. Die Funk-Zange **nie per USB anschließen, während der Motor läuft** (galvanische Verbindung zum PC).

## Einstieg

1. [Installation](Installation.md) – PyST auf den Rechner bringen
2. [Erste Schritte](Erste-Schritte.md) – mit dem Simulator ausprobieren, dann den Prüfstand verbinden
3. [Messen](Messen.md) – der erste Lauf

## Alle Seiten

| Seite | Inhalt |
|---|---|
| **Am Prüfstand** | |
| [Messen](Messen.md) | Lauf starten, Live-Werte, Ergebnis, Läufe im Diagramm |
| [Übersetzung](Übersetzung.md) | eintragen, aus Reifen und Gang rechnen, einmessen, live abgleichen, Funkenmessung |
| [Fahrzeuge und Setups](Fahrzeuge-und-Setups.md) | Datenbank mit Motor, Vergaser/ECU, Zündung, Antrieb und Reifen |
| [Ausrollversuch](Ausrollversuch.md) | Verluste bestimmen, Motorleistung neben der Radleistung |
| **Auswerten** | |
| [Auswertung](Auswertung.md) | Läufe überlagern, Setups vergleichen, Mittelwerte, PDF und CSV, Import |
| [Läufe weitergeben](Läufe-weitergeben.md) | `.pyst`-Datei oder HTML-Datei für jeden Browser |
| [Oszi und Dauermessung](Oszi-und-Dauermessung.md) | Störungen an Zündung und Rolle finden |
| **Einrichten** | |
| [Einstellungen](Einstellungen.md) | alle Unterreiter: Rolle/Lauf, Verbindung, Zange, Lambda, ECU, WiFi |
| [Analogeingänge](Analogeingänge.md) | Sensoren benennen und umrechnen, zum Beispiel Volt in bar |
| [PyST-Basis und Zange](PyST-Basis-und-Zange.md) | Funk-Zündzange, Tasten, Lambda-Heizung, WLAN, Steckdosen |
| [Firmware und Updates](Firmware-und-Updates.md) | PyST und Messelektronik aktualisieren |
| [Darstellung](Darstellung.md) | Tag, Nacht, Automatisch, Fenstergröße |
| **Hintergrund** | |
| [Rechenweg](Rechenweg.md) | Formeln, Filter, Fehlerkanäle |
| [Kommandozeile](Kommandozeile.md) | PyST ohne Oberfläche |
| [Fehlersuche](Fehlersuche.md) | häufige Fragen und Lösungen |

## Neu in 1.5.2

- **[Übersetzung aus Reifen und Gang](Übersetzung.md#aus-reifen-und-gang-rechnen):** Reifen wählen, Übersetzungen oder
  Zähne eintragen, fertig. Eigene Reifen lassen sich speichern.
- **Setup:** neue Felder „Gangübersetzung“ und „Reifenumfang [mm]“.
- **Zahlenfelder** nehmen Punkt und Komma.

Frühere Versionen: [Änderungen](https://github.com/chili023/PyST/blob/main/CHANGELOG.md)

## Noch nicht am Prüfstand bestätigt

- Arduino Mega und STM32 F446 aus PyST flashen
- Übersetzungsart **Funkenmessung**
- **Zangentasten** im Fenster „Übersetzung live abgleichen“
- **Rollen-Kalibrierung** mit abgehobenem Rad und Aufteilung der Verluste

Diese Funktionen sind nur im Simulator oder mit Tests geprüft. Rückmeldungen bitte über die [Issues](https://github.com/chili023/PyST/issues).
