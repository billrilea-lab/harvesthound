#!/usr/bin/env python3
"""
HarvestHound v0.3.0 — post-quantum readiness checker for macOS + Linux + Windows.
Built by LemDev. Design: Quantum-Ready-App-Design-2026-12-10.md

Rules baked in:
- Scan is READ-ONLY. Only version/read commands below are ever run.
- Keys: type + SHA256 fingerprint only (what `ssh-keygen -l` prints).
  NEVER collected: private keys or contents, passwords, file contents,
  browsing data, email contents, personal files.
- Output: one self-contained HTML report + one JSON twin.
- v0.3 scope: scan + report + guided fix cards + local-AI *detection*
  only. The checker does NOT send findings to any AI and has NO cloud
  connection of any kind. The optional --fix mode runs ONLY the two safe
  fixes (Linux package upgrades, Linux Tailscale update), each with a
  typed yes from the user, and re-checks that item after it runs.
  Windows arrived in v0.3 (the design's W1–W3 checks): read-only like
  everything else, and on Windows every fix is a guided card — --fix
  never runs anything there.
"""
import datetime, hashlib, html, json, os, platform, re, shutil, socket
import subprocess, sys, urllib.request

VERSION = "0.3.0"
CHECKS = []

def run(cmd, timeout=30):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                           stdin=subprocess.DEVNULL, timeout=timeout)
        return (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired as e:
        # Keep whatever the command printed before the timeout — the TLS
        # wire test's negotiated-group line arrives before s_client exits.
        out = e.stdout or ""
        if isinstance(out, bytes):
            out = out.decode("utf-8", "replace")
        err = e.stderr or ""
        if isinstance(err, bytes):
            err = err.decode("utf-8", "replace")
        return out + err
    except Exception as e:
        return f"__ERR__ {e}"

def add(cid, name, value, threshold, verdict, meaning, source):
    CHECKS.append({"id": cid, "name": name, "value": value,
                   "threshold": threshold, "verdict": verdict,
                   "meaning": meaning, "source": source})

def find_tool(name, extra_paths):
    p = shutil.which(name)
    if p:
        return p
    for cand in extra_paths:
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return None

IS_MAC = platform.system() == "Darwin"
IS_LINUX = platform.system() == "Linux"
IS_WIN = platform.system() == "Windows"
HOME = os.path.expanduser("~")


# ---------- Fix guidance (v0.2) ----------
def fix_guidance(c):
    """Plain-words fix card for one FIX verdict. `command` is guidance the
    user runs themselves. `auto_commands` is set ONLY for the two safe,
    reversible fixes --fix mode may run (Linux apt upgrades, Linux
    Tailscale update); everything else stays guidance-only in v0.2."""
    cid = c["id"]
    if cid == "L2":
        return {"steps": "Install the waiting packages with the OS package manager. If a few stay held back afterwards, that is the OS phasing them in — they clear on a later run; the re-check names whatever is left.",
                "command": "sudo apt-get update && sudo apt-get -y upgrade",
                "auto_commands": [["sudo", "apt-get", "update"],
                                  ["sudo", "apt-get", "-y", "upgrade"]]}
    if cid == "S6" and IS_LINUX:
        return {"steps": "Update Tailscale with its own updater (every node must be updated; one old node drops that link back to plain WireGuard).",
                "command": "sudo tailscale update --yes",
                "auto_commands": [["sudo", "tailscale", "update", "--yes"]]}
    if cid == "S6":
        return {"steps": "Update the Tailscale app on this Mac (App Store or tailscale.com download), and update every other node too — one old node drops that link back to plain WireGuard.",
                "command": None, "auto_commands": None}
    if cid == "M2":
        return {"steps": "Install the listed macOS updates in System Settings > General > Software Update (or the command below, which asks for an admin password).",
                "command": "softwareupdate -ia", "auto_commands": None}
    if cid == "M2b":
        return {"steps": "Turn automatic updates on: System Settings > General > Software Update > Automatic updates.",
                "command": None, "auto_commands": None}
    if cid == "L3":
        return {"steps": "Turn automatic security updates on with the OS tool.",
                "command": "sudo apt-get install -y unattended-upgrades && sudo dpkg-reconfigure -plow unattended-upgrades",
                "auto_commands": None}
    if cid == "W1":
        return {"steps": "Install the waiting updates in Settings > Windows Update, then run HarvestHound again — fixed means re-checked. If this Windows version is past its support end, the real fix is the upgrade Windows offers on that same screen.",
                "command": None, "auto_commands": None}
    if cid == "W2":
        return {"steps": "Turn automatic updates on: Settings > Windows Update > Advanced options. If a policy turned them off, that policy belongs to whoever manages this machine — this card is the note to hand them.",
                "command": None, "auto_commands": None}
    if cid in ("S1", "S2"):
        return {"steps": "Plan item, not an emergency: signatures carry no harvest-now risk. Generate an Ed25519 key (ssh-keygen -t ed25519), add it everywhere the old key is used, confirm it works, then remove the old key. Never delete the old key before the new one is proven.",
                "command": None, "auto_commands": None}
    if cid == "S3":
        return {"steps": "Update OpenSSH through the operating system's own updates (on macOS: Software Update; on Linux: the package manager). The ML-KEM hybrid arrives with OpenSSH 10.0+.",
                "command": None, "auto_commands": None}
    if cid == "S5":
        return {"steps": "Upgrade Caddy to 2.10+ and remove any pinned `curves` list that leaves out x25519mlkem768 — the pin silently turns post-quantum key exchange off.",
                "command": None, "auto_commands": None}
    if cid == "S4":
        return {"steps": "Server-side fix: see the Caddy check (S5) — the server must offer the X25519MLKEM768 group. Re-run this test after the server changes.",
                "command": None, "auto_commands": None}
    return {"steps": c["meaning"], "command": None, "auto_commands": None}

def recheck(cid):
    global CHECKS
    saved = CHECKS
    CHECKS = []
    try:
        {"L2": check_updates, "S6": check_tailscale}[cid]()
        got = [c for c in CHECKS if c["id"] == cid]
    finally:
        CHECKS = saved
    return got[0] if got else None

def run_fixes(assume_yes, dry_run):
    fixes = [c for c in CHECKS if c["verdict"] == "FIX"]
    print(f"\n--- HarvestHound fix mode (v{VERSION}) ---")
    if not fixes:
        print("No FIX items — nothing to fix.")
        return
    for c in fixes:
        g = c.get("fix") or {}
        cmds = g.get("auto_commands")
        if not cmds:
            print(f"[guided] {c['id']} {c['name']}: card only — see the fix card in the report.")
            continue
        pretty = " && ".join(" ".join(x) for x in cmds)
        print(f"[safe fix] {c['id']} {c['name']}: {pretty}")
        if dry_run:
            print("           dry run — nothing executed.")
            continue
        if not assume_yes:
            try:
                ans = input("           Apply this fix now? [y/N] ").strip().lower()
            except EOFError:
                ans = ""
                print("           (no answer possible — input closed)")
            if ans != "y":
                print("           skipped.")
                continue
        ok = True
        for cmd in cmds:
            p = subprocess.run(cmd, timeout=1800)
            if p.returncode != 0:
                ok = False
                break
        new = recheck(c["id"]) if ok else None
        if new:
            print(f"           re-check: {c['id']} is now {new['verdict']} — {new['value'][:100]}")
        elif ok:
            print("           ran, but the re-check could not be read — run HarvestHound again to verify.")
        else:
            print("           the fix command failed — nothing was re-checked. See the output above.")

# ---------- OS ----------
def check_os():
    if IS_MAC:
        v = run(["sw_vers", "-productVersion"]).strip()
        m1 = "PASS" if v and float(".".join(v.split(".")[:2])) >= 26 else "WATCH"
        add("M1", "macOS version", f"macOS {v}", "26 or newer", m1,
            "macOS 26+ offers hybrid post-quantum TLS system-wide (Apple). Older systems follow their update path.",
            "sw_vers -productVersion")
        add("M3", "Safari post-quantum readiness", f"Safari ships with macOS {v} — its post-quantum support rides the OS",
            "Follows the macOS version (M1)", m1,
            "Safari offers hybrid post-quantum TLS on macOS 26+. On older systems this line follows the macOS verdict above (M1) — it is never a separate alarm." if m1 == "PASS"
            else "Follows the macOS verdict above (M1) — Safari's post-quantum support arrives with the OS update.",
            "Derived from M1 (design: Safari rides the OS)")
        return v
    if IS_WIN:
        check_windows()
        return platform.platform()
    if IS_LINUX:
        pretty = ""
        try:
            for line in open("/etc/os-release"):
                if line.startswith("PRETTY_NAME="):
                    pretty = line.split("=", 1)[1].strip().strip('"')
        except Exception:
            pretty = platform.platform()
        kern = platform.release()
        m = re.search(r"Ubuntu (\d+)\.(\d+)", pretty)
        verdict, meaning = "WATCH", "Release support status not verified by this build — named plainly instead of guessed."
        if m and (int(m.group(1)), int(m.group(2))) >= (22, 4):
            verdict, meaning = "PASS", "A supported Ubuntu LTS release."
        add("L1", "Operating system", f"{pretty}, kernel {kern}", "Supported (non-EOL) release",
            verdict, meaning, "/etc/os-release + uname -r")
        return pretty
    add("OS", "Operating system", platform.platform(), "macOS, Linux, or Windows", "WATCH",
        "This build covers macOS, Linux, and Windows; this system is none of the three.", "platform module")
    return platform.platform()

# ---------- Windows (design W1–W3; W3 is the shared OpenSSH check, S3) ----------
def ps_encoded(script):
    """Run a PowerShell script via -EncodedCommand (UTF-16LE base64) so no
    quoting in the script can break the command line. Read-only scripts only."""
    import base64
    enc = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return run(["powershell", "-NoProfile", "-EncodedCommand", enc], timeout=600)

def check_windows():
    # W1 — version (Get-ComputerInfo) + pending updates (Windows Update
    # Agent COM search: read-only, installs nothing). One invocation; the
    # parser tolerates a timeout that keeps only the version lines.
    script = (
        "$ErrorActionPreference = 'SilentlyContinue'\n"
        "$ci = Get-ComputerInfo -Property OsName, OsVersion, OsBuildNumber\n"
        "'OSNAME=' + $ci.OsName\n"
        "'OSVERSION=' + $ci.OsVersion\n"
        "'OSBUILD=' + $ci.OsBuildNumber\n"
        "try {\n"
        "  $s = New-Object -ComObject Microsoft.Update.Session\n"
        "  $r = $s.CreateUpdateSearcher().Search('IsInstalled=0 and IsHidden=0')\n"
        "  'UPDCOUNT=' + $r.Updates.Count\n"
        "  foreach ($u in $r.Updates) { 'UPD=' + $u.Title }\n"
        "} catch { 'UPDCOUNT=ERR' }\n"
    )
    out = ps_encoded(script)
    kv, titles = {}, []
    for line in out.splitlines():
        if "=" not in line:
            continue
        k, val = line.split("=", 1)
        if k == "UPD":
            titles.append(val.strip())
        else:
            kv[k.strip()] = val.strip()
    osname = kv.get("OSNAME", "")
    osver = kv.get("OSVERSION", "")
    build = kv.get("OSBUILD", "")
    pending = None
    if kv.get("UPDCOUNT", "").isdigit():
        pending = int(kv["UPDCOUNT"])
    if not osname:
        add("W1", "Windows version + updates", "Windows version could not be read",
            "Supported Windows version, no pending security updates", "WATCH",
            "Get-ComputerInfo returned nothing readable — reported as unreadable instead of guessed.",
            "Get-ComputerInfo + Windows Update Agent search (read-only)")
    else:
        disp = osname + (f" (version {osver}, build {build})" if osver else "")
        eol = ""
        if "windows 10" in osname.lower():
            eol = " Windows 10 left support on October 14, 2025 (Microsoft lifecycle) unless the paid ESU program covers this machine — this build cannot see ESU enrollment."
        if pending is None:
            add("W1", "Windows version + updates", disp + " | pending-update count could not be read",
                "Supported Windows version, no pending security updates", "WATCH",
                "The version read fine but the update search did not answer — named, not guessed." + eol,
                "Get-ComputerInfo + Windows Update Agent search (read-only)")
        elif pending > 0:
            named = "; ".join(titles[:8])
            add("W1", "Windows version + updates",
                f"{disp} | {pending} update(s) waiting" + (f": {named}" if named else ""),
                "Supported Windows version, no pending security updates", "FIX",
                "Updates are waiting. Fix path: Settings > Windows Update, per-item approval in the full app." + eol,
                "Get-ComputerInfo + Windows Update Agent search (read-only)")
        elif eol:
            add("W1", "Windows version + updates", disp + " | 0 updates waiting",
                "Supported Windows version, no pending security updates", "WATCH", eol.strip(),
                "Get-ComputerInfo + Windows Update Agent search (read-only)")
        else:
            add("W1", "Windows version + updates", disp + " | 0 updates waiting",
                "Supported Windows version, no pending security updates", "PASS",
                "A supported Windows version with nothing waiting.",
                "Get-ComputerInfo + Windows Update Agent search (read-only)")
    # W2 — automatic-update state: the AU policy key (read-only) + the
    # Windows Update service's start type.
    reg = run(["reg", "query", r"HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU", "/v", "NoAutoUpdate"])
    m = re.search(r"NoAutoUpdate\s+REG_DWORD\s+0x([0-9a-fA-F]+)", reg)
    policy_off = bool(m and int(m.group(1), 16) == 1)
    qc = run(["sc", "qc", "wuauserv"])
    ms = re.search(r"START_TYPE\s*:\s*(\d+)", qc)
    start_type = {"2": "automatic", "3": "manual (demand start)", "4": "DISABLED"}.get(ms.group(1), "") if ms else ""
    svc_off = bool(ms and ms.group(1) == "4")
    if policy_off:
        add("W2", "Automatic updates (Windows)", "Policy NoAutoUpdate = 1 (automatic updates turned off by policy)",
            "Automatic updates on", "FIX",
            "A policy is holding updates off. Fix (soft): turn them on — its own approval item in the full app.",
            "Registry policy read + sc qc wuauserv (read-only)")
    elif svc_off:
        add("W2", "Automatic updates (Windows)", "Windows Update service start type: DISABLED",
            "Automatic updates on", "FIX",
            "The Windows Update service itself is disabled, so nothing can arrive on its own. Fix (soft): re-enable it — its own approval item in the full app.",
            "Registry policy read + sc qc wuauserv (read-only)")
    elif start_type:
        add("W2", "Automatic updates (Windows)",
            f"No policy turning updates off; Windows Update service start type: {start_type}",
            "Automatic updates on", "PASS",
            "Automatic updates are on (Windows' default — updates download and install on their own schedule).",
            "Registry policy read + sc qc wuauserv (read-only)")
    else:
        add("W2", "Automatic updates (Windows)", "Update policy and service state could not be read",
            "Automatic updates on", "WATCH",
            "Could not be read — named, not guessed.",
            "Registry policy read + sc qc wuauserv (read-only)")

# ---------- OpenSSL ----------
def check_openssl():
    out = run(["openssl", "version"]).strip()
    m = re.search(r"OpenSSL (\d+)\.(\d+)\.(\d+)", out)
    verdict, meaning = "WATCH", "Version recorded."
    if m:
        if (int(m.group(1)), int(m.group(2))) >= (3, 5):
            verdict, meaning = "PASS", "OpenSSL 3.5+ can offer the X25519MLKEM768 post-quantum group for TLS tests."
        else:
            meaning = "Older TLS library: works, but cannot itself offer the ML-KEM group (needs 3.5+). Not a break — the apps using their own TLS stacks are unaffected."
    add("TLS-LIB", "OpenSSL version", "not found" if "__ERR__" in out else (out or "not found"),
        "3.5+ for ML-KEM TLS offers", verdict, meaning, "openssl version")

# ---------- OpenSSH ----------
def parse_ssh_version(out):
    m = re.search(r"OpenSSH_(\d+)\.(\d+)", out)
    return (int(m.group(1)), int(m.group(2))) if m else None

def check_openssh():
    out = run(["ssh", "-V"]).strip().splitlines()
    ver_line = out[0] if out else "ssh not found"
    v = parse_ssh_version(ver_line)
    kex = run(["ssh", "-Q", "kex"])
    has_mlkem = "mlkem768x25519" in kex
    has_sntrup = "sntrup761x25519" in kex
    if v and v >= (10, 0) and has_mlkem:
        verdict, meaning = "PASS", "OpenSSH 10+ with the ML-KEM hybrid as an offered key exchange."
    elif v and v >= (9, 0):
        verdict = "FIX"
        meaning = ("Has the older sntrup761 post-quantum hybrid (default since 9.0) but not the current ML-KEM hybrid. "
                   "Fix: update OpenSSH through the OS's own updates.") if has_sntrup else \
                  f"OpenSSH {v[0]}.{v[1]} without a PQ hybrid listed. Fix: update OpenSSH through the OS's own updates."
    elif v:
        verdict, meaning = "FIX", "Below OpenSSH 9.0: no post-quantum key exchange at all. Fix: update OpenSSH through the OS's own updates."
    else:
        verdict, meaning = "WATCH", "OpenSSH version could not be read."
    add("S3", "OpenSSH + PQ key exchange",
        f"{ver_line} | ML-KEM offered: {'yes' if has_mlkem else 'no'} | sntrup761 offered: {'yes' if has_sntrup else 'no'}",
        "OpenSSH 10.0+ with mlkem768x25519 offered", verdict, meaning, "ssh -V + ssh -Q kex")

# ---------- SSH keys ----------
def key_lines(path):
    out = run(["ssh-keygen", "-l", "-f", path])
    lines = []
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\s+(SHA256:\S+)\s+(.*?)\s*\((\w+)\)\s*$", line)
        if m:
            lines.append({"bits": m.group(1), "fingerprint": m.group(2),
                          "comment": m.group(3), "type": m.group(4)})
    return lines

def check_user_keys():
    import glob
    pubs = sorted(glob.glob(os.path.join(HOME, ".ssh", "*.pub")))
    if not pubs:
        add("S1", "SSH user key types", "No .ssh/*.pub keys found", "No RSA keys",
            "WATCH", "Nothing to check on this machine.", "~/.ssh/*.pub via ssh-keygen -l")
        return
    allk, rsa = [], []
    for p in pubs:
        for k in key_lines(p):
            allk.append(f"{os.path.basename(p)}: {k['bits']} {k['fingerprint']} ({k['type']})")
            if k["type"].upper() == "RSA":
                rsa.append(os.path.basename(p))
    if not allk:
        add("S1", "SSH user key types", f"{len(pubs)} .pub file(s) found but none could be read as a public key",
            "No RSA keys", "WATCH", "Reported as unreadable instead of guessed — a file that does not parse proves nothing either way.",
            "~/.ssh/*.pub via ssh-keygen -l")
    elif rsa:
        add("S1", "SSH user key types", " ; ".join(allk), "No RSA keys", "FIX",
            f"RSA keys found ({', '.join(rsa)}). Signatures carry no harvest-now risk, but the plan is a guided move to Ed25519 — never automatic.",
            "~/.ssh/*.pub via ssh-keygen -l")
    else:
        add("S1", "SSH user key types", " ; ".join(allk), "No RSA keys", "PASS",
            "No RSA keys on this machine. Types and fingerprints only — key contents are never read.",
            "~/.ssh/*.pub via ssh-keygen -l")

def check_known_hosts():
    kh = os.path.join(HOME, ".ssh", "known_hosts")
    if not os.path.exists(kh):
        add("S2", "SSH host keys on file", "No known_hosts file", "No RSA host keys",
            "WATCH", "Nothing to check.", "~/.ssh/known_hosts")
        return
    ks = key_lines(kh)
    if not ks:
        add("S2", "SSH host keys on file", "known_hosts present but entries unreadable (hashed or empty)",
            "No RSA host keys", "WATCH", "Reported as unreadable instead of guessed.",
            "ssh-keygen -l on known_hosts")
        return
    rsa = [k for k in ks if k["type"].upper() == "RSA"]
    summ = f"{len(ks)} host keys read; types: " + ", ".join(sorted(set(k['type'] for k in ks)))
    if rsa:
        add("S2", "SSH host keys on file", summ, "No RSA host keys", "FIX",
            "RSA host keys present — noted for the re-key plan.", "ssh-keygen -l on known_hosts")
    else:
        add("S2", "SSH host keys on file", summ, "No RSA host keys", "PASS",
            "No RSA host keys.", "ssh-keygen -l on known_hosts")

# ---------- Tailscale ----------
def check_tailscale():
    exe = find_tool("tailscale", ["/usr/local/bin/tailscale", "/opt/homebrew/bin/tailscale",
                                  "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
                                  "C:\\Program Files\\Tailscale\\tailscale.exe"])
    if not exe:
        add("S6", "Tailscale version", "Not found in PATH or common install spots",
            "1.106+", "WATCH", "Not installed, or installed somewhere this build does not look — named, not assumed.",
            "tailscale version")
        return
    out = run([exe, "version"]).strip().splitlines()
    first = out[0].strip() if out else ""
    if not first or "error" in first.lower() or "__ERR__" in first:
        add("S6", "Tailscale version",
            f"A 'tailscale' command exists but its version could not be read ({first[:80] or 'no output'})",
            "1.106+", "WATCH",
            "Reported as unreadable instead of guessed — on this VM the command is a connector shim, not the Tailscale client.",
            "tailscale version")
        return
    m = re.match(r"(\d+)\.(\d+)", first)
    if m and (int(m.group(1)), int(m.group(2))) >= (1, 106):
        add("S6", "Tailscale version", first, "1.106+", "PASS",
            "ML-KEM-768 key agreement when both ends run it (per Tailscale's Dec 3, 2026 post, as reported — label kept until verified on update day).",
            "tailscale version")
    elif m:
        add("S6", "Tailscale version", first, "1.106+", "FIX",
            "Below 1.106. Fix: update Tailscale on EVERY node — one old node silently drops that link back to plain WireGuard.",
            "tailscale version")
    else:
        add("S6", "Tailscale version", first or "unreadable", "1.106+", "WATCH",
            "Version could not be parsed.", "tailscale version")

# ---------- cloudflared ----------
def check_cloudflared():
    if IS_WIN:
        spots = ["C:\\Program Files\\cloudflared\\cloudflared.exe",
                 "C:\\Program Files (x86)\\cloudflared\\cloudflared.exe"]
        shown = ", ".join(spots)
    else:
        spots = ["/usr/local/bin/cloudflared", "/opt/homebrew/bin/cloudflared",
                 os.path.join(HOME, "homebrew/bin/cloudflared"),
                 "C:\\Program Files (x86)\\cloudflared\\cloudflared.exe"]
        shown = ", ".join(spots[:3])
    exe = find_tool("cloudflared", spots)
    if not exe:
        add("S7", "cloudflared version",
            "Not found in PATH or common install spots (" + shown + ")",
            "Current version, vendor notices cleared", "WATCH",
            "The Dec 10 lesson, kept: 'not found in PATH' is its own finding ('installed location unknown — locate before upgrading'), never printed as 'not installed'.",
            "cloudflared --version + install-spot search")
        return
    out = run([exe, "--version"]).strip()
    add("S7", "cloudflared version", out, "Current version, vendor notices cleared", "WATCH",
        "Version recorded. Whether it is 'current' cannot be verified offline — this build says so instead of guessing. Standing notices (e.g. our Oct 26, 2026 cert notice) are cleared by upgrading.",
        "cloudflared --version")

# ---------- Caddy ----------
def check_caddy():
    exe = find_tool("caddy", ["/opt/paos-guard/bin/caddy", "/usr/local/bin/caddy", "/opt/homebrew/bin/caddy"])
    cands = [os.environ.get("CADDYFILE", ""), "Caddyfile", "/opt/paos-guard/caddy/Caddyfile",
             "/etc/caddy/Caddyfile", os.path.join(HOME, "Caddyfile")]
    cfile = next((c for c in cands if c and os.path.isfile(c)), None)
    if not exe:
        add("S5", "Caddy server", "No Caddy binary found in PATH or common spots",
            "Caddy 2.10+ and no curves pin that omits x25519mlkem768", "WATCH",
            "Not applicable on this machine.", "caddy version + Caddyfile read")
        return
    vout = run([exe, "version"]).strip()
    m = re.search(r"v?(\d+)\.(\d+)\.(\d+)", vout)
    pin_bad, pin_seen = False, False
    if cfile:
        try:
            txt = open(cfile, errors="ignore").read()
            for cm in re.finditer(r"curves\s+([^\n}]+)", txt):
                pin_seen = True
                if "x25519mlkem768" not in cm.group(1).lower().replace("_", ""):
                    pin_bad = True
        except Exception:
            pass
    ver_ok = m and (int(m.group(1)), int(m.group(2))) >= (2, 10)
    if not m:
        add("S5", "Caddy server", f"{vout or 'version output unreadable'} | Caddyfile: {cfile or 'none found in common spots'}",
            "Caddy 2.10+ and no curves pin that omits x25519mlkem768", "WATCH",
            "A Caddy binary is present but its version could not be read — reported as unreadable instead of guessed.",
            "caddy version + Caddyfile read")
    elif pin_bad:
        add("S5", "Caddy server", f"{vout} | Caddyfile: {cfile} — curves pin omits x25519mlkem768",
            "Caddy 2.10+ and no curves pin that omits x25519mlkem768", "FIX",
            "The pin silently turns post-quantum key exchange OFF. Fix: remove the pin or add x25519mlkem768 to it.",
            "caddy version + Caddyfile read")
    elif ver_ok:
        add("S5", "Caddy server", f"{vout} | Caddyfile: {cfile or 'none found in common spots'}",
            "Caddy 2.10+ and no curves pin that omits x25519mlkem768", "PASS",
            "Caddy 2.10+ enables the X25519MLKEM768 hybrid by default (Go 1.24+) unless a Caddyfile pin turns it off." +
            ("" if pin_seen else " No curves pin found."),
            "caddy version + Caddyfile read")
    else:
        add("S5", "Caddy server", vout, "Caddy 2.10+", "FIX",
            "Below Caddy 2.10. Fix: upgrade Caddy.", "caddy version")

# ---------- Browsers ----------
def check_chrome():
    ver = ""
    if IS_WIN:
        for hive in ("HKCU", "HKLM"):
            out = run(["reg", "query", hive + r"\SOFTWARE\Google\Chrome\BLBeacon", "/v", "version"])
            mv = re.search(r"version\s+REG_SZ\s+(\S+)", out)
            if mv:
                ver = mv.group(1)
                break
    elif IS_MAC:
        plist = "/Applications/Google Chrome.app/Contents/Info.plist"
        if os.path.exists(plist):
            ver = run(["/usr/libexec/PlistBuddy", "-c", "Print CFBundleShortVersionString", plist]).strip()
    else:
        for cmd in (["google-chrome", "--version"], ["google-chrome-stable", "--version"], ["chromium", "--version"]):
            if shutil.which(cmd[0]):
                ver = run(cmd).strip()
                break
    m = re.search(r"(\d+)\.", ver)
    if not ver or "__ERR__" in ver:
        add("S8", "Chrome version", "Chrome not found on this machine", "Chrome 124+",
            "WATCH", "Browser not present — nothing to check.", "Chrome version file / --version")
    elif m and int(m.group(1)) >= 124:
        add("S8", "Chrome version", ver, "Chrome 124+", "PASS",
            "Chrome offers the hybrid post-quantum key exchange by default since 124.", "Chrome version file / --version")
    elif m:
        add("S8", "Chrome version", ver, "Chrome 124+", "FIX",
            "Below Chrome 124. Fix: update Chrome.", "Chrome version file / --version")
    else:
        add("S8", "Chrome version", ver, "Chrome 124+", "WATCH",
            "Version could not be parsed.", "Chrome version file / --version")

# ---------- Updates ----------
def check_updates():
    if IS_LINUX:
        out = run(["apt", "list", "--upgradable"], timeout=90)
        pkgs = [l for l in out.splitlines() if "/" in l and not l.startswith("Listing")]
        n = len(pkgs)
        if "__ERR__" in out:
            add("L2", "Pending updates", "apt list failed or timed out", "0 pending",
                "WATCH", "Could not be read — named, not guessed.", "apt list --upgradable (list only)")
        elif n == 0:
            add("L2", "Pending updates", "0 packages upgradable", "0 pending", "PASS",
                "Nothing waiting.", "apt list --upgradable (list only)")
        else:
            names = ", ".join(p.split("/")[0] for p in pkgs[:8])
            add("L2", "Pending updates", f"{n} packages upgradable (first: {names})", "0 pending", "FIX",
                "Updates are waiting. Fix path: the OS package manager, per-item approval in the full app.",
                "apt list --upgradable (list only)")
        en = run(["systemctl", "is-enabled", "unattended-upgrades"]).strip()
        if en == "static":
            add("L3", "Automatic updates", "unattended-upgrades: static (timer-driven unit, no enablement state)",
                "Enabled", "WATCH",
                "The unit is 'static' — it runs on its own timer rather than an enabled/disabled switch, so this build reports it as not cleanly verifiable instead of guessing.",
                "systemctl is-enabled unattended-upgrades")
        elif en == "enabled":
            add("L3", "Automatic updates", "unattended-upgrades: enabled", "Enabled", "PASS",
                "Security updates apply themselves.", "systemctl is-enabled unattended-upgrades")
        elif en:
            add("L3", "Automatic updates", f"unattended-upgrades: {en}", "Enabled", "FIX",
                "Automatic updates are not on. Fix (soft): turn them on — its own approval item in the full app.",
                "systemctl is-enabled unattended-upgrades")
        else:
            add("L3", "Automatic updates", "unattended-upgrades state unreadable", "Enabled", "WATCH",
                "Not installed or not readable — the report says so.", "systemctl is-enabled unattended-upgrades")
    if IS_MAC:
        out = run(["softwareupdate", "-l"], timeout=240)
        if "No new software available" in out:
            add("M2", "Pending updates", "No new software available", "No pending security updates", "PASS",
                "Nothing waiting.", "softwareupdate -l (list only — never installs)")
        elif "__ERR__" in out:
            add("M2", "Pending updates", "softwareupdate -l failed or timed out", "No pending security updates",
                "WATCH", "Could not be read — named, not guessed.", "softwareupdate -l (list only)")
        else:
            labels = re.findall(r"\*\s+Label:\s+(.+)", out)
            add("M2", "Pending updates",
                f"{len(labels)} update(s) available: " + "; ".join(labels[:6]) if labels else out.strip()[:200],
                "No pending security updates", "FIX",
                "Updates are waiting. Fix path: macOS Software Update, per-item approval in the full app.",
                "softwareupdate -l (list only — never installs)")
        def clean_default(v):
            return "not set" if ("Could not find" in v or "__ERR__" in v or not v) else v
        ac = clean_default(run(["defaults", "read", "/Library/Preferences/com.apple.SoftwareUpdate", "AutomaticCheckEnabled"]).strip())
        ai = clean_default(run(["defaults", "read", "/Library/Preferences/com.apple.SoftwareUpdate", "AutomaticallyInstallMacOSUpdates"]).strip())
        if ac == "1" or ai == "1":
            add("M2b", "Automatic updates", f"AutomaticCheckEnabled={ac or '?'}, AutomaticallyInstallMacOSUpdates={ai or '?'}",
                "Auto-update on", "PASS", "macOS checks for updates automatically.", "defaults read com.apple.SoftwareUpdate")
        elif ac == "not set" and ai == "not set":
            add("M2b", "Automatic updates", "Neither SoftwareUpdate default is set on this Mac",
                "Auto-update on", "WATCH", "Unset defaults prove nothing either way — reported as unverifiable instead of guessed. Check System Settings > General > Software Update > Automatic updates.",
                "defaults read com.apple.SoftwareUpdate")
        else:
            add("M2b", "Automatic updates", f"AutomaticCheckEnabled={ac or '?'}, AutomaticallyInstallMacOSUpdates={ai or '?'}",
                "Auto-update on", "FIX", "Auto-update appears off. Fix (soft): turn it on — its own approval item in the full app.",
                "defaults read com.apple.SoftwareUpdate")

# ---------- TLS wire test ----------
def best_openssl():
    """The wire test needs an OpenSSL that can offer ML-KEM (3.5+).
    macOS ships LibreSSL (cannot) — Homebrew's openssl@3 can. Pick the
    best binary available and say which one was used."""
    cands = ["/opt/homebrew/opt/openssl@3/bin/openssl", "/opt/homebrew/bin/openssl",
             "/usr/local/opt/openssl@3/bin/openssl", shutil.which("openssl") or "openssl"]
    fallback = None
    for c in cands:
        if not c or (os.path.isabs(c) and not os.path.exists(c)):
            continue
        v = run([c, "version"]).strip()
        m = re.search(r"OpenSSL (\d+)\.(\d+)", v)
        if m and (int(m.group(1)), int(m.group(2))) >= (3, 5):
            return c, v
        if fallback is None:
            fallback = (c, v)
    return fallback if fallback else ("openssl", "")

def check_site(host):
    sslbin, sslver = best_openssl()
    out = run([sslbin, "s_client", "-connect", f"{host}:443", "-servername", host,
               "-groups", "X25519MLKEM768", "-tls1_3"], timeout=25)
    if ("unknown group" in out or "cannot be set" in out or "SSL_CONF_cmd" in out
            or "no group" in out.lower()):
        add("S4", f"TLS wire test — {host}",
            f"No OpenSSL on this machine can offer X25519MLKEM768 (best found: {sslver or 'none'})",
            "Negotiated group = X25519MLKEM768", "WATCH",
            "The test needs a seat with OpenSSL 3.5+ (Studio 1's Homebrew OpenSSL ran it Dec 10 and again in testing). Reported as untestable HERE, not as a failure of the site.",
            f"{sslbin} s_client -groups X25519MLKEM768 (negotiated group only; no page content fetched)")
        return
    m = re.search(r"Negotiated TLS1\.3 group:\s*(\S+)", out)
    if m and "MLKEM" in m.group(1).upper():
        add("S4", f"TLS wire test — {host}", f"Negotiated group: {m.group(1)} (via {sslver})",
            "Negotiated group = X25519MLKEM768", "PASS",
            "This site already speaks post-quantum key exchange to a client that offers only that group.",
            f"{sslbin} s_client -groups X25519MLKEM768 (negotiated group only)")
    elif m:
        add("S4", f"TLS wire test — {host}", f"Negotiated group: {m.group(1)} (via {sslver})",
            "Negotiated group = X25519MLKEM768", "FIX",
            "The server answered but negotiated a classical group only. The fix depends on the server (see the Caddy check).",
            f"{sslbin} s_client -groups X25519MLKEM768 (negotiated group only)")
    else:
        add("S4", f"TLS wire test — {host}", "No TLS 1.3 group negotiated / site unreachable",
            "Negotiated group = X25519MLKEM768", "WATCH",
            "Site unreachable or not TLS from here — named as such.", f"{sslbin} s_client")

# ---------- Local AI detection (detection only — nothing is sent) ----------
def check_local_ai():
    found = []
    for port, label in ((1234, "LM Studio"), (11434, "Ollama")):
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/models")
            with urllib.request.urlopen(req, timeout=2) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
                ids = [d.get("id", "?") for d in data.get("data", [])]
                found.append(f"{label} on this computer (:{port}) — models: {', '.join(ids) if ids else 'none loaded'}")
        except Exception:
            pass
    if found:
        add("AI", "Local AI found", " ; ".join(found), "Optional — report is complete without it", "PASS",
            "Detection only: this MVP sends NOTHING to the AI. In the full app, the first send is an approval with the exact JSON shown first.",
            "GET 127.0.0.1:1234 / :11434 /v1/models")
    else:
        add("AI", "Local AI found", "No local AI answered on this computer (LM Studio :1234, Ollama :11434)",
            "Optional — report is complete without it", "WATCH",
            "No AI found is not a dead end: every FIX in this report already carries its plain-words meaning and official update path.",
            "GET 127.0.0.1:1234 / :11434 /v1/models")

# ---------- PQ certificates: standing fact ----------
def check_pq_certs():
    add("S9", "Post-quantum certificates", "No public PQ certificate exists to install today",
        "— (cannot PASS today)", "WATCH",
        "Let's Encrypt plans ML-DSA via Merkle Tree Certificates, aiming early Feb 2027 — a re-check date, not a promise. Anyone selling a 'quantum-safe certificate' today is selling air.",
        "Standing fact line (design source: Let's Encrypt, Dec 3, 2026)")

def main():
    ap = sys.argv[1:]
    sites, outdir = [], "."
    fix_mode = "--fix" in ap
    assume_yes = "--yes" in ap
    dry_run = "--dry-run" in ap
    i = 0
    while i < len(ap):
        if ap[i] == "--site" and i + 1 < len(ap):
            sites.append(ap[i + 1]); i += 2
        elif ap[i] == "--out" and i + 1 < len(ap):
            outdir = ap[i + 1]; i += 2
        else:
            i += 1
    os.makedirs(outdir, exist_ok=True)

    check_os(); check_openssl(); check_openssh(); check_user_keys(); check_known_hosts()
    check_tailscale(); check_cloudflared(); check_caddy(); check_chrome(); check_updates()
    for s in sites:
        check_site(s)
    if not sites:
        add("S4", "TLS wire test — your own sites", "No sites given (run with --site yoursite.com)",
            "Negotiated group = X25519MLKEM768", "WATCH",
            "The checker tests only addresses the user types in. Nothing is scanned.", "openssl s_client")
    check_local_ai(); check_pq_certs()

    for c in CHECKS:
        if c["verdict"] == "FIX":
            c["fix"] = fix_guidance(c)
    counts = {"PASS": 0, "FIX": 0, "WATCH": 0}
    for c in CHECKS:
        counts[c["verdict"]] = counts.get(c["verdict"], 0) + 1
    now = datetime.datetime.now().astimezone()
    host = socket.gethostname()
    report = {"app": "HarvestHound", "checker_version": VERSION,
              "generated_at": now.isoformat(timespec="seconds"),
              "machine": {"hostname": host, "system": platform.system(),
                          "machine": platform.machine()},
              "counts": counts, "checks": CHECKS}
    stamp = now.strftime("%Y-%m-%d")
    jpath = os.path.join(outdir, f"harvesthound-{host}-{stamp}.json")
    hpath = os.path.join(outdir, f"harvesthound-{host}-{stamp}.html")
    with open(jpath, "w") as f:
        json.dump(report, f, indent=2)
    jhash = hashlib.sha256(open(jpath, "rb").read()).hexdigest()

    color = {"PASS": "#1d7a35", "FIX": "#b26a00", "WATCH": "#5a6b7a"}
    rows = "\n".join(
        f"<tr><td><b>{html.escape(c['name'])}</b><br><span class='src'>{html.escape(c['source'])}</span></td>"
        f"<td>{html.escape(c['value'])}</td><td>{html.escape(c['threshold'])}</td>"
        f"<td><span class='v' style='background:{color[c['verdict']]}'>{c['verdict']}</span></td>"
        f"<td>{html.escape(c['meaning'])}</td></tr>" for c in CHECKS)
    fixlist = [c for c in CHECKS if c["verdict"] == "FIX"]
    if fixlist:
        parts = ["<h2 style='font-size:22px;margin:22px 0 4px'>Fix cards</h2>"
                 "<p class='sub'>One card per FIX. Run the fix, then run HarvestHound again — fixed means re-checked.</p>"]
        for c in fixlist:
            g = c.get("fix") or {}
            cmd = f"<br><code>{html.escape(g['command'])}</code>" if g.get("command") else ""
            auto = " <b>(--fix can run this one, with your typed yes)</b>" if g.get("auto_commands") else ""
            parts.append(f"<div class='card'><b>{html.escape(c['name'])}</b> — {html.escape(g.get('steps',''))}{cmd}{auto}</div>")
        cards = "\n".join(parts)
    else:
        cards = ""
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HarvestHound Report — {html.escape(host)} — {stamp}</title>
<style>
body{{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;margin:0;background:#f4f6f8;color:#14202b;font-size:17px;line-height:1.5}}
.wrap{{max-width:920px;margin:0 auto;padding:22px 16px 50px}}
h1{{font-size:30px;margin:0 0 2px}} .sub{{color:#48606f;font-size:15px}}
.chips{{margin:16px 0}} .chip{{display:inline-block;color:#fff;border-radius:20px;padding:4px 14px;margin-right:8px;font-weight:700}}
table{{width:100%;border-collapse:collapse;background:#fff;font-size:15.5px}}
th,td{{border:1px solid #c9d4dc;padding:8px 9px;text-align:left;vertical-align:top}} th{{background:#e8eef3}}
.v{{color:#fff;border-radius:6px;padding:2px 9px;font-weight:700;font-size:14px}}
.src{{color:#7a8b98;font-size:12.5px}} .card{{background:#fff;border:1px solid #d9b84a;border-left:6px solid #b26a00;border-radius:8px;padding:10px 14px;margin:10px 0}} .card code{{background:#eef3f6;padding:2px 6px;border-radius:4px;font-size:14px}} .note{{background:#fff7e0;border:1px solid #d9b84a;border-radius:8px;padding:10px 14px;margin:14px 0}}
</style></head><body><div class="wrap">
<h1>HarvestHound Report</h1>
<div class="sub">Machine: <b>{html.escape(host)}</b> · {now.strftime("%B %d, %Y %I:%M %p")} · Checker v{VERSION} · Built by LemDev</div>
<div class="chips">
<span class="chip" style="background:#1d7a35">{counts['PASS']} PASS</span>
<span class="chip" style="background:#b26a00">{counts['FIX']} FIX</span>
<span class="chip" style="background:#5a6b7a">{counts['WATCH']} WATCH</span>
</div>
<div class="note"><b>What this scan did:</b> read versions and key fingerprints only. It changed nothing on this machine, collected no private keys, passwords, or file contents, and sent nothing anywhere. <b>v{VERSION}:</b> scan + report + guided fix cards. The optional --fix mode runs only the safe fixes named on the cards, each with your typed yes, and re-checks after it runs.</div>
<table><tr><th style="width:20%">Check</th><th style="width:27%">What was found</th><th style="width:15%">The bar</th><th style="width:9%">Verdict</th><th>What it means</th></tr>
{rows}
</table>
{cards}
<div class="note"><b>Free from LemDev:</b> HarvestHound rides free with the <b>Declaration Briefing</b> — LemDev's daily briefing, with a check like this one as a regular extra. Start at <a href="https://lemdev.com">lemdev.com</a>. <b>Rather have it done for you?</b> LemDev runs this same check on your machine, explains every line in plain words, and signs off the report — <b>$149 per machine</b>. Start at <a href="https://lemdev.com">lemdev.com</a>. This report was made on your own machine; nothing in it was sent anywhere.</div>
<p class="sub">JSON twin: {html.escape(os.path.basename(jpath))} · SHA-256 {jhash}<br>
Post-quantum certificates stay WATCH until the early-Feb-2027 re-check. Report problems to LemDev.</p>
</div></body></html>"""
    with open(hpath, "w") as f:
        f.write(doc)
    print(f"HarvestHound v{VERSION} on {host}: {counts['PASS']} PASS / {counts['FIX']} FIX / {counts['WATCH']} WATCH")
    print(f"HTML: {hpath}")
    print(f"JSON: {jpath} sha256:{jhash[:16]}")
    for c in CHECKS:
        print(f"  [{c['verdict']}] {c['id']} {c['name']}: {c['value'][:110]}")
    if fix_mode:
        run_fixes(assume_yes, dry_run)

if __name__ == "__main__":
    main()
