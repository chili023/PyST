# PyST 1.5 – Release Notes

Stand 21.12.2026. Enthält alles aus 1.4.4. Getestet an der PyST-Basis rev31 mit Funk-Zange.

Neue Firmware für die PyST-Basis: **Basis STM 0.4.1** (im Firmware-Repo, Einstellungen › Software & Firmware ›
Aktualisieren). Sie bringt `#LAMBDA HAND` und die Empfindlichkeit der Zange in der `#ZANGE`-Zeile. Basis-ESP und
Zange bleiben bei 0.4.0, Mega 3.2.0 und PST-STM32 1.2.0 ebenso. Ohne Basis 0.4.1 läuft PyST 1.5 wie bisher, nur die
beiden neuen Funktionen fehlen.

## Wasted Spark

- Haken **Wasted Spark** ganz oben in Messen › Lauf-Einstellungen und unter Einstellungen › Rolle/Lauf.
- Mit Haken rechnet PyST mit 1 Zündimpuls je Umdrehung statt 0,5.
- Der Haken wird im gewählten Setup gespeichert und geht bei verbundener Basis an die Zange.

## Übersetzung

- Aufbau neu: oben **Manuell** (Wert eintragen oder „Von Hand abgleichen …“), darunter **Automatik**
  (Funkenmessung, Einmessen).
- Das Fenster „Übersetzung“ zeigt beim Einmessen die **Empfindlichkeit der Zange**: Stellung von RV1 gegen die
  Spitze der Funken, etwa einmal je Sekunde (Basis ab 0.4.1).

## Lambda ohne Motor

- Knopf **Lambda ein** / **Lambda aus** in der Kopfzeile von Messen und im Reiter Oszi / Dauermessung
  (`#LAMBDA HAND`). Die Sonde heizt dann auch ohne Zange und bei stehender Rolle, etwa im Leerlauf.
- Solange das läuft, steht auf Messen statt des Diagramms der **Lambda-Wert groß** da, darunter AFR bzw. Lambda und
  seit wann die Sonde heizt. Zu jeder vollen Minute blinkt die Anzeige 3 s gelb.
- **Diagramm zeigen** holt das Diagramm zurück, **Lambda groß zeigen** die große Anzeige. Im Lauf steht immer das
  Diagramm da.
- In der Dauermessung steht Lambda als Zahl neben dem Knopf, der Linienschreiber hat den Kanal „Lambda“. Wer AFR
  gewählt hatte, bekommt einmal Lambda an dessen Stelle; AFR bleibt unter „Kanäle …“ wählbar.
- Basis 0.4.1 schaltet nach 2 min auf Bereitschaft zurück. Mit Basis ab 0.4.2 heizt die Sonde ohne Zeitgrenze, bis
  **Lambda aus** gedrückt wird. Ältere Stände lehnen den Befehl ab, PyST meldet das.
- Achtung: Nur bei warmem Abgas einschalten. Kondenswasser im kalten Auspuff kann die Sonde zerstören.

## Firmware-Seite

- Im Expertenmodus gehören „Datei wählen“ und der Knopf derselben Zeile zusammen: Mit eigener Datei flasht die Zeile
  diese Datei, ✕ nimmt sie zurück. Bisher lud „Aktualisieren“ immer die Version aus dem Firmware-Repo.
- Die Kästen „Eigene Datei“ und „Erstflash“ entfallen. Der Erstflash fragt in der Zeile nach Datei bzw.
  Build-Ordner.

## Ordner importieren

- **Datei › Ordner importieren …** legt Fahrzeuge und Setups aus den Ordnernamen an und sortiert die Läufe ein.
- Doppelte Läufe werden erkannt und übersprungen, unlesbare Dateien am Ende genannt.

## Tests

722 Tests bestanden, 1 übersprungen (Linux, Qt offscreen).
