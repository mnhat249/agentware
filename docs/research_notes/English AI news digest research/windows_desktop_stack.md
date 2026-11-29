# Python stack for a single-user Windows 10/11 background desktop app (widget + tray + toasts), late 2026

Research date: 2026-11-29. Package versions and release dates come from the live PyPI JSON API (`https://pypi.org/pypi/<name>/json`), queried on that date. "UNVERIFIED" marks claims from prior knowledge that I could not confirm against a source in this session.

Snapshot of current versions (PyPI, 2026-11-29):

| Package | Latest | Released | Python | License (PyPI metadata) |
|---|---|---|---|---|
| pywebview | 6.2.1 | 2026-04-15 | >=3.8 | BSD-3-Clause |
| PySide6 | 6.12.0 | 2026-10-08 | >=3.10,<3.16 | LGPL-3.0-only OR GPL-2.0/3.0 |
| PyQt6 | 6.12.1 | 2026-11-14 | >=3.10 | (GPL/commercial; not in metadata) |
| customtkinter | 6.0.0 | 2026-06-24 | >=3.7 | CC0 |
| flet | 1.1.4 | 2026-11-26 | >=3.10 | (not in metadata) |
| pystray | 0.19.5 | 2023-09-17 | n/a | LGPLv3 |
| Windows-Toasts | 1.4.0 | 2026-11-23 | >=3.11 | (Apache-2.0 on GitHub, UNVERIFIED) |
| win11toast | 0.36.3 | 2026-01-17 | n/a | MIT |
| winotify | 1.1.0 | 2022-02-07 | n/a | MIT |
| desktop-notifier | 6.2.0 | 2025-08-08 | >=3.9 | (MIT, UNVERIFIED) |
| keyring | 25.7.0 | 2025-11-16 | >=3.9 | (MIT, UNVERIFIED) |
| darkdetect | 0.8.0 | 2022-12-16 | >=3.6 | BSD-3-Clause |
| pywin32 | 312 | 2026-06-04 | >=3.9 | PSF |
| APScheduler | 3.11.3 | 2026-06-28 | >=3.8 | MIT |
| pyinstaller | 6.22.3 | 2026-09-12 | >=3.8,<3.16 | GPLv2+ with bootloader exception |
| Nuitka | 4.4 | 2026-11-26 | n/a | "GNU Affero GPL v3" per PyPI metadata (see Packaging) |
| briefcase | 0.4.7 | 2026-10-27 | >=3.11 | (BSD-3, UNVERIFIED) |

