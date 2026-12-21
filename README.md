# PyST Firmware

Signierte, verschlüsselte Update-Dateien für die PyST-Hardware. PyST lädt `manifest.json`, zeigt „Update verfügbar“,
lädt die Datei, prüft Größe, SHA-256 und Signatur und flasht erst auf Knopfdruck.

| Ziel | Datei | Weg |
|---|---|---|
| Basis STM32G473 (`basis_stm`) | `pyst-basis-<version>.pystfw` | USB, Bootloader 2.0.0 |
| Basis ESP32-C3 (`basis_esp`) | `pyst-basis-esp-<version>.pystfw` | USB über den STM (`#ESPUPD`) |
| Zange ESP32-C3 (`zange`) | `pyst-zange-<version>.pystfw` | USB an der Zange (`#UPD`), nie am laufenden Motor |
| PST Arduino Mega 2560 (`mega`) | `pst-mega-<version>.hex` | USB, Arduino-Bootloader (avrdude, 115200) |
| PST STM32F446 Nucleo-64 (`stm32_f446`) | `pst-stm32-f446-<version>.bin` | USB, Datei auf das Laufwerk NODE_F446RE kopieren oder ST-Link |

Format 2: 256 Byte Kopf, Ed25519-signiert (Schlüssel 2), Nutzdaten AES-256-CTR. Die Geräte prüfen Signatur, Ziel,
Rollback und SHA-256 des Klartexts selbst. Ohne passenden Schlüssel im Gerät wird nichts angenommen.

Voraussetzung: einmal die Auslieferungs-Firmware per ST-Link (Basis STM) bzw. per esptool (Basis-ESP über die
ESP-Brücke, Zange über USB) aufgespielt. Ältere Stände können diese Dateien nicht annehmen.

Mega und F446 (ältere PST-Messelektronik) sind quelloffen und deshalb unverschlüsselt und unsigniert; PyST prüft
Größe und SHA-256 aus dem Manifest. Quellen, Lizenz (GPL v3) und Bibliotheken: chili023/PyST, Branch `release/1.4.2`
(ab der Freigabe `main`), Ordner `firmware/arduino-mega/PST_V3.2.0` und `firmware/stm32`. Beide Dateien sind aus
diesem Stand gebaut; der F446-Build ist bitgleich mit `firmware/stm32/bin/PST-STM32_v1.2.0.bin`.

Mega 3.2.0 und F446 1.2.0 können die Analogeingänge senden (`#CAP …;ai=…`, `#AI <hz>`, Zeilen `A;…`, PST-Diag 1
§11). Ohne `#AI` ist die Ausgabe wie bei 3.1.0 bzw. 1.1.0, LabVIEW merkt nichts. PyST ab 1.4.2 nutzt das.

Basis STM 0.4.1: `#LAMBDA HAND` (Lambda heizen ohne erkannten Motor, 2 min) und Empfindlichkeit der Zange in der `#ZANGE`-Zeile (`empf_mv`, `spitze_mv`, `agc`, `zrpm`). PyST ab 1.5 nutzt beides.

## Lizenzhinweise der enthaltenen Drittsoftware

| Software | Lizenz | in |
|---|---|---|
| TinyUSB 0.20.0 (hathach/tinyusb) | MIT | Basis STM |
| FreeRTOS-Kernel V11.2.0 | MIT | Basis STM |
| STM32CubeG4 1.6.3 (HAL/LL, CMSIS) | BSD-3-Clause bzw. Apache-2.0 | Basis STM |
| TweetNaCl 20140427 (Prüfpfad) | public domain | alle |
| tiny-AES-c (kokke) | Unlicense | alle |
| ESP-IDF 6.1 mit FreeRTOS, mbedTLS, lwIP, newlib und Espressif-Bibliotheken | Apache-2.0, MIT, BSD und Espressif-Lizenz | Basis-ESP, Zange |
| espressif/mdns | Apache-2.0 | Basis-ESP |

Die Lizenztexte stehen bei den jeweiligen Projekten. Der eigene Quellcode der Firmware für Basis und Zange ist nicht
veröffentlicht.
