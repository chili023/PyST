"""Tests fuer die beiden Erweiterungen:
1. Uebersetzungs-Rechner (Primaer, Gang, Sekundaer, Reifenumfang [cm], Rollenumfang) im Fahrzeug-Setup.
2. Schalter „Vorherige Kurven: Ein / Aus“ auf der Messseite (Modus Aus = nur aktuelle Kurve).
"""
import gc
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

from pyst import db as dbm, messen_page as mp, theme  # noqa: E402
from pyst.dialogs import SetupForm, berechne_uebersetzung  # noqa: E402
from pyst.einst_widgets import RatioSpinBox  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
DATA = os.path.join(os.path.dirname(__file__), "data")


class RatioRechnerTests(unittest.TestCase):
    def tearDown(self):
        gc.collect()
        APP.processEvents()

    def test_berechne_uebersetzung_werte_und_grenzfaelle(self):
        val = berechne_uebersetzung("3.0", "1.10", "2.80", "185", 1.57)
        self.assertIsNotNone(val)
        self.assertAlmostEqual(val, 3.0 * 1.10 * 2.80 * (157.0 / 185.0), places=6)

        val_komma = berechne_uebersetzung(" 3,0 ", "1,1", "2,8", "185,0", 1.57)
        self.assertAlmostEqual(val_komma, val, places=6)

        for bad in (("", "1.1", "2.8", "185", 1.57),
                    ("3.0", "", "2.8", "185", 1.57),
                    ("3.0", "1.1", "abc", "185", 1.57),
                    ("3.0", "1.1", "2.8", "0", 1.57),
                    ("3.0", "1.1", "2.8", "-185", 1.57),
                    ("3.0", "1.1", "2.8", "185", 0.0)):
            self.assertIsNone(berechne_uebersetzung(*bad))

    def test_reifenumfang_im_datenmodell(self):
        antrieb = dict(dbm.SETUP_FIELDS)["Antrieb"]
        self.assertTrue(any(k == "reifenumfang" and "cm" in lbl for k, lbl, _t in antrieb))
        self.assertIn("reifenumfang", dbm.all_setup_keys())

    def test_setup_form_live_berechnung_und_kopieren(self):
        rc = [1.57]
        form = SetupForm(roll_circ=lambda: rc[0])
        self.assertEqual(form.ratio_label.text(), "–")
        self.assertFalse(form.ratio_copy_btn.isEnabled())

        form.set_values({"primaer": "3,0", "gang": "1,10", "sekundaer": "2,80", "reifenumfang": "185"})
        expected = 3.0 * 1.10 * 2.80 * (157.0 / 185.0)
        dec = QtCore.QLocale().decimalPoint()
        expected_str = f"{expected:.3f}".replace(".", dec)
        self.assertAlmostEqual(form.calculated_ratio(), expected, places=6)
        self.assertEqual(form.ratio_label.text(), expected_str)
        self.assertTrue(form.ratio_copy_btn.isEnabled())
        self.assertIn("1,570 m", form.ratio_hint.text())

        form.ratio_copy_btn.click()
        self.assertEqual(form.ratio_copy_btn.text(), "Kopiert ✓")
        self.assertEqual(QtWidgets.QApplication.clipboard().text(), expected_str)

        rc[0] = 2.0
        form.update_ratio()
        expected2 = 3.0 * 1.10 * 2.80 * (200.0 / 185.0)
        self.assertEqual(form.ratio_label.text(), f"{expected2:.3f}".replace(".", dec))

        # Bestehendes Setup ohne Reifenumfang laedt sauber mit "–"
        form.set_values({"primaer": "3.0", "gang": "1.0", "sekundaer": "2.5"})
        self.assertIsNone(form.calculated_ratio())
        self.assertEqual(form.ratio_label.text(), "–")
        form.deleteLater()

    def test_ratio_spinbox_paste_punkt_und_komma(self):
        sp = RatioSpinBox()
        sp.setRange(0.01, 100.0)
        sp.setDecimals(3)
        sp.setValue(6.85)
        sp.show()
        APP.processEvents()
        for raw, ziel in (("7.840", 7.84), ("8,125", 8.125), (" 9.5 ", 9.5)):
            QtWidgets.QApplication.clipboard().setText(raw)
            sp.lineEdit().deselect()
            sp.lineEdit().setCursorPosition(len(sp.lineEdit().text()))
            QtTest.QTest.keySequence(sp.lineEdit(), QtGui.QKeySequence.Paste)
            sp.interpretText()
            self.assertAlmostEqual(sp.value(), ziel, places=3)
        sp.close()
        sp.deleteLater()


