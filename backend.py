"""BuddyRemote – backend without UI: MoonDeck CLI (run, download, verify, bundled version),
ping, MoonDeck Buddy API check, Steam status parsing and the GitHub update check."""

import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import cacerts  # system CA store lookup for HTTPS to GitHub (no Qt, nothing bundled)
from config import load_config, save_config
from i18n import t
from paths import APP_DIR, APP_VERSION, BUNDLED_DIR, CLI_BIN, CLI_DIR, CONFIG_FILE, PACKAGED


def bundled_cli_info() -> dict | None:
    """Packaged mode: {'version', 'commit', 'sha256'} written by build-appimage.sh."""
    try:
        d = json.loads((BUNDLED_DIR / "moondeck-cli.version").read_text(encoding="utf-8"))
    except Exception:
        return None
    return d if isinstance(d, dict) else None

def bundled_cli_label() -> str:
    """Short label of the bundled CLI for the 1.3.1 UI: 'nightly 820b7de' (packaged), 'nightly'
    (source mode / no version file)."""
    info = bundled_cli_info() or {}
    ver = str(info.get("version") or "").strip() or "nightly"
    commit = str(info.get("commit") or "").strip()[:7]
    return f"{ver} {commit}" if commit else ver


def child_env(packaged: bool = PACKAGED, base: dict | None = None, platform: str = sys.platform) -> dict:
    """Environment for external programs (MoonDeck CLI, ping). Packaged (Linux): the
    PyInstaller bootloader points LD_LIBRARY_PATH at our bundled libs; give the child
    the user's original value back (or none) so it loads its own / the system libs.
    Packaged (Windows): unchanged except PYINSTALLER_RESET_ENVIRONMENT=1."""
    env = dict(os.environ if base is None else base)
    if packaged and platform == "win32":
        # Windows has no LD_LIBRARY_PATH; a PyInstaller-built custom CLI must not take
        # our bundle's _PYI_* state for its own (PyInstaller >= 6.10).
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        return env
    if packaged:
        orig = env.get("LD_LIBRARY_PATH_ORIG")
        if orig:
            env["LD_LIBRARY_PATH"] = orig
        else:
            env.pop("LD_LIBRARY_PATH", None)
    return env

def _no_window() -> dict:
    """subprocess kwargs: no console window for child programs on Windows."""
    return {"creationflags": 0x08000000} if sys.platform == "win32" else {}   # CREATE_NO_WINDOW

# --- custom CLI (1.3.1) --------------------------------------------------------
# The bundled CLI (packaged: from the AppImage; source mode: the downloaded one in
# APP_DIR/cli) is the default. A custom CLI is only used when the user picked one in
# Options › Dateien (settings "custom_cli"). It is tried once per file version
# (mtime + size) with "--help"; if it does not start, or the file is gone, every call
# falls back to the bundled CLI. The setting itself is never changed here.
_cli_lock = threading.Lock()
_custom = {"path": "", "key": None, "state": "off", "reason": ""}
_cli_listener = None        # callback(state, path, reason) on every state change

def set_cli_listener(cb):
    """cb(state, path, reason); state 'ok' / 'failed' / 'missing' / 'off'. Called from the
    thread that noticed the change (the UI forwards it through a Qt signal)."""
    global _cli_listener
    _cli_listener = cb

def set_custom_cli(path: str):
    """Select the custom CLI (or '' for the bundled one); probed lazily on the next use."""
    path = str(path or "").strip()
    with _cli_lock:
        if path == _custom["path"]:
            return
        _custom.update(path=path, key=None, state="off" if not path else "unknown", reason="")

def custom_cli_path() -> str:
    return _custom["path"]

def custom_cli_state() -> tuple[str, str]:
    """('off' | 'unknown' | 'ok' | 'failed' | 'missing', reason) of the selected custom CLI.
    Lock-free on purpose (the UI thread calls it while a worker may be probing)."""
    c = dict(_custom)
    return c["state"], c["reason"]

def _file_key(p: Path):
    try:
        st = p.stat()
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size) if p.is_file() else None

