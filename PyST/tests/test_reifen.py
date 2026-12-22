"""Übersetzung aus Reifen und Gang: Reifengrößen, Zähne/Verhältnisse, Rechnung, eigene Reifen, Fenster, Weg aus dem
Setup-Formular und aus Messen; Zahlenfeld mit Punkt und Komma."""
import gc
import math
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtWidgets  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from pyst import db as dbm, reifen as rf  # noqa: E402
from pyst.dialogs import EditDialog, SetupForm  # noqa: E402
from pyst.einst_widgets import ZahlFeld  # noqa: E402
from pyst.reifen_dialog import ReifenDialog, rollenumfang  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
ANNEHMEN = QtWidgets.QDialog.Accepted
SIMSON = {"primaer": "65/20", "gang_i": "1", "sekundaer": "15/34", "reifen": "2.75-16, 2,2 bar", "reifen_umfang_mm": ""}


def neue_db(test) -> dbm.Database:
    d = tempfile.TemporaryDirectory()
    db = dbm.Database(os.path.join(d.name, "pyst.db"))
    test.addCleanup(d.cleanup)
    test.addCleanup(db.con.close)
    return db


class Rechnen(unittest.TestCase):
    def test_umfang_aus_groesse(self):
        soll = math.pi * (17 * 25.4 + 2 * 180 * 0.55)                  # 180/55-17: 1979 mm
        for t in ("180/55-17", "180/55 ZR17", "180/55ZR17 M/C 73W", "180/55 R 17", "Dunlop 180/55-17, 2,9 bar"):
            self.assertAlmostEqual(rf.umfang_aus_text(t), soll, delta=0.1, msg=t)
        zoll = math.pi * 25.4 * (16 + 2 * 2.75)
        for t in ("2.75-16", "2,75 - 16", "2 3/4-16", "2¾-16", "Heidenau 2.75-16 2,2 bar"):
            self.assertAlmostEqual(rf.umfang_aus_text(t), zoll, delta=0.1, msg=t)
        for t in ("", "2,1 bar", "2.0-2.2 bar", "Slick weich", "26/18", None):
            self.assertIsNone(rf.umfang_aus_text(t), t)

    def test_vorgaben(self):
        self.assertEqual({r.gruppe for r in rf.VORGABEN}, {"Vespa", "Yamaha R6", "Simson"})
        self.assertEqual(len({r.name for r in rf.VORGABEN}), len(rf.VORGABEN))
        for r in rf.VORGABEN:
            self.assertTrue(rf.UMFANG_MIN < r.umfang < rf.UMFANG_MAX, r.name)
        umfang = {r.name: r.umfang for r in rf.VORGABEN}
        self.assertEqual((umfang["180/55-17"], umfang["3.50-10"], umfang["2.75-16"]), (1979.0, 1356.0, 1716.0))

    def test_stufe(self):
        for t in ("3,25", "3.25", "65/20", "20/65", "1:3,25", "3,25:1", "65/20 geradverzahnt"):
            self.assertAlmostEqual(rf.stufe_wert(t), 3.25, msg=t)
        self.assertAlmostEqual(rf.stufe_wert("26/18", gang=True), 26 / 18)
        self.assertAlmostEqual(rf.stufe_wert("23/25", gang=True), 0.92)       # Gang ins Schnelle: nicht umdrehen
        self.assertAlmostEqual(rf.stufe_wert("1:1,444", gang=True), 1.444)
        for t in ("", None, "abc", "2,83 (23/65)", "23", "0", "0/20", "-3"):
            self.assertIsNone(rf.stufe_wert(t), t)

    def test_rechne(self):
        r = rf.rechne("65/20", "1", "15/34", 1716, 1.57)
        self.assertAlmostEqual(r.i, 3.25 * (34 / 15) * 1570 / 1716, places=3)
        self.assertEqual((r.fehlt, r.hinweise), ([], []))
        # nMotor = i · nRolle bei gleicher Umfangsgeschwindigkeit
        v = 20.0                                                               # m/s
        self.assertAlmostEqual(r.i * v / 1.57, v / 1.716 * 3.25 * 34 / 15, delta=0.01)
        r = rf.rechne("23/65", "35/21", "", 1356, 1.57)                        # Vespa: ohne Sekundärtrieb, mit Hinweis
        self.assertAlmostEqual(r.i, 65 / 23 * 35 / 21 * 1570 / 1356, places=3)
        self.assertIn("Sekundär leer", r.hinweise[0])
        r = rf.rechne("85/41", "", "abc", None, None)
        self.assertIsNone(r.i)
        self.assertEqual(len(r.fehlt), 4)
        self.assertIn("nicht lesbar", " ".join(r.fehlt))
        self.assertIn("Nummer des Gangs", " ".join(rf.rechne("3", "4", "2,5", 1979, 1.57).hinweise))

    def test_text_mit_reifen(self):
        alle = list(rf.VORGABEN) + [rf.Reifen("180/55-17 gemessen", 1950.0)]
        f = lambda alt, neu: rf.text_mit_reifen(alt, neu, alle)
        self.assertEqual(f("", "3.50-10"), "3.50-10")
        self.assertEqual(f("3.50-10, 2,1 bar", "100/90-10"), "100/90-10, 2,1 bar")
        self.assertEqual(f("180/55 ZR17 Dunlop", "180/60-17"), "180/60-17 Dunlop")
        self.assertEqual(f("180/55-17 gemessen 2,9 bar", "180/55-17"), "180/55-17 2,9 bar")
        self.assertEqual(f("180/55-17 2,9 bar", "180/55-17 gemessen"), "180/55-17 gemessen 2,9 bar")
        self.assertEqual(f("2,1 bar", "3.50-10"), "3.50-10, 2,1 bar")
        self.assertEqual(f("3.50-10", ""), "3.50-10")

    def test_eigene_reifen(self):
        db = neue_db(self)
        self.assertEqual(rf.eigene(db), [])
        rf.speichern(db, "  180/55-17  gemessen ", 1950)
        rf.speichern(db, "Heidenau K58", 1340)
        self.assertEqual([(r.name, r.umfang) for r in rf.eigene(db)], [("180/55-17 gemessen", 1950.0),
                                                                       ("Heidenau K58", 1340.0)])
        rf.speichern(db, "Heidenau K58", 1345)                                  # gleicher Name: ersetzt
        self.assertEqual(rf.eigene(db)[1].umfang, 1345.0)
        for name, umfang in (("", 1900), ("180/55-17", 1900), ("zu klein", 100), ("zu gross", 9000)):
            with self.assertRaises(ValueError):
                rf.speichern(db, name, umfang)
        self.assertEqual(len(rf.eigene(db)), 2)
        self.assertTrue(rf.loeschen(db, "Heidenau K58"))
        self.assertFalse(rf.loeschen(db, "Heidenau K58"))
        self.assertEqual(len(rf.alle(db)), len(rf.VORGABEN) + 1)
        for kaputt in ("{", "5", '[{"name": "x"}, 3, {"name": "", "umfang_mm": 1500}]'):
            db.set_meta(rf.META_EIGENE, kaputt)
            self.assertEqual(rf.eigene(db), [])

    def test_setup_felder(self):
        keys = dbm.all_setup_keys()
        for f in rf.FELDER:
            self.assertIn(f, keys)
        self.assertEqual(dbm.field_label(rf.F_UMFANG), "Reifenumfang [mm]")


