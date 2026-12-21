"""
Eingabemasken fuer Fahrzeug- und Setup-Daten (gemeinsam genutzt vom Reiter "Fahrzeuge & Setups"
und von der Auswertung) und ein Bearbeiten-Dialog.
"""
import math
from typing import Any, Callable, Dict, Optional, Union

from PySide6 import QtCore, QtWidgets

from .db import SETUP_FIELDS, VEHICLE_FIELDS, Database


def _parse_decimal(val: Any) -> Optional[float]:
    """Positive Dezimalzahl (Punkt oder Komma) parsen, sonst None."""
    if val is None:
        return None
    s = str(val).strip().replace(",", ".")
    if not s:
        return None
    try:
        x = float(s)
    except ValueError:
        return None
    return x if math.isfinite(x) and x > 0 else None


def berechne_uebersetzung(primaer: Any, gang: Any, sekundaer: Any, reifenumfang_cm: Any,
                          roll_circ_m: float) -> Optional[float]:
    """Gesamtuebersetzung i = nKW / nRolle aus Dezimal-Uebersetzungen, Reifenumfang [cm] und Rollenumfang [m]."""
    p = _parse_decimal(primaer)
    g = _parse_decimal(gang)
    s = _parse_decimal(sekundaer)
    u = _parse_decimal(reifenumfang_cm)
    rc = _parse_decimal(roll_circ_m)
    if None in (p, g, s, u, rc):
        return None
    return p * g * s * (rc * 100.0 / u)


class FieldForm(QtWidgets.QWidget):
    """Formular aus einer Feldliste [(schluessel, beschriftung, typ)], typ = "text" | "num" | [Auswahl]."""

    def __init__(self, fields, parent=None):
        super().__init__(parent)
        form = QtWidgets.QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        self.widgets: Dict[str, QtWidgets.QWidget] = {}
        for key, label, typ in fields:
            if isinstance(typ, list):
                w = QtWidgets.QComboBox()
                w.setEditable(True)
                w.addItems([""] + typ)
            else:
                w = QtWidgets.QLineEdit()
                if typ == "num":
                    w.setPlaceholderText("Zahl")
            form.addRow(label, w)
            self.widgets[key] = w

    def values(self) -> Dict[str, str]:
        return {k: (w.currentText() if isinstance(w, QtWidgets.QComboBox) else w.text())
                for k, w in self.widgets.items()}

    def set_values(self, d: Optional[dict]):
        d = d or {}
        for k, w in self.widgets.items():
            v = str(d.get(k, "") or "")
            if isinstance(w, QtWidgets.QComboBox):
                w.setEditText(v)
            else:
                w.setText(v)

    def has_content(self) -> bool:
        return any(self.values().values())


