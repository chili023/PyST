"""
Fenster „Übersetzung aus Reifen und Gang“: Reifen aus der Liste waehlen (Vespa, Yamaha R6, Simson, eigene), Primaer-,
Gang- und Sekundaeruebersetzung eintragen, PyST rechnet i = nKW/nRolle (reifen.rechne).

Zwei Wege hinein:
- Messen › Lauf-Einstellungen bzw. Einstellungen › Rolle/Lauf („Aus Reifen und Gang …“): „Übernehmen“ setzt die
  Uebersetzung, auf Wunsch (Haken) stehen Reifen und Antrieb danach im gewaehlten Setup.
- Setup-Formular (dialogs.SetupForm, „Reifen wählen …“): „Ins Setup eintragen“ fuellt die Felder des Formulars. Die
  Uebersetzung zum Messen aendert das nicht, das bearbeitete Setup muss nicht das gewaehlte sein.
"""
from typing import Any, Dict, Optional

from PySide6 import QtCore, QtWidgets

from . import reifen as rf
from . import theme
from .einst_widgets import ZahlFeld, abschnitt, neben
from .kacheln import zahl

DATEN = QtCore.Qt.UserRole
NENNMASS = ("Umfang der festen Reifen: aus der Größe gerechnet (Nennmaß). Belastet auf der Rolle ist er etwas kleiner. "
            "Genauer: Reifen mit Fahrer eine Umdrehung abrollen, Strecke messen, als eigenen Reifen speichern.")


def rollenumfang(w: Optional[QtWidgets.QWidget]) -> Optional[float]:
    """Eingestellter Rollenumfang [m] des Hauptfensters, zu dem w gehoert (auch ueber dazwischenliegende Dialoge)."""
    while w is not None:
        seite = getattr(w, "page_settings", None)
        if seite is not None:
            return float(seite.fields["roll_circ"].value())
        w = w.parentWidget()
    return None


