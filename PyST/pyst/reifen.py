"""
Uebersetzung nKW/nRolle aus Reifen und Antrieb (reine Funktionen und die Liste eigener Reifen, Fenster:
reifen_dialog.py).

Reifen und Rolle haben am Aufstandspunkt dieselbe Geschwindigkeit: nRad · URad = nRolle · URolle. Damit ist
  i = nKW / nRolle = Primaer · Gang · Sekundaer · URolle / URad

- VORGABEN: kleine feste Auswahl (Vespa, Yamaha R6, Simson). Der Umfang ist aus der Groesse gerechnet
  (Nennmass, umfang_aus_text), kein Herstellerwert. Belastet auf der Rolle ist er etwas kleiner.
- Eigene Reifen (Name, Umfang) liegen in der Datenbank (meta, META_EIGENE) und gelten fuer alle Fahrzeuge.
- Uebersetzungen duerfen als Zahl ("3,25"), Verhaeltnis ("3,25:1", "1:3,25") oder Zaehne ("65/20") dastehen.
"""
import json
import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

EIGENE = "Eigene Reifen"
META_EIGENE = "reifen_eigene"

# Setup-Felder (db.SETUP_FIELDS, Gruppe Antrieb), mit denen das Fenster arbeitet
F_PRIMAER, F_GANG, F_SEKUNDAER = "primaer", "gang_i", "sekundaer"
F_REIFEN, F_UMFANG = "reifen", "reifen_umfang_mm"
FELDER = (F_PRIMAER, F_GANG, F_SEKUNDAER, F_REIFEN, F_UMFANG)

UMFANG_MIN, UMFANG_MAX = 500.0, 3000.0        # [mm] sonst kein Zweiradreifen
STUFE_MIN, STUFE_MAX = 0.3, 20.0              # Uebersetzung einer Stufe


@dataclass(frozen=True)
class Reifen:
    name: str
    umfang: float                 # Abrollumfang [mm]
    gruppe: str = EIGENE
    hinweis: str = ""

    @property
    def eigener(self) -> bool:
        return self.gruppe == EIGENE


# ------------------------------------------------------------------------------------------------ Reifengroesse
_METRISCH = re.compile(r"(?<!\d)(\d{2,3})\s*/\s*(\d{2,3})(?:\s*[-/]\s*|\s*Z?[RB]\s*-?\s*|\s+)(\d{1,2})(?!\d|[.,/]\d)", re.I)
_BRUCH = {"¼": 0.25, "½": 0.5, "¾": 0.75, "1/4": 0.25, "1/2": 0.5, "3/4": 0.75}
_ZOLL = re.compile(r"(?<![\d.,/])(\d(?:[.,]\d{1,2})?)(?:\s*([¼½¾])|\s+([13]/[24]))?\s*[-xR]\s*(\d{1,2})(?!\d|[.,/]\d)", re.I)


def _groesse(text: str) -> Optional[Tuple[int, int, float]]:
    """Erste Reifengroesse im Text -> (Anfang, Ende, Nennumfang [mm]) oder None."""
    treffer = []
    for m in _METRISCH.finditer(text or ""):
        breite, hoehe, felge = int(m[1]), int(m[2]), int(m[3])
        if 50 <= breite <= 330 and 30 <= hoehe <= 110 and 4 <= felge <= 23:
            treffer.append((m.start(), m.end(), math.pi * (felge * 25.4 + 2.0 * breite * hoehe / 100.0)))
    for m in _ZOLL.finditer(text or ""):
        breite = float(m[1].replace(",", ".")) + _BRUCH.get(m[2] or m[3] or "", 0.0)
        felge = int(m[4])
        if 1.5 <= breite <= 6.0 and 4 <= felge <= 23:        # Zollgroessen: Hoehe = Breite
            treffer.append((m.start(), m.end(), math.pi * 25.4 * (felge + 2.0 * breite)))
    return min(treffer) if treffer else None


def umfang_aus_text(text: str) -> Optional[float]:
    """Nennumfang [mm] zu einer Reifengroesse im Text: "180/55 ZR17", "180/55-17", "3.50-10", "2 3/4-16". Gerechnet
    aus Felge und Reifenhoehe (Zollgroessen ohne Hoehenangabe: Hoehe = Breite). None = keine Groesse erkannt."""
    g = _groesse(text)
    return None if g is None else round(g[2], 1)