class Zahlenfeld(unittest.TestCase):
    def feld(self, land: str, dez: int = 3, hi: float = 100.0) -> ZahlFeld:
        sp = ZahlFeld()
        sp.setLocale(QtCore.QLocale(land))
        sp.setRange(0.0, hi)
        sp.setDecimals(dez)
        sp.setValue(6.85)
        sp.show()
        self.addCleanup(sp.deleteLater)
        return sp

    def tippe(self, sp, text: str) -> float:
        sp.lineEdit().selectAll()
        QTest.keyClicks(sp.lineEdit(), text)
        sp.interpretText()
        return sp.value()

    def test_punkt_und_komma(self):
        for land in ("de_DE", "en_US"):
            for text in ("7.84", "7,84"):
                sp = self.feld(land)
                self.assertAlmostEqual(self.tippe(sp, text), 7.84, msg=f"{land} {text}")
                sp.setValue(6.85)
                sp.lineEdit().selectAll()
                QtWidgets.QApplication.clipboard().setText(text)
                sp.lineEdit().paste()
                sp.interpretText()
                self.assertAlmostEqual(sp.value(), 7.84, msg=f"{land} {text} eingefügt")

    def test_ohne_nachkommastellen_unveraendert(self):
        """„8.000“ in einem Feld ohne Nachkommastellen wird nicht zu 8."""
        sp = self.feld("de_DE", 0, 30000)
        self.assertEqual(sp._dezimal("8.000"), "8.000")
        self.assertNotEqual(self.tippe(sp, "8.000"), 8.0)


