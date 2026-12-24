# Windows acceptance checklist

## Verified in development environment
- Python source compiles.
- 20 core unit tests exercise validation, allowlisted registry writes, missing-value restoration, multiple applies, original backup retention, terminal profile JSON, failed registry/terminal writes, rollback, corrupt backup protection, interrupted recovery, export/import, restore retries, and high-contrast compatibility guard behavior via a simulated backend.
- Tests are performed without touching a real registry. The development host does not provide a Windows desktop or graphical display.

## Required on actual Windows 11
Record OS build, Python version, Terminal version, display scale, and GPU/driver. Prefer a VM snapshot. Test as a normal user (no admin).

| Test | Expected | Status |
|---|---|---|
| Launch source or CI-built portable executable | Dashboard appears, no admin request | Pending |
| Resize/125% and 150% display scales | All controls reachable via scrolling | Pending |
| Apply Midnight Glass | Dark app/shell + native transparency settings match controls | Pending |
| Apply Frost Glass and restart Explorer window | Light mode applies on compatible apps | Pending |
| Apply Cyber Glass | Supported title-bar tint uses selected color | Pending |
| Multiple applies | Baseline preserved, last theme saved | Pending |
| Terminal profile | New named profile appears, acrylic works where supported | Pending |
| Terminal settings | Existing settings.json remains untouched | Pending |
| Explorer selection/opacity 90% | Only selected Explorer window affected, readable contents | Pending |
| Restore Explorer | Exact non-layered state restored, no shell restart | Pending |
| Close app with active opacity | Temporary Explorer effect removed | Pending |
| Close an affected Explorer window | Next refresh does not retain invalid entry | Pending |
| Force-close GlassOS after setting opacity | Recovery clears effect or user can close Explorer window | Pending |
| Interrupt persistent transaction | Recovery restores preceding settings | Pending |
| High Contrast | Apply blocked; accessibility settings not changed | Pending |
| Restore originals | Prior DWORD presence/values and Terminal file bytes restored | Pending |
| CLI --restore | Works without dashboard session | Pending |
| Windows security | No admin elevation, services, scheduled tasks, injection or security-setting modifications | Pending |

Report failures with build number, exact error, action taken, and screenshots if relevant. Do not describe the release as fully Windows-tested until real-device checks pass.