class KurvenSchalterTests(unittest.TestCase):
    def setUp(self):
        from pyst import gui
        self.w = gui.MainWindow()
        self.w.resize(1400, 900)
        self.w.show()
        APP.processEvents()
        db = self.w.db
        self.vid = db.save_vehicle({"hersteller": "Honda", "modell": "CBR", "gemisch": "Vergaser"})
        self.sid = db.save_setup(self.vid, "4. Gang", {
            "primaer": "2.0", "gang": "1.1", "sekundaer": "2.5", "reifenumfang": "190",
        })
        self.w._reload_vehicle_combo(self.vid, self.sid)

    def tearDown(self):
        from conftest import close_window
        self.w.vorherige_kurven_setzen(True)
        self.w.auto_mittel_setzen(False)
        close_window(self.w, APP)
        theme.manager().setze(theme.TAG, speichern=False)
        gc.collect()
        APP.processEvents()

    def _import_runs(self, n=4):
        ids = []
        for f in sorted(x for x in os.listdir(DATA) if x.endswith(".xml"))[:n]:
            rid = self.w.db.import_file(os.path.join(DATA, f), vehicle_id=self.vid, setup_id=self.sid)
            self.w.db.update_run(rid, sichtbar=True)
            ids.append(rid)
        self.w._reload_runs()
        return ids

    def test_roll_circ_aenderung_aktualisiert_setup_rechner(self):
        w = self.w
        w.page_db.reload(self.vid, self.sid)
        dec = QtCore.QLocale().decimalPoint()
        expected1 = 2.0 * 1.1 * 2.5 * (w.page_settings.fields["roll_circ"].value() * 100.0 / 190.0)
        self.assertEqual(w.page_db.sform.ratio_label.text(), f"{expected1:.3f}".replace(".", dec))
        w.page_settings.fields["roll_circ"].setValue(2.0)
        expected2 = 2.0 * 1.1 * 2.5 * (200.0 / 190.0)
        self.assertEqual(w.page_db.sform.ratio_label.text(), f"{expected2:.3f}".replace(".", dec))

    def test_vorherige_kurven_ein_und_aus(self):
        w = self.w
        ids = self._import_runs(4)
        self.assertTrue(w.vorherige_kurven_an())
        self.assertTrue(w.vorherige_kurven_btn.isChecked())
        self.assertEqual(w.vorherige_kurven_btn.text(), "Vorherige Kurven: Ein")
        self.assertEqual(len(w.diagramm_laeufe()), 4)

        # Schloss + Auto-Mittel aktivieren: Modus Aus muss trotzdem NUR die aktuelle Kurve zeigen
        w.schloss(ids[0])
        w.auto_mittel_setzen(True)
        self.assertIn(mp.AUTO_KEY, w.plot.data)

        w.vorherige_kurven_btn.click()
        self.assertFalse(w.vorherige_kurven_an())
        self.assertEqual(w.vorherige_kurven_btn.text(), "Vorherige Kurven: Aus")
        self.assertEqual(len(w.diagramm_laeufe()), 1)
        self.assertEqual(w.diagramm_laeufe()[0], ids[-1])
        self.assertEqual(set(w.plot.data.keys()), {str(ids[-1])})
        self.assertNotIn(mp.AUTO_KEY, w.plot.data)

        # Live-Kurve im Modus Aus verdraengt vorherige Kurven vollstaendig
        n = np.linspace(3000, 9000, 20)
        class FakeRes:
            ps = n / 400.0
            nm = n / 500.0
            afr = np.full_like(n, 13.0)
            egt = np.full_like(n, 600.0)
            dq_used = 1
            segment = slice(None)
        FakeRes.n = n
        from pyst import runner
        w.ctrl = type("FakeCtrl", (), {"frames": [], "params": w.page_settings.params(), "state": runner.DONE})()
        w._draw_live(final=True, res=FakeRes())
        self.assertEqual(set(w.plot.data.keys()), {mp.LIVE_KEY})
        self.assertEqual(w.diagramm_laeufe(), [])

        # Zurueck auf Ein: alle sichtbaren Laeufe (und Auto-Mittel) sind wieder da
        w.plot.remove(mp.LIVE_KEY)
        w.vorherige_kurven_btn.click()
        self.assertTrue(w.vorherige_kurven_an())
        self.assertEqual(len(w.diagramm_laeufe()), 4)
        self.assertIn(mp.AUTO_KEY, w.plot.data)


if __name__ == "__main__":
    unittest.main()
