"""Tests PyST-Basis / Funk-Zange / Zange per USB / WLAN-Steckdosen (docs/04_PST_Diag_1.md §10).

    python -m pytest tests/test_zange.py

Steckdosen werden gegen lokale HTTP-Testserver (pyst.plugs.PlugSimDevice) mit den Beispielantworten von
Shelly Gen2/Gen1, Tasmota und ESPHome geprueft. Mit PYST_SCREENSHOTS=<Ordner> legt der Oberflaechentest
Bildschirmfotos ab.
"""
import os
import shutil
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pyst import basis, channels, diag, link, mdns, physics, plugs, pruef, storage, zange  # noqa: E402
from conftest import close_window  # noqa: E402
from pyst.recorder import Recorder  # noqa: E402
from pyst.auth import KeyStore  # noqa: E402
from pyst.sim import AuthSim, BasisSimSerial  # noqa: E402

D_BASIS = "D;12;4294966914;60.00;49.991;727.981;nan;0.00;nan;1;20104.7;20104.7;0;12;1366.1;1373.7;0;10;3955;1"


class FakeLink(basis.BasisCommands):
    def __init__(self, caps):
        self.caps = caps



class ReplyLink(FakeLink):
    """Liefert feste Antwortzeilen auf command() (wie die Basis-Firmware)."""
    def __init__(self, replies):
        super().__init__({"ign": "zange"})
        self.replies = replies

    def command(self, cmd, timeout=1.0, done=None, **kw):
        return list(self.replies)