def probe_cli(path, timeout: float = 15) -> tuple[bool, str]:
    """Does this file start as a MoonDeck CLI? Runs '<path> --help' (argparse usage,
    exit 0). Returns (ok, reason)."""
    p = Path(path)
    if not p.is_file():
        return False, t("cli_custom_missing_reason")
    try:
        r = subprocess.run([str(p), "--help"], cwd=str(APP_DIR) if APP_DIR.is_dir() else None,
                           capture_output=True, text=True,
                           errors="replace", timeout=timeout, env=child_env(), **_no_window())
    except subprocess.TimeoutExpired:
        return False, "Timeout"
    except OSError as e:
        return False, str(e)
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode == 0 and "usage" in out.lower():
        return True, ""
    first = out.strip().splitlines()[-1][:200] if out.strip() else ""
    return False, f"Exit {r.returncode}" + (f": {first}" if first else "")

def _set_custom_state(state: str, reason: str, key=None) -> bool:
    """Caller holds _cli_lock. True when the state changed."""
    changed = (_custom["state"], _custom["reason"]) != (state, reason)
    _custom.update(state=state, reason=reason, key=key)
    return changed

def _notify_cli(state: str, path: str, reason: str):
    if state in ("failed", "missing"):
        logging.warning("custom MoonDeck CLI %s (%s): %s – using the bundled CLI", state, path, reason)
    elif state == "ok":
        logging.info("custom MoonDeck CLI in use: %s", path)
    cb = _cli_listener
    if cb:
        try:
            cb(state, path, reason)
        except Exception:
            logging.exception("CLI listener")

def active_cli() -> Path:
    """The CLI that run_cli starts: the custom one when selected and it starts,
    otherwise the bundled one (CLI_BIN)."""
    changed = None
    with _cli_lock:
        path = _custom["path"]
        if not path:
            return CLI_BIN
        p = Path(path)
        key = _file_key(p)
        if key is None:
            if _set_custom_state("missing", t("cli_custom_missing_reason")):
                changed = ("missing", path, _custom["reason"])
        elif key != _custom["key"] or _custom["state"] in ("unknown", "missing"):
            ok, why = probe_cli(p)
            if _set_custom_state("ok" if ok else "failed", why, key):
                changed = (_custom["state"], path, why)
        state = _custom["state"]
    if changed:
        _notify_cli(*changed)
    return p if state == "ok" else CLI_BIN

def _custom_start_failed(path: Path, err: str):
    """run_cli could not start the custom CLI (it passed the probe before)."""
    with _cli_lock:
        if str(path) != _custom["path"]:
            return
        changed = _set_custom_state("failed", err, _file_key(path))
    if changed:
        _notify_cli("failed", str(path), err)

def cli_available() -> bool:
    """A CLI to run exists: the bundled one, or a selected custom file."""
    if CLI_BIN.is_file():
        return True
    path = _custom["path"]
    return bool(path) and Path(path).is_file()

def _exec_cli(cli: Path, args: list, timeout, config_override: Path | None, on_start=None):
    cfg = str(config_override or CONFIG_FILE)
    cmd = [str(cli), "--config-file", cfg] + args
    logging.debug("CLI %s", cmd)
    # cwd: the writable user/app dir (never the read-only bundle)
    if on_start is None:
        p = subprocess.run(cmd, cwd=str(APP_DIR), capture_output=True, text=True,
                           timeout=timeout, env=child_env(), **_no_window())
        logging.debug("CLI rc=%s", p.returncode)
        return p.returncode, p.stdout, p.stderr
    # cancellable (pairing): the caller gets the process to stop it
    # POSIX: own process group, so stop_cli reaches the real CLI process too (the bundled
    # MoonDeck CLI is a Nuitka onefile: its bootstrap does not forward SIGINT to the child)
    group = {} if sys.platform == "win32" else {"start_new_session": True}
    with subprocess.Popen(cmd, cwd=str(APP_DIR), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, env=child_env(), **group, **_no_window()) as p:
        on_start(p)
        try:
            out, err = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _signal_cli(p, None)
            p.communicate()
            raise
    logging.debug("CLI rc=%s", p.returncode)
    return p.returncode, out, err

def _signal_cli(p, sig):
    """Send `sig` (None: hard kill) to the CLI and, when it runs in its own process
    group (POSIX pairing), to the whole group."""
    import signal
    sig = signal.SIGKILL if sig is None else sig
    try:
        if os.getpgid(p.pid) == p.pid:
            os.killpg(p.pid, sig)
            return
    except OSError:
        pass
    p.send_signal(sig)

