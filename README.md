# GlassOS Studio

**One offline Windows 11 appearance control center.** A lightweight Python desktop app featuring an original dark dashboard, six presets, native Windows transparency controls, an acrylic Terminal profile, reversible Explorer opacity, and durable recovery.

> **Version 1.0 development build.** Core logic is tested using an in-memory backend. Native Win32 behavior and the executable still require a real Windows 11 validation run. This is not a universal Liquid Glass shell replacement.

## Quick start (source edition)

1. Use Windows 11 (build 22000 or later). Start in a test VM or non-critical account.
2. Install Python 3.11+ from [python.org](https://www.python.org/downloads/windows/) if not already installed. Keep the Tcl/Tk option enabled.
3. Extract the entire project. Double-click `Launch-GlassOS.cmd` (normal user, **not** administrator).
4. Choose a preset, customize the options, and select **Apply theme to Windows**. Open a fresh Explorer window or sign out/in if native colors have not refreshed.
5. Open Windows Terminal and choose **GlassOS • PowerShell** from its profile list. The profile is isolated; existing profiles and settings.json are not rewritten.
6. Under **Recovery & tools**, choose **Restore original settings** before uninstalling or removing the app.

For a standalone portable EXE, run `Build-Windows.cmd` on Windows with Python installed, or use the Windows CI artifact after a successful GitHub Actions run. The Windows build is intentionally not claimed to have been produced or verified until CI or a local Windows build succeeds. No Python is needed by the packaged EXE; the build itself needs the PyInstaller package.

## Feature matrix

| Feature | Implementation | Limit |
|---|---|---|
| Dark/light apps and shell | Per-user personalization registry DWORDs | Native Windows support; refresh may need sign-out |
| Windows transparency | Native transparency preference | Start/taskbar/notification/context menu effects are controlled by Windows |
| Title bar tint | Per-user DWM color preference and accent | DWM/app support varies; some applications ignore it |
| Explorer transparency | Selected Explorer HWND, documented layered-window API | Experimental whole-window opacity, not background-only blur |
| Acrylic Terminal | Separate local Windows Terminal fragment | Requires Windows Terminal; reopen and select the new profile |
| Theme library | Six presets plus validated JSON import/export | No remote themes or executable import |
| Recovery | Baseline + transactional journal + Explorer session recovery | Restore original values only; not a Windows restore point |
| Lock screen / wallpaper | Open native Windows settings | No arbitrary modification of system files |
| Portable offline app | Standard library tkinter/ctypes, packaged via PyInstaller | No subscription or third-party customization app |

**Not implemented:** arbitrary shell control styling, true Explorer background-only Acrylic/Mica recreation, floating taskbar geometry, custom Start menu layout, system-wide blur radius, shell-wide animations, DLL injection, unsigned drivers. These require build-specific shell integrations and further engineering. The product deliberately does not pretend native preferences can provide every effect.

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

Persistent settings remain after exiting; temporary Explorer effects are restored on exit. No updater, telemetry, background daemon, network or administrator permissions are needed at runtime. Backups are saved under `%LOCALAPPDATA%\GlassOS Studio` and intentionally survive removing the launcher.

## Safety & recovery

- Before first apply the app saves only the five targeted DWORD values and its one Terminal fragment. Missing values are preserved as missing.
- If an apply fails, the immediately prior state is restored. If rollback also fails, the journal is retained for a manual recovery attempt.
- If the application is interrupted, recover before applying another theme.
- File Explorer effects are restricted to ordinary Explorer windows, with process identity checks. The minimum opacity is 70%. Existing layered windows are skipped rather than overwritten.
- If an Explorer window fails to redraw, close that particular window and reopen it. No forced Explorer restart.
- High Contrast blocks native theme application and experimental Explorer changes.
- To restore without opening the dashboard, use `Launch-GlassOS.cmd --restore` or `GlassOS-Studio.exe --restore`. Close the main dashboard first.

## Developer workflow

```powershell
python -m unittest discover -s tests -v
python -m compileall -q app.py glassos
.\Build-Windows.cmd
```

Use Windows 11 x64 as the primary test configuration. CI compiles the source, runs isolated logic tests, imports native bindings and builds an unsigned portable EXE. Windows SmartScreen may display a warning for an unsigned executable; verify the SHA-256 and inspect the source or build it yourself. Never disable security protections.

See [Windows acceptance checklist](docs/WINDOWS-TESTING.md) for testing what cannot be proved by mock-based unit tests.

## Reference implementations and documentation

No third-party customization app is bundled. Windows APIs and fragment format follow Microsoft documentation:

- [Layered window attributes](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-setlayeredwindowattributes)
- [Using layered windows](https://learn.microsoft.com/windows/win32/winmsg/using-windows)
- [Windows Terminal JSON fragments](https://learn.microsoft.com/windows/terminal/json-fragment-extensions)
- [DWM window attributes](https://learn.microsoft.com/windows/win32/api/dwmapi/ne-dwmapi-dwmwindowattribute)

## License

MIT — see LICENSE.
