# GlassOS Studio

## 3.0 beta • Original Explorer

Open Glass engine. The main controls now target the Windows Explorer extension. Glass Files remains optional. The preview locally samples the primary Windows picture wallpaper (not every monitor or live wallpaper). A fallback illustration appears when no usable file is available. No wallpaper is uploaded.

1. Turn on Windows transparency. Use **Get Explorer extension** to prepare the verified publisher package. Preparing does not activate it.
2. If not yet installed, follow the publisher's setup in a matching test VM first. Keep the extension folder in a permanent location. Run the publisher's register.cmd as administrator only if you trust it. Open a fresh Explorer window and use **Check setup**. Registration is detected via CLSID InprocServer32 values. A registered DLL is not proof of successful rendering.
3. **Apply to Windows Explorer** writes the chosen material to the registered, matching extension. **Follow wallpaper tint** adjusts tint for the selected material based on picture brightness while GlassOS runs, polling every five seconds. Reopen Explorer to load changes. Live blur shows whatever is behind the window. Tint does not change background content. Use writable config locations for sync. Protected folders may require manually copying the exported INI.
4. Stop sync or choose **Restore config** to recover the saved INI. This does not remove the extension. Use the publisher's uninstall.cmd as administrator for removal. If Explorer crashes, hold Esc while opening Explorer per the publisher. No forced shell restarts.

Windows 11 build 26300.10253 remains experimental. There is no universal third-party application glass support.

## 2.1 beta • Glass Files

Select **Open Glass Files** or launch the packaged app with `--files`. This standalone folder browser uses translucent Qt surfaces and requests Windows acrylic for its own window. If the compositor ignores the request you may see clear transparency without blur. Adjust Tint to keep text legible. Browse actual folders, filter names, open items, copy paths and open locations in Explorer. No system Explorer, Start menu or desktop context menu replacement. The older provider controls below remain optional. For source installs run `python -m pip install -r requirements-build.txt` first. Qt for Python (PySide6 Essentials) is used under LGPLv3, see https://www.qt.io/licensing/open-source-lgpl-obligations and https://download.qt.io/official_releases/QtForPython/ for upstream sources.


**One Windows 11 appearance control center.** Version 3 includes an optional provider bridge for background-only Explorer materials and a separately supervised transparent/blurred taskbar, alongside native personalization and recovery. The core runs offline; initial optional provider downloads require internet.

> **Version 3.0.0-beta.1.** Target machine: Windows 11 26H2, build 26300.10253 (x64 provider only). This exact build has not been live-tested. Earlier builds in the 26300 series have reported Explorer and taskbar styling regressions. Native personalization remains available; external shell changes are experimental and explicitly opt-in.
>
> ExplorerBlurMica 2.1.0 and TranslucentTB 2026.4 are independent publisher products, not GlassOS-authored engines. They are not redistributed or automatically installed in the GlassOS EXE. The dashboard prepares a digest-verified publisher package and controls permitted configurations. Explorer registration/removal is a publisher-guided, manual step; no DLL injection or shell registration is performed by GlassOS itself.

## Background glass (v2)