def _vorgabe(gruppe: str, groesse: str, hinweis: str) -> Reifen:
    return Reifen(groesse, float(round(umfang_aus_text(groesse) or 0.0)), gruppe, hinweis)


VORGABEN: Tuple[Reifen, ...] = tuple(_vorgabe(*v) for v in (
    ("Vespa", "3.00-10", "50er, Smallframe"),
    ("Vespa", "3.50-10", "PX, Largeframe"),
    ("Vespa", "90/90-10", "statt 3.00-10"),
    ("Vespa", "100/90-10", "statt 3.50-10"),
    ("Vespa", "100/80-10", "Sportreifen"),
    ("Vespa", "3.50-8", "ältere mit 8 Zoll"),
    ("Vespa", "120/70-10", "LX hinten"),
    ("Vespa", "130/70-12", "GTS hinten"),
    ("Yamaha R6", "180/55-17", "Serie hinten"),
    ("Yamaha R6", "180/60-17", "Rennreifen"),
    ("Simson", "2.75-16", "S50, S51, S70, Schwalbe"),
    ("Simson", "80/80-16", "Sportreifen"),
    ("Simson", "90/80-16", "Sportreifen breit"),
    ("Simson", "3.00-12", "SR50, SR80"),
))


# ------------------------------------------------------------------------------------------------ eigene Reifen
def eigene(db) -> List[Reifen]:
    """Gespeicherte eigene Reifen, nach Name sortiert. Kaputte Eintraege fallen heraus."""
    if db is None:
        return []
    try:
        roh = json.loads(db.get_meta(META_EIGENE) or "[]")
    except ValueError:
        roh = []
    out: Dict[str, Reifen] = {}
    for e in roh if isinstance(roh, list) else []:
        try:
            name, umfang = str(e["name"]).strip(), float(e["umfang_mm"])
        except (KeyError, TypeError, ValueError):
            continue
        if name and UMFANG_MIN <= umfang <= UMFANG_MAX:
            out[name] = Reifen(name, umfang)
    return sorted(out.values(), key=lambda r: r.name.lower())


def _schreiben(db, liste: List[Reifen]):
    db.set_meta(META_EIGENE, json.dumps([{"name": r.name, "umfang_mm": r.umfang} for r in liste], ensure_ascii=False))


def ist_vorgabe(name: str) -> bool:
    return any(r.name == name.strip() for r in VORGABEN)


def speichern(db, name: str, umfang: float) -> Reifen:
    """Eigenen Reifen ablegen (gleicher Name: ersetzen). ValueError mit Text, wenn das nicht geht."""
    name = " ".join((name or "").split())
    if not name:
        raise ValueError("Der Reifen braucht einen Namen.")
    if ist_vorgabe(name):
        raise ValueError(f"„{name}“ gehört zur festen Liste. Bitte einen eigenen Namen vergeben, z. B. „{name} gemessen“.")
    if not UMFANG_MIN <= umfang <= UMFANG_MAX:
        raise ValueError(f"Der Umfang muss zwischen {UMFANG_MIN:.0f} und {UMFANG_MAX:.0f} mm liegen.")
    r = Reifen(name, float(umfang))
    _schreiben(db, [e for e in eigene(db) if e.name != name] + [r])
    return r


def loeschen(db, name: str) -> bool:
    alt = eigene(db)
    neu = [r for r in alt if r.name != name]
    if len(neu) == len(alt):
        return False
    _schreiben(db, neu)
    return True


def alle(db) -> List[Reifen]:
    """Eigene Reifen, dann die feste Auswahl (Reihenfolge der Liste im Fenster)."""
    return eigene(db) + list(VORGABEN)


def im_text(text: str, bekannte: List[Reifen]) -> Optional[Reifen]:
    """Bekannter Reifen, dessen Name im Setup-Feld „Reifen / Luftdruck“ steht (der laengste Name gewinnt)."""
    passend = [r for r in bekannte if r.name in (text or "")]
    return max(passend, key=lambda r: len(r.name)) if passend else None


def text_mit_reifen(alt: str, name: str, bekannte: List[Reifen]) -> str:
    """Setup-Feld „Reifen / Luftdruck“ mit dem gewaehlten Reifen: Der bisherige Reifen im Text wird ersetzt, der Rest
    (Luftdruck, Marke) bleibt. "3.50-10, 2,1 bar" + "100/90-10" -> "100/90-10, 2,1 bar"."""
    alt, name = (alt or "").strip(), (name or "").strip()
    if not name or not alt:
        return name or alt
    war = im_text(alt, bekannte)
    if war is not None:
        return alt.replace(war.name, name, 1)
    if name in alt:
        return alt
    g = _groesse(alt)
    if g is not None:
        return alt[:g[0]] + name + alt[g[1]:]
    return f"{name}, {alt}"