def _win_child_pids(root: int) -> list:
    """Windows: PIDs of all descendants of `root` (deepest first), via a Toolhelp snapshot."""
    import ctypes
    from ctypes import wintypes

    class PE32(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_char * 260)]
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)          # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return []
    parent = {}
    try:
        e = PE32()
        e.dwSize = ctypes.sizeof(PE32)
        ok = k32.Process32First(wintypes.HANDLE(snap), ctypes.byref(e))
        while ok:
            parent[e.th32ProcessID] = e.th32ParentProcessID
            ok = k32.Process32Next(wintypes.HANDLE(snap), ctypes.byref(e))
    finally:
        k32.CloseHandle(wintypes.HANDLE(snap))
    out, todo = [], [root]
    while todo:
        cur = todo.pop()
        kids = [pid for pid, pp in parent.items() if pp == cur and pid not in (root, cur) and pid not in out]
        out[:0] = kids
        todo.extend(kids)
    return out

def _win_terminate(pid: int):
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = ctypes.c_void_p
    h = k32.OpenProcess(0x0001, False, pid)              # PROCESS_TERMINATE
    if h:
        k32.TerminateProcess(ctypes.c_void_p(h), 1)
        k32.CloseHandle(ctypes.c_void_p(h))

def stop_cli(p, grace: float = 3.0):
    """Stop a running CLI: SIGINT first (the MoonDeck CLI then cancels its pairing at
    Buddy), hard kill after `grace` seconds. Windows: terminate the CLI and its child
    processes right away (no Buddy abort there; the pairing ends with Buddy's timeout)."""
    if p is None or p.poll() is not None:
        return
    try:
        if sys.platform == "win32":
            try:                                    # the onefile payload first (the bootstrap
                for pid in _win_child_pids(p.pid):  # does not end it), then the bootstrap
                    _win_terminate(pid)
            except Exception:
                logging.debug("CLI child processes not stopped", exc_info=True)
            p.terminate()
            return
        import signal
        _signal_cli(p, signal.SIGINT)
        p.wait(grace)
    except subprocess.TimeoutExpired:
        _signal_cli(p, None)
    except OSError:
        pass

def run_cli(args: list, timeout=90, config_override: Path | None = None, on_start=None) -> tuple[int, str, str]:
    cli = active_cli()
    if not cli.is_file():
        return -1, "", t("cli_not_found")
    try:
        try:
            return _exec_cli(cli, args, timeout, config_override, on_start)
        except OSError as e:
            if cli == CLI_BIN or not CLI_BIN.is_file():
                raise
            # the custom CLI did not even start: nothing ran, the bundled one takes over
            _custom_start_failed(cli, str(e))
            return _exec_cli(CLI_BIN, args, timeout, config_override, on_start)
    except subprocess.TimeoutExpired:
        return -1, "", "Timeout"
    except Exception as e:
        logging.exception("CLI error")
        return -1, "", str(e)

_ping_warned = False

def ping_icmp(ip: str, timeout_s: int = 1) -> bool:
    """One ICMP echo through the system ping binary (no raw sockets / root needed).
    Windows: success only with 'TTL=' in the output ('Destination host unreachable'
    replies also exit 0 there)."""
    if not ip:
        return False
    win = sys.platform == "win32"
    if win:
        cmd = ["ping", "-n", "1", "-w", str(int(timeout_s * 1000)), ip]
    elif sys.platform == "darwin":
        cmd = ["ping", "-c", "1", "-t", str(max(1, int(timeout_s))), ip]
    else:
        cmd = ["ping", "-c", "1", "-W", str(max(1, int(timeout_s))), ip]
    env = child_env()       # packaged: do not hand our bundled libs to a system binary
    kw = _no_window()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                           timeout=timeout_s + 4, env=env, **kw)
    except OSError as e:
        global _ping_warned
        if not _ping_warned:
            _ping_warned = True
            logging.warning("ping not usable (%s): PC state comes from Buddy only", e)
        return False
    except subprocess.SubprocessError:
        return False
    if win:
        return p.returncode == 0 and "TTL=" in (p.stdout or "").upper()
    return p.returncode == 0

def parse_steam_status(out: str) -> dict | None:
    """'steam status --json' output -> {'running': bool, 'bpm': bool} or None."""
    try:
        data = json.loads(out[out.index("{"):out.rindex("}") + 1])
    except ValueError:
        return None
    st = data.get("status", data) if isinstance(data, dict) else None
    if not isinstance(st, dict) or "running" not in st:
        return None
    return {"running": bool(st.get("running")), "bpm": bool(st.get("bpm"))}

