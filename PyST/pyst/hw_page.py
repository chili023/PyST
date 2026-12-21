"""
Unterreiter „Zange“ (Entwurf 08.11.2026) und die Gruppen für Lambda und WiFi (PyST-Basis, Funk-Zange, Zange per USB,
WLAN-Steckdosen).

- Zange: Kopfkarten Verbindung, Signal, Akku, Sync, Funken, Blitz φ, Log, Firmware; Kopplung (Liste der gekoppelten
  Zangen, Koppeln, Identifizieren, Entkoppeln), Aufnahme & Log (Funk: Aufnahme, Markieren, Log nachladen; USB: Log
  auslesen -> Dauermessung / .pyst, Log herunterladen), Geräte-Einstellungen der Zange auf der Seite (#ZANGE SET/GET),
  Zange ausschalten. Tasten und Tests setzt das Hauptfenster in box_tasten/box_tests.
- Lambda-Heizung: Knopf ein/aus, Zustand mit Restzeit und Grund, AFR-Eingang und 12-V-Grenze (#GET/#SET).
  Die Abschaltzeit läuft in der Basis.
- Netzwerk: WLAN der Basis (Access Point / im Werkstattnetz / aus), PC per WLAN mit der Basis verbinden.
- Steckdosen: über die Basis oder direkt vom PC (Shelly Gen1/Gen2+, Tasmota, ESPHome), Ein/Aus, Leistung,
  Totmann-Zeit, Automatik (beim Laufstart ein, nach Laufende + Nachlaufzeit aus).
Netzwerk- und Funkzugriffe laufen im Hintergrund, damit die Oberfläche nicht hängt.
"""
import os
import re
import time
from typing import Callable, Dict, List, Optional

from PySide6 import QtCore, QtGui, QtWidgets

from . import einst_widgets as ew
from . import farben
from . import pruef
from . import theme
from . import storage
from . import update
from .auth import AuthError, refusal_text, wlan_password
from .bg import Bg, wait_in_thread
from .basis import (LAMBDA_GRUND, MAX_PLUGS, PLUG_TYPE_TEXT, PLUG_TYPES, ZANGE_KEYS, ZANGE_USB_WARNUNG, LambdaStatus,
                    NetState, ZangeStatus, main_zange, net_commands, lambda_hand_alt)
from .kv_dialog import KvDialog
from .plugs import NO_FALLBACK, PlugConfig, PlugManager, start_demo_plugs
from .umbruch import UmbruchLayout



class ZangeSettingsDialog(KvDialog):
    """Einstellungen der Zange über die Basis (#ZANGE GET/SET)."""

    def __init__(self, link, parent=None):
        super().__init__(link, "Zange – Einstellungen",
                         "Werte werden per Funk an die Zange übertragen (Antwort nach Quittung). Die Zange speichert "
                         "sie gesammelt rund 5 s später, ein Speicherfehler kommt hier nicht an.", parent)
        self.resize(640, 460)
        self.layout_buttons()
        self.reload()

    def reload(self):
        items = self.wait(self.link.zange_get_all)
        self.values = dict(items)
        self.fill([(k, self.values.get(k, ""), help_) for k, (help_, _d) in ZANGE_KEYS.items()])
        self.msg.setText(f"{len(items)} von {len(ZANGE_KEYS)} Einstellungen gelesen." if items
                         else "Keine Antwort der Zange (nicht gekoppelt oder außer Reichweite?).")

    def apply(self) -> bool:
        return self.send(self.changes(skip_empty=True), self.link.zange_set, "übertragen")


class PlugDialog(QtWidgets.QDialog):
    """Steckdose anlegen/bearbeiten."""

    def __init__(self, cfg: PlugConfig, direct: bool, parent=None, found: Optional[List[dict]] = None):
        super().__init__(parent)
        self.setWindowTitle(f"Steckdose {cfg.nr}")
        form = QtWidgets.QFormLayout(self)
        self.nr = QtWidgets.QSpinBox()
        self.nr.setRange(1, MAX_PLUGS)
        self.nr.setValue(cfg.nr)
        self.name = QtWidgets.QLineEdit(cfg.name)
        self.name.setPlaceholderText("z.B. Gebläse, Absaugung, Heizlüfter")
        self.typ = QtWidgets.QComboBox()
        for t in PLUG_TYPES:
            self.typ.addItem(PLUG_TYPE_TEXT[t], t)
        self.typ.setCurrentIndex(max(0, PLUG_TYPES.index(cfg.typ) if cfg.typ in PLUG_TYPES else 0))
        self.host = QtWidgets.QComboBox()
        self.host.setEditable(True)
        for f in found or []:
            self.host.addItem(f"{f.get('host')}", f)
        self.host.setEditText(cfg.host)
        self.host.currentIndexChanged.connect(self._found_chosen)
        self.channel = QtWidgets.QSpinBox()
        self.channel.setRange(0, 3)
        self.channel.setValue(cfg.channel)
        self.esp_id = QtWidgets.QLineEdit(cfg.esphome_id)
        self.power_id = QtWidgets.QLineEdit(cfg.power_id)
        self.fail = QtWidgets.QComboBox()
        self.fail.addItems(["fällt aus (z.B. Heizlüfter)", "bleibt an (z.B. Absaugung, Lüfter)"])
        self.fail.setCurrentIndex(1 if cfg.fail_on else 0)
        self.totmann = QtWidgets.QSpinBox()
        self.totmann.setRange(5, 3600)
        self.totmann.setSuffix(" s")
        self.totmann.setValue(int(cfg.totmann_s))
        self.auto_lauf = QtWidgets.QCheckBox("beim Laufstart ein")
        self.auto_lauf.setChecked(cfg.auto_lauf)
        self.auto_dauer = QtWidgets.QCheckBox("während der Dauermessung ein")
        self.auto_dauer.setChecked(cfg.auto_dauer)
        self.nachlauf = QtWidgets.QDoubleSpinBox()
        self.nachlauf.setRange(0, 3600)
        self.nachlauf.setSuffix(" s")
        self.nachlauf.setValue(cfg.nachlauf_s)
        form.addRow("Nummer", self.nr)
        form.addRow("Name", self.name)
        form.addRow("Typ", self.typ)
        form.addRow("IP / Name", self.host)
        if direct:
            form.addRow("Relais-Kanal", self.channel)
            form.addRow("ESPHome Switch-ID", self.esp_id)
            form.addRow("ESPHome Leistungs-Sensor", self.power_id)
        form.addRow("Bei Ausfall von PyST/Basis", self.fail)
        form.addRow("Totmann-Zeit", self.totmann)
        form.addRow("Automatik", self.auto_lauf)
        form.addRow("", self.auto_dauer)
        form.addRow("Nachlaufzeit", self.nachlauf)
        note = QtWidgets.QLabel("Komfortfunktion, keine Sicherheitsfunktion – kein Not-Aus über WLAN.\n"
                                "„fällt aus“: Einschalten immer mit Rückfallzeit (Totmann), wird laufend erneuert.\n"
                                "ESPHome kennt keine Rückfallzeit – dort nur zyklisch erneuert.")
        theme.rolle(note, "neben")
        form.addRow(note)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def _found_chosen(self, i: int):
        f = self.host.itemData(i)
        if isinstance(f, dict):
            if f.get("typ") in PLUG_TYPES:
                self.typ.setCurrentIndex(PLUG_TYPES.index(f["typ"]))
            if f.get("name") and not self.name.text():
                self.name.setText(str(f["name"]))

    def config(self) -> PlugConfig:
        return PlugConfig(self.nr.value(), self.typ.currentData(), self.host.currentText().strip(),
                          self.name.text().strip(), self.channel.value(), self.esp_id.text().strip() or "relay",
                          self.power_id.text().strip(), self.fail.currentIndex() == 1, self.totmann.value(),
                          self.auto_lauf.isChecked(), self.auto_dauer.isChecked(), self.nachlauf.value())