class Fenster(unittest.TestCase):
    def tearDown(self):
        gc.collect()
        APP.processEvents()

    def dialog(self, db=None, werte=None, rolle=1.57, **kw) -> ReifenDialog:
        d = ReifenDialog(db, dict(SIMSON) if werte is None else werte, rolle, **kw)
        self.addCleanup(d.deleteLater)
        return d

    def test_aus_setup_und_auswahl(self):
        d = self.dialog(neue_db(self), setup="Serie", ist=6.85)
        self.assertEqual(d.name.text(), "2.75-16")
        self.assertEqual(d.liste.currentItem().text(0), "2.75-16")
        self.assertAlmostEqual(d.uebersetzung(), 6.740, places=3)
        self.assertEqual(d.ergebnis.text(), "6,740")
        self.assertIn("= 2,267", d.gelesen["sekundaer"].text())
        self.assertIn("eingestellt: 6,850  (-1,6 %)", d.vergleich.text())
        self.assertTrue(d.im_setup())
        self.assertTrue(d.waehle("3.00-12"))
        self.assertAlmostEqual(d.uebersetzung(), 3.25 * 34 / 15 * 1570 / 1436, places=3)
        f = d.felder()
        self.assertEqual((f["reifen"], f["reifen_umfang_mm"]), ("3.00-12, 2,2 bar", "1436"))
        d.stufen["gang_i"].setText("")
        self.assertIsNone(d.uebersetzung())
        self.assertFalse(d.b_ok.isEnabled())
        self.assertIn("Gangübersetzung", d.hinweis.text())

    def test_umfang_aus_setup_gewinnt(self):
        """Gemessener Umfang im Setup gilt vor dem Wert der Liste."""
        d = self.dialog(None, {**SIMSON, "reifen_umfang_mm": "1688"})
        self.assertEqual(d.umfang.value(), 1688)
        self.assertFalse(d.im_setup())                                          # kein Setup gewählt
        self.assertFalse(d.b_speichern.isEnabled())                             # ohne Datenbank

    def test_groesse_tippen_speichern_loeschen(self):
        db = neue_db(self)
        d = self.dialog(db, {})
        self.assertEqual(d.umfang.value(), 0)
        self.assertEqual(d.felder()["reifen_umfang_mm"], "")
        QTest.keyClicks(d.name, "190/50 ZR17")
        self.assertEqual(d.umfang.value(), 1953)
        d.b_speichern.click()
        self.assertEqual([r.name for r in rf.eigene(db)], ["190/50 ZR17"])
        self.assertEqual(d.liste.currentItem().text(0), "190/50 ZR17")
        self.assertTrue(d.b_loeschen.isEnabled())
        self.assertTrue(d.waehle("180/55-17"))
        self.assertFalse(d.b_loeschen.isEnabled())                              # feste Reifen bleiben
        d.umfang.setValue(1950)
        d.b_speichern.click()
        self.assertIn("feste", d.meldung.text())
        self.assertEqual(len(rf.eigene(db)), 1)
        d.waehle("190/50 ZR17")
        d.b_loeschen.click()
        self.assertEqual(rf.eigene(db), [])

    def test_enter_uebernimmt_nicht(self):
        d = self.dialog(None)
        d.show()
        d.stufen["primaer"].setFocus()
        QTest.keyClick(d.stufen["primaer"], QtCore.Qt.Key_Return)
        self.assertTrue(d.isVisible())
        d.reject()

    def test_ohne_rolle(self):
        d = self.dialog(None, rolle=None, fuer_formular=True)
        self.assertIsNone(d.uebersetzung())
        self.assertTrue(d.b_ok.isEnabled())                                     # Reifen eintragen geht trotzdem
        self.assertIsNone(rollenumfang(d))

    def test_setup_formular(self):
        db = neue_db(self)
        form = SetupForm(db=db)
        self.addCleanup(form.deleteLater)
        form.set_values({"primaer": "65/20", "reifen": "2,2 bar", "hauptduese": "75"})

        def exec_(dlg):
            dlg.waehle("2.75-16")
            dlg.stufen["gang_i"].setText("1,0")
            return ANNEHMEN
        with mock.patch.object(ReifenDialog, "exec", exec_):
            form.reifen_btn.click()
        v = form.values()
        self.assertEqual((v["reifen"], v["reifen_umfang_mm"], v["gang_i"], v["primaer"], v["hauptduese"]),
                         ("2.75-16, 2,2 bar", "1716", "1,0", "65/20", "75"))
        with mock.patch.object(ReifenDialog, "exec", lambda dlg: (dlg.waehle("3.00-12"), QtWidgets.QDialog.Rejected)[1]):
            form.reifen_btn.click()
        self.assertEqual(form.values(), v)                                      # Abbrechen ändert nichts


