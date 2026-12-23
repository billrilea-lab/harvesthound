# HarvestHound — Change Log
### Built by LemDev · Plain words: what changed, and why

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