# Geräte-Einstellungen der Zange auf der Seite: (Gruppe, [(Schluessel, Beschriftung, Art)]).
# Art: ("zahl", min, max) | ("x10", min, max) Anzeige /10 | ("wahl", [(Wert, Text)]) | ("text",)
ZANGE_FELDER = (
    ("Zündsignal", (("imp_per_rev_x10", "Zündimpulse/U × 10", ("zahl", 1, 160)),
                    ("deadtime_us", "Totzeit nach Funke [µs]", ("zahl", 0, 20000)),
                    ("plaus_lo_pct", "Plausibilität min [%]", ("zahl", 1, 100)),
                    ("plaus_hi_pct", "Plausibilität max [%]", ("zahl", 100, 1000)),
                    ("agc_mode", "Verstärkung (AGC)", ("wahl", (("0", "aus"), ("1", "ein"), ("2", "automatisch")))))),
    ("Probe-Eingang", (("probe_enable", "Probe benutzen", ("wahl", (("0", "nein"), ("1", "ja")))),
                       ("probe_edge", "Flanke", ("wahl", (("1", "Laden (steigend)"), ("2", "Funke (fallend)")))))),
    ("Blitz", (("blitz_mode", "Blitzmodus", ("wahl", (("0", "aus"), ("1", "Trigger"), ("2", "Funken")))),
               ("blitz_phi_x10", "Verstellung φ [°KW]", ("x10", -900, 900)),
               ("blitz_pulse_us", "Pulsdauer [µs]", ("zahl", 1, 25)))),
    ("Funk & Gerät", (("status_rate_hz", "Statusmeldungen [1/s]", ("zahl", 0, 20)),
                      ("tx_power", "Sendeleistung", ("zahl", 0, 84)))),
)
# Lambda/AFR-Werte der Basis (#GET/#SET), Unterreiter Lambda
LAMBDA_FELDER = (
    ("AFR-Eingang", (("afr_src", "AFR-Quelle (Analogeingang)", ("text",)),
                     ("afr_0v", "AFR bei 0 V", ("text",)),
                     ("afr_fs", "AFR bei Vollausschlag", ("text",)))),
    ("Heizung", (("lambda_umin", "12-V-Grenze [V × 10]", ("text",)),
                 ("lambda_off_min", "Abschalten ohne Motor [min]", ("text",)))),
)
LAMBDA_HILFE = {"afr_src": "Quelle AFR (Analogeingang)", "afr_0v": "AFR bei 0 V", "afr_fs": "AFR bei Vollausschlag",
                "lambda_umin": "Heizung nur über dieser Bordspannung (V × 10, 110 = 11,0 V)",
                "lambda_off_min": "ohne Motor schaltet die Basis die Sonde nach so vielen Minuten aus"}
HAUPTZANGE_FEHLT = ("Kommt mit einer Basis-Firmware, die die Hauptzange wählen lässt. Bis dahin ist die erste "
                    "verbundene Zange die Hauptzange.")


def log_belegt(text: str):
    """Log der Zange ('#ZANGE;…;log=…'): „55022/452000“ (belegt/gesamt) oder „12 %“ -> (Prozent, Rest) bzw. (None, "")."""
    text = text or ""
    m = re.match(r"\s*(\d+)\s*/\s*(\d+)\s*(.*)$", text)
    if m and int(m.group(2)) > 0:
        belegt, gesamt = int(m.group(1)), int(m.group(2))
        return 100.0 * belegt / gesamt, f"{belegt:,} von {gesamt:,}".replace(",", ".") + (f" · {m.group(3)}"
                                                                                           if m.group(3) else "")
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)\s*%\s*[,·]?\s*(.*)$", text)
    if m:
        return float(m.group(1).replace(",", ".")), m.group(2)
    return None, ""


class WerteFormular(QtWidgets.QWidget):
    """Werte eines Geräts direkt auf der Seite (statt Dialog). Gelesen und übertragen wird im Hintergrund (Seite)."""

    def __init__(self, gruppen, standard: Dict[str, str], hilfe: Dict[str, str]):
        super().__init__()
        self.standard = standard
        self.felder: Dict[str, QtWidgets.QWidget] = {}
        self.arten: Dict[str, tuple] = {}
        self.gelesen: Dict[str, str] = {}
        lay = UmbruchLayout(self, abstand=28, zeilenabstand=12)   # Spalten; schmal untereinander
        lay.setContentsMargins(0, 0, 0, 0)
        for titel, felder in gruppen:
            col = QtWidgets.QVBoxLayout()
            col.setSpacing(6)                      # sonst erben Spalte und Formular die 28 px der Zeile
            col.addWidget(ew.abschnitt(titel))
            form = QtWidgets.QFormLayout()
            form.setVerticalSpacing(6)
            form.setHorizontalSpacing(10)
            form.setLabelAlignment(QtCore.Qt.AlignLeft)
            for key, text, art in felder:
                w = self._feld(art)
                w.setToolTip(hilfe.get(key, ""))
                w.setMinimumWidth(120)
                form.addRow(text, w)
                self.felder[key] = w
                self.arten[key] = art
            col.addLayout(form)
            col.addStretch(1)
            lay.add(col)
        lay.addStretch(1)

    @staticmethod
    def _feld(art) -> QtWidgets.QWidget:
        if art[0] == "wahl":
            w = QtWidgets.QComboBox()
            for wert, text in art[1]:
                w.addItem(text, wert)
            return w
        if art[0] == "zahl":
            w = QtWidgets.QSpinBox()
            w.setRange(art[1], art[2])
            return w
        if art[0] == "x10":
            w = QtWidgets.QDoubleSpinBox()
            w.setDecimals(1)
            w.setSingleStep(0.5)
            w.setRange(art[1] / 10, art[2] / 10)
            return w
        return QtWidgets.QLineEdit()

    def wert(self, key: str) -> str:
        """Wert im Format des Geräts."""
        w, art = self.felder[key], self.arten[key]
        if art[0] == "wahl":
            return str(w.currentData())
        if art[0] == "zahl":
            return str(w.value())
        if art[0] == "x10":
            return str(int(round(w.value() * 10)))
        return w.text().strip()

    def setze(self, key: str, wert: str):
        w, art = self.felder[key], self.arten[key]
        try:
            if art[0] == "wahl":
                i = w.findData(str(wert))
                if i < 0:
                    w.addItem(str(wert), str(wert))
                    i = w.count() - 1
                w.setCurrentIndex(i)
            elif art[0] == "zahl":
                w.setValue(int(float(wert)))
            elif art[0] == "x10":
                w.setValue(float(wert) / 10)
            else:
                w.setText(str(wert))
        except (TypeError, ValueError):
            pass

    def fuellen(self, items):
        self.gelesen = {k: str(v) for k, v in items if k in self.felder}
        for k, v in self.gelesen.items():
            self.setze(k, v)

    def standardwerte(self):
        for k in self.felder:
            if k in self.standard:
                self.setze(k, self.standard[k])

    def aenderungen(self) -> List[tuple]:
        """Geänderte Werte gegenüber dem zuletzt gelesenen Stand; nie gelesene Werte werden nicht geschickt."""
        return [(k, self.wert(k)) for k in self.felder if k in self.gelesen and self.wert(k) != self.gelesen[k]]