# Update check: only reads the latest GitHub release; nothing is downloaded.
RELEASES_API = "https://api.github.com/repos/deciderino/BuddyRemote/releases/latest"

def version_tuple(v: str) -> tuple[int, ...]:
    """'v1.2' / '1.10.0' / '1.3-beta' -> (1, 2) / (1, 10) / (1, 3); trailing zeros dropped."""
    import re
    m = re.match(r"\s*[vV]?\s*(\d+(?:\.\d+)*)", v or "")
    if not m:
        return ()
    parts = [int(x) for x in m.group(1).split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)

def is_prerelease(v: str) -> bool:
    """'1.4-preview' / '1.4rc1' / '1.4 beta' -> True; '1.4' / 'v1.4.0' -> False."""
    import re
    m = re.match(r"\s*[vV]?\s*\d+(?:\.\d+)*", v or "")
    return bool(m) and bool((v or "")[m.end():].strip())

def is_newer_version(remote: str, local: str = APP_VERSION) -> bool:
    """remote > local by number; on equal numbers a final release is newer than a
    pre-release of it (1.4 > 1.4-preview), never the other way round."""
    r, lo = version_tuple(remote), version_tuple(local)
    if not r:
        return False
    if r != lo:
        return r > lo
    return is_prerelease(local) and not is_prerelease(remote)