class ImHauptfenster(unittest.TestCase):
    def setUp(self):
        from pyst import gui
        self.w = gui.MainWindow()
        self.w.show()
        APP.processEvents()
        db = self.w.db
        self.vid = db.save_vehicle({"hersteller": "Simson", "modell": "S51"})
        self.sid = db.save_setup(self.vid, "Serie", {"primaer": "65/20", "gang_i": "1", "sekundaer": "15/34",
                                                     "reifen": "2.75-16", "hauptduese": "75"})
        self.w._reload_vehicle_combo(self.vid, self.sid)
        self.ratio = self.w.page_settings.fields["ratio"]
        self.ratio.setValue(6.0)

    def tearDown(self):
        from conftest import close_window
        close_window(self.w, APP)
        gc.collect()
        APP.processEvents()

    def test_uebernehmen(self):
        w, s = self.w, self.w.page_settings
        s.ratio_art.setCurrentIndex(s.ratio_art.findData("funken"))
        w.setup_zeile.set_wert("hauptduese", "78")                              # ungespeichert, bleibt es auch
        w.setup_zeile.set_wert("sekundaer", "16/34")                            # ungespeichert, gilt im Fenster
        gesehen = {}

        def exec_(dlg):
            gesehen.update(sek=dlg.stufen["sekundaer"].text(), setup=dlg.setup_haken.text(), ist=dlg.ist)
            return ANNEHMEN
        w._lauf_popup_zeigen()
        with mock.patch.object(ReifenDialog, "exec", exec_):
            w.lauf_popup.b_reifen.click()
        soll = round(3.25 * 34 / 16 * s.fields["roll_circ"].value() * 1000 / 1716, 3)
        self.assertEqual((gesehen["sek"], gesehen["ist"]), ("16/34", 6.0))
        self.assertIn("Serie", gesehen["setup"])
        self.assertAlmostEqual(self.ratio.value(), soll, places=3)
        self.assertAlmostEqual(w.settings["params"]["ratio"], soll, places=3)
        self.assertEqual(s.ratio_art.currentData(), "hand")
        setup = w.db.setup(self.sid)
        self.assertEqual((setup["reifen_umfang_mm"], setup["sekundaer"], setup["hauptduese"], setup["name"]),
                         ("1716", "16/34", "75", "Serie"))
        self.assertEqual(w.setup_zeile.aenderungen(), {"hauptduese": "78"})
        self.assertEqual(w.setup_combo.currentData(), self.sid)

    def test_ohne_haken_und_abbrechen(self):
        w = self.w
        vorher = w.db.setup(self.sid)
        with mock.patch.object(ReifenDialog, "exec", lambda dlg: (dlg.waehle("3.00-12"), QtWidgets.QDialog.Rejected)[1]):
            w.page_settings.reifen_btn.click()
        self.assertAlmostEqual(self.ratio.value(), 6.0)

        def exec_(dlg):
            dlg.setup_haken.setChecked(False)
            return ANNEHMEN
        with mock.patch.object(ReifenDialog, "exec", exec_):
            w.page_settings.reifen_btn.click()
        self.assertNotAlmostEqual(self.ratio.value(), 6.0)
        self.assertEqual(w.db.setup(self.sid), vorher)

    def test_kein_setup(self):
        w = self.w
        w.setup_combo.setCurrentIndex(0)

        def exec_(dlg):
            self.assertFalse(dlg.im_setup())
            for k, v in SIMSON.items():
                if k in dlg.stufen:
                    dlg.stufen[k].setText(v)
            dlg.waehle("2.75-16")
            return ANNEHMEN
        with mock.patch.object(ReifenDialog, "exec", exec_):
            w.on_reifen_uebersetzung()
        self.assertGreater(self.ratio.value(), 6.5)

    def test_rollenumfang_in_allen_formularen(self):
        """Fahrzeuge & Setups und Dialoge über dem Hauptfenster rechnen mit dem eingestellten Rollenumfang."""
        w = self.w
        w.page_settings.fields["roll_circ"].setValue(1.985)
        self.assertAlmostEqual(rollenumfang(w.page_db.sform), 1.985)
        d = EditDialog(w.db, self.vid, self.sid, w)
        self.assertAlmostEqual(rollenumfang(d.sform), 1.985)
        d.deleteLater()


if __name__ == "__main__":
    unittest.main()