def wait_until(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


# ---------------------------------------------------------------------------------------------- Parser
class Parser(unittest.TestCase):
    def test_caps(self):
        caps = link.parse_caps("#CAP;proto=1;fw=PyST-Basis 0.1.0;tick_ns=6.25;ch=I,R;burst_max=4096;modes=N,D;"
                               "set=1;hw=rev31;ign=zange")
        f = FakeLink(caps)
        self.assertTrue(f.is_basis)
        self.assertEqual(f.ign_source, "zange")
        self.assertFalse(f.is_zange_usb)
        self.assertEqual(f.channels, "I,R")
        f = FakeLink(link.parse_caps("#CAP;proto=1;fw=PyST-Basis 0.1.0;tick_ns=6.25;ch=R;burst_max=4096;"
                                     "modes=N,D;set=1;hw=rev31;ign=none"))
        self.assertEqual((f.ign_source, f.channels), ("none", "R"))
        f = FakeLink(link.parse_caps("#CAP;proto=1;fw=X 1;tick_ns=1000;ch=I;burst_max=2000;modes=N,D;set=1"))
        self.assertTrue(f.is_zange_usb)
        self.assertFalse(f.is_basis)
        f = FakeLink(link.parse_caps("#CAP;proto=1;fw=PST-Mega 3.1.0;tick_ns=62.5;ch=I,R;burst_max=800;modes=N,D;set=1"))
        self.assertFalse(f.is_basis or f.is_zange_usb)
        self.assertEqual(f.ign_source, "")

    def test_esp_bruecke_ausgelassen(self):
        from types import SimpleNamespace as P
        mess = P(device="/dev/ttyACM0", description="PyST Basis rev31", interface="PyST Basis", vid=0x1209,
                 pid=0x0001, location="1-2:1.0", hwid="USB VID:PID=1209:0001")
        esp = P(device="/dev/ttyACM1", description="PyST Basis rev31", interface="PyST Basis ESP-Bruecke",
                vid=0x1209, pid=0x0001, location="1-2:1.2", hwid="USB VID:PID=1209:0001")
        win = P(device="COM7", description="USB Serial Device (COM7)", interface=None, vid=0x1209, pid=0x0001,
                location=None, hwid="USB VID:PID=1209:0001 SER=1 LOCATION=1-2:x.2 MI_02")
        self.assertFalse(link.is_esp_bridge(mess))
        self.assertTrue(link.is_esp_bridge(esp))
        self.assertTrue(link.is_esp_bridge(win))
        orig = link.list_ports
        link.list_ports = P(comports=lambda: [mess, esp, win])
        try:
            devs = [d for d, _ in link.list_serial_ports()]
        finally:
            link.list_ports = orig
        self.assertIn("/dev/ttyACM0", devs)
        self.assertNotIn("/dev/ttyACM1", devs)
        self.assertNotIn("COM7", devs)

    def test_mehrere_zangen(self):
        z1 = ("#ZANGE;id=1;mac=34:85:18:00:00:01;akku_mv=;akku_pct=;vbus=;rssi=;funken=;log=;blitz=;phi=;fw=0.1.0;"
              "sync_us=-1;verbunden=0")
        z2 = ("#ZANGE;id=2;mac=34:85:18:00:00:02;akku_mv=3900;akku_pct=80;vbus=0;rssi=-55;funken=1234;log=10;"
              "blitz=0;phi=0.0;fw=0.1.0;sync_us=150;verbunden=1")
        f = ReplyLink([z1, z2, "#OK;ZANGE;n=2"])
        zs = f.zangen_status()
        self.assertEqual([z.id for z in zs], [1, 2])
        st = f.zange_status()                                              # Hauptzange = erste verbundene
        self.assertEqual((st.id, st.connected, st.sync_ok), (2, True, True))
        self.assertFalse(zs[0].sync_ok)
        f = ReplyLink(["#ERR;ZANGE;keine gekoppelt"])
        self.assertFalse(f.zange_status().connected)
        self.assertIsNone(basis.main_zange([]))

    def test_diag_appended(self):
        fr = link.parse_diag(D_BASIS, 1.0)
        self.assertEqual(fr.diag["ign_peak_mv"], 3955.0)
        self.assertEqual(fr.diag["ign_src"], 1.0)
        self.assertEqual(fr.diag["flags"], 0x10)
        fr = link.parse_diag(D_BASIS + ";99;weiteres", 1.0)            # unbekannte Felder am Ende
        self.assertEqual(fr.diag["ign_peak_mv"], 3955.0)
        fr = link.parse_diag(D_BASIS.rsplit(";", 2)[0], 1.0)            # ohne Zusatzfelder (Mega/F446)
        self.assertNotIn("ign_peak_mv", fr.diag)
        fr = link.parse_diag(D_BASIS.rsplit(";", 1)[0], 1.0)            # nur ign_peak_mv
        self.assertTrue(np.isnan(fr.diag["ign_src"]))

    def test_line_kinds(self):
        k = lambda line: (link.parse_line(line, 0) or (None,))[0]
        self.assertEqual(k("E;1234;MARK;zange;T1"), "E")
        self.assertEqual(k("L;1;F;5000000;0;0;3900"), "L")
        self.assertEqual(k("E;kaputt"), "T")
        self.assertEqual(k("L;x;F;1"), "T")
        self.assertEqual(k("#ZANGE;id=1"), "#")
        self.assertEqual(k(D_BASIS), "D")

    def test_events(self):
        e = basis.parse_event("E;1234;MARK;zange;T1")
        self.assertEqual((e.master_ms, e.kind, e.args), (1234.0, "MARK", ["zange", "T1"]))
        self.assertTrue(e.is_marker)
        self.assertEqual(e.text, "Marker Zange: T1")
        self.assertEqual(basis.parse_event("E;5;ZANGE;verloren").text, "Zange verloren")
        self.assertEqual(basis.parse_event("E;5;DOSE;2;1").text, "Steckdose 2 an")
        self.assertEqual(basis.parse_event("E;5;DOSE;2;aus").text, "Steckdose 2 aus")
        self.assertEqual(basis.parse_event("E;5;NEU;x;y").text, "NEU x y")
        # Lambda: Bedienung, kein Marker
        e = basis.parse_event("E;5;LAMBDA;aus;zeit")
        self.assertFalse(e.is_marker)
        self.assertEqual(e.text, "Lambda aus: kein Motor, abgeschaltet")
        self.assertEqual(basis.parse_event("E;5;LAMBDA;scharf;t4;180").text, "Lambda bereit (an der Zange)")
        self.assertEqual(basis.parse_event("E;5;LAMBDA;heizt;motor").text, "Lambda heizt")
        self.assertIn("Watchdog", basis.parse_event("E;5;LAMBDA;abgelehnt;gesperrt_watchdog").text)
        self.assertIsNone(basis.parse_event("E;abc;MARK"))

    def test_lambda(self):
        kv = diag.parse_kv("#OK;LAMBDA;1;heat=0;wb=wartet;lambda_st=scharf;lambda_grund=-;lambda_rest=151;"
                           "lambda_motor=0;lambda_uv=0")
        st = basis.parse_lambda(kv)
        self.assertTrue(st.known and st.on and not st.low_voltage)
        self.assertEqual(st.state_text, "bereit")
        self.assertEqual(st.detail, "wartet auf Motor, aus in 2:31")
        st = basis.parse_lambda({"lambda_st": "scharf", "lambda_grund": "unterspannung", "lambda_rest": "60",
                                 "lambda_uv": "1"})
        self.assertTrue(st.low_voltage)
        self.assertEqual(st.detail, "12 V zu niedrig, aus in 1:00")
        st = basis.parse_lambda({"lambda_st": "aus", "lambda_grund": "zeit", "lambda_uv": "1"})
        self.assertFalse(st.on or st.low_voltage)        # aus: keine Warnung, nur der Grund
        self.assertEqual(st.summary, "Lambda aus · kein Motor, abgeschaltet")
        self.assertEqual(basis.parse_lambda({"lambda_st": "heizt", "lambda_grund": "-"}).detail, "Motor läuft")
        self.assertFalse(basis.parse_lambda(diag.parse_kv("#OK;LAMBDA;0;heat=0;wb=reset")).known)   # Firmware bis 0.2.1

    def test_zange(self):
        st = basis.parse_zange("#ZANGE;id=1;mac=34:85:18:a1:b2:c3;akku_mv=4082;akku_pct=87;vbus=1;rssi=-61;"
                               "funken=12345;log=52023/452000;blitz=1;phi=12.5;fw=0.1.0;sync_us=180")
        self.assertEqual((st.id, st.akku_pct, st.rssi, st.funken, st.blitz, st.phi), (1, 87, -61, 12345, 1, 12.5))
        self.assertTrue(st.vbus and st.connected and st.sync_ok)
        self.assertIn("Blitz φ 12.5°", st.summary())
        st = basis.parse_zange("#ZANGE;id=1;sync_us=-1;verbunden=0")
        self.assertFalse(st.connected or st.sync_ok)
        st = basis.parse_zange("#ZANGE;id=1;blitz_phi_x10=-35")
        self.assertEqual(st.phi, -3.5)
        self.assertIsNone(basis.parse_zange("#NET;mode=AP"))

    def test_net_dose_pair(self):
        n = basis.parse_net("#NET;mode=sta;kanal=11;ssid=Werkstatt;ip=192.168.178.57;rssi=-63;tcp=1;err=0")
        self.assertEqual((n.mode, n.channel, n.ssid, n.ip, n.rssi, n.tcp), ("STA", 11, "Werkstatt", "192.168.178.57",
                                                                            -63, True))
        self.assertIn("Werkstatt", n.summary())
        d = basis.parse_dose("#DOSE;nr=2;typ=shelly1;host=192.168.4.21;an=1;p_mw=650500;erreichbar=1;rest_s=40;"
                             "ausfall=an;fehler=0")
        self.assertEqual((d.nr, d.typ, d.on, d.power_w, d.rest_s, d.fail_on), (2, "SHELLY1", True, 650.5, 40, True))
        d = basis.parse_dose("#DOSE;nr=1;type=TASMOTA;ip=10.0.0.5;on=0;p_w=0;reachable=0")
        self.assertEqual((d.typ, d.host, d.on, d.power_w, d.reachable, d.state_text()),
                         ("TASMOTA", "10.0.0.5", False, 0.0, False, "nicht erreichbar"))
        d = basis.parse_dose("#DOSE;SCAN;nr=0;typ=SHELLY2;host=shellyplugsg3-a1.local;ip=192.168.4.30")
        self.assertEqual((d.nr, d.host), (0, "shellyplugsg3-a1.local"))
        self.assertTrue(np.isnan(basis.parse_dose("#DOSE;nr=3;an=1").power_w))
        p = basis.parse_pair("#PAIR;id=1;mac=aa;typ=zange;sn=Z-1;fw=0.1.0;verbunden=1")
        self.assertEqual((p.id, p.typ, p.connected), (1, "zange", True))
        self.assertIsNone(basis.parse_pair("#PAIR;mac=aa"))

    def test_log_read_all_gaps(self):
        """Leere Bloecke (Startluecken) beenden das Lesen nicht, ein fehlerhafter Block wird neu geholt oder gemeldet."""
        class Fake(basis.BasisCommands):
            def __init__(self):
                self.caps = {"fw": "PyST-Zange 0.3.0"}
                self.calls = []
                self.bad = {100: 2, 200: 99}          # von -> so oft unvollstaendig

            def log_info(self):
                return {"head": 300, "tail": 0, "n": 300}

            def log_get(self, start, n, timeout=0, progress=None):
                self.calls.append((start, n))
                out = [basis.parse_log_line(f"L;{i};F;{i};0;0;100") for i in (0, 1, 120, 210, 299) if start <= i < start + n]
                self.log_complete = self.bad.get(start, 0) == 0
                if not self.log_complete:
                    self.bad[start] -= 1
                    return out[:0]
                return out

        f = Fake()
        self.assertEqual(f.log_block_size(), 40)
        f.caps["fw"] = "PyST-Zange 0.3.1"
        self.assertEqual(f.log_block_size(), 4000)
        got = f.log_read_all(block=100)
        self.assertEqual([e.idx for e in got], [0, 1, 120])          # 210 und 299 liegen im gescheiterten Block
        self.assertEqual(f.log_gaps, [(200, 100)])

    def test_log_starts(self):
        lines = ["L;1;B;70000;1;3", "L;2;F;100000;0;0;200", "L;3;F;200000;0;0;400", "L;4;S;5000000;4100;90;0",
                 "L;5;A;6000000;2;3299", "L;1030;B;70000;1;3", "L;1031;F;9000000;0;0;300",
                 "L;2060;B;70000;1;3", "L;3090;B;70000;4;3", "L;3091;F;80000;0;0;100"]
        r = zange.log_starts([basis.parse_log_line(x) for x in lines])
        self.assertEqual(len(r), 4)
        self.assertEqual((r[0]["funken"], r[0]["akku_mv"], r[0]["ende"]), (2, 4100, "sauber aus: Akku leer"))
        self.assertEqual(r[1]["ende"], "kein Aus im Log: Spannung weg")
        self.assertEqual(r[2]["ende"], "Reset: Absturz (panic)")
        self.assertEqual(r[3]["ende"], "läuft oder Log-Ende")
        self.assertIn("4 Starts", zange.starts_report([basis.parse_log_line(x) for x in lines]))

    def test_log(self):
        e = basis.parse_log_line("L;1001;F;5000123;0;1;3900")
        self.assertEqual((e.idx, e.art, e.local_us, e.num(2)), (1001, "F", 5000123, 3900))
        self.assertEqual(basis.parse_log_line("L;1;funke;5;0;0;1").art, "F")
        self.assertEqual(basis.parse_log_line("L;1;2;5;1").art, "M")
        self.assertEqual(basis.parse_log_line("L;1;SYNC;5;123").art, "Y")
        self.assertEqual(basis.parse_log_line("L;1;X;5").art, "X")      # unbekannt bleibt erhalten
        self.assertIsNone(basis.parse_log_line("L;a;F;5"))
        self.assertEqual(basis.parse_log_info(["#LOG;head=200;tail=100"]), {"head": 200, "tail": 100, "n": 100})
        self.assertEqual(basis.parse_log_info(["#OK;LOG;INFO;head=5;tail=1;n=4"])["n"], 4)
        self.assertEqual(basis.parse_log_info(["#ERR;LOG;x"]), {})

    def test_net_commands(self):
        self.assertEqual(basis.net_commands("AP", "PyST", "geheim123", 6), "#NET AP 6 PyST geheim123")
        self.assertEqual(basis.net_commands("sta", "Werkstatt", "geheim123"), "#NET STA Werkstatt geheim123")
        self.assertEqual(basis.net_commands("OFF"), "#NET OFF")
        for args in (("AP", "mit Leer", "12345678"), ("AP", "x", "kurz"), ("STA", "", "x"),
                     ("STA", "s" * 32, "p" * 30), ("XX",)):
            with self.assertRaises(ValueError):
                basis.net_commands(*args)

    def test_tcp_port(self):
        self.assertEqual(link.parse_tcp_port("tcp://192.168.4.1:2323"), ("192.168.4.1", 2323))
        self.assertEqual(link.parse_tcp_port("tcp://pyst-basis.local"), ("pyst-basis.local", 2323))
        self.assertEqual(link.parse_tcp_port("tcp://[::1]:7000"), ("::1", 7000))
        self.assertTrue(link.is_tcp_port("TCP://x"))
        names = [p for p, _d in link.list_serial_ports()]
        self.assertIn(link.TCP_DEFAULT, names)
        self.assertIn("SIM:basis", names)
        self.assertIn("SIM:zange", names)


# ---------------------------------------------------------------------------------------------- mDNS
class Mdns(unittest.TestCase):
    def test_query_and_response(self):
        q = mdns.build_query([("_shelly._tcp.local", mdns.T_PTR)])
        self.assertEqual(struct.unpack("!H", q[4:6])[0], 1)
        self.assertIn(b"\x07_shelly\x04_tcp\x05local\x00", q)
        # Antwort: PTR -> Instanz, SRV -> Host:80, TXT gen=2, A -> IP (mit Namenskompression)
        name = mdns._encode_name
        inst = name("shellyplugsg3-a1._shelly._tcp.local")
        ans = struct.pack("!HHHHHH", 0, 0x8400, 0, 4, 0, 0)
        ptr_rd = inst
        ans += name("_shelly._tcp.local") + struct.pack("!HHIH", 12, 1, 120, len(ptr_rd)) + ptr_rd
        srv_rd = struct.pack("!HHH", 0, 0, 80) + name("shellyplugsg3-a1.local")
        ans += inst + struct.pack("!HHIH", 33, 0x8001, 120, len(srv_rd)) + srv_rd
        txt_rd = b"\x05gen=2\x08app=Plug"
        ans += inst + struct.pack("!HHIH", 16, 0x8001, 120, len(txt_rd)) + txt_rd
        ans += name("shellyplugsg3-a1.local") + struct.pack("!HHIH", 1, 0x8001, 120, 4) + socket.inet_aton("192.168.4.30")
        recs = mdns.parse_response(ans)
        self.assertEqual(len(recs), 4)
        found = mdns.collect(recs, "_shelly._tcp.local")
        self.assertEqual(found[0]["name"], "shellyplugsg3-a1")
        self.assertEqual((found[0]["ip"], found[0]["port"], found[0]["txt"]["gen"]), ("192.168.4.30", 80, "2"))
        # Kompressionszeiger
        pkt = struct.pack("!HHHHHH", 0, 0x8400, 0, 1, 0, 0)
        base = len(pkt)
        pkt += name("pyst-basis.local") + struct.pack("!HHIH", 1, 1, 120, 4) + socket.inet_aton("10.0.0.7")
        pkt2 = struct.pack("!HHHHHH", 0, 0x8400, 0, 2, 0, 0) + pkt[12:] + \
            struct.pack("!H", 0xC000 | base) + struct.pack("!HHIH", 1, 1, 120, 4) + socket.inet_aton("10.0.0.8")
        recs = mdns.parse_response(pkt2)
        self.assertEqual([r[0] for r in recs], ["pyst-basis.local", "pyst-basis.local"])
        self.assertEqual(recs[1][2], "10.0.0.8")

    def test_resolve_ip(self):
        self.assertEqual(mdns.resolve("127.0.0.1"), "127.0.0.1")


# ---------------------------------------------------------------------------------------------- Simulator
class BasisSim(unittest.TestCase):
    def setUp(self):
        self.l = link.DynoLink("SIM:basis")
        self.l.info()

    def tearDown(self):
        self.l.close()

    def test_caps_and_telegram(self):
        l = self.l
        self.assertEqual((l.ign_source, l.default_mode, l.caps["hw"], l.caps["tick_ns"]), ("zange", "D", "rev31", "6.25"))
        self.assertTrue(l.set_mode("D"))
        l.start()
        self.assertTrue(wait_until(lambda: l.frames.qsize() > 20))
        fr = l.drain_frames()
        self.assertTrue(all("ign_peak_mv" in f.diag for f in fr))
        self.assertTrue(any(f.diag["ign_peak_mv"] > 3000 and f.diag["ign_src"] == 1 for f in fr))
        self.assertGreater(fr[-1].ign_hz, 30)

    def test_zange_commands(self):
        l = self.l
        st = l.zange_status()
        self.assertTrue(st.connected and st.sync_ok)
        self.assertEqual(st.id, 1)
        self.assertEqual(l.zange_get("deadtime_us"), "300")
        self.assertTrue(l.ok(l.zange_set("blitz_phi_x10", 125)))
        self.assertEqual(l.zange_get("blitz_phi_x10"), "125")
        self.assertFalse(l.ok(l.zange_set("blitz_pulse_us", 99)))          # > 25 µs
        self.assertFalse(l.ok(l.zange_set("gibts_nicht", 1)))
        self.assertEqual(len(l.zange_get_all()), len(basis.ZANGE_KEYS))
        l.set_mode("D")
        l.start()
        wait_until(lambda: l.frames.qsize() > 5)
        self.assertTrue(l.ok(l.zange_cmd("MARK")))
        self.assertTrue(wait_until(lambda: not l.events.empty()))
        ev = l.drain_events()[0]
        self.assertEqual((ev.kind, ev.args[0]), ("MARK", "pyst"))
        self.assertLess(abs(ev.t_pc - time.time()), 1.0)                 # Geraetezeit -> PC-Zeit
        for sub in ("REC 1", "REC 0", "IDENT", "LOG"):
            self.assertTrue(l.ok(l.zange_cmd(sub)), sub)
        self.assertEqual(l.pair_list()[0].typ, "zange")
        self.assertTrue(l.ok(l.zange_cmd("OFF")))
        self.assertTrue(wait_until(lambda: any(e.text == "Zange verloren" for e in l.drain_events())))
        self.assertFalse(l.zange_status().connected)
        self.assertIsNotNone(l.zange)                                    # letzter Status bleibt gemerkt

    def sim_lambda(self):
        l = self.l
        l.drain_events()
        return l.lambda_status(), l.ser

    def test_lambda_hand(self):
        """#LAMBDA HAND: heizt ohne Motor, zweiter Befehl verlängert nicht, nach der Zeit zurück auf bereit mit neuer
        Abschaltzeit, #LAMBDA 0 beendet, ältere Basis lehnt ab."""
        l = self.l
        st, sim = self.sim_lambda()
        self.assertEqual((st.st, st.hand_s), ("aus", 0))
        self.assertTrue(link.DynoLink.ok(l.lambda_hand()))
        st = l.lambda_status()
        self.assertEqual((st.st, st.motor, st.hand), ("heizt", False, True))
        self.assertTrue(110 < st.hand_s <= 120)
        self.assertIn("ohne Motor", st.detail)
        self.assertTrue(wait_until(lambda: any("ohne Motor" in e.text for e in l.drain_events())))
        bis = sim.lam_hand_until
        l.lambda_hand()                                    # läuft noch: keine Verlängerung
        self.assertEqual(sim.lam_hand_until, bis)
        sim.settings["sim_u12"] = "10.2"                   # Unterspannung sperrt weiter
        self.assertTrue(wait_until(lambda: l.lambda_status().st == "scharf"))
        self.assertTrue(l.lambda_status().low_voltage)
        sim.settings["sim_u12"] = "13.8"
        self.assertTrue(wait_until(lambda: l.lambda_status().st == "heizt"))
        sim.lam_t_ref -= 500.0                             # die Abschaltzeit läuft in der Hand-Zeit nicht ab
        sim.lam_hand_until = time.time() - 0.01            # Hand-Zeit vorbei
        self.assertTrue(wait_until(lambda: l.lambda_status().st == "scharf"))
        st = l.lambda_status()
        self.assertEqual(st.hand_s, 0)
        self.assertGreater(st.rest_s, 170)                 # Abschaltzeit neu
        self.assertTrue(wait_until(lambda: any("2 min ohne Motor vorbei" in e.text for e in l.drain_events())))
        self.assertTrue(link.DynoLink.ok(l.lambda_hand()))  # danach neu startbar
        self.assertEqual(l.lambda_status().st, "heizt")
        l.lambda_set(False)
        st = l.lambda_status()
        self.assertEqual((st.st, st.hand_s), ("aus", 0))
        sim.lam_hand_alt = True                            # Basis vor 0.4.1
        res = l.lambda_hand()
        self.assertTrue(basis.lambda_hand_alt(res))
        self.assertEqual(l.lambda_status().st, "aus")

    def test_lambda(self):
        l = self.l
        st, sim = self.sim_lambda()
        self.assertEqual(st.st, "aus")
        # Knopf: bereit, Restzeit sofort, ohne Motor keine Heizung
        self.assertTrue(link.DynoLink.ok(l.lambda_set(True)))
        st = l.lambda_status()
        self.assertEqual((st.st, st.motor), ("scharf", False))
        self.assertGreater(st.rest_s, 170)
        # Motor kommt
        sim.lam_motor_t = time.time()
        self.assertTrue(wait_until(lambda: l.lambda_status().st == "heizt"))
        self.assertTrue(l.lambda_status().motor)
        # Motor weg, 12 V zu niedrig, Basis schaltet nach der Zeit selbst ab
        sim.lam_motor_t = 0.0
        self.assertTrue(wait_until(lambda: l.lambda_status().st == "scharf"))
        sim.settings["sim_u12"] = "10.2"
        self.assertTrue(l.lambda_status().low_voltage)
        sim.settings["sim_u12"] = "13.8"
        sim.lam_t_ref -= 200.0
        self.assertTrue(wait_until(lambda: l.lambda_status().st == "aus"))
        self.assertEqual(l.lambda_status().grund, "zeit")
        self.assertTrue(wait_until(lambda: any(e.text.startswith("Lambda aus") for e in l.drain_events())))
        # T4 lang: ein, aus; nicht als Marker
        sim.sim_t4()
        self.assertEqual(l.lambda_status().st, "scharf")
        sim.sim_t4()
        st = l.lambda_status()
        self.assertEqual((st.st, st.grund), ("aus", "t4"))
        self.assertFalse(any(e.is_marker and "LAMBDA" in e.kind for e in l.drain_events()))
        # Sperre nach Watchdog-Reset: T4 abgelehnt, der Knopf löst sie
        sim.lam_watchdog = True
        sim.sim_t4()
        self.assertEqual(l.lambda_status().st, "aus")
        self.assertEqual(l.lambda_status().grund, "gesperrt_watchdog")
        self.assertTrue(wait_until(lambda: any("abgelehnt" in e.text for e in l.drain_events())))
        l.lambda_set(True)
        self.assertEqual(l.lambda_status().st, "scharf")
        # SWD: Scharf endet, Einschalten abgelehnt
        l.command("#LAMBDA SWD")
        self.assertTrue(wait_until(lambda: l.lambda_status().st == "aus"))
        self.assertEqual(l.lambda_status().grund, "swd")
        self.assertIn("#ERR;LAMBDA;swd", l.lambda_set(True))
        # Prüfen zeigt den Zustand
        sim.lam_swd_until = 0.0
        l.lambda_set(True)
        c = _by_name(pruef.check_basis(l.caps, l.command("#STAT", timeout=1.0, done=lambda s: s.startswith("#STAT;u12")), []))
        self.assertEqual(c["Lambda-Heizung"].ergebnis, pruef.INFO)
        self.assertTrue(c["Lambda-Heizung"].wert.startswith("bereit"))
        sim.settings["sim_u12"] = "10.2"
        c = _by_name(pruef.check_basis(l.caps, l.command("#STAT", timeout=1.0, done=lambda s: s.startswith("#STAT;u12")), []))
        self.assertEqual(c["Lambda-Heizung"].ergebnis, pruef.WARN)

    def test_lambda_automatik(self):
        l = self.l
        _st, sim = self.sim_lambda()
        sim.settings["lambda_heat"] = "1"
        self.assertTrue(wait_until(lambda: l.lambda_status().st == "aus"))
        sim.lam_motor_t = time.time()
        self.assertTrue(wait_until(lambda: l.lambda_status().on))
        # aus von Hand bei laufendem Motor bleibt aus
        l.lambda_set(False)
        sim.lam_motor_t = time.time()
        time.sleep(0.1)
        self.assertEqual(l.lambda_status().st, "aus")

    def test_net_and_plugs(self):
        l = self.l
        self.assertEqual(l.net_state().mode, "AP")
        self.assertTrue(l.ok(l.net_set("STA", "Werkstatt", "geheim123")))
        n = l.net_state()
        self.assertEqual((n.mode, n.ssid, n.ip), ("STA", "Werkstatt", "192.168.178.57"))
        self.assertTrue(l.ok(l.net_set("AP", "PyST-Basis", "geheim123", 11)))
        self.assertEqual(l.net_state().channel, 11)
        self.assertEqual(len(l.dose_list()), 2)
        self.assertTrue(l.ok(l.dose_add(3, "tasmota", "192.168.4.22")))
        self.assertFalse(l.ok(l.dose_add(9, "TASMOTA", "x")))
        self.assertFalse(l.ok(l.dose_add(4, "FRITZ", "x")))
        self.assertTrue(l.ok(l.dose_switch(3, True, 60)))
        d = {p.nr: p for p in l.dose_list()}[3]
        self.assertTrue(d.on)
        self.assertGreater(d.power_w, 1500)
        self.assertGreater(d.rest_s, 30)
        self.assertTrue(l.ok(l.dose_switch(3, "TOGGLE")))
        self.assertFalse({p.nr: p for p in l.dose_list()}[3].on)
        self.assertTrue(l.ok(l.dose_delete(3)))
        self.assertEqual(len(l.dose_list()), 2)
        self.assertEqual(len(l.dose_scan()), 3)
        evs = [e for e in l.drain_events() if e.kind == "DOSE"]
        self.assertEqual([e.text for e in evs], ["Steckdose 3 an", "Steckdose 3 aus"])


class BasisSimPairing(unittest.TestCase):
    def test_pair_and_faults(self):
        l = link.DynoLink("SIM:basis:ohne")
        try:
            l.info()
            self.assertEqual((l.ign_source, l.channels, l.default_mode), ("none", "R", "N"))
            self.assertFalse(l.zange_status().connected)
            l.set_mode("D")
            l.start()
            wait_until(lambda: l.frames.qsize() > 5)
            fr = l.drain_frames()[-1]
            self.assertEqual(fr.ign_hz, 0.0)
            self.assertTrue(fr.diag["flags"] & 1)                       # Zuendung: Timeout
            self.assertTrue(l.pair(True))
            self.assertTrue(wait_until(lambda: any(e.kind == "ZANGE" for e in l.drain_events()), 6.0))
            l.probe_caps()
            self.assertEqual((l.ign_source, l.channels), ("zange", "I,R"))
            # Funkstoerungen: Paketverlust -> 'stale', Zange zeitweise weg
            self.assertTrue(l.ok(l.set_setting("sim_funkverlust", "50")))
            l.drain_frames()
            wait_until(lambda: l.frames.qsize() > 40)
            self.assertTrue(any(f.diag["flags"] & 0x10 for f in l.drain_frames()))
            self.assertTrue(l.ok(l.set_setting("sim_zange_weg", "3000")))
            self.assertTrue(wait_until(lambda: any(e.text == "Zange verloren" for e in l.drain_events()), 4.0))
            self.assertTrue(l.pair_delete(1))
            l.probe_caps()
            self.assertEqual(l.ign_source, "none")
        finally:
            l.close()


class TcpBasis(unittest.TestCase):
    """Basis per WLAN: DynoLink('tcp://…') gegen einen lokalen TCP-Server, der den Basis-Simulator anbindet."""

    def test_tcp(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        keys = KeyStore(os.path.join(tmp, "schluessel.json"))
        auth = AuthSim()
        keys.put(auth.uid, auth.key.hex())
        sim = BasisSimSerial(tcp=True, auth=auth)
        stop = threading.Event()

        def serve():
            conn, _ = srv.accept()
            conn.settimeout(0.02)
            while not stop.is_set():
                try:
                    data = conn.recv(4096)
                    if not data:
                        break
                    sim.write(data)
                except socket.timeout:
                    pass
                out = sim.read(65536)
                if out:
                    conn.sendall(out)
            conn.close()
        th = threading.Thread(target=serve, daemon=True)
        th.start()
        l = link.DynoLink(f"tcp://127.0.0.1:{port}", keys=keys)
        try:
            self.assertTrue(l.is_tcp)
            t0 = time.time()
            self.assertIn("PyST-Basis", l.info())
            self.assertLess(time.time() - t0, 1.5)                       # keine Wartezeit wie beim Mega-Reset
            self.assertEqual(l.auth_state, "ok")
            self.assertEqual(l.ign_source, "zange")
            l.set_mode("D")
            l.start()
            self.assertTrue(wait_until(lambda: l.frames.qsize() > 10))
            self.assertIn("ign_peak_mv", l.drain_frames()[-1].diag)
            self.assertTrue(l.zange_status().connected)
            self.assertTrue(l.alive)
            stop.set()
            th.join(2)
            self.assertTrue(wait_until(lambda: not l.alive, 3.0))        # Abriss wird erkannt
        finally:
            stop.set()
            l.close()
            sim.close()
            srv.close()

    def test_tcp_refused(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        with self.assertRaises(OSError):
            link.DynoLink(f"tcp://127.0.0.1:{port}")


# ---------------------------------------------------------------------------------------------- Zange per USB
class ZangeUsb(unittest.TestCase):
    def test_usb_and_log_to_pyst(self):
        l = link.DynoLink("SIM:zange")
        try:
            self.assertIn("PyST-Zange", l.info())
            self.assertTrue(l.is_zange_usb)
            self.assertEqual((l.channels, l.caps["tick_ns"], l.default_mode), ("I", "1000", "N"))
            self.assertIn("imp_per_rev_x10", dict(l.get_settings()))
            l.set_mode("D")
            l.start()
            self.assertTrue(wait_until(lambda: l.frames.qsize() > 20))
            fr = l.drain_frames()
            self.assertTrue(all(f.roll_hz == 0 for f in fr))
            self.assertTrue(any(f.ign_hz > 20 for f in fr))
            ok = l.request_burst("I", 20, "F")
            self.assertTrue(l.ok(ok))
            b = l.bursts.get(timeout=5)
            self.assertEqual((b.tick_ns, len(b.edges)), (1000.0, 20))
            l.ensure_stopped()
            info = l.log_info()
            self.assertGreater(info["n"], 1000)
            seen = []
            entries = l.log_read_all(block=1500, progress=lambda a, b: seen.append(a))
            self.assertEqual(len(entries), info["n"])
            self.assertEqual([e.idx for e in entries], list(range(info["tail"], info["head"])))
            self.assertGreater(len(seen), 1)
            settings = dict(l.get_settings())
        finally:
            l.close()
        with tempfile.TemporaryDirectory() as tmp:
            folder = zange.write_log_folder(entries, os.path.join(tmp, "z"), physics.DynoParams(imp=2.0),
                                            firmware="PyST-Zange 0.1.0 SIM", settings=settings)
            run = storage.load_any(folder)
            self.assertEqual(run["kind"], "dauermessung")
            self.assertEqual(run["params"].imp, 1.0)                     # aus imp_per_rev_x10 = 10
            self.assertEqual(len(run["markers"]), 2)
            self.assertEqual(run["markers"][0][1], "Marker 1 (Taste T1)")
            self.assertAlmostEqual(run["markers"][0][0], 12.0, delta=0.1)
            n = run["n_meas"]
            self.assertGreater(np.nanmax(n), 10000)
            self.assertLess(np.nanmax(n), 12500)
            self.assertTrue(np.all(run["n_roll"] == 0))
            ch = channels.run_channels(run, None, run["params"])
            zs = ch["Zündstärke"].values
            self.assertGreater(np.nanmedian(zs), 3000)
            self.assertEqual(ch["Zündstärke"].group, "Zange")
            self.assertIn("zange_akku_pct", ch)                         # Zusatzspalte
            self.assertTrue(os.path.exists(os.path.join(folder, "zange_log.csv")))
            meta = run["meta"]["zange_log"]
            self.assertEqual(meta["funken"] + meta["verworfen"], sum(e.art == "F" for e in entries))
            path = storage.export_pyst(os.path.join(tmp, "zange"), [{"ordner": folder, "name": "Zange-Log",
                                                                     "art": "dauermessung"}])
            back = storage.load_pyst(path)[0]
            self.assertEqual(len(back["n_meas"]), len(run["n_meas"]))
            self.assertIn("diag_ign_peak_mv", back["columns"])

    def test_log_gap_and_timeout(self):
        # zwei Aufnahmen mit 1 h Pause: keine Stunde leerer Telegramme
        lines = [f"L;{i};F;{1_000_000 + i * 10_000};0;0;4000" for i in range(100)]
        lines += [f"L;{100 + i};F;{3_601_000_000 + i * 20_000};0;0;3000" for i in range(50)]
        res = zange.log_to_rows([basis.parse_log_line(x) for x in lines], physics.DynoParams())
        self.assertLess(len(res["rows"]), 200)
        hz = np.array([float(r[3]) for r in res["rows"]])
        self.assertAlmostEqual(float(np.median(hz[:40])), 100.0, delta=1)
        self.assertIn(0.0, hz)                                          # Timeout nach der ersten Aufnahme
        self.assertAlmostEqual(float(np.median(hz[-20:])), 50.0, delta=1)
        with self.assertRaises(ValueError):
            zange.log_to_rows([], physics.DynoParams())

    def test_log_restart(self):
        # Neustart: lokal_us beginnt neu, idx springt um 1024; Sitzungen duerfen sich nicht ueberlagern
        def session(idx, per_us, boot=True):
            head = [f"L;{idx};B;300000;1;0"] if boot else []
            sparks = [f"L;{idx + 1 + i};F;{1_000_000 + i * per_us};0;0;4000" for i in range(200)]
            mark = [f"L;{idx + 201};M;{1_000_000 + 100 * per_us};1"]
            return head + sparks + mark
        for boot in (True, False):                                      # ohne B: Ring hat die Zeile ueberschrieben
            lines = session(1, 20_000) + session(1300, 10_000, boot)
            res = zange.log_to_rows([basis.parse_log_line(x) for x in lines], physics.DynoParams())
            self.assertEqual(res["sparks"], 400)
            hz = np.array([float(r[3]) for r in res["rows"]])
            self.assertLessEqual(hz.max(), 100.5)
            self.assertAlmostEqual(float(np.median(hz[:100])), 50.0, delta=1)
            self.assertAlmostEqual(float(np.median(hz[-50:])), 100.0, delta=1)
            times = [float(r[1]) for r in res["rows"]]
            self.assertEqual(times, sorted(times))
            self.assertLess(len(res["rows"]), 400)                      # Sitzungsabstand nicht aufgefuellt (sonst 518)
            self.assertGreater(hz[hz > 0].min(), 40.0)                  # keine Scheinperiode ueber die Grenze
            t1, t2 = [m[0] for m in res["markers"]]
            self.assertGreater(t2, t1)

    def test_log_small_disorder_is_no_restart(self):
        # idx kommt beim Schreiben dazu: Status darf kurz hinter einem spaeteren Funken liegen
        lines = [f"L;{i};F;{1_000_000 + i * 20_000};0;0;4000" for i in range(100)]
        lines.insert(50, f"L;49;S;{1_000_000 + 49 * 20_000 - 5_000};3900;64;16")
        es = sorted((basis.parse_log_line(x) for x in lines), key=lambda e: e.idx)
        times = zange._timeline(es)
        self.assertAlmostEqual(max(times), 99 * 0.02, places=6)


# ---------------------------------------------------------------------------------------------- Pruefen
# Antwortzeilen der echten Hardware vom 05.11.2026 (Basis B1, Zange Z3-7CE8B1C5F018)
STAT_BASIS = ["#STAT;roll_edges=0;roll_valid=0;roll_rej=0;rollb_edges=0;pos=0;lost=0;drop=0",
              "#STAT;clk=HSE;reset=einschalten/bor;sync_ofs=0;usb=1",
              "#STAT;egt1=nan;egt1_st=offen;egt2=nan;egt2_st=offen;cj=24.47;ads=ok;bme=BMP280@0x76;klima=ok",
              "#STAT;wb=reset;lambda=nan;afr=nan;wb_temp=-1;wb_status=-;heat_cmd=0;heat=0;can_rx=0;can_err=2570;"
              "wb_reset=1;wb_guard=aus",
              "#STAT;u12=12.16;u5s=4.963;ai1=0.011V;ai2=0.011V;vref=2.497;t_mcu=30.9"]
NET_BASIS = ["#NET;mode=AP;kanal=6;ssid=;ip=192.168.4.1;clients=0;rssi=;tcp=0;err=0;esp=1;esp_fw=basis-esp 0.1.0;"
             "esp_neustarts=0"]
ZANGE_FUNK = ("#ZANGE;id=1;mac=7C:E8:B1:C5:F0:18;akku_mv=3846;akku_pct=53;vbus=0;rssi=-29;funken=0;log=3111;blitz=0;"
              "phi=0.0;fw=0.1.0;sync_us=-1;verbunden=1")
ZANGE_USB = ["#ZANGE;id=1;mac=7C:E8:B1:C5:F0:18;akku_mv=4201;akku_pct=100;vbus=1;laden=0;agc=0;empf_mv=534;"
             "spitze_mv=0;rpm=0",
             "#ZANGE;rec=0;gekoppelt=1;sync=1;rssi=-57;kanal=6;blitz=0;phi_x10=0;blitz_w_ns=0;log_head=8031;"
             "log_tail=1;fw=0.1.0"]
STAT_ZANGE = ["#STAT;funken=0;verworfen=0;luecken=0;probe=0;isr_verlust=0;blitze=0;blitz_aus=0",
              "#STAT;tx_ok=15;tx_fehler=0;beacons=75;brownouts=0;reset=usb"]


def _by_name(checks):
    return {c.name: c for c in checks}


class Pruefen(unittest.TestCase):
    def test_basis_echte_antworten(self):
        caps = {"fw": "PyST-Basis 0.1.0", "ign": "zange"}
        c = _by_name(pruef.check_basis(caps, STAT_BASIS, NET_BASIS))
        for name in ("Firmware", "Takt", "12 V", "5 V Sensor", "ADC-Referenz", "Klimasensor", "ESP-Link"):
            self.assertEqual(c[name].ergebnis, pruef.OK, name)
        self.assertEqual(c["WLAN-Name"].ergebnis, pruef.WARN)            # ssid leer

    def test_basis_fehlerbilder(self):
        bad = [s.replace("clk=HSE", "clk=HSI16").replace("u5s=4.963", "u5s=4.2").replace("klima=ok", "klima=fehler")
               for s in STAT_BASIS]
        c = _by_name(pruef.check_basis({"fw": "PyST-Basis"}, bad, [NET_BASIS[0].replace("esp=1", "esp=0")]))
        for name in ("Takt", "5 V Sensor", "Klimasensor", "ESP-Link"):
            self.assertEqual(c[name].ergebnis, pruef.FEHLER, name)
        self.assertEqual(pruef.check_basis({}, [], [])[1].ergebnis, pruef.FEHLER)

    def test_zange_funk(self):
        z = basis.parse_zange(ZANGE_FUNK)
        c = _by_name(pruef.check_zangen([z]))
        self.assertEqual(c["Verbindung"].ergebnis, pruef.OK)
        self.assertEqual(c["Zeitsync"].ergebnis, pruef.INFO)              # ohne Funken kein Fehler
        z.funken = 500
        self.assertEqual(_by_name(pruef.check_zangen([z]))["Zeitsync"].ergebnis, pruef.FEHLER)
        z.sync_us = 48
        self.assertEqual(_by_name(pruef.check_zangen([z]))["Zeitsync"].ergebnis, pruef.OK)
        self.assertEqual(pruef.check_zangen([])[0].ergebnis, pruef.FEHLER)
        z.connected = False
        self.assertEqual(len(pruef.check_zangen([z])), 1)

    def test_zange_usb(self):
        c = _by_name(pruef.check_zange_usb({"fw": "PyST-Zange 0.1.0"}, ZANGE_USB, STAT_ZANGE))
        for name in ("Firmware", "USB-Spannung", "Gekoppelt", "Sync mit Basis", "Brownouts"):
            self.assertEqual(c[name].ergebnis, pruef.OK, name)
        bad = [s.replace("brownouts=0", "brownouts=3") for s in STAT_ZANGE]
        self.assertEqual(_by_name(pruef.check_zange_usb({"fw": "Zange"}, ZANGE_USB, bad))["Brownouts"].ergebnis, pruef.WARN)

    def test_funken_und_blitz(self):
        c = _by_name(pruef.check_funken(1000, 20.0, 0, 50.0))
        self.assertEqual(c["Frequenz"].ergebnis, pruef.OK)
        self.assertEqual(_by_name(pruef.check_funken(800, 20.0, 0, 50.0))["Frequenz"].ergebnis, pruef.FEHLER)
        self.assertEqual(pruef.check_funken(0, 20.0, 0, 50.0)[0].ergebnis, pruef.FEHLER)
        self.assertEqual(pruef.check_blitz(["#OK;BLITZ;w_us=5"], 5, 3, 4)[0].ergebnis, pruef.OK)
        self.assertEqual(pruef.check_blitz(["#OK;BLITZ;w_us=5"], 5, 3, 3)[0].ergebnis, pruef.WARN)
        self.assertEqual(pruef.check_blitz(["#ERR;BLITZ;zu schnell"], 5, 3, 3)[0].ergebnis, pruef.WARN)
        self.assertEqual(pruef.check_blitz([], 5, 0, 0)[0].ergebnis, pruef.FEHLER)

    def test_log_erkennt_altes_format(self):
        gut = [basis.parse_log_line(f"L;{i};F;{1_000_000 + i * 20_000};0;0;850") for i in range(100)]
        c = _by_name(pruef.check_log(gut))
        self.assertEqual(c["Zeilenarten"].ergebnis, pruef.OK)
        self.assertEqual(c["Funken / verworfen"].wert, "100 / 0")
        alt = gut + [basis.parse_log_line("L;200;Z;3000000;0;3900")]     # Firmware vor der Korrektur
        self.assertEqual(_by_name(pruef.check_log(alt))["Zeilenarten"].ergebnis, pruef.FEHLER)
        self.assertEqual(pruef.check_log([])[0].ergebnis, pruef.INFO)

    def test_klima(self):
        c = _by_name(pruef.check_klima((22.4, 968.1, 0.0)))
        self.assertEqual((c["Temperatur"].ergebnis, c["Luftdruck"].ergebnis), (pruef.OK, pruef.OK))
        self.assertNotIn("Luftfeuchte", c)                               # BMP280
        self.assertIn("Luftfeuchte", _by_name(pruef.check_klima((22.4, 968.1, 45.0))))
        self.assertEqual(pruef.check_klima((20.0, 1013.25, 0.0))[0].ergebnis, pruef.FEHLER)
        self.assertEqual(pruef.check_klima(None)[0].ergebnis, pruef.FEHLER)

    def test_simulator_ende_zu_ende(self):
        lk = link.DynoLink("SIM:basis")
        try:
            lk.info()
            c = _by_name(pruef.run_all(lk))
            self.assertEqual(c["Takt"].ergebnis, pruef.OK)
            self.assertEqual(c["Verbindung"].ergebnis, pruef.OK)
            self.assertEqual(c["Luftdruck"].ergebnis, pruef.OK)
            lk.start()                            # Live-Ausgabe: Klima pausiert sie, die Zange bleibt sichtbar
            self.assertTrue(wait_until(lk.streaming))
            c = _by_name(pruef.run_all(lk))
            self.assertEqual(c["Verbindung"].ergebnis, pruef.OK)
            self.assertEqual(c["Luftdruck"].ergebnis, pruef.OK)
            self.assertTrue(wait_until(lk.streaming))
            self.assertEqual(_by_name(pruef.run_all(lk, aufnahme=True))["Messwerte"].ergebnis, pruef.INFO)
        finally:
            lk.close()
        lk = link.DynoLink("SIM:zange")
        try:
            lk.info()
            self.assertTrue(lk.is_zange_usb)
            self.assertEqual(_by_name(pruef.run_all(lk))["Brownouts"].ergebnis, pruef.OK)
            self.assertEqual(pruef.run_blitz(lk, 5)[0].ergebnis, pruef.OK)
            self.assertTrue(any(c.name == "Zeilenarten" and c.ergebnis == pruef.OK for c in pruef.run_log(lk)))
        finally:
            lk.close()


# ---------------------------------------------------------------------------------------------- Speichern
class StorageZange(unittest.TestCase):
    def test_recorder_and_run_events(self):
        fr = [link.parse_diag(D_BASIS.replace("D;12;", f"D;{i};"), 100.0 + i / 60) for i in range(1, 30)]
        with tempfile.TemporaryDirectory() as tmp:
            rec = Recorder(tmp, physics.DynoParams(), diag=True, zange=True)
            rec.add_frames(fr)
            folder = rec.close()
            run = storage.load_any(folder)
            self.assertEqual(run["columns"]["diag_ign_peak_mv"][0], 3955.0)
            self.assertIn("Zündstärke", channels.run_channels(run, None, run["params"]))
            # Lauf mit Ereignissen der Basis
            evs = [basis.parse_event("E;1;MARK;zange;T1", 100.2), basis.parse_event("E;2;DOSE;1;1", 100.3),
                   basis.parse_event("E;3;ZANGE;verloren", 100.4)]
            os.makedirs(os.path.join(tmp, "lauf"))
            self.assertEqual(storage.write_side_events(os.path.join(tmp, "lauf"), 100.0, evs), (1, 2))
            side = storage._read_side_files(storage._folder_reader(os.path.join(tmp, "lauf"))[0], [])
            self.assertEqual(side["markers"], [(0.2, "Marker 1")])
            self.assertEqual([e[1] for e in side["events"]], ["Steckdose", "Zange"])
            hdr = storage.ROH_HEADER + storage.DIAG_HEADER + storage.ZANGE_HEADER
            self.assertEqual(len(storage.frame_row(fr[0], 100.0, physics.DynoParams(), True, True)), len(hdr))


# ---------------------------------------------------------------------------------------------- Steckdosen
class PlugHttp(unittest.TestCase):
    def setUp(self):
        self.devs = []

    def tearDown(self):
        for d in self.devs:
            d.close()

    def dev(self, typ, **kw):
        d = plugs.PlugSimDevice(typ, 1000.0, **kw)
        self.devs.append(d)
        return d

    def test_types(self):
        for typ in plugs.PLUG_TYPES:
            with self.subTest(typ=typ):
                d = self.dev(typ)
                self.assertEqual(plugs.detect_type(d.host), typ)
                cfg = plugs.PlugConfig(1, typ, d.host, esphome_id="relay")
                drv = plugs.PlugDriver(cfg)
                note = drv.init_defaults()
                if typ == "ESPHOME":
                    self.assertIn("restore_mode", note)
                else:
                    self.assertEqual(note, "")
                    self.assertIn(d.initial, ("off", "0"))
                st = drv.status()
                self.assertTrue(st.reachable)
                self.assertFalse(st.on)
                st = drv.set(True, 30)
                self.assertTrue(d.on and st.on)
                self.assertAlmostEqual(st.power_w, 1000.0, delta=20)
                if typ == "ESPHOME":
                    self.assertIsNone(d.off_at)                          # kein Rueckfall-Timer
                else:
                    self.assertAlmostEqual(d.off_at - time.time(), 30, delta=2)
                if typ in ("SHELLY2", "SHELLY1"):
                    self.assertTrue(st.rest_s > 25)
                st = drv.set(False, 30)
                self.assertFalse(d.on or st.on)
                self.assertEqual(st.power_w, 0.0)
        reqs = {d.typ: d.requests for d in self.devs}
        self.assertIn("/rpc/Switch.Set?id=0&on=true&toggle_after=30", reqs["SHELLY2"])
        self.assertIn("/rpc/Switch.Set?id=0&on=false", reqs["SHELLY2"])       # Timer nur mit "ein"
        self.assertIn("/relay/0?turn=on&timer=30", reqs["SHELLY1"])
        self.assertIn("/cm?cmnd=PulseTime1%20130", reqs["TASMOTA"])          # 30 s = 130
        self.assertIn("/cm?cmnd=PowerOnState%200", reqs["TASMOTA"])

    def test_tasmota_pulsetime_short_and_none(self):
        d = self.dev("TASMOTA")
        drv = plugs.PlugDriver(plugs.PlugConfig(1, "TASMOTA", d.host))
        drv.set(True, 5)
        self.assertEqual(d.pulsetime, 50)                               # 0,1-s-Schritte
        drv.set(True, None)
        self.assertEqual(d.pulsetime, 0)                                # „bleibt an“: kein Rueckfall
        self.assertIsNone(d.off_at)

    def test_reject_and_unreachable(self):
        with self.assertRaises(plugs.PlugRejected):
            plugs.detect_type(self.dev("SHELLY2", auth=True).host)
        with self.assertRaises(plugs.PlugRejected):
            plugs.detect_type(self.dev("SHELLY2", relay=False).host)
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        st = plugs.PlugDriver(plugs.PlugConfig(1, "SHELLY2", f"127.0.0.1:{port}"), timeout=0.5).status()
        self.assertFalse(st.reachable)
        self.assertEqual(st.state_text(), "nicht erreichbar")

    def test_manager_direct_and_totmann(self):
        d1, d2 = self.dev("SHELLY2"), self.dev("ESPHOME")
        bad = self.dev("SHELLY2", relay=False)
        m = plugs.PlugManager(mode="direkt")
        try:
            m.add(plugs.PlugConfig(1, "", d1.host, "Heizlüfter", totmann_s=6))
            m.add(plugs.PlugConfig(2, "ESPHOME", d2.host, "Licht", fail_on=True))
            m.add(plugs.PlugConfig(3, "SHELLY2", bad.host, "PM"))
            self.assertTrue(m.wait_idle())
            self.assertEqual(m.configs[1].typ, "SHELLY2")                # erkannt
            self.assertNotIn(3, m.configs)                               # ohne Relais abgewiesen
            self.assertTrue(any("kein Relais" in x for x in m.messages))
            m.switch(1, True)
            m.switch(2, True)
            self.assertTrue(m.wait_idle())
            self.assertTrue(m.states[1].on and m.states[2].on)
            self.assertTrue(d1.on and d2.on)
            n0 = sum("toggle_after" in r for r in d1.requests)
            time.sleep(2.2)
            m.poll()                                                     # Totmann erneuern (alle 2 s)
            self.assertTrue(m.wait_idle())
            self.assertGreater(sum("toggle_after" in r for r in d1.requests), n0)
            self.assertFalse(any("toggle_after" in r for r in d2.requests))
            m.switch(1, "TOGGLE")
            self.assertTrue(m.wait_idle())
            self.assertFalse(d1.on)
            self.assertEqual(len(m.to_settings()), 2)
            m.delete(2)
            m.refresh()
            self.assertTrue(m.wait_idle())
            self.assertEqual(set(m.states), {1})
        finally:
            m.close()

    def test_manager_basis(self):
        l = link.DynoLink("SIM:basis")
        m = plugs.PlugManager(mode="basis", get_link=lambda: l)
        try:
            l.info()
            m.refresh()
            self.assertTrue(m.wait_idle())
            self.assertEqual(set(m.configs), {1, 2})
            m.configs[1].fail_on = False
            m.configs[1].totmann_s = 45
            m.switch(1, True)
            self.assertTrue(m.wait_idle())
            self.assertTrue(m.states[1].on)
            self.assertGreater(m.states[1].rest_s, 30)                   # Totmann an die Basis gegeben
            m.add(plugs.PlugConfig(5, "ESPHOME", "werkstatt-licht.local", "Licht"))
            self.assertTrue(m.wait_idle())
            self.assertIn(5, m.states)
            m.scan()
            self.assertTrue(m.wait_idle())
            self.assertEqual(len(m.found), 3)
        finally:
            m.close()
            l.close()

    def test_automation(self):
        a = plugs.PlugAutomation()
        cfgs = [plugs.PlugConfig(1, auto_lauf=True, nachlauf_s=30), plugs.PlugConfig(2, auto_dauer=True, nachlauf_s=0),
                plugs.PlugConfig(3)]
        self.assertEqual(a.update(cfgs, False, False, 0), [])
        self.assertEqual(a.update(cfgs, True, False, 1), [(1, True)])
        self.assertEqual(a.update(cfgs, True, False, 2), [])            # nur einmal schalten
        self.assertEqual(a.update(cfgs, False, False, 10), [])          # Nachlauf beginnt
        self.assertEqual(a.pending_text(1, 10), "aus in 30 s")
        self.assertEqual(a.update(cfgs, False, False, 39), [])
        self.assertEqual(a.update(cfgs, True, False, 39.5), [])         # neuer Lauf im Nachlauf: bleibt an
        self.assertEqual(a.update(cfgs, False, False, 50), [])
        self.assertEqual(a.update(cfgs, False, False, 80), [(1, False)])
        self.assertEqual(a.update(cfgs, False, True, 81), [(2, True)])
        self.assertEqual(a.update(cfgs, False, False, 82), [(2, False)])  # ohne Nachlauf


# ---------------------------------------------------------------------------------------------- Oberflaeche
class GuiZange(unittest.TestCase):
    """Unterreiter „Zange · Netz · Steckdosen“ offscreen: Basis-Simulator, Demo-Steckdosen mit Automatik,
    Marker der Zange in Oszi und Lauf, Zange per USB mit Warnhinweis und Log -> .pyst."""

    def test_gui(self):
        shots = os.environ.get("PYST_SCREENSHOTS", "")
        with tempfile.TemporaryDirectory() as home:
            old = {k: os.environ.get(k) for k in ("HOME", "QT_QPA_PLATFORM")}
            os.environ["HOME"] = home
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
            try:
                from PySide6 import QtWidgets
                app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
                import importlib
                from pyst import gui
                importlib.reload(gui)
                w = gui.MainWindow()
                w.resize(1480, 900)

                def run(sec, cond=None):
                    end = time.time() + sec
                    while time.time() < end:
                        app.processEvents()
                        if cond is not None and cond():
                            return True
                        time.sleep(0.01)
                    return cond is None

                def shot(name, widget=None):
                    if shots:
                        os.makedirs(shots, exist_ok=True)
                        (widget or w).grab().save(os.path.join(shots, name))

                w.page_settings.port_combo.setEditText("SIM:basis")
                self.assertTrue(w.on_connect())
                self.assertEqual(w.link.mode, "D")
                hw = w.page_hw
                w.show_page(hw)
                hw.start_demo()
                ecu = w.statusleiste.feld("ecu")
                self.assertTrue(run(5, lambda: "Akku" in w.statusleiste.feld("zange").text()))
                self.assertTrue(run(5, lambda: len(hw.plugs.states) == 4))
                self.assertTrue(hw.b_mark.isEnabled())
                # Lambda: Knopf, Zustand, Statusleiste, Warnung bei 12 V
                self.assertTrue(run(3, lambda: hw.b_lambda.isEnabled()))
                self.assertEqual((hw.b_lambda.text(), hw.lam_state.text()), ("Lambda ein", "aus"))
                self.assertTrue(run(2, lambda: "Lambda aus" in ecu.text()), ecu.text())
                w.link.ser.settings["sim_motor"] = "0"
                w.link.ser.lam_motor_t = 0.0
                hw.b_lambda.click()
                self.assertTrue(run(3, lambda: hw.lam_state.text() == "bereit"))
                self.assertEqual(hw.b_lambda.text(), "Lambda aus")
                self.assertIn("wartet auf Motor, aus in", hw.lam_detail.text())
                hw.b_lambda.click()
                self.assertTrue(run(3, lambda: hw.lam_state.text() == "aus"))
                self.assertEqual(hw.lam_detail.text(), "von PyST ausgeschaltet")
                hw.b_lambda.click()
                self.assertTrue(run(3, lambda: hw.lam_state.text() == "bereit"))
                self.assertTrue(run(2, lambda: "Lambda bereit · aus in" in ecu.text()), ecu.text())
                self.assertTrue(hw.lam_warn.isHidden())
                w.link.ser.settings["sim_u12"] = "10.1"
                self.assertTrue(run(3, lambda: not hw.lam_warn.isHidden()))
                self.assertTrue(run(2, lambda: "12 V zu niedrig" in ecu.text()), ecu.text())
                w.link.ser.settings["sim_u12"] = "13.8"
                w.link.ser.settings["sim_motor"] = "1"
                self.assertTrue(run(3, lambda: hw.lam_state.text() == "heizt"))
                self.assertTrue(run(2, lambda: "Lambda heizt" in ecu.text()), ecu.text())
                w.link.ser.sim_t4()                                  # T4 lang an der Zange
                self.assertTrue(run(3, lambda: hw.lam_state.text() == "aus"))
                self.assertEqual(hw.lam_detail.text(), "an der Zange ausgeschaltet")
                # Lauf: Automatik schaltet Gebläse und Absaugung ein, Marker der Zange gehoert zum Lauf
                w.on_start()
                self.assertTrue(run(5, lambda: hw.plugs.states.get(1) is not None and hw.plugs.states[1].on))
                hw.mark()
                self.assertTrue(run(3, lambda: any(e.is_marker for e in w.ctrl.basis_events)))
                w.show_page(hw)
                run(1.0)
                shot("zange_netz_steckdosen.png")
                w.on_abort()
                run(0.5)
                self.assertTrue(hw.plugs.automation.pending_text(1).startswith("aus in"))
                # Oszi: Dauermessung mit Zuendstaerke und Marker der Zange
                o = w.page_oszi
                w.show_page(o)
                o._toggle_channel("Zündstärke", True)
                o.rec_btn.setChecked(True)
                run(2.0)
                hw.mark()
                self.assertTrue(run(3, lambda: any("Marker" in m[1] for m in o.markers)))
                run(1.0)
                self.assertGreater(np.nanmax(o.store.v["Zündstärke"][:o.store.n]), 3000)
                shot("zange_oszi.png")
                o.rec_btn.setChecked(False)
                self.assertEqual(w.link.mode, "D")                       # Basis mit Zange bleibt in D
                folder = w.db.runs()[0].path
                folder = folder if os.path.isdir(folder) else os.path.dirname(folder)
                run_ = storage.load_any(folder)
                self.assertIn("diag_ign_peak_mv", run_["columns"])
                self.assertTrue(any("Marker" in t for _x, t in run_["markers"]))
                # Zange per USB
                w.on_connect()
                w.page_settings.port_combo.setEditText("SIM:zange")
                self.assertTrue(w.on_connect())
                self.assertIsNotNone(w._warn_box)
                self.assertIn("galvanische", w._warn_box.text())
                w._warn_box.close()
                w.show_page(hw)
                self.assertTrue(run(3, lambda: not hw.banner.isHidden()))
                self.assertTrue(hw.b_log.isEnabled())
                shot("zange_usb.png")
                csv_pfad = hw.download_log(os.path.join(home, "zange.csv"))
                self.assertEqual(csv_pfad, os.path.join(home, "zange.csv"))
                self.assertTrue(os.path.exists(os.path.join(home, "zange.txt")))
                folder = hw.read_log(save_pyst=os.path.join(home, "zange.pyst"))
                self.assertTrue(os.path.exists(os.path.join(home, "zange.pyst")))
                rid = w.db.runs()[0].id
                self.assertEqual(w.db.run(rid).notiz, "Zange-Log")
                w._open_in_viewer(rid)
                run(1.0)
                shot("zange_log_auswertung.png", w.viewer)
                close_window(w, app)
                app.processEvents()
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