Source for the whole table: the PyPI JSON API, e.g. [pywebview](https://pypi.org/pypi/pywebview/json), [PySide6](https://pypi.org/pypi/PySide6/json), [Windows-Toasts](https://pypi.org/pypi/Windows-Toasts/json), [pystray](https://pypi.org/pypi/pystray/json), [keyring](https://pypi.org/pypi/keyring/json), [darkdetect](https://pypi.org/pypi/darkdetect/json), [pyinstaller](https://pypi.org/pypi/pyinstaller/json), [Nuitka](https://pypi.org/pypi/Nuitka/json), [APScheduler](https://pypi.org/pypi/APScheduler/json).

Python version: the overlap of PySide6 6.12 (<3.16), Windows-Toasts 1.4 (>=3.11) and PyInstaller 6.22 (<3.16) is **Python 3.11-3.15**. Python 3.12 or 3.13 is the safe target for packaging.

---

## 1. UI toolkit for the widget: pywebview vs PySide6/PyQt6 vs Tkinter/CustomTkinter vs Flet

### Takeaway
There are two strong options. **PySide6 6.12** is the most self-contained: one event loop with tray, always-on-top, frameless and dark mode built in, and an LGPL license. **pywebview 6.2.1** gives an HTML/CSS card UI and a much smaller bundle, but you have to add a tray library, it relies on the Edge WebView2 runtime, and its built-in single-instance support and several Windows fixes are only in the unreleased 7.0 branch. Tkinter/CustomTkinter is light but poor for a modern card list. Flet is not recommended for a tray widget (see Gaps).

### Cited Findings
**pywebview**
- `create_window` supports `frameless=True`, `on_top=True` and `easy_drag`, which lets you drag a frameless window from any point. HTML elements with the CSS class `pywebview-drag-region` act as drag handles. — [pywebview 6.0 API docs (Debian mirror)](https://sources.debian.org/src/python-pywebview/6.0%2Bdfsg-1/docs/guide/api.md)
- You can toggle `on_top` at runtime (`window.on_top = False`). The official `on_top.py` example does this. — [pywebview examples/on_top.py](https://sources.debian.org/src/python-pywebview/6.1%2Bdfsg-1/examples/on_top.py)
- 6.0 added state management and network events, with breaking API changes. — [pywebview 6 blog post](https://sources.debian.org/src/python-pywebview/6.0%2Bdfsg-1/docs/blog/pywebview6.md)
- 6.2 (2026-04-13): WinForms window icon support. Theme detection switched to the `AppsUseLightTheme` registry key. DPI-aware `Screen` objects and multi-monitor position-scaling fixes. Fallback to CoreCLR when .NET Framework is missing. WebView2 SDK 1.0.3856.49. 6.2.1 (2026-04-15) fixes screen-scale reporting. — [pywebview CHANGELOG](https://raw.githubusercontent.com/r0x0r/pywebview/master/docs/CHANGELOG.md)
- 5.x: "Winforms Dark mode support with automatic theme changing (#1595)". — [pywebview CHANGELOG](https://raw.githubusercontent.com/r0x0r/pywebview/master/docs/CHANGELOG.md)
- **Unreleased (7.0, on master) as of Nov 2026, not on PyPI:**
  - New `webview.start(single_instance=...)`: a second launch hands its command line to the running instance, which shows its window. `webview.has_running_instance()` reports whether one is running.
  - Async JS API functions.
  - A WinUI 3 backend.
  - Frameless windows keep the native resize frame. On Windows 10 a thin native border stays visible.
  - Fixed: `set_on_top()` deadlocking when called from a non-GUI thread such as a JS API function (#1831).
  - Fixed: transparent windows on WinForms (#1887).
  - Breaking: Python >=3.10; MSHTML and CEF removed, so WebView2 is required; the JS API is limited to `ALLOWED_ORIGINS`; `ALLOW_FILE_URLS` is off by default; drag regions only move frameless windows.
  - [pywebview CHANGELOG "Unreleased"](https://raw.githubusercontent.com/r0x0r/pywebview/master/docs/CHANGELOG.md)
- pywebview raises `WebViewException('pywebview must be run on a main thread.')` if you start it from a non-main thread. The FAQ says the GUI loop must run on the main thread. — [pywebview FAQ](https://sources.debian.org/src/python-pywebview/6.1%2Bdfsg-1/docs/guide/faq.md); [webview/__init__.py](https://sources.debian.org/data/main/p/python-pywebview/6.1%2Bdfsg-1/webview/__init__.py)

**PySide6 / Qt**
- Qt 6.5 added `QStyleHints.colorScheme` (Light/Dark/Unknown) and the `colorSchemeChanged` signal. — [Qt blog: Dark mode on Windows 11 with Qt 6.5](https://www.qt.io/blog/dark-mode-on-windows-11-with-qt-6.5)
- Current PySide6 docs list `colorScheme()`, `setColorScheme()`, `unsetColorScheme()` and the `colorSchemeChanged()` signal. `setColorScheme()` overrides the scheme for the current application only. — [PySide6 QStyleHints docs](https://doc.qt.io/qtforpython-6/PySide6/QtGui/QStyleHints.html)
- On Windows, dark mode is not applied with the old native (UxTheme-based) `windowsvista` style, because that style ignores the palette. The usual fix is the Fusion style. Windows 11's newer default style is reported to work with dark mode. — [Qt blog](https://www.qt.io/blog/dark-mode-on-windows-11-with-qt-6.5); [Qt forum](https://forum.qt.io/post/833559); [Qt interest list 2023](https://lists.qt-project.org/pipermail/interest/2023-June/039127.html)
- A bug report says `colorSchemeChanged` did not fire on theme change. It was closed as invalid, so the status is unclear. — [QTBUG-124490](https://bugreports.qt.io/browse/QTBUG-124490)
- PySide6 is licensed "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0". PyQt6 is GPL/commercial (UNVERIFIED from metadata, which is empty). — [PySide6 PyPI JSON](https://pypi.org/pypi/PySide6/json)

**Tkinter / CustomTkinter, Flet**
- customtkinter 6.0.0 was released 2026-06-24 under CC0. Flet 1.1.4 was released 2026-11-26. — [PyPI JSON](https://pypi.org/pypi/customtkinter/json), [PyPI JSON](https://pypi.org/pypi/flet/json)

### Inferences
- **Card list with pagination and filters.** This is easiest in pywebview: plain HTML/CSS/JS, or a tiny framework such as Alpine/Preact loaded from local files, calling Python through `window.pywebview.api`. In Qt, use `QListView` with a model and a custom delegate, or `QScrollArea` with card widgets. That means more code but native performance. Tk/CustomTkinter has no virtualized list. A scrolling frame of many card frames becomes slow and looks dated (UNVERIFIED, experience-based).
- **Bundle size, startup and RAM (all UNVERIFIED estimates, not measured here):**
  - pywebview + PyInstaller one-folder: about 15-40 MB, plus the WebView2 runtime the OS already has. Startup takes about 1-2 s. RAM is about 80-150 MB including msedgewebview2 processes.
  - PySide6 with only QtCore/QtGui/QtWidgets: about 40-80 MB after excluding unused Qt modules. Startup takes about 0.5-1.5 s. RAM is about 50-90 MB.
  - Tkinter: about 10-20 MB.
  - QtWebEngine would add more than 100 MB, so avoid it.
- **WebView2 dependency.** WebView2 Evergreen ships with Windows 11 and is installed on most Windows 10 machines through Edge updates (UNVERIFIED). Since 6.1, pywebview can bundle a fixed runtime with `webview.settings['WEBVIEW2_RUNTIME_PATH']` ([CHANGELOG](https://raw.githubusercontent.com/r0x0r/pywebview/master/docs/CHANGELOG.md)).
- **pywebview also needs pythonnet/.NET** for the WinForms backend. The 6.2 CoreCLR fallback reduces "netfx not found" failures.
- **Qt widget window flags.** `Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.Tool`. `Qt.Tool` keeps the widget off the taskbar (UNVERIFIED but standard Qt behaviour). Combine with `setAttribute(Qt.WA_TranslucentBackground)` for rounded cards. Close-to-tray: override `closeEvent` to `event.ignore(); self.hide()`, and call `app.setQuitOnLastWindowClosed(False)`.
- **LGPL compliance.** For PySide6 in a free app, dynamic linking (PyInstaller one-folder keeps the Qt DLLs separate) plus a license notice is generally enough (UNVERIFIED legal interpretation).

### Gaps
- I found no measured, current (2026) benchmark comparing bundle size, RAM or startup across these toolkits. The figures above are estimates.
- I did not research Flet's tray, always-on-top, frameless or multi-window support in 1.x. Flet runs a Flutter client process, so tray and toast integration would still need separate libraries (UNVERIFIED).
- I did not confirm whether QTBUG-124490 (colorSchemeChanged not firing) still affects Qt 6.12 on Windows 10.

---

## 2. Tray: pystray vs QSystemTrayIcon, and threading

### Takeaway
With Qt, use **QSystemTrayIcon**: it shares the Qt event loop, so there are no threading issues. With pywebview, use **pystray 0.19.5** in a daemon thread (`run_detached`/`run` off the main thread is documented as safe on Windows only) and keep `webview.start()` on the main thread. Be aware that pystray has had no release since 2023-09 and exit handling is fiddly.

### Cited Findings
- `pystray.Icon.run()` blocks. It "must be performed from the main thread" for macOS, but "If you only target Windows, calling run() from a thread other than the main thread is safe." To integrate with other frameworks, use `run_detached()`. `MenuItem(default=True)` sets the default (left-click) action. Check `Icon.HAS_DEFAULT` at runtime. — [pystray usage docs](https://pystray.readthedocs.io/en/latest/usage.html)
- pywebview ships an official `pystray_icon.py` example that uses `multiprocessing` with a queue. The FAQ recommends multiprocessing when your logic must run on the main thread. — [pywebview example](https://sources.debian.org/src/python-pywebview/6.1%2Bdfsg-1/examples/pystray_icon.py); [pywebview FAQ](https://sources.debian.org/src/python-pywebview/6.1%2Bdfsg-1/docs/guide/faq.md)
- Users report `Thread(target=icon.run, daemon=True)` plus `webview.start()` on the main thread working, but the process did not exit cleanly. — [pywebview discussion #1366](https://github.com/r0x0r/pywebview/discussions/1366)
- An older issue reported the threaded approach failing on Windows 10 only. The maintainer suspected an incompatibility between pywebview and pystray rather than threading. WinForms icon handling was later fixed "to make pywebview compatible with pystray. #720", and an earlier "pystray compatibility" fix (#486) exists. — [pywebview #720](https://github.com/r0x0r/pywebview/issues/720); [pywebview CHANGELOG](https://raw.githubusercontent.com/r0x0r/pywebview/master/docs/CHANGELOG.md)
- pystray's last release was 0.19.5 on 2023-09-17. — [PyPI JSON](https://pypi.org/pypi/pystray/json)
- In pywebview, calling `set_on_top()` from a non-GUI thread (for example a JS API call, or by extension a pystray callback thread) could deadlock on WinForms. The fix is only in unreleased master. — [pywebview CHANGELOG](https://raw.githubusercontent.com/r0x0r/pywebview/master/docs/CHANGELOG.md)

### Inferences
- **pywebview + pystray pattern.** Create the window with `hidden=True` or close-to-tray. Subscribe to `window.events.closing` and return `False` after calling `window.hide()` (UNVERIFIED API detail; check the pywebview events docs). pystray menu callbacks run on the pystray thread, so they should only call thread-safe pywebview methods such as `window.show()`, `window.hide()` and `evaluate_js()`, or post to a queue. Quit: `icon.stop()`, then `window.destroy()`.
- **Qt pattern.** Build a `QSystemTrayIcon` with a `QMenu` (Show / Run now / Pause / Quit), connect `activated` to show on left click, and call `app.setQuitOnLastWindowClosed(False)`. Background jobs on worker threads must reach the GUI through signals, never by touching widgets directly.
- **Balloons are not toasts.** Qt's `QSystemTrayIcon.showMessage` gives only basic notifications without action buttons (UNVERIFIED for Qt 6.12). Use a toast library for "Mark read"/"Save" buttons in either stack.

### Gaps
- I could not confirm whether the pystray + pywebview Windows 10 incompatibility in #720 is fully resolved in 6.2.1.
- I found no maintained fork of pystray worth recommending.

---

## 3. Toasts with action buttons and callbacks (AUMID for unpackaged apps)

### Takeaway
**Windows-Toasts 1.4.0** (released 2026-11-23) is the best fit. It has buttons, text and selection inputs, an `on_activated` callback with `arguments`/`inputs`, and a new **activator** (`register_hkey_aumid --activator`) so clicks work after the toast moves to Action Center, and even after the app exits. It needs Python >=3.11, pywinrt 4, and a **custom AUMID** that you register in HKCU. win11toast is a simpler alternative with in-process callbacks. desktop-notifier is async-only and does not let you set the app identity on Windows. winotify is unmaintained and launch-URL only.

### Cited Findings
- **Windows-Toasts usage.** Use `InteractableWindowsToaster` and `Toast`, add buttons with `ToastButton('Mark read', 'action=read')` via `AddAction`, and read `ToastActivatedEventArgs.arguments` / `.inputs` in `on_activated`. — [Windows-Toasts docs: Interactable toasts](https://windows-toasts.readthedocs.io/en/stable/interactable.html)
  - Without a custom AUMID it uses Command Prompt's AUMID, so the toast shows the cmd icon and name.
  - You need a custom AUMID for activation to fire after the toast moves to Action Center.
  - Callbacks only run while the process is running.
  - You must set `on_activated` before `show_toast()`.
- **Windows-Toasts 1.4.0** (2026-11-23):
  - Drops Python 3.9/3.10, supports 3.13-3.15, requires pywinrt 4 or later.
  - Adds **Activators**: clicks on toasts from earlier runs and on background buttons are delivered, and Windows can start the script when a toast is clicked after it exits (`register_hkey_aumid --activator`, `launched_by_toast()`, `unregister_hkey()` / `--remove`).
  - Adds `ToastButton.background` (handled without foregrounding anything; needs an activator), `ToastButton.pending_update`, `ToastHeader`, and `tag`/`group` in event args.
  - [Windows-Toasts GitHub releases](https://github.com/DatGuy1/Windows-Toasts/releases)
- Windows-Toasts ships a `register_hkey_aumid` CLI for registering a custom AUMID. — [Windows-Toasts Custom AUMIDs](https://windows-toasts.readthedocs.io/en/latest/_sources/custom_aumid.rst.txt)
- **Microsoft guidance for unpackaged apps:** set up an AUMID to send toasts. The AUMID should be at most 129 characters. A stub CLSID on a shortcut only supports protocol activation, because it breaks other activation types; full foreground/background activation needs a COM activator. — [MS Learn: Send a local toast from other types of unpackaged apps](https://learn.microsoft.com/en-us/windows/apps/design/shell/tiles-and-notifications/send-local-toast-other-apps) (page returned 404 when fetched on 2026-11-29; content taken from the search snippet); [MS Learn: Activating toast notifications from desktop apps](https://learn.microsoft.com/en-us/windows/uwp/design/shell/tiles-and-notifications/toast-desktop-apps)
- **win11toast 0.36.3** (2026-01-17, MIT): `toast(..., on_click=callable_or_url)`, `buttons=['Approve','Dismiss']`, `input='reply'`, `selection=[...]`, and `toast_async` for asyncio. The callback receives `{'arguments': ..., 'user_input': {...}}`. — [win11toast README](https://github.com/GitHub30/win11toast); [PyPI JSON](https://pypi.org/pypi/win11toast/json)
- **winotify 1.1.0** (last release 2022-02-07): up to 5 buttons, but each one launches a URL or path (`add_actions(label=..., launch=...)`). The README claims "use function as a callback when clicking the notification". — [winotify README](https://github.com/versa-syahptr/winotify); [PyPI JSON](https://pypi.org/pypi/winotify/json)
- **desktop-notifier 6.2.0** (2025-08-08) on Windows uses pywinrt. It supports buttons (up to 5), a reply field, `on_clicked`, `on_dismissed`, sound and image attachments. `timeout` is not supported. `app_name` and `app_icon` are **not settable on Windows** because the calling app determines them. The API is async and callbacks need a running event loop. — [desktop-notifier platform support](https://desktop-notifier.readthedocs.io/en/latest/background/platform_support.html); [desktop-notifier README](https://github.com/samschott/desktop-notifier)

### Inferences
- **Recommended flow.**
  1. On first run or during install, register an AUMID such as `Agentware.NewsDigest` with a display name and icon. With 1.4 you can also register an activator that points at the packaged exe. Do this with `register_hkey_aumid` or the library's Python API.
  2. Create `InteractableWindowsToaster('News Digest', notifierAUMID='Agentware.NewsDigest')`.
  3. Use button arguments like `action=read&id=123`.
  4. In `on_activated`, marshal back to the GUI thread: a Qt signal or `QMetaObject.invokeMethod` for Qt, a queue for pywebview.
- **Callback threading.** Windows-Toasts callbacks come from WinRT, not the GUI thread (UNVERIFIED; the docs do not cover threading). Never touch widgets directly from a callback.
- **Uninstall.** Call `unregister_hkey()` so no stale AUMID/activator registry entries are left behind.
- **Python version.** Pin Python 3.11-3.13 to satisfy Windows-Toasts 1.4.0 (>=3.11) and pywinrt 4 wheels.

### Gaps
- I did not verify that `register_hkey_aumid --activator` works with a PyInstaller-frozen exe (no source found). Test it.
- I did not check Windows 10 versus Windows 11 differences in button rendering or Action Center persistence.
- The Microsoft "unpackaged apps" page returned 404, so I could not re-read its exact current wording.

---

## 4. Detecting Windows light/dark theme and changes

### Takeaway
Read `HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize\AppsUseLightTheme` (0 = dark). pywebview 6.2 switched to this key. In Qt, use `styleHints().colorScheme()` and `colorSchemeChanged` with the Fusion style. darkdetect 0.8.0 works but has not been released since 2022.

### Cited Findings
- pywebview 6.2: "Improved theme detection using AppsUseLightTheme registry key instead of SystemUsesLightTheme" (#1760). `SystemUsesLightTheme` is the taskbar/Start setting, `AppsUseLightTheme` is the app setting. — [pywebview CHANGELOG](https://raw.githubusercontent.com/r0x0r/pywebview/master/docs/CHANGELOG.md)
- darkdetect API: `theme()`, `isDark()`, `isLight()`, and `listener(callback)`, run in a daemon thread in the README example. The macOS listener needs an extra; Windows listener specifics are not documented in the README. Latest version 0.8.0 (2022-12-16). — [darkdetect README](https://github.com/albertosottile/darkdetect); [PyPI JSON](https://pypi.org/pypi/darkdetect/json)
- Qt `colorScheme` / `colorSchemeChanged` / `setColorScheme` (see section 1). — [PySide6 QStyleHints](https://doc.qt.io/qtforpython-6/PySide6/QtGui/QStyleHints.html)

### Inferences
- **pywebview.** In HTML, prefer CSS `@media (prefers-color-scheme: dark)`. WebView2 follows the OS app theme (UNVERIFIED for WebView2 inside pywebview). Then only the native frame needs handling, and pywebview already does that. For explicit control, read the registry with `winreg` and poll every few seconds, or use darkdetect's listener thread.
- **Event-driven change detection** without polling would need `RegNotifyChangeKeyValue` or the `WM_SETTINGCHANGE` "ImmersiveColorSet" message (UNVERIFIED that darkdetect uses this on Windows).

### Gaps
- I did not confirm darkdetect's Windows listener implementation.

---

## 5. Autostart and single-instance

### Takeaway
For a per-user app, write a value under **HKCU\Software\Microsoft\Windows\CurrentVersion\Run** (no admin needed, easy to toggle from a settings checkbox). For single-instance, use a **named mutex** (`win32event.CreateMutex` + `GetLastError() == ERROR_ALREADY_EXISTS`) plus an IPC channel to tell the first instance to show itself. In Qt, use `QLocalServer`/`QLocalSocket`. In pywebview, the native `single_instance=` exists only in unreleased 7.0.

### Cited Findings
- pywebview master (unreleased): `webview.start(single_instance=...)` hands the second launch's command line to the running instance, which shows its window and fires `webview.events.started`. `webview.has_running_instance()` reports whether another instance is running. — [pywebview CHANGELOG "Unreleased"](https://raw.githubusercontent.com/r0x0r/pywebview/master/docs/CHANGELOG.md)
- pywin32 312 (2026-06-04) provides `win32event`, `win32api` and `win32cred`. — [PyPI JSON](https://pypi.org/pypi/pywin32/json)
- `tendo` (singleton helper) was last released 0.3.0 on 2022-10-09. — [PyPI JSON](https://pypi.org/pypi/tendo/json)

### Inferences (all UNVERIFIED, prior knowledge, no source fetched this session)
- **Run key:** `winreg.SetValueEx(key, "NewsDigest", 0, REG_SZ, f'"{sys.executable}" --minimized')`. Quote the path because the project path contains spaces. Users can disable the entry in Task Manager > Startup apps, and Windows then records that in `...\Explorer\StartupApproved\Run`. Respect it rather than re-enabling.
- **Startup folder shortcut** (`shell:startup`): visible to users, but needs a .lnk. pywin32's `win32com.client` can create one. If you create a Start-menu shortcut anyway (for AUMID and toasts), the installer can also put one in the Startup folder.
- **Task Scheduler** "At log on" task: supports a delay and "run only on AC power", but is overkill and more fragile to set up from Python. Only use it if you need a delayed start.
- **Single-instance mutex:** `h = win32event.CreateMutex(None, False, "Local\\Agentware.NewsDigest")`, then check `win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS`. Use the `Local\` prefix for per-session scope.
- **Signal the running instance** in one of these ways:
  - Listen on a localhost TCP socket bound to 127.0.0.1. Write the port to `%LOCALAPPDATA%\<app>\instance.port` and have the second instance send `SHOW\n`.
  - Use a named pipe.
  - Use `FindWindow` + `SetForegroundWindow`. Windows foreground-lock rules often only flash the taskbar, so call `AllowSetForegroundWindow` from the second process first.
- **Qt:** a `QLocalServer` named after the app. If `QLocalSocket.connectToServer` succeeds, send "show" and exit. Otherwise `listen()`. Call `QLocalServer.removeServer(name)` before listening to clean up stale servers after a crash.

### Gaps
- I did not fetch Microsoft docs on Run-key or StartupApproved semantics or on foreground-lock rules in this session.

---

## 6. Secrets: keyring with Windows Credential Manager

### Takeaway
**keyring 25.7.0** uses `WinVaultKeyring` (pywin32 `win32cred`, generic credentials). It stores passwords as **UTF-16**, so the 2560-byte `CRED_MAX_CREDENTIAL_BLOB_SIZE` means about **1280 characters** per secret. That is fine for API keys, but too small for OAuth token blobs. In frozen apps, set the backend explicitly, because entry-point discovery can fail.

### Cited Findings
- `CredentialBlobSize` "cannot be larger than CRED_MAX_CREDENTIAL_BLOB_SIZE (5*512) bytes". A generic `TargetName` can be up to 32767 characters, `UserName` up to 513 and `Comment` up to 256. `CRED_PERSIST_ENTERPRISE` roams with roaming profiles, `CRED_PERSIST_LOCAL_MACHINE` stays on this computer. — [MS Learn: CREDENTIAL structure](https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentiala)
- The keyring Windows backend (`WinVaultKeyring`) writes the blob in UTF-16 and reads UTF-16, falling back to UTF-8 with a warning. The default persistence is `CRED_PERSIST_ENTERPRISE`, which you can override with the `persist` property. If a second username is saved under the same service, the existing one moves to a compound target name. — [keyring/backends/Windows.py](https://raw.githubusercontent.com/jaraco/keyring/main/keyring/backends/Windows.py)
- Other keyring ports enforce the same 2560-byte cap, and Rust's keyring counts UTF-16 bytes. A common workaround is chunking, or storing an encryption key in the vault and the data in a file. — [zalando/go-keyring](https://www.github.com/zalando/go-keyring/blob/master/keyring_windows.go); [Rust keyring windows.rs](https://docs.rs/crate/keyring/2.3.3/source/src/windows.rs); [r-lib keyring notes](https://rdrr.io/cran/keyring/f/inst/development-notes.md)
- keyring discovers backends through entry points. You can force a backend with the `default-keyring` config, `keyring.set_keyring()`, or the `PYTHON_KEYRING_BACKEND` env var. The Windows backend's security notes say "No analysis has been performed." — [keyring README](https://github.com/jaraco/keyring)

### Inferences
- **In a packaged app**, call `keyring.set_keyring(keyring.backends.Windows.WinVaultKeyring())` explicitly at startup. PyInstaller one-file/one-folder may not carry the entry-point metadata (UNVERIFIED; PyInstaller has a keyring hook, so check that `keyring.get_keyring()` reports WinVaultKeyring in the frozen build).
- **Persistence:** set `persist = 'local machine'` if you do not want keys roaming to other domain machines.
- **Naming:** use `service="Agentware.NewsDigest"` with `username=<provider name>`, one credential per API key.

### Gaps
- I did not confirm what exception keyring raises above 2560 bytes (probably `pywintypes.error` from `CredWrite`).

---

## 7. Scheduling inside the app (APScheduler vs a simple loop; sleep/wake)

### Takeaway
Use **APScheduler 3.11.3** (stable, MIT) with a `BackgroundScheduler` (or `AsyncIOScheduler`), an `IntervalTrigger`, and `coalesce=True`, `max_instances=1`, `misfire_grace_time`. Avoid APScheduler 4.x, which is still pre-release. For a single fetch every N minutes, a hand-written loop based on wall-clock comparison is just as good.

### Cited Findings
- The APScheduler 4.0 series is still labelled pre-release ("do NOT use this release in production"). The newest alpha seen is 4.0.0a6. — [APScheduler docs version history](https://apscheduler.readthedocs.io/en/master/versionhistory.html); [newreleases 4.0.0a6](https://newreleases.io/project/pypi/APScheduler/release/4.0.0a6)
- The latest stable release on PyPI is 3.11.3 (2026-06-28). PyPI's "latest" pointer is 3.x, so 4.0 is not final. — [PyPI JSON](https://pypi.org/pypi/APScheduler/json)

### Inferences (UNVERIFIED design advice)
- **Sleep/wake.** `time.sleep(N)` and monotonic timers do not advance predictably across Windows sleep. Store `next_run_at` as wall-clock UTC in SQLite, and wake every 30-60 s to check `now >= next_run_at`. After resume this fires one coalesced catch-up run, not a burst.
- **"Run now"** sets `next_run_at = now`, or calls `scheduler.get_job(id).modify(next_run_time=datetime.now())`. **"Pause"** calls `scheduler.pause_job()` or sets a flag.
- **Network after resume.** Add a short delay or retry with backoff, because Wi-Fi often isn't up for several seconds after resume.
- **Event-driven resume detection** would need `WM_POWERBROADCAST`/`PBT_APMRESUMEAUTOMATIC` on a hidden window. The polling approach avoids that.

### Gaps
- I found no source on APScheduler 3.x misfire behaviour specifically across Windows sleep.

---

## 8. Packaging and storage

### Takeaway
Ship a **PyInstaller 6.22.3 one-folder** build (`--windowed`, no UPX), wrapped in a free per-user installer such as Inno Setup (UNVERIFIED tool choice). Also publish a zip of the folder and a `pip install -r requirements.txt && python -m app` path for judges. One-file starts slower, leaves temp folders behind after crashes, and draws more antivirus flags. Nuitka 4.4 is an option, but check its license metadata. Briefcase 0.4.7 can produce an MSI but adds a toolchain.

### Cited Findings
- **PyInstaller one-file** unpacks to a temp folder on every launch, so it is "a little slower to start than a one-folder app". Each running copy gets its own temp folder. If the app is killed the folder can remain, so users "will lose disk space". "Do not give administrator privileges to a one-file executable on Windows." The docs recommend making the app work as one-folder first. — [PyInstaller: What PyInstaller does / operating mode](https://pyinstaller.org/en/stable/operating-mode.html)
- **Antivirus false positives** on PyInstaller exes are a long-running problem.
  - Maintainers advise reporting them to AV vendors. Microsoft has a submission portal.
  - A checksum change "appeases McAfee and inconsistently fixes MS Defender".
  - UPX-compressed binaries trigger ML-based Defender detections.
  - Rebuilding the bootloader is a community workaround and is not guaranteed.
  - [discuss.python.org thread](https://discuss.python.org/t/pyinstaller-false-positive/43171); [PyInstaller #5579](https://github-redirect.dependabot.com/pyinstaller/pyinstaller/issues/5579); [microsoft/apm #487 (UPX)](https://github.com/microsoft/apm/issues/487); [MS Q&A](https://learn.microsoft.com/en-us/answers/questions/4078397/where-executables-created-by-pyinstaller-are-being)
- A blog claims switching to Nuitka avoided false positives. This is a single anecdote. — [dev.to post](https://dev.to/weisshufer/from-pyinstaller-to-nuitka-convert-python-to-exe-without-false-positives-19jf)
- Current versions: PyInstaller 6.22.3 (2026-09-12, Python <3.16), Nuitka 4.4 (2026-11-26), Briefcase 0.4.7 (2026-10-27, Python >=3.11). Nuitka's PyPI license metadata reads "GNU Affero General Public License v3". This conflicts with my prior knowledge that Nuitka is Apache-2.0 (UNVERIFIED; check the repository LICENSE before choosing it). — [PyPI JSON](https://pypi.org/pypi/Nuitka/json), [PyPI JSON](https://pypi.org/pypi/pyinstaller/json), [PyPI JSON](https://pypi.org/pypi/briefcase/json)
- pywebview can bundle a fixed WebView2 runtime via `WEBVIEW2_RUNTIME_PATH`. That makes the bundle much larger but removes the runtime dependency. — [pywebview CHANGELOG 6.1](https://raw.githubusercontent.com/r0x0r/pywebview/master/docs/CHANGELOG.md)

### Inferences (UNVERIFIED)
- **SmartScreen.** Unsigned exes show the "Windows protected your PC" prompt. A free option is to tell users to click "More info > Run anyway". Code signing costs money, so it is out of scope for a free project. Mention this in the README.
- **PySide6 bundle size.** Exclude unused modules (`--exclude-module PySide6.QtWebEngineCore`, Qt3D, QtQuick if unused) and remove unused `Qt6*.dll` / translations to cut size a lot.
- **Toasts in the installed build.** AUMID and activator registration should point at the installed exe path. Register at first run so the zip and pip paths also work.
- **Local storage:** `%LOCALAPPDATA%\Agentware\NewsDigest\app.db`, using `os.environ['LOCALAPPDATA']` or `platformdirs`. Run `PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA busy_timeout=5000;`. Use one connection per thread, or one writer thread with a queue. WAL creates `-wal`/`-shm` side files, so keep the DB off network or OneDrive-synced folders. Also store logs and the instance port file under LOCALAPPDATA, never next to the exe in Program Files.

### Gaps
- I took no measured PyInstaller startup times or sizes for PySide6 or pywebview builds in 2026.
- I did not verify Briefcase's Windows tray/toast compatibility.
- I did not confirm the Nuitka license.

### Inferences: overall stack recommendation (synthesis across all sections, for the report writer)

**Option A (recommended for robustness): PySide6 6.12 + Windows-Toasts 1.4 + keyring 25.7 + APScheduler 3.11 + PyInstaller 6.22 one-folder, on Python 3.12/3.13.**
- One Qt event loop runs everything: `QSystemTrayIcon`, a frameless `WindowStaysOnTopHint|Tool` widget, `colorSchemeChanged` with the Fusion style, and `QLocalServer` single-instance.
- Toasts with "Mark read"/"Save" buttons come from Windows-Toasts with a registered custom AUMID and activator. Route callbacks back to the GUI thread through Qt signals.
- License: LGPL.
- Downsides: a larger bundle, and the card UI must be built with Qt widgets or delegates.

**Option B (HTML UI, smaller bundle): pywebview 6.2.1 (WinForms + WebView2) + pystray 0.19.5 in a daemon thread + Windows-Toasts 1.4 + darkdetect/registry + a pywin32 mutex and local socket for single-instance.**
- The card list with filters and pagination is easiest here.
- Watch for these gotchas:
  - pywebview must own the main thread.
  - pystray is unmaintained and exiting is awkward.
  - `set_on_top` from a non-GUI thread can deadlock in 6.2.1 (fixed only on master).
  - The native `single_instance` support is unreleased.
  - It depends on WebView2 and .NET (pythonnet).
  - The 7.0 security changes (`ALLOWED_ORIGINS`, `ALLOW_FILE_URLS`) will break naive `file://` UIs when you upgrade. Serve the UI through pywebview's built-in HTTP server (`http_server=True`) to stay compatible.

**Not recommended:** Tkinter/CustomTkinter (dated card UI, no tray of its own), Flet (an extra Flutter process, and tray and toasts still need separate libraries; not researched in depth), winotify (stale, no in-process button callbacks), APScheduler 4.x (still pre-release), PyInstaller one-file with UPX (slower startup, more AV flags).
