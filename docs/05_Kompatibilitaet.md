# Kompatibilität

Welche Messelektronik mit welcher Software läuft und wie das geprüft ist.

| Messelektronik | LabVIEW 3.2.1 | STM-LabVIEW 0.2.0 | PyST |
|---|---|---|---|
| STM32 + PST-STM32-Firmware 1.0 | ✅ am Prüfstand | ✅ Protokoll geprüft¹ | ✅ am Prüfstand |
| STM32 + PST-STM32-Firmware 1.1 / 1.2 | ✅ Format byte-identisch⁴ | ✅ Format byte-identisch⁴ | ✅ + PST-Diag 1 (ab PyST 1.3), Analogeingänge ab 1.2 |
| Arduino Mega + Sketch 3.0.0 | ✅ (Original) | Arduino-Modus² | ✅ im Simulator geprüft³ |
| Arduino Mega + Sketch 3.1.0 / 3.2.0 | ✅ Format byte-identisch⁴ | Arduino-Modus² | ✅ + PST-Diag 1 (ab PyST 1.3), Analogeingänge ab 3.2.0 |
| PyST-Basis + Funk-Zange (Firmware 0.3.x) | – | – | ✅ ab PyST 1.4, am Prüfstand |
| PyST-Basis + Funk-Zange (Firmware 0.4.0, signierte Updates) | – | – | ✅ ab PyST 1.4.1, im Simulator geprüft⁵ |

- ¹ 8-Byte-Befehle und 20-Byte-Binärtelegramm per Host-Test gegen die aus LabVIEW rekonstruierte Auswertung.
- ² Umschalter „Arduino<>STM“ der STM-LabVIEW, nicht getestet.
- ³ `SIM:mega` bildet den Sketch nach (Umschalten mit `m`, ganze Hz, 61 Hz); am echten Mega noch zu bestätigen.
- ⁴ Normales Telegramm per Host-Test geprüft (F446: gegen 1.0.0; Mega: zusätzlich im AVR-Simulator gegen
  Arduino `Serial.print`); am echten Gerät mit LabVIEW noch zu bestätigen.
- ⁵ Update-Format 2 und Zangen-/ESP-Update per USB gegen den Simulator und mit Host-Tests geprüft; an der Hardware noch zu bestätigen.