def fetch_latest_release(timeout: float = 5.0) -> dict:
    """{'version', 'url', 'name'} of the latest release; raises on any problem."""
    req = urllib.request.Request(RELEASES_API, headers={
        "User-Agent": f"BuddyRemote/{APP_VERSION} (+https://github.com/deciderino/BuddyRemote)",
        "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout, context=cacerts.https_context()) as r:
        data = json.loads(r.read().decode("utf-8", errors="replace"))
    tag = str(data.get("tag_name") or "")
    if not version_tuple(tag):
        raise ValueError(f"no version in tag {tag!r}")
    url = str(data.get("html_url") or "")
    if not url.startswith("https://github.com/"):
        url = "https://github.com/deciderino/BuddyRemote/releases/latest"
    names = [str(a.get("name") or "") for a in (data.get("assets") or []) if isinstance(a, dict)]
    return {"version": tag.lstrip("vV").strip(), "url": url, "name": str(data.get("name") or tag),
            "has_asset": release_asset_name() in names}

# Release asset of BuddyRemote for this OS (the update check only links the release page).
def release_asset_name(platform: str = sys.platform) -> str:
    return "BuddyRemote-Windows-x86_64.zip" if platform == "win32" else "BuddyRemote-x86_64.AppImage"

def release_is_update(rel: dict, platform: str = sys.platform) -> bool:
    """Is this release (fetch_latest_release) an update for this install? Windows: only
    if it also ships the Windows package (a Linux-only release is not offered there)."""
    if not is_newer_version(rel.get("version", "")):
        return False
    return bool(rel.get("has_asset", True)) if platform == "win32" else True

# MoonDeck Buddy API the bundled CLI speaks (moondeck lib/constants.py BUDDY_API_VERSION);
# build-appimage.sh may write it into moondeck-cli.version as "buddy_api".
BUDDY_API_DEFAULT = 9
BUDDY_NEEDS_UPDATE = "MoonDeck/Buddy needs update!"     # CLI output on an API mismatch

def expected_buddy_api() -> int:
    try:
        v = int((bundled_cli_info() or {}).get("buddy_api") or 0)
    except (TypeError, ValueError):
        v = 0
    return v if v > 0 else BUDDY_API_DEFAULT

def parse_api_version(body: str) -> int | None:
    """Body of Buddy's /apiVersion ({"version": 9}) -> 9; None if unreadable."""
    try:
        data = json.loads(body)
    except (TypeError, ValueError):
        return None
    v = data.get("version") if isinstance(data, dict) else None
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, str) and v.strip().isdigit():
        return int(v.strip())
    return None

def api_mismatch(host_api: int | None, cli_output: str = "", want: int | None = None) -> dict | None:
    """{'host': n|None, 'want': m, 'dir': 'host_old' | 'host_new' | 'unknown'} when the
    Buddy API does not match what the bundled CLI expects, else None. The CLI's
    "MoonDeck/Buddy needs update!" counts as a mismatch even without a version."""
    want = expected_buddy_api() if want is None else want
    if host_api is not None:
        if host_api == want:
            return None
        return {"host": host_api, "want": want, "dir": "host_old" if host_api < want else "host_new"}
    if BUDDY_NEEDS_UPDATE in (cli_output or ""):
        return {"host": None, "want": want, "dir": "unknown"}
    return None

_buddy_ctx = None
_buddy_ctx_lock = threading.Lock()

def _buddy_ssl_context():
    """The SSL context for the Buddy check (self-signed cert: no hostname / cert check),
    built once on first use and shared by all status threads (an SSLContext is safe to
    share; building one costs ~6 ms, which used to happen on every check)."""
    global _buddy_ctx
    with _buddy_ctx_lock:
        if _buddy_ctx is None:
            import ssl
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            _buddy_ctx = ctx
        return _buddy_ctx

def check_buddy_api(ip: str, port: int = 59999, timeout=5.0) -> tuple[bool, str]:
    """Direct HTTPS check to Buddy, ignoring self-signed cert. Returns (ok, message)."""
    ctx = _buddy_ssl_context()
    url = f"https://{ip}:{port}/apiVersion"
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            body = r.read().decode(errors="replace")[:200]
            return True, body
    except Exception as e:
        return False, str(e)


# --- GameStream auto-discovery (1.4, optional) ---------------------------------------
# "Add host" can search the local network for GameStream hosts (Sunshine, Apollo and
# other forks announce _nvstream._tcp via mDNS) with "moondeck-cli host scan". This is
# only a convenience: many PCs run no stream host at all and are added by hand as before.
SCAN_TIMEOUT = 3

def parse_scan_output(out: str) -> list | None:
    """'host scan --json' output (a log line, then a JSON list of {address, port,
    hostName, uniqueId}) -> [{'name', 'ip', 'gs_id'}], one entry per uniqueId (first
    address wins), sorted by name. None when no JSON list is found."""
    text = out or ""
    dec = json.JSONDecoder()
    data = None
    pos = 0
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("["):
            try:
                data, _ = dec.raw_decode(text, pos + len(line) - len(line.lstrip()))
            except ValueError:
                data = None
            if isinstance(data, list):
                break
            data = None
        pos += len(line)
    if data is None:
        return None
    hosts, seen = [], set()
    for h in data:
        if not isinstance(h, dict):
            continue
        ip = str(h.get("address") or "").strip()
        uid = str(h.get("uniqueId") or "").strip()
        if not ip or not uid or uid in seen:
            continue
        seen.add(uid)
        name = str(h.get("hostName") or "").strip() or ip
        hosts.append({"name": name, "ip": ip, "gs_id": uid})
    hosts.sort(key=lambda h: (h["name"].lower(), h["ip"]))
    return hosts

def scan_gamestream(buddy_port: int = 59999, timeout: float = SCAN_TIMEOUT,
                    probe=None) -> tuple[bool, list, str]:
    """Search GameStream hosts and check Buddy on each one (blocking, run it in a thread).
    Returns (ok, hosts, error); every host gets 'buddy': True/False.
    The CLI runs with --dry on a throw-away config path: it never writes a config."""
    tmp = APP_DIR / f".tmp_scan_{os.urandom(3).hex()}.json"
    try:
        rc, out, err = run_cli(["host", "scan", "--dry", "--json", "--timeout", str(timeout)],
                               timeout=timeout + 30, config_override=tmp)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    hosts = parse_scan_output(out) if rc == 0 else None
    if hosts is None:
        msg = (err or out or f"Exit {rc}").strip().splitlines()
        return False, [], (msg[-1][:200] if msg else f"Exit {rc}")
    probe = probe or (lambda ip, port: check_buddy_api(ip, port, timeout=2.5)[0])
    threads = []
    for h in hosts:
        h["buddy"] = False
        def one(h=h):
            try:
                h["buddy"] = bool(probe(h["ip"], buddy_port))
            except Exception:
                h["buddy"] = False
        th = threading.Thread(target=one, daemon=True)
        th.start()
        threads.append(th)
    for th in threads:
        th.join(6)
    return True, hosts, ""

def discovery_state(found: dict, hosts: list) -> str:
    """'known' when the found host is already in the list (same gs_id; hosts without
    gs_id - the normal case for hosts added by hand - by the same IP), else 'ok'
    (Buddy answers) or 'nobuddy'."""
    for h in hosts or []:
        if not isinstance(h, dict):
            continue
        gid = h.get("gs_id")
        if gid:
            if gid == found.get("gs_id"):
                return "known"
        elif str(h.get("ip") or "").strip() == found.get("ip"):
            return "known"
    return "ok" if found.get("buddy") else "nobuddy"


# --- MoonDeck CLI release (nightly) -------------------------------------------------
CLI_RELEASE_API = "https://api.github.com/repos/MoonDeckTeam/moondeck/releases/tags/nightly"
CLI_TAG_API = "https://api.github.com/repos/MoonDeckTeam/moondeck/git/ref/tags/nightly"
CLI_RELEASE_PAGE = "https://github.com/MoonDeckTeam/moondeck/releases/tag/nightly"

def cli_asset_name(platform: str = sys.platform) -> str:
    """Release asset of the MoonDeck CLI for this OS."""
    return "moondeck-cli-win.exe" if platform == "win32" else "moondeck-cli-linux.bin"

def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def _github_json(url: str, timeout: float):
    """GET a GitHub API URL and return the decoded JSON body; raises on any problem."""
    req = urllib.request.Request(url, headers={
        "User-Agent": f"BuddyRemote/{APP_VERSION} (+https://github.com/deciderino/BuddyRemote)",
        "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout, context=cacerts.https_context()) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))

def _commit_short(value: str) -> str:
    """First 7 hex digits of a SHA, or '' if this is not a commit (e.g. a branch name)."""
    s = str(value or "").strip()
    if not all(ch in "0123456789abcdef" for ch in s.lower()) or len(s) < 7:
        return ""
    return s[:7]

def parse_cli_release(data: dict, asset: str | None = None, tag_commit: str = "") -> dict:
    """GitHub release JSON -> {'digest', 'commit', 'url', 'published'} (digest '' if
    the asset has none).

    On a moving tag such as "nightly", target_commitish is often the branch start
    (or a branch name), not the commit that was built. Prefer tag_commit (the SHA
    of refs/tags/nightly) when it is given."""
    asset = asset or cli_asset_name()
    digest = ""
    for a in data.get("assets", []) or []:
        if a.get("name") == asset:
            digest = str(a.get("digest") or "").split(":")[-1].strip().lower()
            break
    commit = _commit_short(tag_commit) or _commit_short(data.get("target_commitish") or "")
    url = str(data.get("html_url") or "")
    if not url.startswith("https://github.com/"):
        url = CLI_RELEASE_PAGE
    return {"digest": digest, "commit": commit, "url": url,
            "published": str(data.get("published_at") or "")}

def fetch_cli_tag_commit(timeout: float = 15) -> str:
    """Short SHA of refs/tags/nightly (the built commit), or '' if it cannot be read.
    Only lightweight tags (object type "commit") are used; an annotated tag would
    point at a tag object, not the commit."""
    try:
        data = _github_json(CLI_TAG_API, timeout)
    except Exception:
        return ""
    obj = data.get("object") if isinstance(data, dict) else None
    if not isinstance(obj, dict) or obj.get("type") != "commit":
        return ""
    return _commit_short(str(obj.get("sha") or ""))

def fetch_cli_release(timeout: float = 15) -> dict:
    """parse_cli_release() of the MoonDeck nightly release; raises on any problem.
    The displayed commit comes from the nightly tag itself when that lookup works;
    otherwise target_commitish is used as a fallback. The digest is unchanged."""
    data = _github_json(CLI_RELEASE_API, timeout)
    if not isinstance(data, dict):
        raise ValueError("unexpected release data")
    return parse_cli_release(data, tag_commit=fetch_cli_tag_commit(timeout))

def bundled_cli_digest() -> str:
    """SHA-256 of the bundled CLI (never the custom one): packaged from the version file
    (pinned at build time), else / as fallback hashed from the file."""
    info = bundled_cli_info() or {}
    d = str(info.get("sha256") or "").strip().lower()
    if PACKAGED and len(d) == 64:
        return d
    try:
        return sha256_file(CLI_BIN)
    except OSError:
        return d if len(d) == 64 else ""

def compare_cli_release(local_digest: str, rel: dict) -> dict:
    """{'ok', 'newer', 'commit', 'url'}: the nightly asset differs from the bundled CLI
    (nightly only moves forward, so 'different' means 'newer')."""
    remote = rel.get("digest", "")
    if not remote or not local_digest:
        return {"ok": False, "newer": False, "commit": rel.get("commit", ""), "url": rel.get("url", ""),
                "error": "no checksum" if not remote else "bundled CLI not found"}
    return {"ok": True, "newer": remote != local_digest.lower(), "commit": rel.get("commit", ""),
            "url": rel.get("url") or CLI_RELEASE_PAGE}

def check_cli_update(timeout: float = 10) -> dict:
    """Update check for the bundled MoonDeck CLI: reads the nightly release, downloads nothing."""
    return compare_cli_release(bundled_cli_digest(), fetch_cli_release(timeout))


def verify_existing_cli() -> tuple[bool, str]:
    """Re-check the already downloaded CLI against the current GitHub digest."""
    if not CLI_BIN.exists():
        return False, "CLI not found"
    try:
        expected = fetch_cli_release(15)["digest"]
        if not expected:
            return False, "No official checksum available"
        actual = sha256_file(CLI_BIN)
        if actual != expected:
            return False, f"Mismatch\nExpected: {expected[:16]}…\nGot: {actual[:16]}…"
        # Save result
        cfg = load_config()
        cfg["settings"]["cli_verified"] = True
        cfg["settings"]["cli_hash"] = actual
        cfg["settings"]["cli_verified_at"] = time.strftime("%Y-%m-%d %H:%M")
        save_config(cfg)
        return True, f"Verified\n{actual[:16]}…"
    except Exception as e:
        return False, str(e)

def download_cli(progress_cb=None) -> bool:
    """Download and verify the MoonDeck CLI binary. Returns True on success."""
    CLI_RELEASE = "nightly"
    ASSET = cli_asset_name()
    CLI_URL = f"https://github.com/MoonDeckTeam/moondeck/releases/download/{CLI_RELEASE}/{ASSET}"
    API_URL = f"https://api.github.com/repos/MoonDeckTeam/moondeck/releases/tags/{CLI_RELEASE}"
    SOURCE = "github.com/MoonDeckTeam/moondeck"

    CLI_DIR.mkdir(parents=True, exist_ok=True)
    dest = CLI_BIN                       # source mode: CLI_DIR / "moondeck-cli"

    def status(msg, pause=1.2):
        if progress_cb:
            progress_cb(msg)
        time.sleep(pause)

    try:
        status(f"Preparing MoonDeck CLI\nSource: {SOURCE}\nRelease: {CLI_RELEASE}")

        status("Fetching release information...")
        with urllib.request.urlopen(API_URL, timeout=15, context=cacerts.https_context()) as r:
            data = json.loads(r.read().decode())
        expected = ""
        for a in data.get("assets", []):
            if a.get("name") == ASSET:
                expected = a.get("digest", "").split(":")[-1]
                break

        if expected:
            status(f"Expected checksum:\n{expected[:16]}…")
        else:
            status("No official checksum available\n(download continues)")

        status(f"Downloading\n{ASSET}\nfrom {SOURCE}")
        with urllib.request.urlopen(CLI_URL, timeout=60, context=cacerts.https_context()) as r, \
                open(dest, "wb") as out:
            shutil.copyfileobj(r, out, 1 << 20)
        dest.chmod(0o755)

        if expected:
            status("Verifying checksum…")
            h = hashlib.sha256()
            with open(dest, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            actual = h.hexdigest()
            if actual != expected:
                dest.unlink(missing_ok=True)
                status("Checksum mismatch!\nDownload aborted.", pause=2.0)
                return False
            status(f"Checksum verified\n{actual[:16]}…", pause=1.5)
            # Persist verification result
            try:
                cfg = load_config()
                cfg["settings"]["cli_verified"] = True
                cfg["settings"]["cli_hash"] = actual
                cfg["settings"]["cli_verified_at"] = time.strftime("%Y-%m-%d %H:%M")
                save_config(cfg)
            except Exception:
                pass
        else:
            status("No checksum to verify\n(file saved)", pause=1.5)

        status("MoonDeck CLI ready.", pause=1.2)
        return True
    except Exception as e:
        logging.exception("CLI download failed")
        status(f"Download failed:\n{e}", pause=2.5)
        return False