# ------------------------------------------------------------------------------------------------ Uebersetzung
_STUFE = re.compile(r"(\d+(?:[.,]\d+)?)(?:\s*[/:]\s*(\d+(?:[.,]\d+)?))?")


def zahl_wert(text: Any) -> Optional[float]:
    """Positive Zahl mit Komma oder Punkt, sonst None."""
    try:
        x = float(str(text if text is not None else "").strip().replace(",", "."))
    except ValueError:
        return None
    return x if math.isfinite(x) and x > 0 else None


def stufe_wert(text: Any, gang: bool = False) -> Optional[float]:
    """Uebersetzung einer Stufe aus Zahl, Verhaeltnis oder Zaehnezahlen; None = leer oder nicht eindeutig.
    Primaer und Sekundaer uebersetzen immer ins Langsame, die Reihenfolge der Zaehne ist egal ("20/65" = "65/20").
    Ein Gang kann ins Schnelle gehen: dort zaehlt getrieben/treibend ("26/18" = 1,444)."""
    text = str(text if text is not None else "").strip()
    treffer = list(_STUFE.finditer(text))
    if len(treffer) != 1 or text.startswith("-"):             # „2,83 (23/65)“: zwei Angaben, nicht raten
        return None
    a = float(treffer[0][1].replace(",", "."))
    if treffer[0][2] is None:
        w = a
    else:
        b = float(treffer[0][2].replace(",", "."))
        if a <= 0 or b <= 0:
            return None
        if gang:
            w = b if a == 1 else a / b                          # „1:1,444“ ist ein Verhaeltnis, keine Zaehne
        else:
            w = max(a, b) / min(a, b)
    return w if STUFE_MIN <= w <= STUFE_MAX else None


@dataclass
class Rechnung:
    """Ergebnis von rechne(): i None, solange etwas fehlt."""
    i: Optional[float] = None
    primaer: Optional[float] = None
    gang: Optional[float] = None
    sekundaer: Optional[float] = None
    fehlt: List[str] = field(default_factory=list)       # was noch fehlt oder nicht lesbar ist
    hinweise: List[str] = field(default_factory=list)    # gerechnet, aber bitte ansehen


def rechne(primaer: Any, gang: Any, sekundaer: Any, umfang_mm: Optional[float], rolle_m: Optional[float]) -> Rechnung:
    """Gesamtuebersetzung aus den Texten der drei Stufen, Reifenumfang [mm] und Rollenumfang [m]. Leerer Sekundaertrieb
    zaehlt als 1 (Vespa: das Rad sitzt auf der Getriebewelle) und wird als Hinweis genannt."""
    r = Rechnung(primaer=stufe_wert(primaer), gang=stufe_wert(gang, gang=True), sekundaer=stufe_wert(sekundaer))
    leer = lambda t: not str(t if t is not None else "").strip()
    for name, text, wert in (("Primärübersetzung", primaer, r.primaer), ("Gangübersetzung", gang, r.gang)):
        if wert is None:
            r.fehlt.append(name if leer(text) else f"{name} („{str(text).strip()}“ nicht lesbar)")
    if leer(sekundaer):
        r.sekundaer = 1.0
        r.hinweise.append("Sekundär leer: mit 1 gerechnet (Vespa, Rad auf der Getriebewelle). Bei Kette oder Riemen "
                          "eintragen.")
    elif r.sekundaer is None:
        r.fehlt.append(f"Sekundärübersetzung („{str(sekundaer).strip()}“ nicht lesbar)")
    if r.gang is not None and re.fullmatch(r"[2-9]", str(gang).strip()):
        r.hinweise.append(f"Gangübersetzung „{str(gang).strip()}“: Ist das die Nummer des Gangs? Gemeint ist die "
                          "Übersetzung, z. B. 1,444 oder 26/18.")
    if umfang_mm is None or not UMFANG_MIN <= umfang_mm <= UMFANG_MAX:
        r.fehlt.append("Reifen")
    if not rolle_m or rolle_m <= 0:
        r.fehlt.append("Rollenumfang")
    if not r.fehlt:
        r.i = round(r.primaer * r.gang * r.sekundaer * rolle_m * 1000.0 / umfang_mm, 3)
    return r
