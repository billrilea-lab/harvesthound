# HarvestHound — by LemDev

**Sniffs out what they can harvest today — before they can read it tomorrow.**

Attackers are recording encrypted traffic now to decrypt later, when quantum computers are ready ("harvest now, decrypt later"). HarvestHound checks whether your Mac, Windows, or Linux machine is ready for post-quantum cryptography — and tells you, in plain words, what to fix.

## Run it (free taste)

No install. No admin needed to scan. One file — or double-click the launcher for your system (`HarvestHound-Mac.command`, `HarvestHound-Linux.sh`, `HarvestHound-Windows.bat`):

```
python3 harvesthound.py                      # Mac/Linux: report lands in this folder
py harvesthound.py                           # Windows: same thing
python3 harvesthound.py --site yoursite.com  # also wire-test your own site's TLS
python3 harvesthound.py --out ~/reports      # choose where the report goes
```

You get two files: an **HTML report** anyone can open, and a **JSON twin** for a local AI or an office roll-up. See `sample-report.html` for a real (masked) example.

## What it checks

SSH key types · OpenSSH version + post-quantum key exchange · your own sites' TLS on the wire (negotiated group only) · Tailscale version · Caddy version + the curves-pin trap · cloudflared · browser version · pending updates · automatic updates · on Windows: Windows version + pending updates counted and named, and the automatic-update policy/service state · post-quantum certificates (honest WATCH — they don't exist publicly yet).

## What it never does

- Never collects private keys or their contents, passwords, file contents, browsing data, or email contents. Versions and key fingerprints only.
- Never phones home. No accounts, no cloud, no telemetry.
- The scan itself changes nothing on your machine. This free build scans, reports, and prints a guided fix card for every FIX. Its optional --fix mode runs only the two safe fixes (Linux package updates, Linux Tailscale update), each with your typed yes, and re-checks after it runs — on Windows and Mac every fix stays a guided card. Office mode and shop licensing are the paid LemDev editions.

## The paid side (LemDev)

- **Done-for-you audits — $149 per machine.** We run the check on your machine, explain every line in plain words, and hand you the signed-off report. Start at https://lemdev.com.
- **Quarterly re-checks** — post-quantum is a moving target; the re-scan diff is the subscription.
- **Shop licenses** — IT shops and MSPs: your logo on the report, office mode, offline license key.

Support: help@lemdev.com · Publisher: LemDev — https://lemdev.com

## License

Free to run for your own machines. Redistribution and resale terms are in `LICENSE` (LemDev). The checker is a single Python file using only the standard library — read it top to bottom before you run it; it's short, and it does exactly what this page says. Version history: see `CHANGELOG.md`.