1. Start in a Windows 11 VM matching your build, with a snapshot. Use **Theme Studio** to enable Windows transparency.
2. In **Glass engine**, choose Explorer **clear-blur**, Acrylic, Mica, or Mica Alt. Use **Get Explorer extension** to download the pinned publisher release and generate config.ini. The selected provider archive must match the SHA-256 and size in the official GitHub release metadata. Missing digest, failed verification or unsupported build blocks the operation.
3. Read the [ExplorerBlurMica publisher instructions](https://github.com/Maplespe/ExplorerBlurMica#how-to-use). Only if you accept the build-specific risk, register it using the publisher's setup instructions in your test VM. The manager does not register the DLL or forcibly restart Explorer. Reopen Explorer to check the actual material. Use **Apply to Windows Explorer** to select the installed, hash-matching DLL and configure its adjacent INI where write access exists. If the folder is protected, Export INI and use Windows Explorer's normal permission prompt to copy it; back up the existing config first.
4. For taskbar glass, choose Clear, Blur or Acrylic and use **Enable taskbar glass**. The app downloads and verifies TranslucentTB 2026.4 from its publisher, launches the portable helper on explicit approval, and opens no other application interface intentionally besides the helper's normal tray behavior. The helper may require upstream runtime dependencies. **Restore taskbar** requests a graceful close; if the helper does not exit, use its tray menu's Exit. The app does not kill explorer.exe. If a prior helper is already running, exit it before starting a new session.
5. Return to the native baseline with **Recovery & tools**. Remove the separate Explorer extension using its publisher's uninstall instructions if you activated it. Restoring native settings or closing GlassOS cannot undo the publisher's separate COM registration.

For 26300.10253, test each individual effect before daily use. Do not disable Defender, SmartScreen, shell crash detection, UAC, or High Contrast to force compatibility. Windows Start, notification center and context menu remain native-only until build-specific integrations have been validated.

### Provider provenance

- [ExplorerBlurMica 2.1.0](https://github.com/Maplespe/ExplorerBlurMica/releases/tag/2.1.0) by Maplespe. The publisher does not release its full current source; GlassOS does not redistribute or claim authorship of its binary.
- [TranslucentTB 2026.4](https://github.com/TranslucentTB/TranslucentTB/releases/tag/2026.4) by TranslucentTB contributors. Official portable artifact only; attribution and source remain with publisher.
- [Taskbar configuration schema](https://translucenttb.github.io/config/).
- Build references: [Explorer 26300 styling report](https://github.com/ramensoftware/windhawk-mods/issues/7097), [Taskbar styler 26300 crash report](https://github.com/ramensoftware/windhawk-mods/issues/6407), [Explorer provider visual bug on 26300](https://github.com/Maplespe/ExplorerBlurMica/issues/298). These do not establish failure or success on 26300.10253, but are a reason to test carefully.

## Quick start (source edition)

1. Use Windows 11 (build 22000 or later). Start in a test VM or non-critical account.
2. Install Python 3.11+ from [python.org](https://www.python.org/downloads/windows/) if not already installed. Keep the Tcl/Tk option enabled.
3. Extract the entire project. Double-click `Launch-GlassOS.cmd` (normal user, **not** administrator).
4. Choose a preset, customize the options, and select **Apply theme to Windows**. Open a fresh Explorer window or sign out/in if native colors have not refreshed.
5. Open Windows Terminal and choose **GlassOS • PowerShell** from its profile list. The profile is isolated; existing profiles and settings.json are not rewritten.
6. Under **Recovery & tools**, choose **Restore original settings** before uninstalling or removing the app.

For a standalone portable EXE, run `Build-Windows.cmd` on Windows with Python installed, or use the Windows CI artifact after a successful GitHub Actions run. The Windows build is intentionally not claimed to have been produced or verified until CI or a local Windows build succeeds. No Python is needed by the packaged EXE; the build needs PyInstaller and Pillow (for the illustrative material preview).

## Feature matrix

| Feature | Implementation | Limit |
|---|---|---|
| Dark/light apps and shell | Per-user personalization registry DWORDs | Native Windows support; refresh may need sign-out |
| Windows transparency | Native transparency preference | Start/taskbar/notification/context menu effects are controlled by Windows |
| Title bar tint | Per-user DWM color preference and accent | DWM/app support varies; some applications ignore it |
| Explorer transparency | Verified optional ExplorerBlurMica preparation/config; legacy selected-window opacity remains separate | Background-only mode needs publisher registration and actual build testing |
| Taskbar glass | Verified optional TranslucentTB portable process and configuration | Exact build / upstream runtime dependency testing pending |
| Acrylic Terminal | Separate local Windows Terminal fragment | Requires Windows Terminal; reopen and select the new profile |
| Theme library | Six presets plus validated JSON import/export | No remote themes or executable import |
| Recovery | Baseline + transactional journal + Explorer session recovery | Restore original values only; not a Windows restore point |
| Lock screen / wallpaper | Open native Windows settings | No arbitrary modification of system files |
| Portable offline app | Standard library tkinter/ctypes, packaged via PyInstaller | No subscription or third-party customization app |

**Not implemented:** an independently authored Explorer background-only rendering engine, arbitrary shell control styling, floating taskbar geometry, custom Start menu layout, system-wide blur radius, shell-wide animations, self-authored DLL injection, or unsigned drivers. Explorer background materials rely on the separately configured publisher component; the manager is not a replacement for that engine.

## Architecture

```
Tkinter desktop dashboard  (glassos/ui.py)
       |
Validated Theme model      (glassos/core.py)
       |
Transactional Engine -- baseline.json + pending.json
       |
WindowsBackend / ExplorerOpacity  (glassos/windows.py)
       |                |                 |
HKCU theme values   Terminal fragment   Selected Explorer HWND
```

Persistent settings remain after exiting; temporary Explorer effects are restored on exit. No telemetry or background service. The optional portable taskbar helper runs only when started; the initial provider archive downloads need network access. Explorer's separately installed publisher component requires its own administrator consent. Backups are saved under `%LOCALAPPDATA%\GlassOS Studio` and intentionally survive removing the launcher.

## Safety & recovery

- Before first apply the app saves only the five targeted DWORD values and its one Terminal fragment. Missing values are preserved as missing.
- If an apply fails, the immediately prior state is restored. If rollback also fails, the journal is retained for a manual recovery attempt.
- If the application is interrupted, recover before applying another theme.
- File Explorer effects are restricted to ordinary Explorer windows, with process identity checks. The minimum opacity is 70%. Existing layered windows are skipped rather than overwritten.
- If an Explorer window fails to redraw, close that particular window and reopen it. No forced Explorer restart.
- High Contrast blocks native theme application and experimental Explorer changes.
- If GlassOS crashes with the portable taskbar helper running, use the provider's tray menu to exit. GlassOS does not force-terminate it.
- To restore native settings without opening the dashboard, use `Launch-GlassOS.cmd --restore` or `GlassOS-Studio.exe --restore`. Close the main dashboard first.

## Developer workflow

```powershell
python -m unittest discover -s tests -v
python -m compileall -q app.py glassos
.\Build-Windows.cmd
```

Use Windows 11 x64 as the primary test configuration. CI compiles the source, runs isolated logic tests, imports native bindings and builds an unsigned portable EXE. Windows SmartScreen may display a warning for an unsigned executable; verify the SHA-256 and inspect the source or build it yourself. Never disable security protections.

See [Windows acceptance checklist](docs/WINDOWS-TESTING.md) for testing what cannot be proved by mock-based unit tests.

## Reference implementations and documentation

No third-party customization binary is bundled; pinned publisher releases can be obtained on explicit user approval. Windows APIs and fragment format follow Microsoft documentation:

- [Layered window attributes](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-setlayeredwindowattributes)
- [Using layered windows](https://learn.microsoft.com/windows/win32/winmsg/using-windows)
- [Windows Terminal JSON fragments](https://learn.microsoft.com/windows/terminal/json-fragment-extensions)
- [DWM window attributes](https://learn.microsoft.com/windows/win32/api/dwmapi/ne-dwmapi-dwmwindowattribute)

## License

MIT — see LICENSE.
