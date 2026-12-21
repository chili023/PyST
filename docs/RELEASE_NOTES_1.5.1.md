# PyST 1.5.1 – Release Notes

Stand 21.12.2026. Enthält alles aus 1.5. Keine neue Firmware nötig (Basis ab 0.4.1).

## Lambda ohne Motor schaltet bei magerem Wert ab

- Läuft **Lambda ein** ohne erkannten Motor und steht Lambda **20 s lang ohne Unterbrechung über 1,6**, schaltet
  PyST die Heizung aus (`#LAMBDA 0`). So hoch steht der Wert, wenn der Motor aus ist und die Sonde Luft misst.
- Die große Lambda-Anzeige wird dabei gelb und zählt herunter: „über 1,6: aus in 12 s“. Fällt Lambda vorher wieder
  auf 1,6 oder darunter, beginnt die Zeit neu.
- Nach dem Abschalten steht im Band über dem Diagramm und in der Statuszeile: „Lambda aus: 20 s lang über 1,6, der
  Motor läuft nicht“.
- Es zählt nur ein echter Messwert. Solange die Sonde aufheizt und noch nichts misst, wird nicht abgeschaltet.
- Die Regel gilt nicht, solange die Basis den Motor erkennt (Zange oder Rolle) und nicht während eines Laufs. Dann
  gilt wie bisher die Abschaltung der Basis.
- Die Abschaltung macht PyST. Fällt der PC aus, heizt die Sonde weiter, bis die Basis stromlos ist.

## Tests

723 Tests bestanden, 1 übersprungen (Linux, Qt offscreen). Nicht an der Basis geprüft.
