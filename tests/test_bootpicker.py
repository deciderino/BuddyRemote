"""bootpicker integration (1.5): HTTP client against a mock bootpicker, the boot-tile
click flow (state machine), entry matching / merging, and that configs without the
new fields load and behave exactly as before. No Qt needed.
    python3 -m unittest tests.test_bootpicker -v
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
import bootpicker  # noqa: E402
import tiles  # noqa: E402

KEY = "abcd-efgh"
BOOTS = [
    {"id": "0001", "name": "Windows Boot Manager\tHD(1,GPT,1111,0x800,0x32000)/File(\\EFI\\Microsoft\\Boot\\bootmgfw.efi)",
     "current": False, "next": False, "default": True},
    {"id": "0002", "name": "debian\tHD(1,GPT,1111,0x800,0x32000)/File(\\EFI\\debian\\shimx64.efi)",
     "current": False, "next": False, "default": False},
    {"id": "000A", "name": "UEFI: USB\tPciRoot(0x0)", "current": True, "next": False, "default": False},
]


class MockBootpicker(ThreadingHTTPServer):
    """Same routes, status codes and JSON shapes as src/bootpicker-api (impl/cursor)."""
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, token=KEY, boots=None):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.token = token
        self.boots = list(BOOTS if boots is None else boots)
        self.rebooting = False
        self.posted = []
        self.auth_seen = []
        self.force = None          # (path, code, error) to inject an error answer
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def port(self):
        return self.server_address[1]

    def stop(self):
        self.shutdown()
        self.server_close()


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):
        pass

    def send_json(self, code, obj):
        data = json.dumps(obj, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _route(self, method):
        s = self.server
        s.auth_seen.append(self.headers.get("Authorization"))
        if s.token and self.headers.get("Authorization") != f"Bearer {s.token}":
            return self.send_json(401, {"error": "unauthorized"})
        path = self.path.rstrip("/") or "/"
        if s.force and s.force[0] == path:
            return self.send_json(s.force[1], {"error": s.force[2]})
        routes = {"/health": "GET", "/boots": "GET", "/boot": "POST", "/default": "POST"}
        if path not in routes:
            return self.send_json(404, {"error": "not found"})
        if routes[path] != method:
            return self.send_json(405, {"error": "method not allowed"})
        if path == "/health":
            return self.send_json(200, {"uptime": 3, "hostname": "bootpicker", "ip": "127.0.0.1",
                                        "ips": ["127.0.0.1"], "timeout_remaining": 58,
                                        "bootorder": ["0001", "0002"], "bootcurrent": "000A",
                                        "bootnext": None, "secureboot": False, "paused": False})
        if path == "/boots":
            return self.send_json(200, s.boots)
        if path == "/boot":
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n)
            if s.rebooting:
                return self.send_json(503, {"error": "rebooting"})
            try:
                data = json.loads(body)
            except Exception:
                return self.send_json(400, {"error": "invalid json"})
            if not isinstance(data, dict) or "id" not in data:
                return self.send_json(400, {"error": "missing id"})
            if data["id"].upper() not in {b["id"].upper() for b in s.boots}:
                return self.send_json(400, {"error": "unknown boot id"})
            s.rebooting = True
            s.posted.append(data["id"].upper())
            return self.send_json(200, {"status": "rebooting", "bootnext": data["id"].upper()})
        return self.send_json(200, {"status": "rebooting_default"})

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")


def free_port():
    import socket
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        return so.getsockname()[1]


# --- client ---------------------------------------------------------------------------
class ClientTests(unittest.TestCase):
    def setUp(self):
        self.srv = MockBootpicker()
        self.c = bootpicker.Client("127.0.0.1", self.srv.port, KEY)

    def tearDown(self):
        self.srv.stop()

    def test_health_boots_boot(self):
        self.assertEqual(self.c.health()["hostname"], "bootpicker")
        boots = self.c.boots()
        self.assertEqual([b["id"] for b in boots], ["0001", "0002", "000A"])
        self.assertEqual(boots[0]["label"], "Windows Boot Manager")      # text before the tab
        self.assertTrue(boots[0]["default"])
        self.assertEqual(self.c.boot("0002"), {"status": "rebooting", "bootnext": "0002"})
        self.assertEqual(self.srv.posted, ["0002"])
        self.assertTrue(all(a == f"Bearer {KEY}" for a in self.srv.auth_seen))

    def test_wrong_key_is_unauthorized(self):
        c = bootpicker.Client("127.0.0.1", self.srv.port, "wrong")
        with self.assertRaises(bootpicker.Unauthorized) as cm:
            c.health()
        self.assertEqual(cm.exception.status, 401)
        self.assertNotIn("wrong", repr(c))

    def test_no_key_header_without_key(self):
        srv = MockBootpicker(token="")
        try:
            bootpicker.Client("127.0.0.1", srv.port, "").health()
            self.assertEqual(srv.auth_seen, [None])
        finally:
            srv.stop()

    def test_http_errors(self):
        self.c.boot("0001")
        with self.assertRaises(bootpicker.HTTPError) as cm:       # second POST while rebooting
            self.c.boot("0002")
        self.assertEqual(cm.exception.status, 503)
        self.assertIn("rebooting", str(cm.exception))
        self.srv.force = ("/boots", 409, "conflict")
        with self.assertRaises(bootpicker.HTTPError) as cm:
            self.c.boots()
        self.assertEqual(cm.exception.status, 409)

    def test_unknown_id_is_http_400(self):
        with self.assertRaises(bootpicker.HTTPError) as cm:
            self.c.boot("0FFF")
        self.assertEqual(cm.exception.status, 400)
        self.assertIn("unknown boot id", str(cm.exception))

    def test_network_error(self):
        c = bootpicker.Client("127.0.0.1", free_port(), KEY, timeout=1.0)
        with self.assertRaises(bootpicker.NetworkError):
            c.health()

    def test_parse_boots_rejects_non_list_and_skips_bad(self):
        with self.assertRaises(bootpicker.BootpickerError):
            bootpicker.parse_boots({"id": "0001"})
        got = bootpicker.parse_boots([{"id": "00x1", "name": "x"}, "junk", {"id": "0003", "name": ""},
                                      {"id": "0003", "name": "dup"}])
        self.assertEqual(got, [{"id": "0003", "label": "0003", "default": False}])


# --- matching / config -------------------------------------------------------------------
class MatchTests(unittest.TestCase):
    LIVE = [{"id": "0004", "label": "Windows Boot Manager"}, {"id": "0002", "label": "debian"}]

    def test_id_first(self):
        e, why = bootpicker.match_entry(self.LIVE, "0002", "something else")
        self.assertEqual((e["id"], why), ("0002", "id"))

    def test_label_fallback(self):
        e, why = bootpicker.match_entry(self.LIVE, "0001", "Windows Boot Manager")
        self.assertEqual((e["id"], why), ("0004", "label"))

    def test_none_and_ambiguous(self):
        self.assertEqual(bootpicker.match_entry(self.LIVE, "0009", "Fedora"), (None, "none"))
        live = self.LIVE + [{"id": "0005", "label": "debian"}]
        self.assertEqual(bootpicker.match_entry(live, "0009", "debian"), (None, "ambiguous"))

    def test_merge_keeps_names_and_hidden(self):
        old = [{"id": "0001", "label": "Windows Boot Manager", "name": "Zocken", "sichtbar": True},
               {"id": "0002", "label": "debian", "name": "Start debian", "sichtbar": False},
               {"id": "0007", "label": "Gone", "name": "Start Gone", "sichtbar": False}]
        live = [{"id": "0004", "label": "Windows Boot Manager"}, {"id": "0002", "label": "debian"},
                {"id": "0003", "label": "Fedora"}]
        got = bootpicker.merge_entries(old, live, lambda lab: f"Start {lab}")
        self.assertEqual(got, [
            {"id": "0004", "label": "Windows Boot Manager", "name": "Zocken", "sichtbar": True},
            {"id": "0002", "label": "debian", "name": "Start debian", "sichtbar": False},
            {"id": "0003", "label": "Fedora", "name": "Start Fedora", "sichtbar": True},
            {"id": "0007", "label": "Gone", "name": "Start Gone", "sichtbar": False}])


def bp_host(**kw):
    h = {"id": "h1", "name": "PC", "ip": "192.0.2.5", "mac": "00:00:5e:00:53:01", "buddy_port": 59999,
         "bootpicker_enabled": True, "bootpicker_port": 8765, "bootpicker_key": KEY,
         "bootpicker_entries": [{"id": "0001", "label": "Windows Boot Manager", "name": "Start Windows",
                                 "sichtbar": True},
                                {"id": "0002", "label": "debian", "name": "", "sichtbar": False}]}
    h.update(kw)
    return h


class TileVisibilityTests(unittest.TestCase):
    def test_off_no_tiles(self):
        self.assertEqual(tiles.bootpicker_tiles(bp_host(bootpicker_enabled=False)), [])
        self.assertEqual(tiles.bootpicker_tiles({"id": "x", "ip": "1.2.3.4"}), [])
        self.assertEqual(tiles.bootpicker_tiles(bp_host(bootpicker_enabled="yes")), [])   # only true counts

    def test_on_without_key_no_tiles(self):
        self.assertEqual(tiles.bootpicker_tiles(bp_host(bootpicker_key="")), [])

    def test_on_visible_entries_only(self):
        got = tiles.bootpicker_tiles(bp_host())
        self.assertEqual(got, [{"typ": "bootpicker_boot", "label": "Start Windows", "boot_id": "0001",
                                "boot_label": "Windows Boot Manager"}])

    def test_grid_tiles_follow_entries(self):
        """1.5.0-rc1: boot tiles are grid tiles in ``aktionen`` (key "bp:<id>"), created by
        migrate_host / sync_boot_tiles for every entry, shown flag from the entry."""
        self.assertIn(tiles.BOOTPICKER_TYPE, tiles.TYPES)
        h = bp_host(aktionen=tiles.template(), layout_rev=tiles.LAYOUT_REV)
        self.assertTrue(tiles.migrate_host(h))
        boot = [a for a in h["aktionen"] if tiles.is_boot(a)]
        self.assertEqual([(tiles.key(a), a["sichtbar"], a["groesse"], a["name"]) for a in boot],
                         [("bp:0001", True, "mittel", "Start Windows"), ("bp:0002", False, "mittel", "debian")])
        self.assertFalse(tiles.migrate_host(h), "stable once synced")
        vis = [a for a in h["aktionen"] if tiles.is_active(a)]
        used = [tiles.cells(a["pos"], a["groesse"]) for a in vis]
        self.assertEqual(sum(len(c) for c in used), len(set().union(*used)), "no overlap")
        self.assertEqual(tiles.matching_template(h["aktionen"]), tiles.DEFAULT_TEMPLATE,
                         "boot tiles do not turn the layout into 'custom'")

    def test_switch_off_parks_place_and_restores(self):
        h = bp_host(aktionen=tiles.template(), layout_rev=tiles.LAYOUT_REV)
        tiles.migrate_host(h)
        i = tiles.find(h["aktionen"], "bp:0001")
        h["aktionen"][i]["pos"], h["aktionen"][i]["groesse"] = [0, 3], "breit"
        tiles.sync_boot_tiles(h, from_tiles=True)
        h["bootpicker_enabled"] = False
        self.assertTrue(tiles.sync_boot_tiles(h))
        self.assertFalse(any(tiles.is_boot(a) for a in h["aktionen"]), "off: out of the grid")
        self.assertEqual((h["bootpicker_entries"][0]["pos"], h["bootpicker_entries"][0]["groesse"]), ([0, 3], "breit"))
        self.assertEqual(tiles.bootpicker_tiles(h), [])
        h["bootpicker_enabled"] = True
        self.assertTrue(tiles.sync_boot_tiles(h))
        a = h["aktionen"][tiles.find(h["aktionen"], "bp:0001")]
        self.assertEqual((a["pos"], a["groesse"]), ([0, 3], "breit"), "back where it was")

    def test_unknown_entry_tile_removed_and_hide_mirrors(self):
        h = bp_host(aktionen=tiles.template(), layout_rev=tiles.LAYOUT_REV)
        tiles.migrate_host(h)
        h["bootpicker_entries"] = h["bootpicker_entries"][:1]           # 0002 gone (dialog)
        self.assertTrue(tiles.sync_boot_tiles(h))
        self.assertIsNone(tiles.find(h["aktionen"], "bp:0002"))
        i = tiles.find(h["aktionen"], "bp:0001")
        new, res = tiles.remove(h["aktionen"], i)                      # hide in edit mode
        self.assertEqual(res, "hidden")
        h["aktionen"] = new
        self.assertTrue(tiles.sync_boot_tiles(h, from_tiles=True))
        self.assertIs(h["bootpicker_entries"][0]["sichtbar"], False, "hidden flag goes into the entry")
        self.assertEqual(tiles.bootpicker_tiles(h), [])

    def test_tray_order_is_grid_order(self):
        h = bp_host(aktionen=tiles.template(), layout_rev=tiles.LAYOUT_REV)
        h["bootpicker_entries"][1]["sichtbar"] = True
        tiles.migrate_host(h)
        ts = h["aktionen"]
        a, b = ts[tiles.find(ts, "bp:0001")], ts[tiles.find(ts, "bp:0002")]
        a["pos"], b["pos"] = b["pos"], a["pos"]                        # debian first now
        self.assertEqual([x["boot_id"] for x in tiles.bootpicker_tiles(h)], ["0002", "0001"])

    def test_no_bootpicker_fields_untouched(self):
        h = {"id": "x", "ip": "1.2.3.4", "aktionen": tiles.template(), "layout_rev": tiles.LAYOUT_REV}
        before = json.dumps(h, sort_keys=True)
        self.assertFalse(tiles.migrate_host(h))
        self.assertEqual(json.dumps(h, sort_keys=True), before)

    def test_broken_entries_ignored(self):
        h = bp_host(bootpicker_entries=[{"id": 1}, "x", {"id": "zz"}, {"id": "0003", "label": "L"}],
                    bootpicker_port="nope")
        self.assertEqual([e["id"] for e in bootpicker.entries(h)], ["0003"])
        self.assertEqual(bootpicker.port_of(h), 8765)


class ConfigMigrationTests(unittest.TestCase):
    """A config from 1.4.x (no bootpicker fields) loads unchanged and stays unchanged."""
    def test_old_config_loads_unchanged(self):
        tmp = tempfile.mkdtemp(prefix="br-bp-")
        try:
            for f in ("paths.py", "config.py", "tiles.py", "bootpicker.py", "i18n.py"):
                shutil.copy(os.path.join(ROOT, f), tmp)
            old = {"version": 1, "settings": {"client_id": "buddyremote-x", "language": "de"},
                   "hosts": [{"id": "a1", "name": "PC", "ip": "192.0.2.9", "mac": "00:00:5e:00:53:09",
                              "buddy_port": 59999, "aktionen": tiles.template(), "layout_rev": tiles.LAYOUT_REV}]}
            with open(os.path.join(tmp, "config.json"), "w") as fh:
                json.dump(old, fh)
            code = ("import json,sys; sys.path.insert(0, %r); import config; c = config.load_config();"
                    "print(json.dumps(c['hosts']))" % tmp)
            import subprocess
            env = dict(os.environ, HOME=os.path.join(tmp, "home"))
            out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=tmp, env=env)
            self.assertEqual(out.returncode, 0, out.stderr)
            hosts = json.loads(out.stdout.strip().splitlines()[-1])
            self.assertEqual(hosts, old["hosts"])
            self.assertFalse(any(k.startswith("bootpicker") for k in hosts[0]))
            self.assertEqual(tiles.bootpicker_tiles(hosts[0]), [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# --- the click flow --------------------------------------------------------------------
class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, s):
        self.now += s


class FakeClient:
    """Scripted bootpicker: health answers from ``up_at`` (seconds) on."""
    def __init__(self, clock, up_at=None, boots=None, unauthorized=False, post_error=None):
        self.clock, self.up_at = clock, up_at
        self.live = boots if boots is not None else bootpicker.parse_boots(BOOTS)
        self.unauthorized, self.post_error = unauthorized, post_error
        self.posted = []
        self.health_calls = 0

    def health(self):
        self.health_calls += 1
        if self.up_at is None or self.clock() < self.up_at:
            raise bootpicker.NetworkError("connection refused")
        if self.unauthorized:
            raise bootpicker.Unauthorized("unauthorized", 401)
        return {"hostname": "bootpicker"}

    def boots(self):
        return self.live

    def boot(self, bid):
        if self.post_error:
            raise self.post_error
        self.posted.append(bid)
        return {"status": "rebooting", "bootnext": bid}


class Flow:
    """Run run_boot_flow with scripted host state. buddy: list of (from_s, to_s) when
    MoonDeck Buddy answers; ping likewise."""
    def __init__(self, client, clock, buddy=(), ping=(), wake_rc=0, restart_rc=0):
        self.client, self.clock = client, clock
        self.buddy, self.ping = buddy, ping
        self.calls, self.phases = [], []
        self.wake_rc, self.restart_rc = wake_rc, restart_rc

    def _in(self, spans):
        return any(a <= self.clock() < b for a, b in spans)

    def run(self, entry=None, **kw):
        entry = entry or {"id": "0002", "label": "debian"}

        def wake():
            self.calls.append("wake")
            return self.wake_rc, "", "no route" if self.wake_rc else ""

        def restart():
            self.calls.append("restart")
            return self.restart_rc, "", "denied" if self.restart_rc else ""
        return bootpicker.run_boot_flow(
            self.client, entry, buddy_up=lambda: self._in(self.buddy), ping_up=lambda: self._in(self.ping),
            wake=wake, restart=restart, progress=lambda code, **k: self.phases.append(code),
            sleep=self.clock.sleep, clock=self.clock, **kw)


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()

    def test_off_wake_then_bootpicker_then_os(self):
        c = FakeClient(self.clock, up_at=20)
        f = Flow(c, self.clock, buddy=[(60, 999)])
        r = f.run()
        self.assertEqual((r["ok"], r["code"], r["boot_id"]), (True, "started", "0002"))
        self.assertEqual(f.calls, ["wake"])
        self.assertEqual(c.posted, ["0002"])
        self.assertEqual(f.phases, ["waking", "waiting", "bootpicker", "posting", "waiting_os"])

    def test_running_os_restart_buddy_still_up_at_first(self):
        """Buddy keeps answering for a few seconds after "host restart": that is not
        "missed"; only Buddy coming back after it was down is."""
        c = FakeClient(self.clock, up_at=30)
        f = Flow(c, self.clock, buddy=[(0, 10), (80, 999)])
        r = f.run()
        self.assertEqual(f.calls, ["restart"])
        self.assertEqual((r["ok"], r["code"]), (True, "started"))
        self.assertEqual(c.posted, ["0002"])

    def test_buddy_answers_first_is_missed(self):
        c = FakeClient(self.clock, up_at=None)
        f = Flow(c, self.clock, buddy=[(25, 999)])
        r = f.run()
        self.assertEqual((r["ok"], r["code"]), (False, "missed"))
        self.assertEqual(c.posted, [])
        self.assertLess(self.clock(), 30)        # stops right away, no waiting on :8765

    def test_restart_then_buddy_back_is_missed(self):
        c = FakeClient(self.clock, up_at=None)
        f = Flow(c, self.clock, buddy=[(0, 8), (40, 999)])
        r = f.run()
        self.assertEqual((f.calls, r["code"]), (["restart"], "missed"))

    def test_timeout(self):
        c = FakeClient(self.clock, up_at=None)
        f = Flow(c, self.clock)
        r = f.run()
        self.assertEqual((r["ok"], r["code"]), (False, "timeout"))
        self.assertGreaterEqual(self.clock(), bootpicker.TOTAL_TIMEOUT)
        self.assertLess(self.clock(), bootpicker.TOTAL_TIMEOUT + 2)
        self.assertGreater(c.health_calls, 100)          # polled about every 1.5 s

    def test_already_in_window(self):
        c = FakeClient(self.clock, up_at=0)
        f = Flow(c, self.clock, ping=[(0, 999)])
        r = f.run(wait_os=False)
        self.assertEqual((r["ok"], r["code"], f.calls), (True, "sent", []))

    def test_label_fallback_and_no_match(self):
        live = [{"id": "0005", "label": "debian"}, {"id": "0001", "label": "Windows Boot Manager"}]
        c = FakeClient(self.clock, up_at=5, boots=live)
        r = Flow(c, self.clock).run({"id": "0002", "label": "debian"}, wait_os=False)
        self.assertEqual((r["code"], c.posted), ("sent", ["0005"]))
        c = FakeClient(self.clock, up_at=0, boots=live)
        r = Flow(c, self.clock).run({"id": "0009", "label": "Fedora"})
        self.assertEqual((r["ok"], r["code"], c.posted), (False, "no_match", []))
        c = FakeClient(self.clock, up_at=0, boots=live + [{"id": "0006", "label": "debian"}])
        r = Flow(c, self.clock).run({"id": "0009", "label": "debian"})
        self.assertEqual((r["code"], c.posted), ("ambiguous", []))

    def test_unauthorized(self):
        c = FakeClient(self.clock, up_at=10, unauthorized=True)
        f = Flow(c, self.clock)
        r = f.run()
        self.assertEqual((r["ok"], r["code"]), (False, "unauthorized"))
        self.assertEqual(c.posted, [])

    def test_post_errors(self):
        c = FakeClient(self.clock, up_at=0, post_error=bootpicker.HTTPError("HTTP 503: rebooting", 503))
        r = Flow(c, self.clock).run()
        self.assertEqual((r["ok"], r["code"]), (False, "boot_failed"))
        self.assertIn("rebooting", r["detail"])
        c = FakeClient(self.clock, up_at=0, post_error=bootpicker.NetworkError("reset"))
        self.assertEqual(Flow(c, self.clock).run()["code"], "network")

    def test_on_but_nothing_answers(self):
        c = FakeClient(self.clock, up_at=None)
        f = Flow(c, self.clock, ping=[(0, 999)])
        r = f.run()
        self.assertEqual((r["code"], f.calls), ("no_window", []))

    def test_no_mac_and_cli_errors(self):
        c = FakeClient(self.clock, up_at=None)
        f = Flow(c, self.clock)
        self.assertEqual(f.run(has_mac=False)["code"], "no_mac")
        self.assertEqual(f.calls, [])
        f = Flow(c, self.clock, wake_rc=1)
        r = f.run()
        self.assertEqual((r["code"], r["detail"]), ("wake_failed", "no route"))
        f = Flow(c, self.clock, buddy=[(0, 999)], restart_rc=2)
        n = c.health_calls
        r = f.run()
        self.assertEqual((r["code"], f.calls), ("restart_failed", ["restart"]))
        self.assertEqual(c.health_calls, n, "no polling after a failed restart")

    def test_os_not_confirmed_is_still_sent(self):
        c = FakeClient(self.clock, up_at=5)
        r = Flow(c, self.clock).run()
        self.assertEqual((r["ok"], r["code"]), (True, "sent"))

    def test_against_mock_server(self):
        """Real HTTP: the flow with the client against the mock bootpicker."""
        srv = MockBootpicker()
        try:
            c = bootpicker.Client("127.0.0.1", srv.port, KEY)
            r = bootpicker.run_boot_flow(c, {"id": "0001", "label": "Windows Boot Manager"},
                                         buddy_up=lambda: False, ping_up=lambda: True,
                                         wake=lambda: (1, "", ""), restart=lambda: (1, "", ""),
                                         sleep=lambda s: None, wait_os=False)
            self.assertEqual((r["ok"], r["code"], srv.posted), (True, "sent", ["0001"]))
            c = bootpicker.Client("127.0.0.1", srv.port, "bad")
            r = bootpicker.run_boot_flow(c, {"id": "0001", "label": "x"}, buddy_up=lambda: False,
                                         ping_up=lambda: True, wake=lambda: (0, "", ""),
                                         restart=lambda: (0, "", ""), sleep=lambda s: None)
            self.assertEqual(r["code"], "unauthorized")
        finally:
            srv.stop()


if __name__ == "__main__":
    unittest.main()
