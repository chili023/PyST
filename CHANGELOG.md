# Änderungen

Alle Versionen von PyST, neueste zuerst. Download: [Releases](https://github.com/chili023/PyST/releases).

## 1.5.2 – 27.12.2026

**Firmware:** keine neue nötig (Basis ab 0.4.1)

### Neu
- **Übersetzung aus Reifen und Gang:** Reifen wählen, Primär-, Gang- und Sekundärübersetzung als Zahl oder Zähne eintragen, PyST rechnet die Übersetzung aus.
- **Reifenliste:** feste Auswahl für Vespa, Yamaha R6 und Simson, dazu eigene Reifen mit gemessenem Umfang.
- **Setup:** neue Felder „Gangübersetzung“ und „Reifenumfang [mm]“, Knopf „Reifen wählen …“.

### Behoben
- **Punkt und Komma:** Zahlenfelder nehmen beide als Dezimalzeichen. Auf deutschen Rechnern wurde aus „7.84“ bisher 78.

### Hinweis
- Mit automatischen Tests geprüft, noch nicht am Prüfstand.

Ausführlich: [Release Notes 1.5.2](docs/RELEASE_NOTES_1.5.2.md)

## 1.5.1 – 21.12.2026

**Firmware:** keine neue nötig (Basis ab 0.4.1)

### Neu
- **Lambda ohne Motor schaltet von selbst ab,** wenn Lambda 20 s lang ohne Unterbrechung über 1,6 steht (Motor aus, Sonde misst Luft).
- Die große Lambda-Anzeige wird dabei gelb und zählt herunter.
- Die Regel gilt nicht im Lauf und nicht, solange die Basis den Motor erkennt.

### Hinweis
- Die Abschaltung macht PyST. Fällt der PC aus, heizt die Sonde weiter, bis die Basis stromlos ist.
- Mit automatischen Tests geprüft, nicht an der Basis.

Ausführlich: [Release Notes 1.5.1](docs/RELEASE_NOTES_1.5.1.md)

## 1.5 – 21.12.2026

**Firmware:** Basis STM 0.4.1 empfohlen (Einstellungen › Software & Firmware › Aktualisieren)

### Neu
- **Wasted Spark:** Haken in den Lauf-Einstellungen, rechnet mit 1 Zündimpuls je Umdrehung und wird im Setup gespeichert.
- **Lambda ohne Motor:** Knopf „Lambda ein / Lambda aus“ mit großer Anzeige, zum Beispiel für den Leerlauf (Basis ab 0.4.1).
- **Übersetzung:** Fenster neu aufgeteilt in Manuell und Automatik, zeigt beim Einmessen die Empfindlichkeit der Zange (Basis ab 0.4.1).
- **Ordner importieren:** legt Fahrzeuge und Setups aus den Ordnernamen an und überspringt doppelte Läufe.
- **Firmware-Seite:** eigene Firmware-Datei direkt in der Zeile des Geräts wählen und flashen.

### Hinweis
- Lambda nur bei warmem Abgas einschalten. Kondenswasser im kalten Auspuff kann die Sonde zerstören.

Ausführlich: [Release Notes 1.5](docs/RELEASE_NOTES_1.5.md)

## 1.4.4 – 16.11.2026

**Firmware:** keine neue nötig (Mega 3.2.0, PST-STM32 1.2.0, Basis 0.4.0)

### Neu
- **Klima-Prüfung:** Korrigiert wird nur mit plausiblem Klima (−30 … 55 °C, 700 … 1100 mbar), sonst rechnet PyST ohne Korrektur (k = 1).
- **Warnung,** wenn der Klimasensor nicht antwortet: beim Lauf, in der Statuszeile und neben START.
- **Auswertung:** Skala links für die angeklickte Kurve, Fähnchen mit Werten am Cursor.

### Behoben
- **PS und Nm fast doppelt so hoch,** wenn der Klimasensor nicht antwortete und 0 °C / 500 mbar eingetragen waren. Alte Läufe rechnet PyST beim Öffnen neu.

### Hinweis
- Antwortet der Sensor nicht: unter Verbindung › Geräte-Einstellungen `bme_addr` prüfen (0x76 oder 0x77).

Ausführlich: [Release Notes 1.4.4](docs/RELEASE_NOTES_1.4.4.md)

## 1.4.3 – 16.11.2026

**Firmware:** keine neue nötig (Mega 3.2.0, PST-STM32 1.2.0, Basis 0.4.0)

### Behoben
- **Leistungslauf während einer Dauermessung** stockte und endete nicht.
- **Klima 0 °C / 500 mbar** eines stummen Sensors wurde als Messwert übernommen.
- **Dauermessung ohne Telegramm** ließ sich nicht speichern (KeyError).

Ausführlich: [Release Notes 1.4.3](docs/RELEASE_NOTES_1.4.3.md)

## 1.4.2 – 11.11.2026

**Firmware:** Mega 3.2.0 und PST-STM32 1.2.0 für die Analogeingänge, sonst keine neue nötig

### Neu
- **Laufstart:** Klima messen, dann GO. Die Messung beginnt, sobald die Drehzahl 1 s lang steigt.
- **Anweisungen und Ergebnis groß** über dem Diagramm (GO, GAS WEG, Pmax/Mmax), Fähnchen am Cursor.
- **Fenster „Lauf fertig“:** Notiz und Setup-Werte nach dem Lauf nachtragen, Knopf „Lauf speichern“.
- **Läufe hinzufügen mit ＋** und **Ø automatisch mitteln** in der Seitenleiste Läufe.
- **Nachfrage vor START** bei unverändertem Setup.
- **Rollen-Kalibrierung:** teilt die Verluste in Rolle und Reifen/Kette/Getriebe auf.
- **Analogeingänge** von Basis, STM32 F446 und Arduino Mega benennen und umrechnen.
- **PDF-Bericht** druckt, was im Diagramm steht. **Ordner mit Unterordnern** importieren.
- **Software & Firmware:** zeigt installierte und verfügbare PyST-Version.

### Hinweis
- Ein Teil der Funktionen war bei der Freigabe noch nicht an der Hardware bestätigt, siehe Release Notes.

Ausführlich: [Release Notes 1.4.2](docs/RELEASE_NOTES_1.4.2.md)

## 1.4.1 – 09.11.2026

**Firmware:** Basis, Zange und Basis-ESP 0.4.0 · Enthält auch die Betas 1.3 und 1.4

### Neu
- **Neue Oberfläche** mit fünf Hauptreitern, Tag-, Nacht- und Auto-Thema und Statusleiste.
- **Messen:** Setup-Werte im Messbildschirm, Live-Kacheln, 5 Plätze für Läufe mit Schloss.
- **Übersetzung live abgleichen** mit dem Drehzahlmesser des Motorrads, neue Übersetzungsart Funkenmessung.
- **Auswertung:** Mittelwert aus mehreren Läufen, Werte am Cursor, Setup-Vergleich.
- **PyST-Basis und Funk-Zange** per USB oder WLAN, Tasten der Zange frei belegbar, WLAN-Steckdosen (aus 1.4).
- **Ausrollversuch:** Verlustmoment und Motorleistung neben der Radleistung (aus 1.4).
- **Firmware aus PyST flashen:** Basis, Zange, Arduino Mega und STM32 F446, Updates der Basis und Zange signiert.
- **Oszi / Dauermessung,** Fehlerkanäle, Läufe weitergeben als `.pyst` oder HTML (aus 1.3).

### Hinweis
- Beim ersten Start installiert das Startskript das Paket `cryptography` (Internet nötig). Klappt das nicht, `PyST/.venv` löschen und neu starten.
- Die Zange nie am laufenden Motor per USB anschließen: Sie ist dann galvanisch mit dem PC verbunden.
- Ein Teil der Funktionen war bei der Freigabe noch nicht an der Hardware bestätigt, siehe Release Notes.

Ausführlich: [Release Notes 1.4.1](docs/RELEASE_NOTES_1.4.1.md)

## 1.2 – 08.10.2026

**Firmware:** unverändert (PST-STM32 1.0, Mega-Sketch 3.0.0)

### Neu
- **Das Projekt heißt durchgehend PyST:** Repository `chili023/PyST` (alte Links leiten weiter), Fenstertitel, Doku und Firmware-Kommentare.
- **Übersetzung im eigenen Dialog:** Der Knopf im Reiter Messen zeigt die eingestellte Übersetzung. Eintragen geht auch ohne verbundenes Messboard.

### Hinweis
- Ein vorhandener Datenordner `~/SimpleDyno` zieht beim ersten Start automatisch nach `~/PyST` um. Datenbank, Läufe und Einstellungen bleiben erhalten.

## 1.1 – 30.09.2026

**Firmware:** unverändert (PST-STM32 1.0, Mega-Sketch 3.0.0)

### Neu
- **Übersetzung einmessen:** Verlauf über der Messzeit, rote Linie = getrimmter Mittelwert, per Ziehen, Klicken oder Eingabe anpassbar.
- **Anzeigen und Diagramme frei belegbar,** Achsgrenzen direkt an den Achsen eintippen, auch für λ/EGT.
- **Verbinden im Hauptfenster:** Messboard mit PST-Firmware wird automatisch erkannt und verbunden.
- **Layout wird gespeichert:** Fenster, Aufteilungen und Spalten, im Auswerter speicherbare Layouts.
- **Steuergerät (rusEFI) als zweite Datenquelle** (experimentell): gewählte Kanäle werden mit dem Lauf gespeichert.
- Import, PDF-Bericht und CSV-Export sind in die Auswertung gewandert.

### Behoben
- „Übersetzung gefiltert“ war beim Beschleunigen etwas zu groß.
- Die Kanalauswahl im Auswerter ging verloren, wenn ein Lauf ohne diesen Kanal geladen wurde.

### Hinweis
- Von 1.0 kommend einmal die neuen Pakete installieren: `./.venv/bin/pip install -r requirements.txt` im Ordner `PyST` (Windows: `.venv\Scripts\pip install -r requirements.txt`).