class ReifenDialog(QtWidgets.QDialog):
    """werte: Setup-Felder rf.FELDER (Text). rolle_m: Rollenumfang [m] oder None (dann keine Uebersetzung).
    fuer_formular: True = Felder fuer das Setup-Formular, False = Uebersetzung uebernehmen. setup: Name des gewaehlten
    Setups ("" = keins). ist: eingestellte Uebersetzung zum Vergleich.
    Nach accept(): felder(), uebersetzung(), im_setup()."""

    def __init__(self, db, werte: Dict[str, Any], rolle_m: Optional[float], fuer_formular: bool = False,
                 setup: str = "", ist: Optional[float] = None, parent: Optional[QtWidgets.QWidget] = None):
        super().__init__(parent)
        self.db, self.rolle_m, self.fuer_formular, self.ist = db, rolle_m, fuer_formular, ist
        self.reifen_alt = str(werte.get(rf.F_REIFEN) or "")
        self.rechnung = rf.Rechnung()
        self.setWindowTitle("Reifen wählen" if fuer_formular else "Übersetzung aus Reifen und Gang")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        spalten = QtWidgets.QHBoxLayout()
        spalten.setSpacing(18)
        lay.addLayout(spalten, 1)

        # ---- links: Reifen
        links = QtWidgets.QVBoxLayout()
        links.addWidget(abschnitt("REIFEN AUF DER ROLLE"))
        self.liste = QtWidgets.QTreeWidget()
        self.liste.setHeaderLabels(["Reifen", "Umfang [mm]", ""])
        self.liste.setRootIsDecorated(False)
        self.liste.setIndentation(12)
        self.liste.setMinimumSize(400, 300)
        kopf = self.liste.header()
        kopf.setStretchLastSection(True)
        kopf.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeToContents)
        kopf.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeToContents)
        links.addWidget(self.liste, 1)
        form = QtWidgets.QFormLayout()
        self.name = QtWidgets.QLineEdit()
        self.name.setPlaceholderText("Größe oder Name, z. B. 180/55-17")
        self.name.setToolTip("Steht eine Größe im Text (180/55 ZR17, 3.50-10, 2 3/4-16), rechnet PyST den Umfang")
        form.addRow("Reifen", self.name)
        self.umfang = ZahlFeld()
        self.umfang.setRange(0.0, rf.UMFANG_MAX)
        self.umfang.setDecimals(0)
        self.umfang.setSpecialValueText("–")
        self.umfang.setSuffix(" mm")
        self.umfang.setToolTip("Abrollumfang des Reifens, darf vom Wert der Liste abweichen (gemessen)")
        form.addRow("Umfang", self.umfang)
        links.addLayout(form)
        kn = QtWidgets.QHBoxLayout()
        self.b_speichern = QtWidgets.QPushButton("Als eigenen Reifen speichern")
        self.b_loeschen = QtWidgets.QPushButton("Eigenen löschen")
        kn.addWidget(self.b_speichern)
        kn.addWidget(self.b_loeschen)
        kn.addStretch(1)
        links.addLayout(kn)
        self.meldung = QtWidgets.QLabel("")
        self.meldung.setWordWrap(True)
        links.addWidget(self.meldung)
        links.addWidget(neben(NENNMASS))
        spalten.addLayout(links, 3)

        # ---- rechts: Antrieb und Ergebnis
        rechts = QtWidgets.QVBoxLayout()
        rechts.addWidget(abschnitt("ANTRIEB"))
        gitter = QtWidgets.QGridLayout()
        self.stufen: Dict[str, QtWidgets.QLineEdit] = {}
        self.gelesen: Dict[str, QtWidgets.QLabel] = {}
        for z, (key, text, platz, tip) in enumerate((
                (rf.F_PRIMAER, "Primärübersetzung", "z. B. 65/20", "Zahl oder Zähne, Reihenfolge egal"),
                (rf.F_GANG, "Gangübersetzung", "z. B. 26/18", "Übersetzung des Messgangs, nicht seine Nummer: Zahl oder "
                                                              "Zähne getrieben/treibend"),
                (rf.F_SEKUNDAER, "Sekundärübersetzung", "leer = ohne",
                 "Kette oder Riemen: Zahl oder Zähne, Reihenfolge egal. Leer: Rad sitzt auf der Getriebewelle (Vespa)"))):
            e = QtWidgets.QLineEdit(str(werte.get(key) or ""))
            e.setPlaceholderText(platz)
            e.setToolTip(tip)
            e.setMinimumWidth(130)
            e.textChanged.connect(self.rechnen)
            g = QtWidgets.QLabel("")
            g.setMinimumWidth(80)
            gitter.addWidget(QtWidgets.QLabel(text), z, 0)
            gitter.addWidget(e, z, 1)
            gitter.addWidget(g, z, 2)
            self.stufen[key], self.gelesen[key] = e, g
        gitter.addWidget(QtWidgets.QLabel("Rollenumfang"), 3, 0)
        self.rolle = QtWidgets.QLabel(f"{zahl(rolle_m, 3)} m" if rolle_m else "–")
        self.rolle.setToolTip("Einstellungen › Rolle/Lauf")
        gitter.addWidget(self.rolle, 3, 1)
        rechts.addLayout(gitter)
        rechts.addSpacing(10)
        rechts.addWidget(abschnitt("ÜBERSETZUNG  nKW/nRolle"))
        self.ergebnis = QtWidgets.QLabel("–")
        self.ergebnis.setStyleSheet("font-size: 34px; font-weight: 800;")
        self.ergebnis.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        rechts.addWidget(self.ergebnis)
        self.formel = neben("")
        rechts.addWidget(self.formel)
        self.vergleich = QtWidgets.QLabel("")
        rechts.addWidget(self.vergleich)
        self.hinweis = theme.stufe(QtWidgets.QLabel(""), "warn")
        self.hinweis.setWordWrap(True)
        rechts.addWidget(self.hinweis)
        rechts.addStretch(1)
        self.setup_haken = QtWidgets.QCheckBox(f"Reifen und Antrieb im Setup „{setup}“ speichern" if setup else
                                               "Reifen und Antrieb im Setup speichern (kein Setup gewählt)")
        self.setup_haken.setChecked(bool(setup))
        self.setup_haken.setEnabled(bool(setup))
        self.setup_haken.setVisible(not fuer_formular)
        rechts.addWidget(self.setup_haken)
        rechts.addWidget(neben("„Ins Setup eintragen“ füllt die Felder des Setups. Zum Messen übernehmen: Messen › "
                               "Lauf-Einstellungen › Aus Reifen und Gang …" if fuer_formular else
                               "„Übernehmen“ setzt die Übersetzung und stellt auf „Manuell“. Feinabgleich danach mit "
                               "„Von Hand abgleichen …“."))
        spalten.addLayout(rechts, 3)

        self.bb = QtWidgets.QDialogButtonBox()
        self.b_ok = self.bb.addButton("Ins Setup eintragen" if fuer_formular else "Übernehmen",
                                      QtWidgets.QDialogButtonBox.AcceptRole)
        theme.rolle(self.b_ok, "primaer")
        self.bb.addButton("Abbrechen", QtWidgets.QDialogButtonBox.RejectRole)
        self.bb.accepted.connect(self.accept)
        self.bb.rejected.connect(self.reject)
        lay.addWidget(self.bb)
        for b in (self.b_speichern, self.b_loeschen):
            b.setAutoDefault(False)

        self._liste_fuellen()
        war = rf.im_text(self.reifen_alt, rf.alle(db))
        self.name.setText(war.name if war else self.reifen_alt if rf.umfang_aus_text(self.reifen_alt) else "")
        self.umfang.setValue(rf.zahl_wert(werte.get(rf.F_UMFANG)) or (war.umfang if war else
                             rf.umfang_aus_text(self.reifen_alt) or 0.0))
        self._markieren()
        self.liste.currentItemChanged.connect(self._gewaehlt)
        self.name.textEdited.connect(self._name_getippt)
        self.umfang.valueChanged.connect(self.rechnen)
        self.b_speichern.clicked.connect(self._speichern)
        self.b_loeschen.clicked.connect(self._loeschen)
        self.rechnen()
        self.resize(940, 620)

    def keyPressEvent(self, ev):
        """Enter in einem Eingabefeld traegt nur ein, uebernommen wird mit dem Knopf."""
        if ev.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter) and \
                isinstance(self.focusWidget(), (QtWidgets.QLineEdit, QtWidgets.QAbstractSpinBox)):
            ev.accept()
            return
        super().keyPressEvent(ev)

    # ------------------------------------------------------------ Reifenliste
    def _liste_fuellen(self):
        self.liste.blockSignals(True)
        self.liste.clear()
        gruppen: Dict[str, QtWidgets.QTreeWidgetItem] = {}
        for r in rf.alle(self.db):
            g = gruppen.get(r.gruppe)
            if g is None:
                g = gruppen[r.gruppe] = QtWidgets.QTreeWidgetItem([r.gruppe])
                g.setFlags(QtCore.Qt.ItemIsEnabled)
                f = g.font(0)
                f.setBold(True)
                g.setFont(0, f)
                self.liste.addTopLevelItem(g)
                g.setFirstColumnSpanned(True)
            it = QtWidgets.QTreeWidgetItem([r.name, f"{r.umfang:.0f}", r.hinweis])
            it.setTextAlignment(1, QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            it.setData(0, DATEN, r)
            g.addChild(it)
        self.liste.expandAll()
        self.liste.blockSignals(False)

    def _eintraege(self):
        for g in range(self.liste.topLevelItemCount()):
            top = self.liste.topLevelItem(g)
            for i in range(top.childCount()):
                yield top.child(i)

    def _markieren(self):
        """Zeile des Reifens im Feld auswaehlen (keine, wenn er nicht in der Liste steht)."""
        name = self.name.text().strip()
        it = next((e for e in self._eintraege() if e.data(0, DATEN).name == name), None)
        self.liste.blockSignals(True)
        self.liste.setCurrentItem(it)
        if it is None:
            self.liste.clearSelection()
        else:
            self.liste.scrollToItem(it)
        self.liste.blockSignals(False)
        self._knoepfe()

    def _knoepfe(self):
        it = self.liste.currentItem()
        r = it.data(0, DATEN) if it is not None else None
        self.b_loeschen.setEnabled(r is not None and r.eigener)
        self.b_speichern.setEnabled(self.db is not None)

    def waehle(self, name: str) -> bool:
        """Reifen der Liste waehlen wie per Klick."""
        it = next((e for e in self._eintraege() if e.data(0, DATEN).name == name), None)
        if it is not None:
            self.liste.setCurrentItem(it)
        return it is not None

    def _gewaehlt(self, it, _vorher=None):
        r = it.data(0, DATEN) if it is not None else None
        if r is not None:
            self.name.setText(r.name)
            self.umfang.setValue(r.umfang)
            self._melden("")
        self._knoepfe()

    def _name_getippt(self, text: str):
        u = rf.umfang_aus_text(text)
        if u is not None:
            self.umfang.setValue(u)
        self._markieren()

    def _melden(self, text: str, stufe: str = ""):
        self.meldung.setText(text)
        theme.stufe(self.meldung, stufe)

    def _speichern(self):
        self.umfang.interpretText()
        try:
            r = rf.speichern(self.db, self.name.text(), self.umfang.value())
        except ValueError as exc:
            self._melden(str(exc), "err")
            return
        self.name.setText(r.name)
        self._liste_fuellen()
        self._markieren()
        self._melden(f"„{r.name}“ mit {r.umfang:.0f} mm gespeichert.", "ok")

    def _loeschen(self):
        it = self.liste.currentItem()
        r = it.data(0, DATEN) if it is not None else None
        if r is None or not r.eigener or not rf.loeschen(self.db, r.name):
            return
        self._liste_fuellen()
        self._markieren()
        self._melden(f"„{r.name}“ aus der Liste gelöscht. Setups mit diesem Reifen behalten ihren Umfang.")

    # ------------------------------------------------------------ Rechnung
    def rechnen(self, *_a):
        s = {k: e.text() for k, e in self.stufen.items()}
        u = self.umfang.value()
        r = self.rechnung = rf.rechne(s[rf.F_PRIMAER], s[rf.F_GANG], s[rf.F_SEKUNDAER], u or None, self.rolle_m)
        for key, wert in ((rf.F_PRIMAER, r.primaer), (rf.F_GANG, r.gang), (rf.F_SEKUNDAER, r.sekundaer)):
            self.gelesen[key].setText(f"= {zahl(wert, 3)}" if wert is not None else "")
        if r.i is not None:
            self.ergebnis.setText(zahl(r.i, 3))
            self.formel.setText(f"{zahl(r.primaer, 3)} × {zahl(r.gang, 3)} × {zahl(r.sekundaer, 3)} × "
                                f"{zahl(self.rolle_m * 1000.0)} mm / {zahl(u)} mm")
        else:
            self.ergebnis.setText("–")
            self.formel.setText("Primär × Gang × Sekundär × Rollenumfang / Reifenumfang")
        if self.ist and r.i is not None:
            self.vergleich.setText(f"eingestellt: {zahl(self.ist, 3)}  ({100.0 * (r.i / self.ist - 1.0):+.1f} %)"
                                   .replace(".", ",") if abs(r.i - self.ist) >= 0.0005 else
                                   f"eingestellt: {zahl(self.ist, 3)} (gleich)")
        else:
            self.vergleich.setText("")
        zeilen = ([f"Es fehlt: {', '.join(r.fehlt)}."] if r.fehlt else []) + r.hinweise
        self.hinweis.setText("\n".join(zeilen))
        # ins Formular darf auch Unvollstaendiges (nur der Reifen), als Uebersetzung nur ein fertiger Wert
        self.b_ok.setEnabled(self.fuer_formular or r.i is not None)

    # ------------------------------------------------------------ Ergebnis
    def uebersetzung(self) -> Optional[float]:
        return self.rechnung.i

    def im_setup(self) -> bool:
        return self.setup_haken.isEnabled() and self.setup_haken.isChecked()

    def felder(self) -> Dict[str, str]:
        """Setup-Felder mit den Werten des Fensters. Luftdruck und Marke im Feld „Reifen / Luftdruck“ bleiben."""
        out = {k: e.text().strip() for k, e in self.stufen.items()}
        out[rf.F_REIFEN] = rf.text_mit_reifen(self.reifen_alt, self.name.text(), rf.alle(self.db))
        u = self.umfang.value()
        out[rf.F_UMFANG] = f"{u:.0f}" if u >= rf.UMFANG_MIN else ""
        return out
