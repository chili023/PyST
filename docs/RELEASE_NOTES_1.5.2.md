# PyST 1.5.2 – Release Notes

Stand 27.12.2026. Enthält alles aus 1.5.1. Keine neue Firmware nötig (Basis ab 0.4.1).

## Übersetzung aus Reifen und Gang

- Neues Fenster **Aus Reifen und Gang …** (Messen › Lauf-Einstellungen und Einstellungen › Rolle/Lauf): Reifen wählen,
  Primär-, Gang- und Sekundärübersetzung als Zahl (3,25) oder Zähne (65/20) eintragen. PyST rechnet daraus
  i = nKW/nRolle mit dem eingestellten Rollenumfang. Ein Zündsignal ist dafür nicht nötig.
- **Übernehmen** setzt die Übersetzung und stellt die Art auf **Manuell**. Mit dem Haken stehen Reifen und Antrieb danach
  auch im gewählten Setup.
- Feste Auswahl für Vespa, Yamaha R6 und Simson. Der Umfang ist aus der Größe gerechnet, belastet auf der Rolle ist er
  etwas kleiner.
- **Eigene Reifen** mit gemessenem Umfang lassen sich speichern und gelten für alle Fahrzeuge.
- Für Variomatik gibt es keine feste Übersetzung, dort hilft die Rechnung nicht.

## Setup

- Neue Felder **Gangübersetzung** und **Reifenumfang [mm]** in der Gruppe Antrieb.
- Der Knopf **Reifen wählen …** trägt Reifen und Umfang aus der Liste ein.

## Behoben

- Alle Zahlenfelder mit Nachkommastellen nehmen **Punkt und Komma**. Auf deutschen Rechnern wurde aus getipptem „7.84“
  bisher 78.

## Dokumentation

- README, Wiki-Startseite und Release-Beschreibungen aufgeräumt, neue Übersicht aller Versionen in
  [CHANGELOG.md](../CHANGELOG.md).

## Tests

742 Tests bestanden, 1 übersprungen (Linux, Qt offscreen). Noch nicht am Prüfstand geprüft.
