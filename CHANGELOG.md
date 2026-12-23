# HarvestHound — Change Log
### Built by LemDev · Plain words: what changed, and why

## v0.3.0 — December 23, 2026
**Windows arrives** — the design's v1.1 item, landed the same day as the "update to the best" pass:

- **Windows checks (W1–W3).** Windows version read the official way (Get-ComputerInfo), pending updates counted and named by the Windows Update Agent's own read-only search — it installs nothing. Automatic-update state read from the policy key and the update service: a policy holding updates off, or the service disabled, reads FIX; the normal on state reads PASS. OpenSSH for Windows rides the same check as everywhere else (same bar: 10.0+ with the ML-KEM hybrid). Chrome's version is read from the registry. Every Windows fix is a guided card — `--fix` still runs nothing but the two safe Linux fixes.
- **Honest edges on Windows, same as everywhere:** a Windows 10 machine is told plainly that its support ended October 14, 2025 (unless the paid ESU program covers it — the checker says it cannot see that). An update search that doesn't answer reads WATCH, never a guessed number.
- **Safari check added on Mac (M3)** — it was in the design from the start: Safari's post-quantum support rides the macOS version, so the line follows the macOS verdict and never raises a separate alarm.
- **One-button Windows launcher** (`HarvestHound-Windows.bat`) joins the Mac and Linux ones, with the same guard: a failed run opens no report, so you never see a stale one.
- **Small print fixed:** the report's scope note used to carry the version number typed by hand — it now prints the checker's real version, so it can't go stale again.
- Tested before release: this pass ran the checker fresh on a Linux machine and a Mac (verdicts matched hand-read values, including a hand-counted 178 waiting packages on the Linux box), proved the `--fix` path end-to-end with a stand-in for sudo (both commands in order, re-check after, no real change), and unit-tested every Windows verdict path against recorded-style Windows output. The Windows checks themselves are **code-complete but not yet run on a Windows machine** — the house Windows box was unreachable on release day; the first real Windows run is owed and will be reported here when it lands.

## v0.2.1 — December 23, 2026
A quality pass, ordered the same morning it shipped: "code, even free code, needs to be tested and corrected." Six defects found, fixed, and re-tested:

- **`--fix` no longer crashes** when it runs without a keyboard attached (script, schedule, or pipe). Closed input now means "no" — the item is skipped with a plain note instead of a crash report.
- **No more false PASS on SSH keys.** A key file the checker could not read was silently skipped, and the check could report PASS on nothing. It now says WATCH — "unreadable instead of guessed."
- **The TLS wire test keeps its proof.** It can no longer hang waiting on terminal input, and if it times out, whatever it already printed (including the negotiated post-quantum group) is kept instead of thrown away.
- **Caddy verdicts no longer guess.** A Caddy whose version cannot be read now reports WATCH with the reason, not a made-up "too old" FIX.
- **OpenSSH wording fixed.** The report names the version actually found (a 10.x install was being described as "9.x").
- **Mac automatic-updates check calmed down.** Settings that were never touched (normal on a fresh Mac) read WATCH, not FIX. A setting that is genuinely off still reads FIX.
- **Launchers hardened.** The one-button Mac and Linux launchers used to open the newest report on disk even when the run had just failed — you could be shown yesterday's report as if it were today's. On failure they now say so and open nothing.
- **Every report now names the done-for-you door:** the $149 LemDev audit (we run the check, explain every line, sign off the report), beside the Declaration Briefing note. The "nothing in this report was sent anywhere" line is unchanged.

## v0.2.0 — December 21, 2026 (pushed to GitHub December 22)
- **Fix cards in every report.** Each FIX verdict carries plain-words steps and the exact command where one exists, in the HTML report and the JSON twin.
- **A `--fix` mode for the two safe fixes only** — Linux package upgrades and the Linux Tailscale update. Each needs a typed yes, runs the operating system's own tools, then re-checks that item and prints the new verdict. `--dry-run` shows what would run and executes nothing. Everything else stays guidance-only.
- **One-button launchers** for Mac and Linux — double-click, the report opens. The raw Python file is no longer the front door.
- **The Declaration Briefing note** in the report footer: HarvestHound rides free with the Briefing.
- Tested on four seats before release (two Macs, two Linux), including a real fix run on a throwaway Linux seat: 140 waiting packages cleared to 4 held back, and the re-check honestly kept the verdict at FIX and named the 4.

## v0.1.0-mvp — December 17, 2026 (first public release December 19)
- The first checker: one Python file, standard library only, read-only scan, one HTML report + one JSON twin per run.
- 16 checks across macOS and Linux: SSH key types, OpenSSH and its post-quantum key exchange, a TLS wire test for your own sites, Tailscale, Caddy (including the curves-pin trap), cloudflared, browser version, pending and automatic updates, and an honest WATCH on post-quantum certificates — they do not exist publicly yet.
- Local-AI detection only: the checker notices a local AI if you run one and sends it nothing.
- Tested on three machines the day it was built; the OpenSSH finding on our own Linux box matched the hand-read table exactly.
