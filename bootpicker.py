"""bootpicker integration (1.5, optional per host, off by default).

bootpicker is a small live system on a USB stick / ESP that a PC boots into before
any OS. While it runs it answers plain HTTP (default port 8765, JSON, optional
``Authorization: Bearer <key>``):

    GET  /health   -> {"uptime", "hostname", "ip", "timeout_remaining", ...}
    GET  /boots    -> [{"id": "0001", "name": "Windows Boot Manager\\tHD(...)",
                        "current", "next", "default"}, ...]
    POST /boot     {"id": "0001"} -> {"status": "rebooting", "bootnext": "0001"}

Errors are ``{"error": "..."}`` with 400 / 401 / 404 / 405 / 409 / 5xx (503 while a
reboot is already running).

This module has no Qt: an HTTP client (``Client``), helpers for the per-host config
fields and the click flow of a boot tile (``run_boot_flow``). The flow only *calls*
the existing actions it gets passed (MoonDeck CLI ``host wake`` / ``host restart``
through MainWindow._run_action); Wake-on-LAN, power and CLI code stay untouched.

Host config fields (all optional; without ``bootpicker_enabled`` nothing changes):

    "bootpicker_enabled": false,
    "bootpicker_port": 8765,
    "bootpicker_key": "",
    "bootpicker_entries": [{"id": "0001", "label": "Windows Boot Manager",
                            "name": "Start Windows Boot Manager", "sichtbar": true}]

``label`` is the EFI entry name before the tab (from GET /boots), ``name`` is the
tile text (renameable), ``sichtbar: false`` hides the tile. The key is never logged.
Since 1.5.0-rc1 the boot tiles are grid tiles in ``aktionen`` (tiles.sync_boot_tiles);
an entry may also carry the tile's ``pos`` / ``groesse`` while the switch is off, and the
host ``bootpicker_last_id`` (the entry last started, for the OS pill in the card header).
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request

DEFAULT_PORT = 8765
POLL_INTERVAL = 1.5          # seconds between GET /health polls
TOTAL_TIMEOUT = 180.0        # whole flow, from the click
HTTP_TIMEOUT = 2.0           # one request
HEX4 = re.compile(r"[0-9A-Fa-f]{4}")


# --- errors ---------------------------------------------------------------------------
class BootpickerError(Exception):
    """Base class. ``kind``: 'network' | 'unauthorized' | 'http' | 'protocol'."""
    kind = "protocol"

    def __init__(self, msg: str = "", status: int | None = None):
        super().__init__(msg)
        self.status = status


class NetworkError(BootpickerError):
    kind = "network"


class Unauthorized(BootpickerError):
    kind = "unauthorized"


class HTTPError(BootpickerError):
    kind = "http"


# --- client ---------------------------------------------------------------------------
class Client:
    """Tiny JSON client for one bootpicker (``ip``, ``port``, ``key``)."""

    def __init__(self, ip: str, port: int = DEFAULT_PORT, key: str = "", timeout: float = HTTP_TIMEOUT):
        self.ip = ip
        self.port = int(port or DEFAULT_PORT)
        self.key = key or ""
        self.timeout = timeout

    def __repr__(self):            # never shows the key
        return f"Client({self.ip!r}, {self.port})"

    def _url(self, path: str) -> str:
        host = f"[{self.ip}]" if ":" in self.ip else self.ip
        return f"http://{host}:{self.port}{path}"

    def request(self, method: str, path: str, body=None):
        data = None
        headers = {"Accept": "application/json", "User-Agent": "BuddyRemote"}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        req = urllib.request.Request(self._url(path), data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                raw = r.read(65536)
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read(4096).decode("utf-8", "replace")).get("error", "")
            except Exception:
                err = ""
            err = str(err or e.reason or "")[:200]
            if e.code == 401:
                raise Unauthorized(err or "unauthorized", 401) from None
            raise HTTPError(f"HTTP {e.code}" + (f": {err}" if err else ""), e.code) from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            reason = getattr(e, "reason", None) or e
            raise NetworkError(str(reason)[:200]) from None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise BootpickerError("invalid JSON from bootpicker") from None

    def health(self) -> dict:
        data = self.request("GET", "/health")
        if not isinstance(data, dict):
            raise BootpickerError("unexpected /health answer")
        return data

    def boots(self) -> list:
        return parse_boots(self.request("GET", "/boots"))

    def boot(self, boot_id: str) -> dict:
        data = self.request("POST", "/boot", {"id": boot_id})
        return data if isinstance(data, dict) else {}


# --- parsing / matching ---------------------------------------------------------------
def label_of(name) -> str:
    """EFI entry name before the tab (the device path behind it is not needed)."""
    return str(name or "").split("\t", 1)[0].strip()


def parse_boots(data) -> list:
    """GET /boots answer -> [{'id': '0001', 'label': 'Windows Boot Manager', 'default': bool}].
    Entries without a valid 4-hex id are skipped. Raises BootpickerError if it is no list."""
    if not isinstance(data, list):
        raise BootpickerError("unexpected /boots answer")
    out, seen = [], set()
    for e in data:
        if not isinstance(e, dict):
            continue
        bid = str(e.get("id") or "")
        if not HEX4.fullmatch(bid) or bid.upper() in seen:
            continue
        seen.add(bid.upper())
        out.append({"id": bid.upper(), "label": label_of(e.get("name")) or bid.upper(),
                    "default": bool(e.get("default"))})
    return out


def match_entry(boots: list, boot_id: str, label: str):
    """Live entry for a cached tile: the same id first, then exactly one entry with the
    same label. Returns (entry | None, reason) with reason 'id' | 'label' |
    'ambiguous' | 'none'."""
    bid = (boot_id or "").upper()
    for e in boots:
        if e["id"].upper() == bid and bid:
            return e, "id"
    lab = (label or "").strip()
    hits = [e for e in boots if lab and e["label"] == lab]
    if len(hits) == 1:
        return hits[0], "label"
    return None, ("ambiguous" if hits else "none")


# --- per-host config --------------------------------------------------------------------
def enabled(host: dict) -> bool:
    return bool(isinstance(host, dict) and host.get("bootpicker_enabled") is True)


def port_of(host: dict) -> int:
    p = host.get("bootpicker_port") if isinstance(host, dict) else None
    return p if isinstance(p, int) and not isinstance(p, bool) and 1 <= p <= 65535 else DEFAULT_PORT


def entries(host: dict) -> list:
    """The cached entries of a host (broken items dropped; never raises)."""
    raw = host.get("bootpicker_entries") if isinstance(host, dict) else None
    out = []
    for e in raw if isinstance(raw, list) else []:
        if isinstance(e, dict) and isinstance(e.get("id"), str) and HEX4.fullmatch(e["id"]):
            label = str(e.get("label") or e["id"])
            item = {"id": e["id"].upper(), "label": label,
                    "name": str(e.get("name") or "").strip(),
                    "sichtbar": e.get("sichtbar", True) is not False}
            for k in ("pos", "groesse"):       # 1.5.0-rc1: grid place kept while the switch is off
                if k in e:
                    item[k] = e[k]
            out.append(item)
    return out


def merge_entries(old: list, live: list, default_name) -> list:
    """After "Booteinträge abfragen": keep renamed names and hidden flags of known
    entries (matched by id, then by label), add new ones, keep cached ones that are
    gone live (hidden tiles are never deleted by a refresh)."""
    old = [dict(e) for e in old]
    used, out = set(), []
    for e in live:
        hit = next((i for i, o in enumerate(old) if i not in used and o["id"] == e["id"]), None)
        if hit is None:
            hit = next((i for i, o in enumerate(old) if i not in used and o["label"] == e["label"]), None)
        if hit is not None:
            used.add(hit)
            o = old[hit]
            out.append({"id": e["id"], "label": e["label"], "name": o.get("name") or default_name(e["label"]),
                        "sichtbar": o.get("sichtbar", True),
                        **{k: o[k] for k in ("pos", "groesse") if k in o}})
        else:
            out.append({"id": e["id"], "label": e["label"], "name": default_name(e["label"]), "sichtbar": True})
    out += [o for i, o in enumerate(old) if i not in used]
    return out


def tiles_for(host: dict) -> list:
    """Visible boot tiles of a host; [] while the switch is off (or without a key)."""
    if not enabled(host) or not host.get("bootpicker_key"):
        return []
    return [e for e in entries(host) if e["sichtbar"]]


# --- the click flow -----------------------------------------------------------------------
class Result(dict):
    """{'ok': bool, 'code': str, 'detail': str, 'boot_id': str}. Codes:
    ok:    'started' (POST /boot accepted, target OS confirmed by MoonDeck Buddy)
           'sent'    (POST /boot accepted, Buddy did not answer within the time)
    error: 'missed', 'timeout', 'no_window', 'no_mac', 'wake_failed', 'restart_failed',
           'unauthorized', 'no_match', 'ambiguous', 'boot_failed', 'network'"""


def run_boot_flow(client: Client, entry: dict, *, buddy_up, ping_up, wake, restart,
                  has_mac: bool = True, progress=lambda code, **kw: None,
                  sleep=time.sleep, clock=time.monotonic,
                  interval: float = POLL_INTERVAL, total: float = TOTAL_TIMEOUT,
                  wait_os: bool = True) -> Result:
    """One boot-tile click, run off the UI thread.

    buddy_up() -> bool            existing MoonDeck Buddy check (apiVersion)
    ping_up()  -> bool            existing ICMP ping
    wake() / restart() -> (rc, out, err)   the existing CLI actions, unchanged
    progress(code, **kw)          'waking', 'restarting', 'waiting', 'bootpicker',
                                  'posting', 'waiting_os' (for the log / status bar)
    """
    start = clock()

    def left() -> float:
        return total - (clock() - start)

    def res(ok, code, detail="", boot_id=""):
        return Result(ok=ok, code=code, detail=str(detail or ""), boot_id=boot_id)

    def try_health():
        try:
            client.health()
            return True, None
        except Unauthorized as e:
            return False, e
        except BootpickerError:
            return False, None

    # --- idle: where is the PC right now? -------------------------------------------
    seen_down = True          # MoonDeck Buddy counts as "missed" only after it was down
    if buddy_up():
        progress("restarting")
        rc, out, err = restart()
        if rc != 0:
            return res(False, "restart_failed", (err or out or f"Exit {rc}").strip())
        seen_down = False     # Buddy keeps answering until the OS really goes down
    else:
        ok, auth = try_health()
        if auth is not None:
            return res(False, "unauthorized", str(auth))
        if ok:
            progress("bootpicker")
            return _match_and_boot(client, entry, res, progress, buddy_up, sleep, left, interval, wait_os)
        if ping_up():
            return res(False, "no_window")
        if not has_mac:
            return res(False, "no_mac")
        progress("waking")
        rc, out, err = wake()
        if rc != 0:
            return res(False, "wake_failed", (err or out or f"Exit {rc}").strip())

    # --- waiting: poll /health, abort when Buddy (the default OS) answers ------------
    progress("waiting")
    while left() > 0:
        ok, auth = try_health()
        if auth is not None:
            return res(False, "unauthorized", str(auth))
        if ok:
            progress("bootpicker")
            return _match_and_boot(client, entry, res, progress, buddy_up, sleep, left, interval, wait_os)
        up = buddy_up()
        if up and seen_down:
            return res(False, "missed")
        if not up:
            seen_down = True
        sleep(min(interval, max(left(), 0)))
    return res(False, "timeout")


def _match_and_boot(client, entry, res, progress, buddy_up, sleep, left, interval, wait_os):
    try:
        live = client.boots()
    except Unauthorized as e:
        return res(False, "unauthorized", str(e))
    except NetworkError as e:
        return res(False, "network", str(e))
    except BootpickerError as e:
        return res(False, "boot_failed", str(e))
    hit, why = match_entry(live, entry.get("id", ""), entry.get("label", ""))
    if hit is None:
        return res(False, "ambiguous" if why == "ambiguous" else "no_match", entry.get("label", ""))
    progress("posting", boot_id=hit["id"], by=why)
    try:
        client.boot(hit["id"])
    except Unauthorized as e:
        return res(False, "unauthorized", str(e), hit["id"])
    except NetworkError as e:
        return res(False, "network", str(e), hit["id"])
    except BootpickerError as e:
        return res(False, "boot_failed", str(e), hit["id"])
    if not wait_os:
        return res(True, "sent", "", hit["id"])
    progress("waiting_os", boot_id=hit["id"])
    while left() > 0:
        if buddy_up():
            return res(True, "started", "", hit["id"])
        sleep(min(interval, max(left(), 0)))
    return res(True, "sent", "", hit["id"])
