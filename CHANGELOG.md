# Changelog

All notable changes to BuddyRemote are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versions are plain numbers (`1.0`, `1.2`, `1.3`, `1.3.1`, `1.4`, `1.4.1`); there was no 1.1 release. Pre-releases carry a suffix (`1.4-preview5`, `1.5.0-beta1`, `1.5.0-rc1`).

## [Unreleased]

## [1.5.0-rc1] - 2026-12-03

Pre-release (release candidate). Everything from 1.5.0-beta1, plus the following.

### Changed

- **Boot tiles are normal grid tiles.** The bootpicker boot tiles no longer sit in an extra row below the card: they are part of the tile grid (new tiles go to the next free place as Medium). In edit mode they move, resize and hide like every other tile, and "Arrange" (Compact, Spacious, by usage) places them too; boot tiles count their own usage. They cannot be duplicated. Hiding a boot tile in edit mode and unticking it in the connection settings are the same switch. With the bootpicker switch off the boot tiles leave the grid and come back at the same place when it is switched on again. Stored in `aktionen` as `{"typ": "bootpicker_boot", "boot_id": ...}`; older versions keep such entries untouched and ignore them.
- **Flatter tray menu.** The "Hosts" level is gone: every host is a submenu directly in the tray menu, and with only one host its actions are in the tray menu itself under the host name. Hosts with bootpicker get a "Start into" section (a heading, not a submenu) with their visible boot targets in grid order; a click works like the tile, with the same confirmation.
- **Connection settings scroll.** The ⚙ dialog always sits in one scroll area capped at 90 % of the screen, and the buttons (Delete host, Save, Cancel) scroll with the contents, like the global settings. Switching bootpicker on or off resizes the dialog instead of growing past the screen.
- **Gear icon.** The ⚙ button on the cards is a bundled line icon (`icons/gear.svg`) instead of the ⚙ text glyph, which some UI fonts do not have. Same 48 px button.

### Added

- **Show / hide the bootpicker key.** An eye in the key field switches between dots and plain text.
- **"Pair again"** in the bootpicker section of the connection settings (only while the switch is on): runs the normal pairing with PIN for this host again, with the IP and port from the dialog. The host entry and the global client id stay the same; no second host is added.
- **OS pill.** For bootpicker hosts, while the PC is on, a second pill next to the IP shows the boot target BuddyRemote started last (`bootpicker_last_id`). Nothing is shown while the PC is off or before the first start. MoonDeck Buddy does not report the running OS, so the pill can be out of date if another system was picked at the PC itself.

### Fixed

- **Moving tiles with a controller.** After grabbing a tile with X, every D-pad step was computed from the layout at grab time, so each tile you passed jumped to the grabbed tile's original place and back on the next step, and a move over several cells swapped the far tile with the origin instead of shifting the tiles in between. Each step now starts from the previous one: the tile you pass slides into the cell you just left. Stepping back restores the layout, B still puts everything back as it was at grab time, X or A drops, and one drop is one undo step. Mouse and touch dragging are unchanged. The grab stays a press toggle (no holding).

## [1.5.0-beta1] - 2026-12-02

Pre-release. Contains everything from 1.4.1 plus the optional bootpicker integration.

### Added