class HardwarePage(QtWidgets.QScrollArea):
    """Unterreiter Zange (Entwurf 08.11.2026): Kopfkarten, Kopplung, Aufnahme & Log, Tasten, Tests, Geräte-Einstellungen.
    Lambda-Heizung, Netzwerk und Steckdosen baut die Seite ebenfalls (box_lambda, box_net, box_plugs), das Hauptfenster
    setzt sie in die Unterreiter Lambda und WiFi. Tasten und Tests setzt es in box_tasten/box_tests."""
    zange_text = QtCore.Signal(str)          # Kurztext für die Statusleiste
    zange_state = QtCore.Signal(str)         # Anzeige Statusleiste: ok, weg, usb oder leer
    lambda_text = QtCore.Signal(str, str)    # Statusleiste: Text, Farbe; leer = keine Basis
    lambda_meldung = QtCore.Signal(str)      # Ablehnung nach dem Knopf auf der Messen-Seite (Band dort)
    log_saved = QtCore.Signal(str)           # ausgelesenes Zangen-Log (Ordner) -> Datenbank
    connect_port = QtCore.Signal(str)        # „Per WLAN verbinden“ -> Hauptfenster
    zur_firmware = QtCore.Signal()           # Karte Firmware: Unterreiter Firmware zeigen

    def __init__(self, settings: dict, save_settings: Callable[[], None], get_link: Callable[[], object],
                 get_params: Callable, runs_dir: Callable[[], str]):
        super().__init__()
        self.settings = settings
        self.save_settings = save_settings
        self.get_link = get_link
        self.get_params = get_params
        self.runs_dir = runs_dir
        self.link = None
        self.bg = Bg()
        self.zst: Optional[ZangeStatus] = None
        self.zangen: List[ZangeStatus] = []
        self.demo = []                         # simulierte Steckdosen (Demo)
        self._last_zange = 0.0
        self.zange_takt = 2.0                  # Abstand der #ZANGE-Abfrage [s]; das Einmess-Fenster stellt 1 s ein
        self._last_plugs = 0.0
        self._last_net = 0.0
        self._last_lambda = 0.0
        self.fw_neu = ""                       # neuere Zangen-Firmware laut Unterreiter Firmware
        self.kanal = 0                         # WLAN-/Funkkanal laut '#NET' 
        self.lam: Optional[LambdaStatus] = None
        self.setWidgetResizable(True)
        inner = QtWidgets.QWidget()
        self.setWidget(inner)
        root = QtWidgets.QVBoxLayout(inner)
        root.setSpacing(8)
        self.banner = QtWidgets.QLabel("ACHTUNG: " + ZANGE_USB_WARNUNG.replace("\n", " "))
        theme.rolle(self.banner, "banner_fehler")
        self.banner.setWordWrap(True)
        self.banner.hide()
        root.addWidget(self.banner)
        root.addLayout(self._build_karten())
        self.z_msg = ew.AutoLabel("")
        self.z_msg.setWordWrap(True)
        theme.rolle(self.z_msg, "neben")
        root.addWidget(self.z_msg)
        # Gruppen als Attribute: Zange hier, Lambda und Netz/Steckdosen setzt das Hauptfenster in ihre Unterreiter
        self.box_zange = self._build_kopplung()
        self.box_log = self._build_aufnahme()
        self.box_tasten = QtWidgets.QGroupBox("Tasten der Zange")
        self.tasten_lay = QtWidgets.QVBoxLayout(self.box_tasten)
        self.box_tests = QtWidgets.QGroupBox("Tests")
        self.tests_lay = QtWidgets.QVBoxLayout(self.box_tests)
        self.box_geraet = self._build_geraet()
        self.box_net = self._build_net()
        self.box_lambda, self.box_plugs = self._build_lambda(), self._build_plugs()
        mitte = UmbruchLayout(abstand=root.spacing(), zeilenabstand=root.spacing())   # schmal: Tests darunter
        links = QtWidgets.QVBoxLayout()
        links.addWidget(self.box_zange, 1)
        links.addWidget(self.box_log)
        mitte.add(links, 10)
        mitte.add(self.box_tasten, 8)
        mitte.add(self.box_tests, 10)
        root.addLayout(mitte, 1)
        root.addWidget(self.box_geraet)
        mode = settings.get("steckdosen_weg", "direkt")
        key = "steckdosen" if mode == "direkt" else "steckdosen_basis"
        self.plugs = PlugManager([PlugConfig.from_dict(d) for d in settings.get(key, [])], mode=mode,
                                 get_link=self.get_link)
        self.plug_mode.setCurrentIndex(0 if mode == "basis" else 1)
        self.plug_mode.currentIndexChanged.connect(self._plug_mode_changed)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(250)
        self._link_changed()

    # ------------------------------------------------------------------ Aufbau
    def _build_karten(self):
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        self.karten: Dict[str, ew.Karte] = {}
        for k, titel, balken in (("verb", "Verbindung", False), ("rssi", "Signal", True), ("akku", "Akku", True),
                                 ("sync", "Sync", False), ("funken", "Funken", False), ("blitz", "Blitz φ", False),
                                 ("log", "Log", True), ("fw", "Firmware", False)):
            karte = ew.Karte(titel, balken)
            karte.setMinimumHeight(84)
            row.addWidget(karte, 1)
            self.karten[k] = karte
        self.karten["fw"].chip.setCursor(QtCore.Qt.PointingHandCursor)
        self.karten["fw"].chip.setToolTip("Zum Unterreiter Software & Firmware")
        self.karten["fw"].chip.mousePressEvent = lambda _e: self.zur_firmware.emit()
        return row

    def _build_kopplung(self):
        g = QtWidgets.QGroupBox("Kopplung")
        lay = QtWidgets.QVBoxLayout(g)
        self.ztable = QtWidgets.QTableWidget(0, 5)
        self.ztable.setHorizontalHeaderLabels(["Zange", "Kennung (MAC)", "Rolle", "Signal", "zuletzt"])
        self.ztable.verticalHeader().setVisible(False)
        self.ztable.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.ztable.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.ztable.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.ztable.setShowGrid(False)
        hh = self.ztable.horizontalHeader()
        for col in range(4):
            hh.setSectionResizeMode(col, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(4, QtWidgets.QHeaderView.Stretch)
        self.ztable.setMinimumHeight(110)
        lay.addWidget(self.ztable, 1)
        row = QtWidgets.QHBoxLayout()
        self.b_pair = QtWidgets.QPushButton("Koppeln …")
        theme.rolle(self.b_pair, "primaer")
        self.b_pair.setToolTip("Kopplungsfenster der Basis öffnen (30 s). An der Zange T1 + T2 gleichzeitig 3 s halten.")
        self.b_ident = QtWidgets.QPushButton("Identifizieren")
        self.b_ident.setToolTip("Die Zange lässt ihre LED blinken.")
        self.b_haupt = QtWidgets.QPushButton("Als Hauptzange")
        self.b_haupt.setEnabled(False)
        self.b_haupt.setToolTip(HAUPTZANGE_FEHLT)
        self.b_unpair = QtWidgets.QPushButton("Entkoppeln")
        self.b_unpair.setToolTip("Gewählte Zange aus der Kopplungsliste der Basis löschen")
        for b in (self.b_pair, self.b_ident, self.b_haupt, self.b_unpair):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addWidget(ew.neben("Koppeln: Knopf drücken, dann an der Zange T1 + T2 gleichzeitig 3 s halten. "
                               "Identifizieren lässt die LED der Zange blinken."))
        self.b_pair.clicked.connect(self.pair)
        self.b_ident.clicked.connect(lambda: self._zcmd("IDENT"))
        self.b_unpair.clicked.connect(self.unpair_selected)
        return g

    def _build_aufnahme(self):
        g = QtWidgets.QGroupBox("Aufnahme && Log")
        lay = QtWidgets.QVBoxLayout(g)
        lay.addWidget(ew.abschnitt("per Funk (über die Basis)"))
        row = QtWidgets.QHBoxLayout()
        self.b_rec = QtWidgets.QPushButton("● Aufnahme Zange")
        self.b_rec.setCheckable(True)
        self.b_mark = QtWidgets.QPushButton("Markieren (F3)")
        self.b_lognach = QtWidgets.QPushButton("Log nachladen (Lücken)")
        self.b_lognach.setToolTip("Die Zange schickt fehlende Log-Blöcke über die Basis nach")
        for b in (self.b_rec, self.b_mark, self.b_lognach):
            row.addWidget(b, 1)
        lay.addLayout(row)
        lay.addWidget(ew.abschnitt("per USB an der Zange"))
        row = UmbruchLayout(abstand=lay.spacing(), zeilenabstand=lay.spacing())   # schmal: untereinander
        self.b_log = QtWidgets.QPushButton("Log auslesen … (als Dauermessung)")
        self.b_log.setToolTip("Zange per USB: Log auslesen und als Dauermessung (und .pyst) speichern")
        self.b_log_csv = QtWidgets.QPushButton("Log herunterladen … (CSV + Bericht)")
        self.b_log_csv.setToolTip("Zange per USB: ganzes Log als CSV speichern, dazu ein Bericht mit allen Starts")
        row.add(self.b_log, 1)
        row.add(self.b_log_csv, 1)
        lay.addLayout(row)
        warn = QtWidgets.QLabel("⚠ " + ZANGE_USB_WARNUNG.replace("\n", " "))
        warn.setWordWrap(True)
        theme.rolle(warn, "banner_fehler")
        lay.addWidget(warn)
        self.b_mark.clicked.connect(self.mark)
        self.b_rec.toggled.connect(lambda on: self._zcmd("REC 1" if on else "REC 0"))
        self.b_lognach.clicked.connect(lambda: self._zcmd("LOG"))
        self.b_log.clicked.connect(lambda: self.read_log())
        self.b_log_csv.clicked.connect(lambda: self.download_log())
        return g

    def _build_geraet(self):
        g = QtWidgets.QGroupBox("Geräte-Einstellungen der Zange (per Funk)")
        lay = QtWidgets.QHBoxLayout(g)
        self.zform = WerteFormular(ZANGE_FELDER, {k: d for k, (_h, d) in ZANGE_KEYS.items()},
                                   {k: h for k, (h, _d) in ZANGE_KEYS.items()})
        left = QtWidgets.QVBoxLayout()
        left.addWidget(self.zform)
        self.zform_msg = ew.neben("Erst „Lesen“: Die Werte gehen per Funk an die Zange (Antwort nach Quittung), sie "
                                  "speichert sie gesammelt rund 5 s später. Zündimpulse für die Rechnung: Rolle/Lauf.")
        left.addWidget(self.zform_msg)
        lay.addLayout(left, 1)
        knoepfe = QtWidgets.QVBoxLayout()
        self.b_zlesen = QtWidgets.QPushButton("Lesen")
        self.b_zsenden = QtWidgets.QPushButton("Übertragen")
        theme.rolle(self.b_zsenden, "primaer")
        self.b_zstandard = QtWidgets.QPushButton("Standardwerte")
        self.b_zstandard.setToolTip("Standardwerte eintragen; zur Zange gehen sie erst mit „Übertragen“")
        self.b_zaus = QtWidgets.QPushButton("Zange ausschalten")
        for b in (self.b_zlesen, self.b_zsenden, self.b_zstandard, self.b_zaus):
            b.setMinimumWidth(150)
            knoepfe.addWidget(b)
        knoepfe.addStretch(1)
        lay.addLayout(knoepfe)
        self.b_zlesen.clicked.connect(self.zange_lesen)
        self.b_zsenden.clicked.connect(self.zange_senden)
        self.b_zstandard.clicked.connect(self.zform.standardwerte)
        self.b_zaus.clicked.connect(lambda: self._zcmd("OFF"))
        return g

    def _build_lambda(self):
        g = QtWidgets.QGroupBox("Lambda-Heizung")
        lay = QtWidgets.QVBoxLayout(g)
        row = QtWidgets.QHBoxLayout()
        self.b_lambda = QtWidgets.QPushButton("Lambda ein")
        self.b_lambda.setMinimumWidth(130)
        self.b_lambda.setToolTip("Schaltet die Sonde bereit: Vorheizen, volle Heizung erst mit Motor. Ohne Motor schaltet "
                                 "die Basis selbst ab (lambda_off_min). An der Zange: Standard T4 lang, siehe Zange › Tasten.")
        self.b_lambda.clicked.connect(self.lambda_toggle)
        self.lam_state = QtWidgets.QLabel("–")
        self.lam_state.setStyleSheet("font-size: 15px; font-weight: 600;")
        self.lam_detail = QtWidgets.QLabel("")
        theme.rolle(self.lam_detail, "neben")
        row.addWidget(self.b_lambda)
        row.addSpacing(12)
        row.addWidget(QtWidgets.QLabel("Zustand"))
        row.addWidget(self.lam_state)
        row.addWidget(self.lam_detail, 1)
        lay.addLayout(row)
        self.lam_warn = QtWidgets.QLabel("12-V-Spannung zu niedrig: Sonde heizt nicht (lambda_umin).")
        theme.rolle(self.lam_warn, "banner_fehler")
        self.lam_warn.hide()
        lay.addWidget(self.lam_warn)
        lay.addWidget(ew.neben("Die Basis heizt die Sonde nur über der 12-V-Grenze (lambda_umin) und schaltet sie "
                               "ohne Motor nach lambda_off_min Minuten selbst ab. Volle Heizung erst mit Motor."))
        # Werte der Basis zu Lambda/AFR (#GET/#SET; alle Werte unter Verbindung › Geräte-Einstellungen der Basis)
        self.box_afr = QtWidgets.QGroupBox("AFR-Eingang und 12-V-Grenze (Werte des Messboards)")
        al = QtWidgets.QHBoxLayout(self.box_afr)
        self.lform = WerteFormular(LAMBDA_FELDER, {}, LAMBDA_HILFE)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(self.lform)
        self.lform_msg = ew.neben("Für PST-Diag-Geräte (Basis, Mega 3.1, F446 1.1). Nicht jedes Gerät kennt alle "
                                  "Werte; was es nicht kennt, bleibt leer.")
        left.addWidget(self.lform_msg)
        al.addLayout(left, 1)
        kn = QtWidgets.QVBoxLayout()
        self.b_llesen = QtWidgets.QPushButton("Lesen")
        self.b_lsenden = QtWidgets.QPushButton("Übernehmen")
        theme.rolle(self.b_lsenden, "primaer")
        for b in (self.b_llesen, self.b_lsenden):
            b.setMinimumWidth(130)
            kn.addWidget(b)
        kn.addStretch(1)
        al.addLayout(kn)
        self.b_llesen.clicked.connect(self.basis_lesen)
        self.b_lsenden.clicked.connect(self.basis_senden)
        return g

    def _build_net(self):
        g = QtWidgets.QGroupBox("WLAN der Basis")
        form = QtWidgets.QFormLayout(g)
        self.net_state = QtWidgets.QLabel("–")
        self.net_state.setWordWrap(True)
        form.addRow("Zustand", self.net_state)
        self.net_mode = QtWidgets.QComboBox()
        self.net_mode.addItem("Access Point (Basis macht eigenes WLAN)", "AP")
        self.net_mode.addItem("Im Werkstatt-WLAN anmelden", "STA")
        self.net_mode.addItem("WLAN aus", "OFF")
        self.net_ch = QtWidgets.QSpinBox()
        self.net_ch.setRange(1, 13)
        self.net_ch.setValue(6)
        self.net_ssid = QtWidgets.QLineEdit("PyST-Basis")
        self.net_pw = QtWidgets.QLineEdit()
        self.net_pw.setEchoMode(QtWidgets.QLineEdit.PasswordEchoOnEdit)
        self.net_pw.setPlaceholderText("mind. 8 Zeichen, keine Leerzeichen")
        form.addRow("Betrieb", self.net_mode)
        form.addRow("Kanal (AP)", self.net_ch)
        form.addRow("SSID", self.net_ssid)
        pw_row = QtWidgets.QHBoxLayout()
        self.b_net_pw = QtWidgets.QPushButton("Vorschlagen")
        self.b_net_pw.setToolTip("Zufälliges Passwort eintragen. Offenes WLAN gibt es nicht.")
        pw_row.addWidget(self.net_pw, 1)
        pw_row.addWidget(self.b_net_pw)
        form.addRow("Passwort", pw_row)
        row = QtWidgets.QHBoxLayout()
        self.b_net_apply = QtWidgets.QPushButton("Übernehmen")
        theme.rolle(self.b_net_apply, "primaer")
        self.b_net_read = QtWidgets.QPushButton("Neu lesen")
        self.b_tcp = QtWidgets.QPushButton("PC per WLAN verbinden")
        self.b_tcp.setToolTip("Statt USB: PyST verbindet sich über TCP (Port 2323) mit der Basis und meldet sich mit dem "
                              "Schlüssel an, den es beim letzten USB-Verbinden geholt hat")
        self.b_key_neu = QtWidgets.QPushButton("Neuer Schlüssel")
        self.b_key_neu.setToolTip("Nur per USB: Die Basis vergibt einen neuen Schlüssel. Andere PCs müssen dann einmal "
                                  "per USB verbinden.")
        for b in (self.b_net_apply, self.b_net_read, self.b_tcp, self.b_key_neu):
            row.addWidget(b)
        form.addRow(row)
        kanal = QtWidgets.QLabel("Der Kanal gilt auch für den Funk zur Zange (ESP-NOW): Nach einem Wechsel sucht die "
                                 "Zange die Basis neu.")
        kanal.setWordWrap(True)
        theme.stufe(kanal, "info")
        form.addRow(kanal)
        self.net_msg = QtWidgets.QLabel("")
        self.net_msg.setWordWrap(True)
        theme.rolle(self.net_msg, "neben")
        form.addRow(self.net_msg)
        self.net_mode.currentIndexChanged.connect(self._net_mode_ui)
        self.b_net_apply.clicked.connect(self.net_apply)
        self.b_net_read.clicked.connect(lambda: self._refresh_net(force=True))
        self.b_tcp.clicked.connect(self._connect_tcp)
        self.b_net_pw.clicked.connect(self._suggest_pw)
        self.b_key_neu.clicked.connect(self.key_new)
        self._net_mode_ui()
        return g

    def _build_plugs(self):
        g = QtWidgets.QGroupBox("Steckdosen (Shelly, Tasmota, ESPHome: Lüfter, Absaugung, Heizlüfter …)")
        lay = QtWidgets.QVBoxLayout(g)
        bar = QtWidgets.QHBoxLayout()
        bar.addWidget(QtWidgets.QLabel("Schalten über"))
        self.plug_mode = QtWidgets.QComboBox()
        self.plug_mode.addItem("die Basis", "basis")
        self.plug_mode.addItem("direkt vom PC (gleiches Netz, ohne Basis)", "direkt")
        bar.addWidget(self.plug_mode)
        bar.addStretch(1)
        self.b_demo = QtWidgets.QPushButton("Demo-Steckdosen (Simulator)")
        self.b_demo.setToolTip("Vier simulierte Steckdosen (Shelly Gen2, Shelly Gen1, Tasmota, ESPHome) auf diesem PC")
        bar.addWidget(self.b_demo)
        lay.addLayout(bar)
        self.ptable = QtWidgets.QTableWidget(0, 9)
        self.ptable.setHorizontalHeaderLabels(["Nr", "Name", "Typ", "IP / Name", "Zustand", "Leistung [W]",
                                               "Totmann", "Bei Ausfall", "Automatik"])
        self.ptable.verticalHeader().setVisible(False)
        self.ptable.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.ptable.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        hh = self.ptable.horizontalHeader()
        for col in range(8):
            hh.setSectionResizeMode(col, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(8, QtWidgets.QHeaderView.Stretch)
        self.ptable.cellDoubleClicked.connect(lambda r, _c: self.edit_plug())
        lay.addWidget(self.ptable, 1)
        row = QtWidgets.QHBoxLayout()
        self.b_on = QtWidgets.QPushButton("Ein")
        self.b_off = QtWidgets.QPushButton("Aus")
        self.b_add = QtWidgets.QPushButton("Hinzufügen …")
        self.b_scan = QtWidgets.QPushButton("Suchen")
        self.b_edit = QtWidgets.QPushButton("Bearbeiten …")
        self.b_del = QtWidgets.QPushButton("Entfernen")
        self.b_prefresh = QtWidgets.QPushButton("Aktualisieren")
        for b in (self.b_on, self.b_off, self.b_add, self.b_scan, self.b_edit, self.b_del, self.b_prefresh):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.p_msg = QtWidgets.QLabel("Komfortfunktion, keine Sicherheitsfunktion – kein Not-Aus über WLAN.")
        self.p_msg.setWordWrap(True)
        theme.rolle(self.p_msg, "neben")
        lay.addWidget(self.p_msg)
        self.b_on.clicked.connect(lambda: self._switch_selected(True))
        self.b_off.clicked.connect(lambda: self._switch_selected(False))
        self.b_add.clicked.connect(lambda: self.add_plug())
        self.b_scan.clicked.connect(self.scan_plugs)
        self.b_edit.clicked.connect(self.edit_plug)
        self.b_del.clicked.connect(self.delete_plug)
        self.b_prefresh.clicked.connect(lambda: self.plugs.refresh())
        self.b_demo.clicked.connect(self.start_demo)
        return g

    # ------------------------------------------------------------------ Gerät
    def _link_changed(self):
        link = self.link
        basis = bool(link and link.is_basis)
        usb = bool(link and link.is_zange_usb)
        self.banner.setVisible(usb)
        self.b_pair.setEnabled(basis)
        zange_ok = basis and link.ign_source == "zange"
        for b in (self.b_mark, self.b_rec, self.b_ident, self.b_lognach, self.b_unpair, self.b_zlesen, self.b_zaus,
                  self.b_zstandard):
            b.setEnabled(zange_ok)
        self.b_zsenden.setEnabled(zange_ok and bool(self.zform.gelesen))
        self.zform.setEnabled(zange_ok)
        diag = bool(link and link.has_diag and not usb)
        for b in (self.b_llesen, self.lform):
            b.setEnabled(diag)
        self.b_lsenden.setEnabled(diag and bool(self.lform.gelesen))
        self.b_log.setEnabled(usb)
        self.b_log_csv.setEnabled(usb)
        if not basis:
            self._show_lambda(None)
            self.zangen = []
            self._fill_zangen()
        self.b_key_neu.setEnabled(bool(basis and not link.needs_login))
        for w in (self.net_mode, self.net_ch, self.net_ssid, self.net_pw, self.b_net_pw, self.b_net_apply, self.b_net_read):
            w.setEnabled(basis)
        if not basis:
            self.net_state.setText("–")
        if usb:
            self._show_zange(None)
            self.zange_state.emit("usb")
            self.karten["verb"].set_wert("per USB", stufe=theme.WARNUNG, unten="Zange direkt am PC")
            self._show_fw(link.caps.get("fw", ""))
            self.z_msg.setText("Zange direkt per USB: Zündungs-Oszi im Reiter „Oszi / Dauermessung“ "
                               "(nur Kanal Zündung), Log auslesen hier unter Aufnahme & Log.")
        elif link is None:
            self._show_zange(None)
            self.z_msg.setText("Keine Basis verbunden (USB oder WLAN, oder Simulator „SIM:basis“) – "
                               "Einstellungen › Verbindung.")
        elif not basis:
            self._show_zange(None)
            self.z_msg.setText("Das verbundene Gerät ist keine PyST-Basis – Zange und Netzwerk nicht verfügbar.")
        elif not zange_ok:
            self._show_zange(None)
            self.zange_state.emit("weg")
            self.z_msg.setText("Keine Zange gekoppelt – „Koppeln …“ drücken.")
        else:
            self.z_msg.setText("")
        self._last_zange = self._last_net = self._last_lambda = 0.0

    def _check_link(self):
        link = self.get_link()
        if link is not self.link:
            self.link = link
            self.zst = None
            self.zform.gelesen = {}
            self.lform.gelesen = {}
            self._link_changed()

    def _show_fw(self, fw: str):
        """Karte Firmware: Version, darunter der Hinweis auf eine neuere Firmware (Unterreiter Firmware)."""
        hit = re.search(r"\d+\.\d+\.\d+", fw or "")
        ver = hit.group(0) if hit else (fw or "–")
        neu = self.fw_neu if self.fw_neu and hit and update.is_newer(self.fw_neu, ver) else ""
        self.karten["fw"].set_wert(ver, chip=f"{neu} verfügbar › Firmware" if neu else "",
                                   unten="aktuell" if hit and self.fw_neu and not neu else "Unterreiter Firmware")

    def set_fw_verfuegbar(self, version: str):
        """Aus dem Unterreiter Firmware: neueste Zangen-Firmware laut Manifest."""
        self.fw_neu = version or ""
        fw = self.zst.fw if self.zst is not None else (self.link.caps.get("fw", "") if self.link is not None
                                                       and self.link.is_zange_usb else "")
        if fw:
            self._show_fw(fw)

    def _show_zange(self, st: Optional[ZangeStatus]):
        k = self.karten
        if st is None:
            for karte in k.values():
                karte.set_wert("–", stufe=theme.AUS if karte is k["verb"] else "")
            k["verb"].set_wert("–", stufe=theme.AUS, unten="keine Zange")
            self.zange_text.emit("")
            self.zange_state.emit("")
            return
        nan = lambda x: x != x
        kanal = f" · Kanal {self.kanal}" if self.kanal else ""
        k["verb"].set_wert("Funk ok" if st.connected else "nicht erreichbar",
                           stufe=theme.GUT if st.connected else theme.FEHLER, unten=f"über Basis{kanal}")
        if nan(st.rssi):
            k["rssi"].set_wert("–")
        else:
            gut = st.rssi > pruef.RSSI_WARN_DBM
            k["rssi"].set_wert(f"{st.rssi:.0f}", "dBm", "gut" if st.rssi > -65 else "ausreichend" if gut else "schwach",
                               balken=max(0.0, min(100.0, (st.rssi + 100) * 100 / 60)),
                               zone="zone_ok" if gut else "zone_warn")
        if nan(st.akku_pct):
            k["akku"].set_wert("–")
        else:
            volt = "–" if nan(st.akku_mv) else f"{st.akku_mv / 1000:.2f}".replace(".", ",")
            k["akku"].set_wert(volt, "V" if volt != "–" else "", f"≈ {st.akku_pct:.0f} %" + (", lädt" if st.vbus else ""),
                               balken=st.akku_pct, zone="zone_ok" if st.akku_pct > pruef.AKKU_WARN_PCT else "zone_warn")
        if st.sync_ok:
            k["sync"].set_wert(f"{st.sync_us / 1000:.2f}".replace(".", ","), "ms", "Zeitabgleich mit Basis")
        else:
            k["sync"].set_wert("kein Sync", stufe=theme.WARNUNG, unten="Zeitabgleich fehlt")
        k["funken"].set_wert(f"{st.funken:,}".replace(",", "."), "", "Zündimpulse seit dem Einschalten")
        if not st.blitz:
            k["blitz"].set_wert("aus", unten="Blitzmodus T2 lang")
        else:
            k["blitz"].set_wert("Trigger" if st.blitz == 1 else "Funken",
                                unten="" if nan(st.phi) else f"φ {st.phi:.1f} °KW".replace(".", ","))
        p, rest = log_belegt(st.log)
        if p is not None:
            k["log"].set_wert(f"{p:.0f}", "% belegt", rest, balken=p, zone="zone_ok" if p < 80 else "zone_warn")
        else:
            k["log"].set_wert(st.log or "–")
        self._show_fw(st.fw)
        self.zange_text.emit(st.summary())
        self.zange_state.emit("ok" if st.connected else "weg")

    def _fill_zangen(self):
        """Tabelle Kopplung aus der letzten '#ZANGE'-Antwort."""
        t = self.ztable
        main = self.zst
        rows = [z for z in self.zangen if z.id]
        sel = self._selected_zange()
        t.setRowCount(len(rows))
        for r, z in enumerate(rows):
            haupt = main is not None and z.id == main.id
            vals = [f"Zange {z.id}", z.mac or "–", "Hauptzange (Zündkanal)" if haupt else "weitere",
                    "–" if z.rssi != z.rssi else f"{z.rssi:.0f} dBm", "jetzt" if z.connected else "nicht erreichbar"]
            for col, v in enumerate(vals):
                it = t.item(r, col)
                if it is None:
                    it = QtWidgets.QTableWidgetItem()
                    t.setItem(r, col, it)
                it.setText(v)
                it.setData(QtCore.Qt.UserRole, z.id)
            if z.id == sel:
                t.selectRow(r)

    def _selected_zange(self) -> Optional[int]:
        r = self.ztable.currentRow()
        it = self.ztable.item(r, 0) if r >= 0 else None
        return it.data(QtCore.Qt.UserRole) if it is not None else None

    def unpair_selected(self, frage: bool = True) -> bool:
        """Gewählte (sonst einzige) Zange entkoppeln."""
        link = self.link
        if link is None or not link.is_basis:
            return False
        ids = [z.id for z in self.zangen if z.id]
        zid = self._selected_zange() or (ids[0] if len(ids) == 1 else None)
        if zid is None:
            self.z_msg.setText("Erst eine Zange in der Liste wählen.")
            return False
        if frage and QtWidgets.QMessageBox.question(self, "Entkoppeln", f"Zange {zid} wirklich entkoppeln?") != \
                QtWidgets.QMessageBox.Yes:
            return False
        ok = link.pair_delete(zid)
        self.z_msg.setText(f"Zange {zid} entkoppelt." if ok else "Basis lehnt ab.")
        if ok:
            self.zangen = [z for z in self.zangen if z.id != zid]
            self._fill_zangen()
            link.probe_caps()
            self._link_changed()
        return ok

    # ------------------------------------------------------------------ Geräte-Einstellungen (Zange, Basis)
    def zange_lesen(self):
        link = self.link
        if link is None or link.ign_source != "zange":
            return
        self.zform_msg.setText("Lese die Werte der Zange …")
        self.b_zlesen.setEnabled(False)
        self.bg.submit("zlesen", link.zange_get_all, self._zange_gelesen)

    def _zange_gelesen(self, items, err):
        self.b_zlesen.setEnabled(self.link is not None and self.link.ign_source == "zange")
        if err is not None or not items:
            self.zform_msg.setText(f"Lesen fehlgeschlagen: {err}" if err else
                                   "Keine Antwort der Zange (nicht gekoppelt oder außer Reichweite?).")
            return
        self.zform.fuellen(items)
        self.b_zsenden.setEnabled(True)
        self.zform_msg.setText(f"{len(items)} von {len(ZANGE_KEYS)} Werten gelesen.")

    def zange_senden(self):
        link = self.link
        if link is None or link.ign_source != "zange":
            return
        aend = self.zform.aenderungen()
        if not aend:
            self.zform_msg.setText("Nichts geändert.")
            return
        self.zform_msg.setText(f"Übertrage {len(aend)} Wert(e) …")
        self.bg.submit("zsenden", lambda: [(k, v, link.zange_set(k, v)) for k, v in aend],
                       lambda res, err: self._gesendet(self.zform, self.zform_msg, res, err, "übertragen"))

    def basis_lesen(self):
        link = self.link
        if link is None or not link.has_diag:
            return
        self.lform_msg.setText("Lese die Werte des Messboards …")
        self.bg.submit("llesen", link.get_settings, self._basis_gelesen)

    def _basis_gelesen(self, items, err):
        if err is not None or items is None:
            self.lform_msg.setText(f"Lesen fehlgeschlagen: {err}")
            return
        self.lform.fuellen(items)
        n = len(self.lform.gelesen)
        self.b_lsenden.setEnabled(n > 0)
        self.lform_msg.setText(f"{n} von {len(self.lform.felder)} Werten gelesen." if n else
                               "Das Messboard kennt keinen dieser Werte.")

    def basis_senden(self):
        link = self.link
        if link is None or not link.has_diag:
            return
        aend = self.lform.aenderungen()
        if not aend:
            self.lform_msg.setText("Nichts geändert.")
            return
        self.bg.submit("lsenden", lambda: [(k, v, link.set_setting(k, v)) for k, v in aend],
                       lambda res, err: self._gesendet(self.lform, self.lform_msg, res, err, "übernommen (flüchtig; "
                                                       "dauerhaft: Geräte-Einstellungen › Im Gerät speichern)"))

    def _gesendet(self, form: WerteFormular, msg: QtWidgets.QLabel, res, err, text: str):
        if err is not None:
            msg.setText(f"Fehler: {err}")
            return
        fehler, n = [], 0
        for k, v, lines in res or []:
            if self.link is not None and self.link.ok(lines):
                form.gelesen[k] = v
                n += 1
            else:
                fehler.append(f"{k}: {lines[-1] if lines else 'keine Antwort'}")
        msg.setText(f"{n} Wert(e) {text}." + ("  Fehler: " + "; ".join(fehler) if fehler else ""))

    # ------------------------------------------------------------------ Lambda
    def _show_lambda(self, st: Optional[LambdaStatus]):
        self.lam = st
        known = st is not None and st.known
        self.b_lambda.setEnabled(known)
        self.b_lambda.setText("Lambda aus" if known and st.on else "Lambda ein")
        self.lam_warn.setVisible(known and st.low_voltage)
        if not known:
            self.lam_state.setText("–")
            self.lam_state.setStyleSheet("font-size: 15px; font-weight: 600;")
            theme.stufe(self.lam_state, "")
            self.lam_detail.setText("Basis-Firmware ab 0.2.2 nötig" if st is not None else "")
            self.lambda_text.emit("", "")
            return
        self.lam_state.setText(st.state_text)
        self.lam_state.setStyleSheet("font-size: 15px; font-weight: 600;")
        theme.stufe(self.lam_state, farben.stufe_von(st.color))
        self.lam_detail.setText(st.detail)
        text = f"● Lambda {st.state_text}"
        if st.on:
            text += " · 12 V zu niedrig" if st.low_voltage else f" · aus in {st.rest_s // 60}:{st.rest_s % 60:02d}"
        self.lambda_text.emit(text, farben.FEHLER if st.low_voltage else st.color)

    def _lambda_result(self, st, err):
        if err is None and st is not None and self.link is not None and self.link.is_basis:
            self._show_lambda(st)

    def _lambda_done(self, res, err):
        if err is not None:
            self.lam_detail.setText(str(err))
        elif res and res[-1].startswith("#ERR"):
            why = res[-1].split(";")[-1]
            self.lam_detail.setText(LAMBDA_GRUND.get(why) and "Basis lehnt ab: " + LAMBDA_GRUND[why]
                                    or refusal_text(res[-1]))
        self._last_lambda = 0.0

    def lambda_toggle(self):
        link = self.link
        if link is None or not link.is_basis or self.lam is None:
            return
        on = not self.lam.on
        self.bg.submit("lam_set", lambda: link.lambda_set(on), self._lambda_done)

    def lambda_hand(self):
        """Knopf „Lambda ein/aus“ auf der Messen-Seite: aus oder bereit -> heizen ohne Motor (#LAMBDA HAND, die Basis
        begrenzt das auf 2 min), heizt -> aus. Ablehnungen kommen als lambda_meldung."""
        link = self.link
        if link is None or not link.is_basis or self.lam is None or not self.lam.known:
            return
        if self.lam.st == "heizt" or self.lam.hand:
            self.bg.submit("lam_set", lambda: link.lambda_set(False), self._lambda_hand_done)
        else:
            self.bg.submit("lam_set", link.lambda_hand, self._lambda_hand_done)

    def lambda_hand_aus(self):
        """Heizung aus, von der Messen-Seite: Lambda ohne Motor stand zu lange über der Magergrenze."""
        link = self.link
        if link is None or not link.is_basis:
            return
        self.bg.submit("lam_set", lambda: link.lambda_set(False), self._lambda_hand_done)

    def _lambda_hand_done(self, res, err):
        if err is None and lambda_hand_alt(res or []):
            text = "Lambda ohne Motor braucht die Basis-Firmware ab 0.4.1 (Einstellungen › Firmware)"
            self.lam_detail.setText(text)
            self._last_lambda = 0.0
            self.lambda_meldung.emit(text)
            return
        self._lambda_done(res, err)
        if err is not None or (res and res[-1].startswith("#ERR")):
            self.lambda_meldung.emit("Lambda: " + self.lam_detail.text())

    # ------------------------------------------------------------------ Zange
    def _zcmd(self, sub: str):
        link = self.link
        if link is None:
            return
        self.bg.submit("z" + sub, lambda: link.zange_cmd(sub),
                       lambda res, err: self.z_msg.setText(
                           f"{sub}: " + (str(err) if err else (res[-1] if res else "keine Antwort"))))

    def mark(self):
        if self.link is not None and self.link.ign_source == "zange":
            self._zcmd("MARK")

    def pair(self):
        link = self.link
        if link is None or not link.is_basis:
            return
        if not link.pair(True):
            self.z_msg.setText("Basis lehnt das Koppeln ab.")
            return
        self.z_msg.setText("Kopplungsfenster 30 s offen – an der Zange T1 + T2 gleichzeitig 3 s halten …")

    def show_pairs(self):
        """Gekoppelte Geräte laut '#PAIR LIST' (mit Typ und Seriennummer) im Dialog, OK = entkoppeln."""
        link = self.link
        if link is None:
            return
        entries = link.pair_list()
        if not entries:
            QtWidgets.QMessageBox.information(self, "Gekoppelte Geräte", "Keine Geräte gekoppelt.")
            return
        items = [f"ID {e.id}: {e.typ} {e.sn} · {e.mac} · FW {e.fw}" + ("" if e.connected is None else
                                                                       (" · verbunden" if e.connected else " · weg"))
                 for e in entries]
        item, ok = QtWidgets.QInputDialog.getItem(self, "Gekoppelte Geräte", "Gerät (OK = entkoppeln):", items, 0,
                                                  False)
        if ok and QtWidgets.QMessageBox.question(self, "Entkoppeln", f"{item}\nwirklich entkoppeln?") == \
                QtWidgets.QMessageBox.Yes:
            e = entries[items.index(item)]
            self.z_msg.setText("Entkoppelt." if link.pair_delete(e.id) else "Basis lehnt ab.")
            link.probe_caps()
            self._link_changed()

    def zange_settings(self):
        if self.link is not None and self.link.ign_source == "zange":
            ZangeSettingsDialog(self.link, self).exec()

    def on_event(self, ev):
        """Ereignis der Basis (aus dem Hauptfenster)."""
        if ev.kind in ("ZANGE", "PAIR") and self.link is not None:
            # ign=zange|none kann sich geändert haben
            self.bg.submit("caps", self.link.probe_caps, lambda _r, _e: self._link_changed())
            self.z_msg.setText(ev.text)
        elif ev.kind == "DOSE":
            self.plugs.refresh()
        elif ev.kind == "LAMBDA":
            self._last_lambda = 0.0                        # Wechsel sofort anzeigen, auch von T4 an der Zange

    def _read_entries(self):
        """Zange per USB: ganzes Log lesen, mit Fortschritt. Liefert (Eintraege, Einstellungen) oder None."""
        link = self.link
        if link is None or not link.is_zange_usb:
            return None
        was = link.streaming()
        if was:
            link.ensure_stopped()
        dlg = QtWidgets.QProgressDialog("Log der Zange wird gelesen …", "", 0, 100, self)
        dlg.setCancelButton(None)
        dlg.setMinimumDuration(0)
        dlg.setWindowModality(QtCore.Qt.WindowModal)

        stand = {"done": 0, "total": 1}

        def work():
            return link.log_read_all(progress=lambda done, total: stand.update(done=done, total=total)), \
                dict(link.get_settings())
        try:
            entries, settings = wait_in_thread(work, lambda: dlg.setValue(int(100 * stand["done"] / max(1, stand["total"]))))
        except Exception as exc:
            dlg.close()
            self.z_msg.setText(f"Log lesen fehlgeschlagen: {exc}")
            return None
        finally:
            if was:
                link.start()
        dlg.close()
        if not entries:
            self.z_msg.setText("Log ist leer.")
            return None
        return entries, settings

    def _gaps_text(self) -> str:
        gaps = getattr(self.link, "log_gaps", [])
        return f" Achtung: {len(gaps)} Blöcke nicht vollständig gelesen." if gaps else ""

    def download_log(self, path: Optional[str] = None) -> Optional[str]:
        """Zange per USB: ganzes Log als CSV speichern, daneben der Bericht mit allen Starts (.txt). Liefert den Pfad."""
        from . import zange
        res = self._read_entries()
        if res is None:
            return None
        entries = res[0]
        if path is None:
            name = time.strftime("%y%m%d_%H%M%S") + "_Zange-Log.csv"
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Zangen-Log speichern",
                                                            os.path.join(os.path.expanduser("~"), name), "CSV-Dateien (*.csv)")
        if not path:
            return None
        zange.write_log_csv(entries, path)
        with open(os.path.splitext(path)[0] + ".txt", "w", encoding="utf-8") as fh:
            fh.write(zange.starts_report(entries))
        self.z_msg.setText(f"{len(entries)} Log-Einträge gespeichert: {path}.{self._gaps_text()}")
        return path

    def read_log(self, save_pyst: Optional[str] = None, ask: bool = True) -> Optional[str]:
        """Zange per USB: Log auslesen -> Dauermessung (Ordner) und optional .pyst. Liefert den Ordner."""
        from . import zange
        res = self._read_entries()
        if res is None:
            return None
        entries, settings = res
        link = self.link
        folder = zange.write_log_folder(entries, zange.log_folder_name(self.runs_dir()), self.get_params(),
                                        firmware=link.caps.get("fw", ""), port=link.port, settings=settings)
        self.log_saved.emit(folder)
        msg = f"{len(entries)} Log-Einträge gelesen → Dauermessung „{os.path.basename(folder)}“ (Laufliste).{self._gaps_text()}"
        if save_pyst is None and ask:
            save_pyst, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Zangen-Log weitergeben (.pyst)", os.path.join(os.path.expanduser("~"),
                                                                     os.path.basename(folder) + ".pyst"),
                "PyST-Dateien (*.pyst)")
        if save_pyst:
            path = storage.export_pyst(save_pyst, [{"ordner": folder, "name": os.path.basename(folder),
                                                    "datum": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                                    "quelle": "Dauermessung", "art": "dauermessung",
                                                    "notiz": "Zange-Log"}])
            msg += f" Gespeichert: {path}"
        self.z_msg.setText(msg)
        return folder

    # ------------------------------------------------------------------ Netzwerk
    def _net_mode_ui(self, *_):
        m = self.net_mode.currentData()
        self.net_ch.setEnabled(m == "AP" and self.net_mode.isEnabled())
        self.net_ssid.setEnabled(m != "OFF" and self.net_mode.isEnabled())
        self.net_pw.setEnabled(m != "OFF" and self.net_mode.isEnabled())
        self.b_net_pw.setEnabled(m == "AP" and self.net_mode.isEnabled())
        if m == "AP" and self.net_mode.isEnabled() and not self.net_pw.text():
            self._suggest_pw()

    def _suggest_pw(self):
        """Vorschlag sichtbar eintragen, damit man ihn notieren kann. Gespeichert wird er nirgends in PyST."""
        self.net_pw.setEchoMode(QtWidgets.QLineEdit.Normal)
        self.net_pw.setText(wlan_password())

    def key_new(self):
        link = self.link
        if link is None or link.needs_login:
            return
        if QtWidgets.QMessageBox.question(
                self, "Neuer Schlüssel", "Die Basis vergibt einen neuen Schlüssel für die Anmeldung per WLAN. Andere PCs "
                                         "müssen dann einmal per USB verbinden. Weiter?") != QtWidgets.QMessageBox.Yes:
            return
        self.bg.submit("key_new", link.renew_key, self._key_done)

    def _key_done(self, ok, err):
        self.net_msg.setText(str(err) if isinstance(err, AuthError) else
                             f"Schlüssel nicht gespeichert: {err}" if err is not None else
                             "Neuer Schlüssel gespeichert." if ok else "Die Basis hat keinen neuen Schlüssel vergeben.")

    def _show_net(self, st: Optional[NetState], err=None):
        if err is not None or st is None:
            self.net_state.setText("keine Antwort" if err is None else str(err))
            return
        self.kanal = st.channel
        self.net_state.setText(st.summary())

    def _refresh_net(self, force: bool = False):
        link = self.link
        if link is None or not link.is_basis:
            return
        self.bg.submit("net", link.net_state, lambda res, err: self._show_net(res, err))

    def net_apply(self) -> bool:
        link = self.link
        if link is None:
            return False
        try:
            cmd = net_commands(self.net_mode.currentData(), self.net_ssid.text().strip(), self.net_pw.text(),
                               self.net_ch.value())
        except ValueError as exc:
            self.net_msg.setText(str(exc))
            return False
        if link.is_tcp and QtWidgets.QMessageBox.question(
                self, "Netzwerk", "PyST ist per WLAN mit der Basis verbunden – die Verbindung reißt beim Umstellen "
                                  "ab. Trotzdem übernehmen?") != QtWidgets.QMessageBox.Yes:
            return False
        lines = wait_in_thread(lambda: link.command(cmd, timeout=3.0))
        ok = link.ok(lines)
        self.net_msg.setText("Übernommen." if ok else refusal_text(lines[-1]) if lines else "Abgelehnt: keine Antwort")
        self._refresh_net(force=True)
        return ok

    def _connect_tcp(self):
        from .link import TCP_DEFAULT
        host = TCP_DEFAULT
        st = self.net_state.text()
        if "IP " in st:
            ip = st.split("IP ", 1)[1].split()[0]
            host = f"tcp://{ip}:2323"
        self.connect_port.emit(host)

    # ------------------------------------------------------------------ Steckdosen
    def _plug_mode_changed(self, i: int):
        mode = self.plug_mode.itemData(i)
        self.plugs.mode = mode
        self.plugs.states.clear()
        if mode == "direkt":
            self.plugs.configs = {c["nr"]: PlugConfig.from_dict(c) for c in self.settings.get("steckdosen", [])}
        else:
            self.plugs.configs = {c["nr"]: PlugConfig.from_dict(c) for c in self.settings.get("steckdosen_basis", [])}
        self.settings["steckdosen_weg"] = mode
        self.save_settings()
        self.plugs.refresh()
        self._fill_plugs()

    def _persist_plugs(self):
        key = "steckdosen" if self.plugs.mode == "direkt" else "steckdosen_basis"
        self.settings[key] = self.plugs.to_settings()
        self.save_settings()

    def _selected_nr(self) -> Optional[int]:
        r = self.ptable.currentRow()
        if r < 0 or self.ptable.item(r, 0) is None:
            return None
        return int(self.ptable.item(r, 0).text())

    def _switch_selected(self, on: bool):
        nr = self._selected_nr()
        if nr is not None:
            self.plugs.switch(nr, on)

    def add_plug(self, cfg: Optional[PlugConfig] = None, ask: bool = True):
        nr = self.plugs.free_nr()
        if not nr:
            self.p_msg.setText(f"Höchstens {MAX_PLUGS} Steckdosen.")
            return
        cfg = cfg or PlugConfig(nr, "SHELLY2", "", totmann_s=60)
        if ask:
            dlg = PlugDialog(cfg, self.plugs.mode == "direkt", self, self.plugs.found)
            if dlg.exec() != QtWidgets.QDialog.Accepted:
                return
            cfg = dlg.config()
        if not cfg.host:
            self.p_msg.setText("IP-Adresse oder Name fehlt.")
            return
        try:
            self.plugs.add(cfg)
        except ValueError as exc:
            self.p_msg.setText(str(exc))
            return
        self._persist_plugs()
        self._fill_plugs()

    def edit_plug(self):
        nr = self._selected_nr()
        if nr is None or nr not in self.plugs.configs:
            return
        dlg = PlugDialog(self.plugs.configs[nr], self.plugs.mode == "direkt", self, self.plugs.found)
        dlg.nr.setEnabled(False)
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            c = dlg.config()
            old = self.plugs.configs[nr]
            self.plugs.configs[nr] = c
            if (c.typ, c.host) != (old.typ, old.host):
                self.plugs.add(c)
            self._persist_plugs()
            self._fill_plugs()

    def delete_plug(self):
        nr = self._selected_nr()
        if nr is None:
            return
        self.plugs.delete(nr)
        self._persist_plugs()
        self._fill_plugs()

    def scan_plugs(self):
        self.p_msg.setText("Suche Steckdosen im Netz (mDNS) …")
        self.plugs.scan()

    def start_demo(self):
        """Simulierte Steckdosen auf diesem PC anlegen (direkt vom PC)."""
        if self.plugs.mode != "direkt":
            self.plug_mode.setCurrentIndex(1)
        for dev, cfg in start_demo_plugs():
            self.demo.append(dev)
            cfg.nr = self.plugs.free_nr()
            if not cfg.nr:
                break
            self.plugs.add(cfg)
        self._persist_plugs()
        self.p_msg.setText("Demo-Steckdosen laufen auf 127.0.0.1 (Shelly Gen2, Shelly Gen1, Tasmota, ESPHome). "
                           "Automatik: Gebläse und Absaugung beim Laufstart ein.")
        self._fill_plugs()

    def _fill_plugs(self):
        t = self.ptable
        cfgs = sorted(self.plugs.configs.values(), key=lambda c: c.nr)
        cur = self._selected_nr()
        t.setRowCount(len(cfgs))
        now = time.time()
        for r, c in enumerate(cfgs):
            st = self.plugs.states.get(c.nr)
            state = st.state_text() if st else "?"
            if st and st.on and st.rest_s == st.rest_s and st.rest_s > 0:
                state += f" (Rückfall in {st.rest_s:.0f} s)"
            pw = f"{st.power_w:.1f}" if st and st.power_w == st.power_w else "–"
            tm = "–" if c.fail_on else (f"{c.totmann_s} s" + (" (nur erneuern)" if c.typ in NO_FALLBACK else ""))
            auto = []
            if c.auto_lauf:
                auto.append("Lauf")
            if c.auto_dauer:
                auto.append("Dauermessung")
            a = (" + ".join(auto) + f", Nachlauf {c.nachlauf_s:.0f} s") if auto else "–"
            pend = self.plugs.automation.pending_text(c.nr, now)
            if pend and auto:
                a += f" · {pend}"
            vals = [str(c.nr), c.name or "", c.typ, c.host, state, pw, tm,
                    "bleibt an" if c.fail_on else "fällt aus", a]
            for col, v in enumerate(vals):
                it = t.item(r, col)
                if it is None:
                    it = QtWidgets.QTableWidgetItem()
                    t.setItem(r, col, it)
                it.setText(v)
                if col == 4:
                    tok = "zone_ok" if st and st.on else "zone_err" if st and st.reachable is False else ""
                    hg = QtGui.QColor(theme.farbe(tok)) if tok else QtGui.QColor(0, 0, 0, 0)
                    if tok:
                        hg.setAlpha(70)
                    it.setBackground(hg)
            if c.nr == cur:
                t.selectRow(r)

    def automatic(self, lauf: bool, dauer: bool):
        """Aus dem Hauptfenster-Takt: Automatik der Steckdosen."""
        if self.plugs.automatic(lauf, dauer):
            self._fill_plugs()

    # ------------------------------------------------------------------ Takt
    def poll(self):
        self._check_link()
        self.bg.poll()
        if self.plugs.poll():
            self._fill_plugs()
        if self.plugs.messages:
            self.p_msg.setText(self.plugs.messages[-1])
            self.plugs.messages.clear()
            if self.plugs.found:
                self.p_msg.setText(self.p_msg.text() + ": " + ", ".join(
                    f"{f.get('typ') or '?'} {f.get('host')}" for f in self.plugs.found[:6]) +
                    " – „Hinzufügen …“ und Adresse wählen")
        now = time.time()
        link = self.link
        # auch ohne ign=zange fragen: wer erst nach dem Verbinden koppelt, sieht die Zange sonst nie
        if link is not None and link.is_basis and now - self._last_zange > self.zange_takt:
            self._last_zange = now
            self.bg.submit("zst", link.zangen_status, self._zange_result)
        if link is not None and link.is_basis and now - self._last_lambda > 1.0:
            self._last_lambda = now
            self.bg.submit("lam", link.lambda_status, self._lambda_result)
        if link is not None and link.is_basis and now - self._last_net > 10.0:
            self._last_net = now
            self._refresh_net()
        interval = 3.0 if self.box_plugs.isVisible() else 10.0
        if self.plugs.configs and now - self._last_plugs > interval and self.plugs.idle():
            if self.plugs.mode == "direkt" or (link is not None and link.is_basis):
                self._last_plugs = now
                self.plugs.refresh()

    def _zange_result(self, zangen, err):
        if err is not None or zangen is None or self.link is None or not self.link.is_basis:
            return                                # späte Antwort nach dem Trennen: Anzeige nicht wieder setzen
        self._sync_caps(zangen)
        st = main_zange(zangen)
        if st is None or not st.id:
            self.zangen = []
            self._fill_zangen()
            return
        self.zst = st
        self.zangen = list(zangen)
        self._show_zange(st)
        self._fill_zangen()
        weitere = [z for z in zangen if z is not st]
        if weitere:
            self.zange_text.emit(st.summary() + f" (+{len(weitere)} weitere)")

    def _sync_caps(self, zangen):
        """'#CAP' stammt vom Verbinden: Kopplung oder Entkopplung danach hier nachziehen."""
        link = self.link
        if link is None:
            return
        paired = any(z.id for z in zangen)
        if paired != (link.ign_source == "zange"):
            link.caps["ign"] = "zange" if paired else "none"
            link.caps["ch"] = "I,R" if paired else "R"
            self._link_changed()

    def close_page(self):
        self.plugs.close()
        for d in self.demo:
            try:
                d.close()
            except Exception:
                pass