class SetupForm(QtWidgets.QScrollArea):
    """Alle Setup-Gruppen in zwei Spalten, scrollbar."""

    def __init__(self, parent=None, roll_circ: Union[float, Callable[[], float]] = 1.57):
        super().__init__(parent)
        self._roll_circ = roll_circ
        self._drive_form: Optional[FieldForm] = None
        self.ratio_label: Optional[QtWidgets.QLabel] = None
        self.ratio_hint: Optional[QtWidgets.QLabel] = None
        self.ratio_copy_btn: Optional[QtWidgets.QPushButton] = None
        self.setWidgetResizable(True)
        inner = QtWidgets.QWidget()
        grid = QtWidgets.QGridLayout(inner)
        self.forms = []
        for i, (group, fields) in enumerate(SETUP_FIELDS):
            gb = QtWidgets.QGroupBox(group)
            lay = QtWidgets.QVBoxLayout(gb)
            f = FieldForm(fields)
            lay.addWidget(f)
            if group == "Antrieb":
                self._drive_form = f
                self._add_ratio_box(lay, f)
            grid.addWidget(gb, i // 2, i % 2)
            self.forms.append(f)
        self.setWidget(inner)
        self.update_ratio()

    def _get_roll_circ(self) -> float:
        rc = self._roll_circ() if callable(self._roll_circ) else self._roll_circ
        return float(rc or 0.0)

    def _add_ratio_box(self, lay: QtWidgets.QVBoxLayout, form: FieldForm):
        box = QtWidgets.QHBoxLayout()
        box.setContentsMargins(0, 4, 0, 0)
        lbl = QtWidgets.QLabel("Übersetzung nKW/nRolle:")
        lbl.setToolTip("Berechnet als Primär × Gang × Sekundär × (Rollenumfang / Reifenumfang) "
                       "für den Abgleich (n = nRolle · i). Dezimalzahlen verwenden.")
        self.ratio_label = QtWidgets.QLabel("–")
        self.ratio_label.setStyleSheet("font-weight: 700;")
        self.ratio_label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.ratio_hint = QtWidgets.QLabel("")
        self.ratio_copy_btn = QtWidgets.QPushButton("Kopieren")
        self.ratio_copy_btn.setToolTip("Berechnete Übersetzung i in die Zwischenablage kopieren")
        self.ratio_copy_btn.clicked.connect(self._copy_ratio)
        box.addWidget(lbl)
        box.addWidget(self.ratio_label)
        box.addWidget(self.ratio_hint)
        box.addStretch(1)
        box.addWidget(self.ratio_copy_btn)
        lay.addLayout(box)
        for key in ("primaer", "gang", "sekundaer", "reifenumfang"):
            w = form.widgets.get(key)
            if isinstance(w, QtWidgets.QLineEdit):
                w.textChanged.connect(self.update_ratio)

    def calculated_ratio(self) -> Optional[float]:
        if self._drive_form is None:
            return None
        vals = self._drive_form.values()
        return berechne_uebersetzung(vals.get("primaer"), vals.get("gang"), vals.get("sekundaer"),
                                     vals.get("reifenumfang"), self._get_roll_circ())

    def _format_ratio(self, ratio: float) -> str:
        dec = QtCore.QLocale().decimalPoint()
        return f"{ratio:.3f}".replace(".", dec)

    def update_ratio(self):
        if self.ratio_label is None:
            return
        rc = self._get_roll_circ()
        ratio = self.calculated_ratio()
        if ratio is None:
            self.ratio_label.setText("–")
            self.ratio_copy_btn.setEnabled(False)
        else:
            self.ratio_label.setText(self._format_ratio(ratio))
            self.ratio_copy_btn.setEnabled(True)
        self.ratio_hint.setText(f"(Rollenumfang {rc:.3f} m)".replace(".", ","))

    def _reset_copy_btn(self):
        if self.ratio_copy_btn is not None:
            self.ratio_copy_btn.setText("Kopieren")

    def _copy_ratio(self):
        ratio = self.calculated_ratio()
        if ratio is None:
            return
        cb = QtWidgets.QApplication.clipboard()
        if cb is not None:
            cb.setText(self._format_ratio(ratio))
        if self.ratio_copy_btn is not None:
            self.ratio_copy_btn.setText("Kopiert ✓")
            QtCore.QTimer.singleShot(1500, self, self._reset_copy_btn)

    def values(self) -> Dict[str, str]:
        out = {}
        for f in self.forms:
            out.update(f.values())
        return out

    def set_values(self, d: Optional[dict]):
        for f in self.forms:
            f.set_values(d)
        self.update_ratio()

    def has_content(self) -> bool:
        return any(f.has_content() for f in self.forms)


class EditDialog(QtWidgets.QDialog):
    """Fahrzeug und (optional) Setup eines Laufs bearbeiten."""

    def __init__(self, db: Database, vehicle_id: Optional[int], setup_id: Optional[int], parent=None,
                 title: str = "Fahrzeug / Setup bearbeiten"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(1000, 760)
        self.db = db
        self.vid, self.sid = vehicle_id, setup_id
        lay = QtWidgets.QVBoxLayout(self)

        vbox = QtWidgets.QGroupBox("Fahrzeug")
        vl = QtWidgets.QVBoxLayout(vbox)
        self.vform = FieldForm(VEHICLE_FIELDS[0][1])
        self.vnotiz = QtWidgets.QLineEdit()
        vl.addWidget(self.vform)
        hn = QtWidgets.QFormLayout()
        hn.addRow("Notiz", self.vnotiz)
        vl.addLayout(hn)
        lay.addWidget(vbox)

        sbox = QtWidgets.QGroupBox("Setup")
        sl = QtWidgets.QVBoxLayout(sbox)
        top = QtWidgets.QFormLayout()
        self.sname = QtWidgets.QLineEdit()
        self.snotiz = QtWidgets.QLineEdit()
        top.addRow("Name", self.sname)
        top.addRow("Notiz", self.snotiz)
        sl.addLayout(top)
        self.sform = SetupForm()
        sl.addWidget(self.sform, 1)
        lay.addWidget(sbox, 1)

        btns = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        btns.button(QtWidgets.QDialogButtonBox.Save).setText("Speichern")
        btns.button(QtWidgets.QDialogButtonBox.Cancel).setText("Abbrechen")
        btns.accepted.connect(self._save)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

        v = db.vehicle(vehicle_id) if vehicle_id else None
        self.vform.set_values(v)
        self.vnotiz.setText((v or {}).get("notiz", ""))
        s = db.setup(setup_id) if setup_id else None
        self.sname.setText((s or {}).get("name", ""))
        self.snotiz.setText((s or {}).get("notiz", ""))
        self.sform.set_values(s)

    def _save(self):
        if self.vid or self.vform.has_content():
            vdata = self.vform.values()
            vdata["notiz"] = self.vnotiz.text()
            self.vid = self.db.save_vehicle(vdata, self.vid)
        if self.vid and (self.sid or self.sname.text() or self.sform.has_content()):
            self.sid = self.db.save_setup(self.vid, self.sname.text() or "Setup", self.sform.values(),
                                          self.snotiz.text(), self.sid)
        self.accept()