- **bootpicker (optional, per host, off by default).** For PCs that boot through the [bootpicker](https://github.com/deciderino/bootpicker) stick: a new "Bootpicker" switch in the host's connection settings (⚙). Only when it is on: port (default 8765), key (required, the same value as `token=` on the stick) and "Query boot entries", which reads `GET /boots` while the PC sits in the bootpicker window and stores id and name of every entry in `config.json` (`bootpicker_enabled`, `bootpicker_port`, `bootpicker_key`, `bootpicker_entries`).
- **Boot tiles.** One tile per stored entry ("Start Windows Boot Manager"), in a row below the normal tiles; the name can be changed and tiles can be hidden in the connection settings. A click: PC off → the existing Wake action, OS running → the existing Restart action; then BuddyRemote asks `GET /health` about every 1.5 s, matches the entry (same id, else the same name) with `GET /boots` and sends `POST /boot`. If MoonDeck Buddy answers first, it stops with "Bootpicker missed, default OS is running"; after about 3 minutes it stops with an error. Wrong key (401), other HTTP errors and network errors are reported, the window never blocks. Progress is shown on the tile, in the status bar and in the log; the key is never logged.
- With the switch off (every existing host) nothing changes: no new fields, no tiles, no requests. Wake-on-LAN, shut down, restart, Steam, pairing and the MoonDeck CLI calls are unchanged; the bootpicker flow only calls the existing Wake / Restart actions.

### Known limits

- bootpicker currently resets its countdown on every `GET /health`, so its local fallback does not run while BuddyRemote polls (at most about 3 minutes). A later bootpicker version is planned to change that.

## [1.4.1] - 2026-12-02

### Changed

- **Bundled MoonDeck CLI updated** to the MoonDeck nightly of 2026-11-25 (commit `820b7de`, was `de3f5e4` from 2026-11-12; SHA-256 Linux `8da30635…`, Windows `7fd9657a…`). It speaks the same Buddy API (9), and the commands BuddyRemote uses (`host pair`, `host wake`, `host list --json`, `host scan --dry --json`, `host shutdown/restart/suspend/hibernate`, `steam launch`, `steam close`) have the same options and output. The MoonDeck changes since `de3f5e4` are in the Decky plugin (optional WOL prompt when a host is offline, status polling after relogin), not in the CLI commands. Power and wake behaviour in BuddyRemote is unchanged.

### Fixed

- **CLI update check showed the wrong commit.** The check still compared SHA-256 digests correctly, but the toast said e.g. "nightly e0e48be" (the branch start in `target_commitish`) instead of the commit that was actually built. BuddyRemote now reads the SHA of the `nightly` tag itself (`refs/tags/nightly`) for the label and for "already announced this build".

## [1.4] - 2026-11-15

### Highlights

- **Windows version.** BuddyRemote now also runs on Windows 10/11 x64 (a ZIP with a folder you unpack, MoonDeck CLI included). Linux works as before.
- **Find hosts automatically (optional).** "Add host" can search the local network for PCs running Sunshine or Apollo and check MoonDeck Buddy on them. Adding a host by hand works exactly as before.
- **Editing with a controller.** Two levels (cards, then the tiles of a card), button hints in the edit bar only while you use the controller, PlayStation glyphs for PlayStation pads.
- **Keyboard and Steam hardware.** "Move" and "Move card" in the tile menu make moving possible with the keyboard alone; a Steam Controller or Steam Deck in Steam's desktop layout is left to Steam (no double input).
- **Fits small screens.** Short reasons on greyed tiles, a window that can be made much narrower, a short status bar.
- **Smaller downloads** and a code cleanup without changes in behaviour.
- **New MoonDeck CLI.** Ships with the MoonDeck nightly of 2026-11-12. Same Buddy API (9); pairing, wake and shut down work as before.
- **Your setup is kept.** Just replace the AppImage; nothing changes for pairing, wake or shut down.

### Changed (1.4)

- **Bundled MoonDeck CLI updated** to the MoonDeck nightly of 2026-11-12 (commit `de3f5e4`, was `00f8c31` from 2026-10-20; SHA-256 Linux `347b4716…`, Windows `16999525…`). It speaks the same Buddy API (9), and the commands BuddyRemote uses (`host pair`, `host wake`, `host list --json`, `host scan --dry --json`, `host shutdown/restart/suspend/hibernate`, `steam launch`, `steam close`) have the same options and output. The MoonDeck changes since `00f8c31` are in the Decky plugin and its stream runner (setup command, clearer launch timeouts, flatpak helpers, dual-boot Buddy status), not in the CLI commands.
- **MoonDeck moved to github.com/MoonDeckTeam.** The links in the app, README and manual, the MoonDeck CLI update check and the CLI download when running from source now use the new address (the old one still redirects).
- README: Windows download and start.

### Changed (1.4-preview5)

- **Controller edit mode with two levels.** In edit mode the controller first moves between the host cards (level 1, the D-pad goes up/down from card to card). A opens the card's tiles (level 2): the D-pad moves a 3 px accent ring from tile to tile and the other cards are greyed. A selects the tile, a second A opens its menu (size, duplicate, hide/remove; D-pad chooses, A applies, B closes). X grabs the card (level 1) or the tile (level 2); the D-pad then moves it while the others make room, X releases it, B puts it back where it was. B goes back one level; B on the card level leaves edit mode. LB/RB still jump between rows (cards, edit bar, log). Undo/redo cover moves done with the controller. Mouse and touch work exactly as before.
- **Controller button hints in the edit bar.** While a controller is used in edit mode, the edit bar shows where you are ("Cards:", "Gaming-PC › Tiles:", "Move “Wake”:" …) and what the buttons do right now, e.g. "A Edit tiles · X Grab card · B Done · LB/RB Switch row"; unavailable actions are greyed. The glyphs follow the controller type reported by SDL: PlayStation pads show ✕ ○ □ and L1/R1, all others (Xbox, Steam Deck, Switch, unknown) A B X and LB/RB. The hints disappear at once when the mouse moves (more than 4 px), is clicked or scrolled, the screen is touched or a real key is pressed (keys Steam Input sends together with a controller button do not count); normal mode shows no hints. Replaces the single "Controller: …" hint line. All 8 languages.
- **Steam Controller and Steam Deck are left to Steam.** A real Valve controller (USB vendor 28de: Steam Controller, Steam Deck) no longer switches the app into controller mode. With Steam running in desktop mode Steam turns it into keyboard keys (A = Enter, B = Esc, X = Steam's on-screen keyboard), so the app now simply follows those keys: no controller hints, no double input. Steam's own virtual controller (games started by Steam: Game Mode, Steam Deck, "Add a non-Steam game") and all other controllers (Xbox, PlayStation, Switch, 8BitDo …) work exactly as before. The log names every controller with its vendor:product id (or "ignored" for Steam hardware). If SDL reports no ids, the controller counts as a normal one.
- **"Move" in the tile menu.** The tile menu opened with the keyboard or a controller (Enter or the menu key on the selected tile, the second A with a controller) now starts with "Move" and "Move card". They grab the tile or the whole card exactly like X: arrow keys / D-pad move it while the others make room, Enter / A (or X) drops it, Esc / B puts it back. Without a controller the edit bar says "Arrow keys: move · Enter: drop · Esc: cancel" while something is held; a mouse click or touch puts it back. So moving works with the keyboard alone, e.g. a Steam Controller in Steam's desktop layout. Enter on the already selected tile now opens this menu (Tab / Space still step through the tiles). Right click and long press show the menu without the two entries (mouse and touch simply drag). All 8 languages.
- **Note for an own MoonDeck CLI.** Options › Files shows "Not tested with BuddyRemote – use at your own risk." under a chosen own CLI, the confirmation after saving one repeats it, and the toast about a newer MoonDeck CLI adds "The new CLI has not been tested with BuddyRemote yet." The toast keeps its link to the release page; nothing is downloaded automatically. All 8 languages.

- **Smaller downloads.** The AppImage and the Windows ZIP no longer ship Qt parts BuddyRemote never uses: Qt's translations except `qtbase` for the 8 app languages, image-format plugins other than SVG and ICO, the eglfs/linuxfb/minimal/VNC/vkkhrdisplay platform plugins, the evdev/TUIO input plugins, the network-information plugins and the Qt TLS backends (HTTPS goes through Python's own SSL, not Qt). X11, Wayland and Windows platforms, the GTK3 and portal themes, input methods and the Windows style stay. AppImage 86.8 → 83.7 MB, Windows ZIP 44.6 → 41.6 MB. The app behaves exactly as before.
- Code: dead helpers and three unused language keys removed; the Buddy status check builds its SSL context once instead of on every check (same settings); module loggers instead of the root logger outside the CLI pairing/wake/shutdown code; a `ruff.toml` (imports, bugbear, logging, RET503) and the code is clean under it.

### Fixed (1.4-preview5)

- **Dragging a card to the last place.** While a card was dragged towards the end of the list, the gap that shows where it will land could open one place further down than the drop position, because its position was counted with the old gap still in the layout. The gap now opens exactly where the card will drop.

### Changed (1.4-preview4)

- **Shorter reasons on greyed tiles.** The tooltip of an unavailable tile now only names the reason, without the "Not available:" prefix: "PC is already on", "PC is off or not reachable", "Buddy not reachable", "Update Buddy on the host", "Update BuddyRemote", "Buddy version does not match" (all 8 languages). A PC that is off no longer shows "Buddy is not reachable" on its Shut down/Restart/… tiles. Which tiles are greyed is unchanged.
- **The window can be made narrower.** The minimum width now follows what is really shown: a card needs room for name, IP, ⚙ and the tiles it actually uses (empty tile columns no longer count); "▶ Steam running …" and the grey extras end in "…" instead of widening the card. The fixed lower limit went from 420 to 320 px (one card with one tile and a collapsed control bar: 363 px instead of 557 px). Normal and wide windows look exactly as before; edit mode keeps the full width.
- **Short status bar in narrow windows.** When the full texts do not fit, the status bar shows "2/2 online", "⟳ 30 s" and "CLI ✓" (custom CLI: "CLI ⚠"); the full text is in the tooltip. The switch depends only on the window width, so it never flips back and forth during a status update. Buttons stay 48 px.

### Fixed (1.4-preview4)

- Code: three unused exception variables (pyflakes warnings).

### Added (1.4-preview3)

- **Optional GameStream auto-discovery in "Add host".** A new section "Auto-detect (optional)" with a "Search for GameStream hosts" button looks for PCs running Sunshine or Apollo in the local network (the bundled MoonDeck CLI's `host scan --dry --json`, about 3 s, IPv4) and then checks MoonDeck Buddy on each one with the port from the Buddy port field. Each result is one 48 px row (touch and controller): Buddy answers, Buddy not reachable (greyed but still selectable) or already added (disabled and skipped by the controller). Tapping a row only fills in name and IP; the MAC still comes from pairing. Up to three results are shown at once, more scroll, so the dialog fits 1280×800. While searching the button is greyed and says "Searching …"; if nothing is found or the search fails, a toast says so. The search is only in "Add host", not in the ⚙ connection settings. The CLI runs with `--dry` on a throw-away config path and never touches your settings; no console window on Windows.
- **Discovery is purely optional.** Not every PC runs a stream host: adding a host by hand works exactly as before, and hosts without Sunshine/Apollo are never flagged or treated differently (cards, status, pairing, update check). A host picked from the search remembers the host id Sunshine reports as an optional `gs_id`, used only to show it as "already added" in a later search; hosts without it (the normal case) are matched by IP. Existing configs load unchanged. All texts in all 8 languages.

### Fixed (1.4-preview2)

- **Touch: moving tiles in edit mode.** Holding a tile no longer breaks off at the slightest finger wobble (the allowed movement during the hold went from 12 to 32 px, about 4 mm on the Steam Deck screen). The edit hint now says how it works: "Press and hold, then drag to move anything with ⠿ · tap to edit" (all 8 languages).
- **Controller: leaving the tile editor.** LB/RB jump to the previous/next row, so a controller reaches the other cards and the edit bar again (in dialogs LB/RB act as Shift+Tab/Tab). The D-pad keeps moving tiles. While a controller is in use the edit bar shows "Controller: LB/RB switch row/card · D-pad moves · B exits".
- **Controller: collapsed control bar.** After collapsing, focus moves to the grip, so the bar can be shown again with the controller (and the next press no longer lands on the first card's Wake). Expanding moves focus back to the first button.
- **Custom MoonDeck CLI: no false "Buddy needs update".** With a working custom CLI the Buddy API is no longer compared with the bundled CLI's API; only the custom CLI's own "needs update" counts, and the details no longer name the bundled API. A broken custom CLI still falls back to the bundled one, with its check.
- **Pairing: Cancel really cancels.** Cancel stops the MoonDeck CLI including the real CLI process behind its onefile launcher (Linux: SIGINT to the process group, so it aborts the pairing at Buddy; killed after 3 s if needed; Windows: the CLI and its child processes are terminated, Buddy ends the pending pairing with its own timeout). No "pairing failed" message, no late completion, no MAC lookup, the temporary CLI config is removed.
- **Pairing: no frozen window.** The Buddy check before pairing runs in the background; the window stays responsive while an unreachable host (e.g. 192.0.2.10, "Gaming PC") times out.

### Added (1.4-preview)

- **Windows preview (1.4-preview).** BuddyRemote runs on Windows 10/11 x64 as a ZIP with a folder you unpack (`BuddyRemote\BuddyRemote.exe`); the MoonDeck CLI (`moondeck-cli.exe`) is bundled. Settings live in `%APPDATA%\BuddyRemote`; "Start with the system" uses the per-user Run key; HTTPS checks use the Windows certificate store. The update check only offers releases that ship a Windows ZIP. Linux behaviour is unchanged.
- Build: `packaging/windows/build.py` (Windows Python, PyInstaller onedir) and `build-windows.sh` (the same under Wine on Linux).

## [1.3.1] - 2026-10-31

### Highlights

- **Bring your own MoonDeck CLI.** BuddyRemote still ships with its own CLI, but you can now pick a different one in Settings → Files. If it ever fails, BuddyRemote quietly falls back to the bundled one and tells you.
- **Updates at a glance.** Settings → Updates shows BuddyRemote and the MoonDeck CLI side by side, with one "Check now" button. A newer CLI is only announced, never downloaded.
- **Clear hint when Buddy doesn't match.** If MoonDeck Buddy on the host speaks a different version, the card turns orange and tells you which side to update. Only Start Steam is paused; wake and shut down keep working.
- **Leaner AppImage.** The CLI now runs straight from the AppImage instead of being copied to your settings folder.
- **Your setup is kept.** Just replace the AppImage; nothing changes for pairing, wake or shut down.


### Added

- **Use a custom MoonDeck CLI (Options → Files).** The bundled CLI stays the default. "Choose custom CLI …" checks the file right away (it must start and report a version); a file that does not start is rejected and nothing changes. "Back to the bundled CLI" switches back. If the custom CLI later fails to start or is gone, BuddyRemote falls back to the bundled one, shows an amber note with a **Settings** button and keeps your choice; the status bar then shows "Custom CLI ⚠". Works in the AppImage and from source.
- **Options → Updates shows BuddyRemote and the MoonDeck CLI side by side** (one below the other in a narrow window), with one "Check now" button, "Last checked" and the states "checking …" and "check failed". The CLI check is part of the existing update check: it compares the MoonDeck nightly with the bundled CLI and only shows a note with a **Release page** button – nothing is downloaded (a newer CLI comes with the next BuddyRemote update). The automatic note appears once per new nightly. If the app and the CLI are both newer, you get one combined note. With a custom CLI active the check still refers to the bundled CLI.
- **Buddy version mismatch warning.** BuddyRemote reads the Buddy API version (`/apiVersion`, expected: 9) and also recognises the CLI's "MoonDeck/Buddy needs update!". On a mismatch the host gets an orange dot, a hint line with "ⓘ Details" that says which side needs updating (Buddy on the host is older → update Buddy; Buddy is newer → update BuddyRemote), and only **Start Steam** is disabled (with a tooltip). Wake, shut down, restart, standby and hibernate keep working. No blinking, no pop-ups.

### Changed

- **AppImage: the MoonDeck CLI runs straight from the AppImage.** It is no longer copied to `~/.config/BuddyRemote/cli/`. Every AppImage therefore uses exactly the CLI it was built and checked with. The CLI starts in `~/.config/BuddyRemote/` and gets your own `LD_LIBRARY_PATH` back (like `ping` already did), not the AppImage's internal libraries. A `cli/` folder left there by 1.3 is no longer used; BuddyRemote leaves it alone and you can delete it.
- **Options → MoonDeck CLI** reads the version info only from the AppImage.
- **Default settings file.** The shipped first-start defaults are now `packaging/default-config.json`. Your own `config.json` (and `cli/`, `.attributed`, `.instance.lock`, the log and `window.ini`) is no longer part of the repository and is ignored by git. Running from source, `config.json` is created from the defaults on first start.
- **"Start minimized" is off by default** everywhere, also for a settings file without this option (it already was for new installs). Turn it on in Options if you want it.
- **Language "automatic"** is decided in one place for the start and the Options dialog (same behaviour as before).

### Removed

- Leftovers from the 1.3 development: the unused compact mode, the old status-update path, unused helpers and translation strings (`status`, `unknown`, `online`, `offline`, `error` in all eight languages), and the layout migration steps for draft-only layouts that were never released. Hosts from 1.2 still get a template; 1.3 layouts are kept as they are.
- Running from source: the old `cli/cli.py` fallback. The CLI binary from the first-start download is used, as before.

### Upgrading from source

- `config.json` is no longer tracked. If you changed it in your checkout, back it up before `git pull` (git refuses to overwrite it otherwise), then put it back.

## [1.3] - 2026-10-31

### Highlights

- **A whole new look.** Every PC is a clean card with big tiles. One status dot tells you at a glance: green = ready, orange = on but MoonDeck Buddy isn't answering, grey = off.
- **Make it yours.** Press ✎ and drag tiles where you want them. The other tiles make room. Resize, duplicate or hide tiles, reorder your PCs, and undo any step. Or just pick a template: Standard, Minimal, Server or Gaming.
- **As slim as you like.** Collapse the toolbar and the log, hide IP addresses and the Steam status, and BuddyRemote fits in a tiny window.
- **You see what happens.** A tile says "Waking …" until the PC is up, then a short toast confirms it.
- **Works on more Linux systems.** The update check in the AppImage now works on Fedora, Bazzite, openSUSE and others.
- **Eight languages.** Spanish, French, Italian, Czech, Japanese and Korean join German and English.
- **Your setup is kept.** Hosts and pairings from 1.2 are migrated automatically.


### Added

- **Tiles per host.** Each host card is a 4-column grid of tiles: online status, Wake, Shut down, Restart, Standby, Hibernate and Steam start/close. Tiles come in four fixed sizes: small 1×1, medium 2×1, wide 4×1 and large 2×2. New positions are checked for collisions.
- **Edit mode in the main window.** "Edit" in the toolbar (Ctrl+E) or a touch long press (~350 ms) on a tile switches all cards into edit mode. The ✎ button in the toolbar turns into a coloured "✓ Done" (the only Done button; Esc also leaves), a hint bar with undo/redo appears, and the status bar says "Edit mode active". Tiles are dragged directly on the cards. A click selects a tile, the arrow keys move it, and a blocked move is reported. A slim edit toolbar (size, duplicate, hide, show hidden, template, layout ▾ incl. auto-arrange) is only visible in edit mode. Every change is saved at once.
- **Templates:** Standard, Minimal, Server (without Steam) and Gaming. You can pick one when adding a host or apply it later. Templates hide tiles; they never delete them.
- **Undo** after deleting a host, via a button in the toast (8 s).
- **Drag and drop** in edit mode: tiles snap to the grid cells, other tiles make room with a short animation (160 ms, OutBack) and a placeholder shows the target. A ghost follows the pointer and the target cells light up in the accent colour, or red if the drop is not possible; an invalid drop springs back. Touch: press and hold (~350 ms), drag, release. Esc cancels a running drag. The arrow keys are the alternative to dragging.
- **Right-click menu** on a tile in edit mode: size, duplicate, hide. Everything in it is also reachable without right click, through the edit toolbar.
- **Duplicates:** an action can be on a card up to 3 extra times. "Remove" deletes a duplicate and hides an original tile.
- **Undo/redo for the layout** (Ctrl+Z, Ctrl+Y / Ctrl+Shift+Z and 48 × 48 px buttons in the hint bar): move, resize, show/hide, template, layout, auto-arrange, duplicate, remove. The history covers one edit session; "Done" ends it.
- **Layouts "Compact" and "Spacious"** (sizes and arrangement; which tiles are visible stays up to the template) and **auto-arrange by usage** per host (falls back to the default order without usage data).
- **Calm status in the card header.** One dot next to the name: green = ready, orange (#fb8c00, light theme #f57c00) = PC on but MoonDeck Buddy not answering, grey = off. The tooltip on the dot and the name shows ping, Buddy port and the time of the last check. Only in the problem state a line "Buddy not answering · ⓘ Details" appears; "▶ Steam running" is only shown while Steam runs. Automatic status checks (`auto_status`) work as before.
- **Reorder cards by drag and drop** in edit mode: grab a card by its header or an empty area (touch: hold ~350 ms), a ghost follows, an insertion line shows the target, the card slides into place and the order is saved. Ctrl+↑/↓ moves the focused card. Undo/redo covers it.
- **Resizable log.** The log is separated by a splitter with a 14 px touch-friendly handle instead of a fixed 150 px height. The height is saved in `window.ini` (`log_height`); double-click on the handle resets it. Works at every window size.
- **Collapsible main toolbar.** The toolbar shows icon-only 48 px buttons ＋ ⟳ ✎ ☰; the tooltips give label and shortcut. ⌃ at the right collapses it with a short slide animation into a slim full-width grip ⌄ that expands it again. The state is saved (`toolbar_collapsed`). Shortcuts (Ctrl+N, F5, Ctrl+E, …) work while collapsed, and edit mode expands the bar automatically (and collapses it again afterwards).
- **"App controls" group in edit mode:** the toolbar buttons can be resized (small = icon, medium = icon + label), reordered by drag or Ctrl+←/→ and undone/redone. They cannot be hidden or removed (the app would become unusable): this is shown disabled in the right-click menu and the edit bar, and Delete shows a toast.
- **Third-party licenses viewer** in Settings (Qt, PyQt6, ICU, SDL2, MoonDeck CLI …); About shows the version and the MoonDeck thanks with a link.
- **Languages:** Spanish, French, Italian, Czech, Japanese and Korean in addition to German and English (machine translations, review by native speakers pending). The language list in Settings shows each language by its own name.

- **Edit mode, concept 2.** Everything that can be moved (tiles, cards, the app-control icons including "✓ Done") has the same ⠿ grip and a calm lifted look (shadow, no animation). What cannot be edited in edit mode (IP, log, status bar, the collapse arrow) is dimmed to 40 %. Section labels "App controls · drag to arrange" and "Tiles · drag to arrange". While dragging, only valid drop areas light up: a tile shows its slots ("drop here" / "original place"), a toolbar icon opens a gap with a marker, a card opens a gap with an insertion line. The hint text follows the state (idle, tile selected, dragging a tile / icon / card). The card grip has a tooltip.
- **"Show IP address"** switch in Settings (global). When off, the IP is only in the tooltip of the status dot.
- **"Show 'Steam running'"** switch in Settings (global) for "▶ Steam running" in the card header.
- **"📂 Open data folder"** in Settings opens the folder with config.json, the log, window.ini and cli/ in the system file manager (QDesktopServices, platform neutral). The path is shown next to it and can be selected; if opening fails, the dialog itself says so below the button ("⚠ Could not open the data folder" with the hint to copy the path) and the path turns red, so nothing is hidden behind the dialog.
- **Empty start:** without hosts, a large "＋ Add first host" tile in the middle of the window.
- **Action feedback in the tile:** after a click the tile says e.g. "Waking …" until the status changes (at most 90 s; without automatic status checks until the action returns), then a toast "{Host}: {Action} sent". Failures end the feedback at once and show an error toast.

### Changed

- **Card buttons:** ✎ became ⚙ and opens the connection settings only (name, IP, MAC, Buddy port, delete). The tile preview and arrow buttons are gone from the dialog. The ↑ ↓ buttons for the host order are gone (cards are reordered by drag and drop, see Added), so ⚙ is the only button on the card; its glyph is larger, the button stays 48 × 48 px. The settings button in the toolbar is now ☰. Adding a host still lets you choose a template.
- **Status tiles hidden by migration.** Existing layouts are migrated once (`layout_rev` 2): the online and Steam status tiles are hidden, the remaining tiles keep their positions, and a status row that becomes empty is removed. The online status tile stays available as an optional tile ("Show hidden"); the Steam status tile was removed later (see below). Templates no longer contain them visibly.
- **Deleting a host** moved from the ✕ on the card into the ⚙ dialog ("Delete host…"). It asks for confirmation with a red button, and Cancel is the default.
- The config gets an `aktionen` list per host. 1.2 configs are migrated automatically to the Standard template. No automatic backup copy is written any more. Tile types BuddyRemote doesn't know are kept unchanged; tile entries that are no object at all (hand-edited config) are dropped on load.
- **Edit hint wraps** instead of being cut off at narrow widths.
- **Wake is no longer highlighted when the PC answers.** It is greyed out with the reason "PC is already on" as tooltip; highlighted only when the PC is off.
- **Fewer tooltips.** Kept: toolbar, ⚙, status dot/name, undo/redo, Done, log, licenses and the reasons on disabled buttons. Removed: action tiles, ⓘ Details, check time, edit-bar tool buttons, drag hints and the edit hint. The "duplicate limit reached" note is now a toast.
- **Removed the automatic config backup** (`config.1.2-backup.json`); the 1.2 migration itself is unchanged.
- The two-line compact mode of the card was removed; the grid replaces it.
- The status bar shows only the state: Ready, Action running …, Editing.
- Info messages appear as toasts; dialogs are only used for confirmations.
- All remaining hard-coded UI texts (CLI checksum rows, pairing wait dialog, theme names) are translated.
- The config gets `nutzung` (usage counts) per host, and tiles can carry a `dup` index. The host entry also gets `layout_rev`. 1.2 ignores all three, so going back to 1.2 drops duplicates and usage counts.

- **Steam status tile removed** (not optional any more). Existing layouts lose it on load (`REMOVED_TYPES`); rows that become empty only because of that are removed. "▶ Steam running" in the card header replaces it.
- **Log grip** sits directly on the top edge of the log and is only there while the log is open; "▸ Log (Ctrl+L)" is on the left of the same 48 px row.
- **Settings in sections:** Display / Behaviour / Updates / Files.
- **Consistent wording** in all 8 languages: "Edit" throughout (status bar "Editing"), "Delete" only for permanent things, "Hide" for tiles, "Wake" everywhere, short "Buddy", one success pattern "{Host}: {Action} sent", template "Custom", typographic quotes, unified state texts ("Checking …", "Action running …"). Unused language keys were removed (each checked by grep).

### Fixed

- **Layouts with gaps are saved exactly.** Before, completely empty rows (between tiles or above them) were packed away when saving, so tiles moved up after OK or a restart. Positions are now saved as arranged. On the card, empty rows keep the height of one tile, and the template name only matches when the positions match exactly.
- **Light theme: dropdowns, context menus and tooltips are readable.** With a dark Plasma colour scheme, combo box entries were dark on dark, because popups used the desktop palette. The app now sets a full palette (all roles, including disabled) and explicit popup, menu and tooltip styles for both themes. Hover and selection in combo popups are highlighted, and disabled entries are greyed out.
- **Update check in the AppImage on Fedora, Bazzite, openSUSE and others:** fixes the certificate error "unable to get local issuer certificate". The bundled OpenSSL only searched Debian paths. The system CA store is now found explicitly:
  - `SSL_CERT_FILE` / `SSL_CERT_DIR` first.
  - Then `/etc/pki/tls/certs/ca-bundle.crt`, `/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem`, `/etc/ssl/certs/ca-certificates.crt`, `/etc/ssl/cert.pem`, `/etc/ssl/ca-bundle.pem`, `/var/lib/ca-certificates/ca-bundle.pem`.
  - Then hashed certificate directories.

  Verification always stays on and no CA list is bundled. The same applies to the CLI checksum check. MoonDeck Buddy's self-signed connection is unchanged.
- The update check failure toast is shorter and clearer ("No connection or certificate problem"), or says that no system certificate store was found. The cause and the CA store in use are written to the log.
- **"✓ Done" keeps its accent colour** after it is moved in the app controls (the "selected" style no longer overrides it).
- Entering edit mode no longer briefly creates a stray top-level window (IP pill), which took the focus away from the main window and its shortcuts.
- Esc now cancels a toolbar-icon or card drag even while the dragged button holds the mouse grab.
- The edit-mode hint ("… · Esc cancels") stays readable while dragging; the drop-focus dimming no longer covers it.
- When the cards are rebuilt (for example on leaving edit mode), the old cards disappear at once instead of staying painted until the next event-loop turn. The dragged card's ghost is also less transparent, so its labels no longer mix with the card below.
- **Hand-edited or damaged config.json no longer crashes the app:** tile entries that are no object are dropped, hosts that are no object are dropped, hosts without a usable `id` get a new one (saved, so it stays stable), and `status_interval` is read as a whole number of seconds within 10–300 (otherwise 30). Connection data (IP, MAC, Buddy port, pairing) is not touched.
- **"Start minimized" no longer hides the window** when there is no host yet (the empty start with "＋ Add first host" is always shown) or when the desktop has no system tray (the window could not be brought back).
- **Changing "Show IP address" or "Show 'Steam running'" while an action runs** keeps the tile feedback ("Waking …", busy state, error line) instead of resetting it when the cards are rebuilt.
- **Settings: the "Open data folder" error is shown in the dialog** instead of a toast that was hidden behind the modal dialog.
- **Settings: the checkboxes have a 48 px touch target** (were 42 px).
- **The card grip in edit mode is painted** like the tile and toolbar grips instead of the "⠿" font glyph (looks the same on every platform and font).

## [1.2] - 2026-10-29

### Added

- **Live host status.** Each host is checked in its own thread. BuddyRemote pings the PC (ICMP, system `ping`) and queries the MoonDeck Buddy API at the same time. If Buddy answers, it also asks the MoonDeck CLI for the Steam status (`steam status`).
  - Every host card shows three chips: **PC** (online / online (Ping) / offline), **Buddy** (reachable / not reachable) and **Steam** (Big Picture / running / off), plus the time of the last check.
  - "(Ping)" plus a red hint appears when the PC answers ping but MoonDeck Buddy doesn't.
  - The check interval can be set from 10 to 300 s (default 30 s).
  - Hosts are checked again 3 s and 15 s after an action, and after adding or editing a host.
- **Hibernate** action (`host hibernate`), in the host card and the tray menu. It asks for confirmation first, if confirmations are on.
- **Steam start / close** on the host (`steam launch` / `steam close client`). It is one toggle button whose label follows the Steam status. Closing asks for confirmation, because running games are closed too.
- **Update check.** On startup, BuddyRemote asks the GitHub releases API (`releases/latest`, 5 s timeout) whether a newer version exists. If so, a blue notice with **Download** (opens the release page in the browser) and ✕ appears in the bottom right for about 30 s. Nothing is downloaded or installed automatically.
  - Options adds "Check for updates at startup" (on by default), "Check for updates now" and "Last checked: … – up to date / X available / failed".
  - The automatic check fails silently. A manual check reports its result.
- **Language setting.** German and English, or "auto" (follows the system locale), selectable in Options. A complete German translation is included (`lang/de.json`). Qt's own dialog buttons (Yes/No, Cancel) are translated as well.
- **Version display.** The app version is shown in About and Options.
- **Gamepad support** through SDL2, so Steam doesn't need to be running. The D-pad / left stick moves, A selects, B goes back. It only works while a BuddyRemote window is active. Requires the optional `PySDL2` and `pysdl2-dll` packages when running from source.
- **Keyboard navigation.** Arrow keys, Tab, Enter and Escape work throughout the main window and dialogs. There is a visible focus ring that hides while the mouse is used, and shortcuts F5 (refresh), Ctrl+N (add host), Ctrl+, (options) and Ctrl+L (log).
- **Dialog fields with navigation vs. edit mode.** A/Enter starts editing, Enter accepts, Escape reverts. Clicking or typing edits directly.
- **Toast notifications** (green = success, red = error) with a tray balloon when the window is hidden. Every message is also written to the log and the status bar.
- **Toolbar and status bar.** The status bar shows the last message, the host count / online count, the auto-refresh interval and the CLI state. The log is collapsible.
- The window's size (and its position on X11) is remembered in `window.ini`. A restored window is kept on screen.

### Changed

- **Host cards redesigned for touch screens.** Each card has three lines:
  - status dot, name, IP, then ↑ ↓ ✎ and a separate ✕ (remove) button;
  - the status chips;
  - a **Power** group (wake, shut down, restart, standby, hibernate) and a **Steam** group.
- All touch targets are at least 48 × 48 px, with more spacing between them.
- All buttons stay visible. Buttons that can't be used right now are greyed out, skipped by keyboard/gamepad navigation, and their tooltip says why:
  - **Wake** only works while the PC is offline;
  - **power and Steam actions** only work while MoonDeck Buddy is reachable;
  - before the first check, or with automatic status checks off, every button stays enabled.
- In narrow windows, the group labels move above their buttons. The minimum window size is computed from the real layout.
- The tray icon is "online" when MoonDeck Buddy is reachable on at least one host.
- Confirmations for destructive actions (shut down, restart, standby, hibernate, close Steam, remove host) default to **No**, which is safer with a gamepad or the Enter key.
- Success and error messages name the action (e.g. "hibernate sent", or "hibernate failed" with a hint to enable hibernation on the PC) instead of a generic "Done".
- A second start of BuddyRemote brings the running window to the front (QLockFile + local socket) instead of only refusing to start.
- `config.json` defaults to `"language": "auto"`. An old `"en"` that was never chosen in Options also counts as "auto".
- README updated:
  - new features;
  - how to allow ping on Windows hosts (firewall rule "File and Printer Sharing (Echo Request - ICMPv4-In)");
  - enabling hibernation on the host;
  - window position on Wayland.

### Fixed

- Wake reported its success message based on the host name rather than the action. Action results are now matched by host id and action.
- An invalid Buddy port in the host dialog crashed the app. It is now validated (1–65535) with an inline error.
- The single-instance check could delete another running instance's lock file or check a reused PID (`os.kill`). It now uses an atomic QLockFile.
- The language setting in `config.json` had no effect, and the UI was always English.
- A status line could push the status bar labels out of the window.

### Removed

- The status check no longer treats "TCP connection to the Buddy port succeeded" as online. It now checks ICMP ping plus the Buddy API (see Added).
- Purely informational pop-ups ("Done", "Wake signal sent", "Checksum verified", …) were replaced by non-blocking toasts. Confirmations, the pairing PIN dialog, About and the attribution notice are still dialogs.
- In the AppImage only: the "CLI checksum" display, the "Verify checksum" button and the automatic MoonDeck CLI download, because the AppImage ships a pinned CLI. Running from source still downloads and verifies the CLI as before.

### Packaging

- **New Linux AppImage** (`BuddyRemote-x86_64.AppImage`), built with `packaging/linux/build-appimage.sh` (PyInstaller onedir + appimagetool):
  - **Contents.** Bundles Python, PyQt6/Qt 6 (xcb and wayland platform plugins), libSDL2 for gamepads, and the MoonDeck CLI (nightly, commit 00f8c31). The CLI's SHA-256 is checked at build time.
  - **Version file.** The build writes `bundled/moondeck-cli.version` (version, commit, sha256). Options shows "MoonDeck CLI: bundled (nightly, commit 00f8c31)". When a newer AppImage brings a different CLI, the user copy is replaced.
  - **Requirements.** Needs glibc 2.34 or newer (e.g. Ubuntu 22.04, Debian 12, Fedora 35, Bazzite / SteamOS).
  - **Settings location.** Settings, CLI copy and logs live in `~/.config/BuddyRemote/` (or `$XDG_CONFIG_HOME/BuddyRemote/`).
  - **Licences.** Licence texts for MoonDeck CLI (GPL-3.0), PyQt6, Qt, SDL2, PySDL2, Python and the bundled xcb-util libraries are included under `usr/share/licenses/BuddyRemote/`.
  - **Ping.** The system `ping` is started with the original `LD_LIBRARY_PATH`, so it doesn't load the bundled libraries.
- `requirements.txt`: optional `PySDL2` and `pysdl2-dll` for gamepad support.
- `.gitignore`: build output (`build/`, `dist/`, `AppDir/`) and `window.ini`.

## [1.0]

- First release: a Linux GUI for MoonDeck Buddy with wake, shut down, restart and suspend, pairing with automatic MAC detection, multiple hosts, a tray icon, an automatic MoonDeck CLI download with checksum verification, and optional logging.

[Unreleased]: https://github.com/deciderino/BuddyRemote/compare/1.5.0-beta1...HEAD
[1.5.0-beta1]: https://github.com/deciderino/BuddyRemote/compare/1.4.1...1.5.0-beta1
[1.4.1]: https://github.com/deciderino/BuddyRemote/compare/1.4...1.4.1
[1.4]: https://github.com/deciderino/BuddyRemote/compare/1.3.1...1.4
[1.3.1]: https://github.com/deciderino/BuddyRemote/compare/1.3...1.3.1
[1.3]: https://github.com/deciderino/BuddyRemote/compare/1.2...1.3
[1.2]: https://github.com/deciderino/BuddyRemote/compare/1.0...1.2
[1.0]: https://github.com/deciderino/BuddyRemote/releases/tag/1.0
