#!/usr/bin/env python3
"""
isp_backup.py — Multi-Vendor Network Backup Tool  [build 2026-03-28]
https://github.com/broadcastnetworks/isp-backup
═════════════════════════════════════════════════════════════════════════════

Backs up Mikrotik (RouterOS API + FTP export) and Cisco/multi-vendor (SSH)
devices.  Saves timestamped .rsc and .cfg files, detects config changes,
emails a diff report, and auto-excludes persistently failing devices.

─────────────────────────────────────────────────────────────────────────────
USAGE
─────────────────────────────────────────────────────────────────────────────
  python3 isp_backup.py [TARGET_IP] [OPTIONS]

  TARGET_IP   Optional.  If provided, backs up that single device only.
              Public IPs default to Mikrotik API; RFC1918 IPs default to
              Cisco SSH.  Use --cisco or --mikrotik to override.

─────────────────────────────────────────────────────────────────────────────
DEFAULT OUTPUT (no verbosity flag)
─────────────────────────────────────────────────────────────────────────────
  Without any verbosity flag, logging noise is suppressed and each device
  prints a single completion line as it finishes:

    ✓  198.51.100.1      mikrotik    edge-router-01      7.10.2
    ✓  10.0.0.10          cisco       core-sw01  15.2(2)E7
    ✗  203.0.113.2       FAILED

  Use --progress for a compact bar instead of per-device lines.

─────────────────────────────────────────────────────────────────────────────
VERBOSITY / LOG LEVEL FLAGS
─────────────────────────────────────────────────────────────────────────────
  Control how much log detail is shown.  Named flags take precedence over
  -v shorthand flags.  Without any flag, default output mode applies.

  Short flags (increasing verbosity):
    --v          CRITICAL  — fatal errors only
    --vv         ERROR     — all errors
    --vvv        WARNING   — errors + warnings
    --vvvv       INFO      — normal operational log (previous default)
    --vvvvv      DEBUG     — full detail: credential fallback, cache hits,
                             API probe results, diff internals

  Named flags (same levels, more readable in scripts/cron):
    --critical
    --error
    --warning
    --info
    --debug

  Examples:
    python3 isp_backup.py --vvvv          # INFO — same as old default
    python3 isp_backup.py --debug         # full debug output
    python3 isp_backup.py --warning       # warnings and above only
    python3 isp_backup.py --cisco-only --vv   # Cisco run, errors only

─────────────────────────────────────────────────────────────────────────────
OUTPUT MODE FLAGS
─────────────────────────────────────────────────────────────────────────────
  --progress      Show a single in-place progress bar instead of per-device
                  scroll lines.  Compatible with all verbosity flags.

                    [████████████████░░░░░░░░░░░░░░░░░░░░░░░░] 31/82

─────────────────────────────────────────────────────────────────────────────
SINGLE-DEVICE FLAGS
─────────────────────────────────────────────────────────────────────────────
  These flags are only valid when a TARGET_IP is also supplied.
  They never affect the exclusion list or the full device fleet unless
  --nosave is not specified.

─────────────────────────────────────────────────────────────────────────────
FULL-RUN AND FILTER FLAGS
─────────────────────────────────────────────────────────────────────────────
  --help              Print this help text and exit.

  --setup             Interactive first-run wizard.  Walks you through
                      configuring your device fleet and credentials, then
                      writes fleet.json, credentials.json, and optionally
                      smtp.json.  Run this on a fresh install to get
                      operational in one command.  Safe to re-run -- it
                      will ask before overwriting existing files.

  --list              Print a status table of all configured devices:
                      vendor, hostname, last backup date, software version,
                      and which credential is cached.  No backup is run.
                      Exclusions are highlighted.

  --mikrotik-only     Full run: Mikrotik devices only.
                      Skips all CISCO_DEVICES entries.  Mutually exclusive
                      with --cisco-only.

  --cisco-only        Full run: Cisco / SSH devices only.
                      Skips the Mikrotik fleet.  Mutually exclusive with
                      --mikrotik-only.

  --nosave            Single-target: do not save the IP to the device list
                      and do not write a backup file.  Use for probing.

  --cisco             Single-target: force SSH / Cisco path regardless of
                      IP type.  Mutually exclusive with --mikrotik.

  --mikrotik          Single-target: force Mikrotik API path for an RFC1918
                      address (which defaults to Cisco/SSH otherwise).  When
                      saving (the default), permanently adds the IP to the
                      Mikrotik additional list.  Mutually exclusive with
                      --cisco.

  --tmux              Launch a split-pane tmux session and run the backup
                      inside it.  Panes are divided by device type:
                        top-left     MIKROTIK  — filtered log stream
                        top-right    CISCO     — filtered log stream
                        bottom-left  RUNNER    — raw output + script control
                        bottom-right SUMMARY   — main/summary messages only
                      All output is tee'd to a temp log file in /tmp.
                      Key bindings: Ctrl-b arrow (move pane), Ctrl-b z
                      (zoom pane full-screen), Ctrl-b d (detach).

  --password PWD      Inject a credential to try first this run, and save
                      it to credentials.json for all future runs.
                      Default username is the push_user value from
                      credentials.json unless --username is also supplied.

  --username USER     Pair with --password to specify a full credential.
                      Has no effect without --password.

  --debug-email       Capture full SMTP session transcript and write it
                      to smtp_debug.log in the script directory.
                      Does not affect the verbosity of console output.

  --email-to ADDR     Override the recipient list from smtp.json for this
                      run only.  Accepts a comma-separated list of addresses.
                      Does not modify smtp.json.
                      Example: --email-to ops@example.com,noc@example.com

  --remove-exclusion IP[,IP,...]
                      Remove one or more IPs from excluded_routers.json
                      and exit without running a backup.

                      Devices are added to excluded_routers.json
                      automatically when a backup fails.  Use this flag
                      to clear them so they are retried on the next run.

                      Accepts a comma-separated list of IPs, or the
                      wildcard * (quoted) to clear ALL exclusions at once.

                      Examples:
                        --remove-exclusion 198.51.100.2
                        --remove-exclusion 198.51.100.2,203.0.113.2
                        --remove-exclusion "*"

                      To see what is currently excluded before removing:
                        python3 isp_backup.py --list

  --remove-router IP[,IP,...]
                      Permanently remove one or more IPs from the backup
                      fleet and exit.  Use for decommissioned or persistently
                      unreachable devices.  Writes to removed_routers.json.
                      Also clears the IP from excluded_routers.json.
                      To restore a device, delete its entry from
                      removed_routers.json and re-add it to the device list.
                      Example:
                        --remove-router 198.51.100.2,203.0.113.10

  --retry IP[,IP,...]  Re-run backup on a specific set of IPs, bypassing the
                      exclusion list.  Combine with --mikrotik or --cisco to
                      force a vendor type on all IPs in the list.
                      Removes matched IPs from excluded_routers.json before
                      running so they are not skipped.
                      Example:
                        --retry 10.0.0.49,198.51.100.22 --mikrotik
                        --retry 10.0.0.55 --cisco

  --scanner [IP[,IP,...]]
                      Run security scanner instead of backup.  Checks every
                      Mikrotik device for known compromise indicators:
                        - SOCKS proxy enabled (TrickBot, Meris, 2025 botnet)
                        - Web proxy enabled (cryptomining injection)
                        - Suspicious scheduled tasks (fetch/download scripts)
                        - Unknown user accounts (e.g. 'service')
                        - Suspicious files on flash (.php, .html, .elf)
                        - L2TP clients (Meris 'lvpn' indicator)
                        - Static DNS entries (cache poisoning)
                        - Firewall rules allowing port 5678
                        - Suspicious NAT redirect rules
                        - Unrestricted management services
                        - Packet sniffer running
                        - CVE-2023-30799 version check
                      Uses the same credential fallback as backup mode.
                      Without IPs, scans the full Mikrotik fleet.
                      With IPs, scans only those devices.
                      Example:
                        --scanner                     (full fleet)
                        --scanner 203.0.113.6         (single device)
                        --scanner 203.0.113.6,198.51.100.1  (multiple)

  --attach-configs    Zip all backed-up config files from this run and
                      attach the archive to the email report.  The zip is
                      named configs_YYYYMMDD-HHMMSS.zip and is not retained
                      on disk — it exists only in the email attachment.
                      Has no effect if email is disabled in smtp.json.

─────────────────────────────────────────────────────────────────────────────
EXAMPLES
─────────────────────────────────────────────────────────────────────────────
  # First time?  Run the setup wizard
  python3 isp_backup.py --setup

  # Full run — clean scroll output (default)
  python3 isp_backup.py

  # Full run with standard INFO log output (old default behavior)
  python3 isp_backup.py --vvvv

  # Full run with progress bar only
  python3 isp_backup.py --progress

  # Full run, errors only shown in log
  python3 isp_backup.py --error

  # Full debug output
  python3 isp_backup.py --debug

  # Mikrotik fleet only
  python3 isp_backup.py --mikrotik-only

  # Cisco fleet only
  python3 isp_backup.py --cisco-only

  # Show device status table (no backup)
  python3 isp_backup.py --list

  # Back up a new Cisco switch and add it to the permanent list
  python3 isp_backup.py 10.0.0.50

  # Probe a device without adding it to the list
  python3 isp_backup.py 10.0.0.50 --nosave

  # Try a specific password; save it to credentials.json for all future runs
  python3 isp_backup.py 10.0.0.50 --password newpass123

  # Full credential (username + password) injected, saved, and tried first
  python3 isp_backup.py 10.0.0.50 --username admin --password cisco123

  # Force SSH on a public-IP Cisco device
  python3 isp_backup.py 203.0.113.1 --cisco

  # Inject a rotated password for the current full run and save it
  python3 isp_backup.py --password rotated_password

  # Troubleshoot email delivery — writes full SMTP transcript to smtp_debug.log
  python3 isp_backup.py --debug-email

  # Back up an RFC1918 Mikrotik and add it permanently to the fleet
  python3 isp_backup.py 10.0.0.5 --mikrotik

  # Probe an RFC1918 Mikrotik without saving it to the list
  python3 isp_backup.py 10.0.0.5 --mikrotik --nosave

  # See what is currently excluded (shown in the --list table)
  python3 isp_backup.py --list

  # Remove a single IP from the exclusion list and retry it next run
  python3 isp_backup.py --remove-exclusion 198.51.100.2

  # Remove multiple IPs at once
  python3 isp_backup.py --remove-exclusion 198.51.100.2,203.0.113.2

  # Clear ALL exclusions and retry every device on the next run
  python3 isp_backup.py --remove-exclusion "*"

  # Send this run's report to a different address without changing smtp.json
  python3 isp_backup.py --email-to noc@example.com

  # Cisco-only run, attach all configs as a zip, send to an alternate address
  python3 isp_backup.py --cisco-only --attach-configs --email-to ops@example.com

  # Full run with configs zipped and attached to the normal recipient list
  python3 isp_backup.py --attach-configs

  # Retry specific excluded devices as Mikrotik
  python3 isp_backup.py --retry 10.0.0.49,198.51.100.22,203.0.113.11 --mikrotik

  # Retry a single device as Cisco
  python3 isp_backup.py --retry 10.0.0.55 --cisco

  # Run inside a tmux session with Mikrotik/Cisco split panes
  python3 isp_backup.py --tmux
  python3 isp_backup.py --cisco-only --tmux

  # Scan full Mikrotik fleet for compromise indicators
  python3 isp_backup.py --scanner

  # Scan a single device
  python3 isp_backup.py --scanner 203.0.113.6

  # Scan specific devices
  python3 isp_backup.py --scanner 203.0.113.6,198.51.100.1,198.51.100.5

  # Generate a blank credentials.json template (first-time setup)
  python3 isp_backup.py --reset-all

─────────────────────────────────────────────────────────────────────────────
CREDENTIALS
─────────────────────────────────────────────────────────────────────────────
  Credentials are loaded from credentials.json at startup.  The script will
  not run without this file — run --reset-all to generate a blank template.

    {
        "mikrotik": [
            {"username": "admin", "password": "yourpass"}
        ],
        "cisco": [
            {"username": "admin", "password": "yourpass", "secret": ""}
        ],
        "push_user":          "admin",
        "push_password":      "yourpass",
        "push_group":         "full",
        "cisco_password_only": []
    }

  Multiple entries per list are tried in order until one succeeds.  The
  known-good credential is cached in device_credentials.json and tried
  first on all future connections to that device.

  push_user is created / verified on any Mikrotik where a fallback
  credential was required, ensuring a known-good account on all devices.

  cisco_password_only lists passwords tried on devices that present a
  password-only prompt (no username field), e.g. older IOS VTY auth.

  Use --password [--username] to inject a credential for the current run
  and save it to credentials.json automatically.

─────────────────────────────────────────────────────────────────────────────
EMAIL / SMTP
─────────────────────────────────────────────────────────────────────────────
  SMTP settings are loaded from smtp.json at startup.  If the file is
  missing, email is silently disabled and the run continues normally.
  last_email.txt is always written after a run regardless of this setting.

    {
        "enabled":  true,
        "host":     "smtp.mailgun.org",
        "port":     587,
        "user":     "you@yourdomain.com",
        "password": "your_smtp_password",
        "from":     "you@yourdomain.com",
        "to":       ["recipient@example.com"],
        "subject":  "Router Backup Report",
        "timeout":  15
    }

  Port 587 with a password triggers STARTTLS + login automatically.
  Port 25 with no password sends unauthenticated (open relay).
  Use --debug-email to write a full SMTP session transcript to smtp_debug.log.

─────────────────────────────────────────────────────────────────────────────
RESET
─────────────────────────────────────────────────────────────────────────────
  Each reset switch prints a full manifest of what will be affected and
  requires typing YES before making any changes.

  --reset-state     Delete all backup files, excluded_routers.json, and
                    device_credentials.json.
                    credentials.json, smtp.json, and device lists are NOT changed.

  --reset-devices   Everything in --reset-state, plus clear CISCO_DEVICES
                    and strip any IPs auto-saved to _build_routers().
                    credentials.json is NOT changed.

  --reset-all       Everything in --reset-devices, plus restore
                    credentials.json to factory defaults, removing any
                    passwords added via --password.

─────────────────────────────────────────────────────────────────────────────
STATE FILES  (all in the same directory as isp_backup.py)
─────────────────────────────────────────────────────────────────────────────
  credentials.json        All login credentials.  Required -- script exits
                          without it.  Generate via --setup or --reset-all.

  fleet.json              Device lists (Mikrotik IPs, Cisco devices).
                          Optional -- if missing, uses hardcoded defaults
                          baked into the script.  Created by --setup or
                          when you save a single-target device.  When
                          present, overrides all hardcoded device lists.

  smtp.json               SMTP config.  Optional — email is disabled if missing.

  device_credentials.json Per-device cache of the last working credential.
                          Loaded once at startup, flushed once at end of run.

  excluded_routers.json   Devices that failed last run.  Auto-populated on
                          failure.  Clear with --remove-exclusion.

  last_email.txt          The email body from the most recent run.  Always
                          written regardless of email enabled/disabled.

  smtp_debug.log          Full SMTP session transcript.  Written only when
                          --debug-email is specified.

─────────────────────────────────────────────────────────────────────────────
BACKUP FILES
─────────────────────────────────────────────────────────────────────────────
  backups/mikrotik/   RouterOS .rsc exports  (hostname_YYYYMMDD-HHMMSS.rsc)
  backups/cisco/      Cisco running-configs  (hostname_YYYYMMDD-HHMMSS.cfg)

  A latest.<ext> symlink-equivalent is maintained per device for diff tracking.
  Config diffs are computed on every run and included in the email report.
  Only meaningful changes are reported — volatile lines (timestamps, NTP
  clock-period, build headers) are stripped before comparison.

─────────────────────────────────────────────────────────────────────────────
SCHEDULING
─────────────────────────────────────────────────────────────────────────────
  Linux / WSL cron (daily at 02:00):
    0 2 * * * cd /path/to/scripts && python3 isp_backup.py >> backup.log 2>&1

  Windows Task Scheduler (compiled exe):
    Program:   C:\\Scripts\\isp_backup.exe
    Arguments: --progress
    Start in:  C:\\Scripts

  Build Windows exe (run from Windows Python, not WSL):
    pip install pyinstaller
    pyinstaller --onefile --name isp_backup isp_backup.py
"""

# Handle --help / -h before any imports so it works even if deps are not installed
import sys as _sys
if "--help" in _sys.argv or "-h" in _sys.argv:
    print(__doc__)
    _sys.exit(0)

# Trap unknown flags before imports so the error is immediate and clean
_KNOWN_FLAGS_EARLY = {
    "--help", "-h", "--list",
    "--mikrotik-only", "--cisco-only",
    "--cisco", "--nosave", "--save",
    "--password", "--username",
    "--debug-email",
    "--email-to", "--attach-configs",
    "--mikrotik", "--tmux",
    "--reset-state", "--reset-devices", "--reset-all",
    "--remove-exclusion", "--scanner",
    "--setup",
}
_KNOWN_FLAGS_EARLY |= {
    "--v", "--vv", "--vvv", "--vvvv", "--vvvvv",
    "--debug", "--info", "--warning", "--error", "--critical",
    "--progress", "--retry", "--remove-router",
}
_VALUED_FLAGS_EARLY = {"--password", "--username", "--email-to", "--remove-exclusion", "--retry", "--remove-router", "--scanner"}
_unknown_early = []
_ei = 1
while _ei < len(_sys.argv):
    _ea = _sys.argv[_ei]
    if _ea.startswith("-"):
        if _ea not in _KNOWN_FLAGS_EARLY:
            _unknown_early.append(_ea)
        elif _ea in _VALUED_FLAGS_EARLY:
            _ei += 1
    _ei += 1
if _unknown_early:
    _sep = ", "
    print(f"\nERROR: Unknown argument(s): {_sep.join(_unknown_early)}")
    print(__doc__)
    _sys.exit(1)
del _KNOWN_FLAGS_EARLY, _VALUED_FLAGS_EARLY, _unknown_early, _ei

import threading as _threading_mod

import ftplib
import io
import json
import logging
import os
import re
import smtplib
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from datetime import datetime
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email import encoders as _email_encoders

# ---------------------------------------------------------------------------
# THREAD-LOCAL LOG CONTEXT
# ---------------------------------------------------------------------------
# Each worker thread sets _log_ctx.device before doing any work.
# DeviceLogFilter injects it into every LogRecord so the formatter can
# display which device each message belongs to without touching every
# logging.info() call.

_log_ctx = _threading_mod.local()

class _DeviceLogFilter(logging.Filter):
    def filter(self, record):
        record.device = getattr(_log_ctx, "device", "-" * 15)
        return True



from librouteros import connect
from librouteros.exceptions import TrapError, FatalError
try:
    from netmiko import ConnectHandler
    from netmiko.exceptions import NetMikoAuthenticationException, NetMikoTimeoutException
    NETMIKO_AVAILABLE = True
except ImportError:
    NETMIKO_AVAILABLE = False

# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def is_rfc1918(ip: str) -> bool:
    """Return True if ip falls in 10/8, 172.16/12, or 192.168/16."""
    try:
        parts = list(map(int, ip.split(".")))
        if len(parts) != 4:
            return False
        a, b = parts[0], parts[1]
        return (
            a == 10
            or (a == 172 and 16 <= b <= 31)
            or (a == 192 and b == 168)
        )
    except Exception:
        return False


# ---------------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# FLEET LOADER
# Reads fleet.json if present. Falls back to hardcoded lists if missing.
# fleet.json is created by --setup or can be hand-edited.
# ---------------------------------------------------------------------------

_FLEET_FROM_FILE = False   # set True when fleet.json is the source of device lists

def _load_fleet() -> dict:
    """Load fleet.json if it exists. Returns None if missing."""
    if not os.path.isfile(FLEET_FILE):
        return None
    try:
        with open(FLEET_FILE) as f:
            data = json.load(f)
        return data
    except Exception as exc:
        logging.warning("Could not parse fleet.json: %s -- falling back to hardcoded lists.", exc)
        return None


def _save_fleet(data: dict):
    """Write fleet.json atomically."""
    with open(FLEET_FILE, "w") as f:
        json.dump(data, f, indent=2)


def _build_routers() -> list[dict]:
    global _FLEET_FROM_FILE
    fleet = _load_fleet()
    if fleet and "mikrotik" in fleet:
        _FLEET_FROM_FILE = True
        hosts = fleet["mikrotik"]
        # Accept both plain IP strings and {"host": ..., "port": ...} dicts
        result = []
        for entry in hosts:
            if isinstance(entry, str):
                result.append({"host": entry, "port": 8728})
            elif isinstance(entry, dict):
                result.append({"host": entry["host"], "port": entry.get("port", 8728)})
        return result
    # Hardcoded fallback (only used when fleet.json is absent)
    # Run --setup to populate fleet.json with your own device list.
    return []


def _load_cisco_from_fleet() -> list[dict]:
    """Load Cisco devices from fleet.json if present."""
    fleet = _load_fleet()
    if fleet and "cisco" in fleet:
        result = []
        for entry in fleet["cisco"]:
            if isinstance(entry, dict):
                result.append({
                    "host":        entry.get("host", ""),
                    "port":        entry.get("port", 22),
                    "name":        entry.get("name", ""),
                    "device_type": entry.get("device_type", ""),
                })
        return result
    return None  # signal to use hardcoded

ROUTERS: list[dict] = _build_routers()

API_PORT        = 8728
API_TIMEOUT     = 1
API_RETRIES     = 3
API_RETRY_DELAY = 2

# Local directory to save backup files (created if it does not exist)
BACKUP_DIR         = "backups"
BACKUP_DIR_MIKROTIK = os.path.join(BACKUP_DIR, "mikrotik")
BACKUP_DIR_CISCO    = os.path.join(BACKUP_DIR, "cisco")

# Anchor all state files to the script's own directory so they are found
# regardless of the working directory the script is launched from.
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# File that tracks routers excluded from future runs after consecutive failures
EXCLUDED_FILE   = os.path.join(_SCRIPT_DIR, "excluded_routers.json")

# File that permanently removes routers from the fleet (unresponsive/decommissioned)
REMOVED_FILE    = os.path.join(_SCRIPT_DIR, "removed_routers.json")

# File that records the last successful credential (username+password) per device IP
CRED_CACHE_FILE = os.path.join(_SCRIPT_DIR, "device_credentials.json")

# External credentials file -- loaded at startup, exits if missing
CREDS_FILE      = os.path.join(_SCRIPT_DIR, "credentials.json")

# External fleet file -- device lists loaded from here if present, falls back to hardcoded
FLEET_FILE      = os.path.join(_SCRIPT_DIR, "fleet.json")

# External SMTP/email config file -- loaded at startup, uses safe defaults if missing
SMTP_FILE       = os.path.join(_SCRIPT_DIR, "smtp.json")

# Last email body written after every successful send
LAST_EMAIL_FILE = os.path.join(_SCRIPT_DIR, "last_email.txt")

# SMTP debug log written when --debug-email is passed
EMAIL_DEBUG_LOG = os.path.join(_SCRIPT_DIR, "smtp_debug.log")

# ---------------------------------------------------------------------------
# CREDENTIAL LOADER
# Reads credentials.json from the script directory.
# No credentials are hardcoded — the script will not start without the file.
# Run --reset-all to generate a blank credentials.json template.
# ---------------------------------------------------------------------------

# Template written by --reset-all.  Contains structure only — no real passwords.
_CREDS_TEMPLATE = {
    "mikrotik": [
        {"username": "admin", "password": ""},
    ],
    "cisco": [
        {"username": "admin", "password": "", "secret": ""},
    ],
    "push_user":     "",
    "push_password": "",
    "push_group":    "full",
    "cisco_password_only": []
}


def _load_credentials():
    """
    Load credentials from credentials.json.  Hard-exits with a clear message
    if the file is missing, unreadable, or missing required keys.
    Returns (mikrotik_list, cisco_list, push_user, push_password, push_group).
    """
    if not os.path.isfile(CREDS_FILE):
        print(f"\nERROR: credentials.json not found.")
        print(f"  Expected location: {CREDS_FILE}")
        print(f"\n  First time?  Run:  python3 isp_backup.py --setup")
        print(f"  Or manually run:   python3 isp_backup.py --reset-all")
        print(f"  to generate a blank template, then fill it in.")
        sys.exit(1)
    try:
        with open(CREDS_FILE) as _cf:
            _data = json.load(_cf)
    except Exception as exc:
        print(f"\nERROR: Could not parse credentials.json: {exc}")
        print(f"  Fix or delete {CREDS_FILE} and try again.")
        sys.exit(1)
    _mt  = _data.get("mikrotik")
    _cs  = _data.get("cisco")
    _pu  = _data.get("push_user")
    _pp  = _data.get("push_password")
    _pg  = _data.get("push_group", "full")
    _cpo = _data.get("cisco_password_only", [])
    missing = [k for k, v in [("mikrotik", _mt), ("cisco", _cs),
                               ("push_user", _pu), ("push_password", _pp)] if not v]
    if missing:
        print(f"\nERROR: credentials.json is missing or empty for: {missing}")
        print(f"  Edit {CREDS_FILE} and fill in all required fields.")
        sys.exit(1)
    return _mt, _cs, _pu, _pp, _pg, _cpo


# Defer credential loading when --setup is requested (files may not exist yet)
if "--setup" in _sys.argv:
    CREDENTIALS = []
    CISCO_CREDENTIALS = []
    PUSH_USER = ""
    PUSH_PASSWORD = ""
    PUSH_GROUP = "full"
    _CISCO_PASSWORD_ONLY_FROM_FILE = []
else:
    (
        CREDENTIALS,
        CISCO_CREDENTIALS,
        PUSH_USER,
        PUSH_PASSWORD,
        PUSH_GROUP,
        _CISCO_PASSWORD_ONLY_FROM_FILE,
    ) = _load_credentials()

# ---------------------------------------------------------------------------
# SMTP / EMAIL LOADER
# Reads smtp.json from the script directory.
# Falls back to safe defaults (email disabled) if the file is missing.
# Edit smtp.json to configure — no script edit needed.
# ---------------------------------------------------------------------------

_SMTP_DEFAULTS = {
    "enabled":  False,
    "host":     "",
    "port":     25,
    "user":     "",
    "password": "",
    "from":     "",
    "to":       [],
    "subject":  "Router Backup Report",
    "timeout":  10
}


def _load_smtp():
    """Load SMTP config from smtp.json. Falls back to disabled defaults if missing."""
    try:
        with open(SMTP_FILE) as _sf:
            _d = {**_SMTP_DEFAULTS, **json.load(_sf)}
    except FileNotFoundError:
        logging.warning("smtp.json not found — email reporting disabled.")
        _d = dict(_SMTP_DEFAULTS)
    except Exception as exc:
        logging.warning("Could not parse smtp.json: %s — email reporting disabled.", exc)
        _d = dict(_SMTP_DEFAULTS)
    return _d


_SMTP = _load_smtp()
SMTP_ENABLED  = _SMTP["enabled"]
SMTP_HOST     = _SMTP["host"]
SMTP_PORT     = _SMTP["port"]
SMTP_USER     = _SMTP["user"]
SMTP_PASSWORD = _SMTP["password"]
EMAIL_FROM    = _SMTP["from"]
EMAIL_TO      = _SMTP["to"]
EMAIL_SUBJECT = _SMTP["subject"]
SMTP_TIMEOUT  = int(_SMTP.get("timeout", 10))

# Seconds to wait for input before auto-skipping the re-add prompt
PROMPT_TIMEOUT = 2

# Number of parallel threads for backup
THREADS = 12

# ---------------------------------------------------------------------------
# CISCO DEVICES
# Add Cisco devices here. device_type can be left blank for auto-detection.
# Supported: cisco_ios, cisco_xe, cisco_xr, cisco_nxos, cisco_asa
# ---------------------------------------------------------------------------

CISCO_DEVICES: list[dict] = _load_cisco_from_fleet() or [
    # Run --setup to populate fleet.json with your Cisco/SSH devices.
    # {"host": "10.0.0.1", "port": 22, "name": "core-sw01", "device_type": "cisco_ios"},
]

# Passwords to try when the device presents a password-only prompt (no username field)
# Used for devices like older IOS with "Password:" login or VTY password auth
CISCO_PASSWORD_ONLY = _CISCO_PASSWORD_ONLY_FROM_FILE  # Loaded from credentials.json "cisco_password_only"

# Auto-detection order when device_type is blank
CISCO_DETECT_ORDER = ["cisco_ios", "cisco_xe", "cisco_xr", "cisco_nxos", "cisco_asa"]

# SSH timeout for Cisco (seconds)
CISCO_TIMEOUT = 30

# ---------------------------------------------------------------------------
# CONNECTION
# ---------------------------------------------------------------------------

def get_api(host: str, username: str, password: str, port: int = API_PORT):
    return connect(
        host     = host,
        username = username,
        password = password,
        port     = port,
        timeout  = API_TIMEOUT,
    )


def push_user(api, host: str):
    try:
        existing = list(api.path("user"))
        if any(u.get("name") == PUSH_USER for u in existing):
            logging.info("  User %s already exists on %s — skipping push.", PUSH_USER, host)
            return
        api.path("user").add(**{
            "name":     PUSH_USER,
            "password": PUSH_PASSWORD,
            "group":    PUSH_GROUP,
        })
        logging.info("  Pushed user %s to %s.", PUSH_USER, host)
    except Exception as exc:
        logging.warning("  Could not push user to %s: %s", host, exc)


def get_hostname(api) -> str:
    try:
        result = list(api.path("system", "identity"))
        return result[0].get("name", "") if result else ""
    except Exception as exc:
        logging.warning("  Could not fetch hostname: %s", exc)
        return ""


def get_export(api, hostname: str, host: str,
               credentials=None, port: int = API_PORT,
               working_cred: dict = None):
    """
    Export router config using /export file= then retrieve via FTP.

    RouterOS API does not return file contents for large files.
    Strategy:
      1. Trigger /export file=<name> via API
      2. Temporarily enable FTP on the router
      3. Download the .rsc via Python ftplib
      4. Disable FTP and delete the file from router flash

    credentials/port are passed in so we can reconnect if the RouterOS
    session goes idle during the up-to-45s file-wait loop (RouterOS drops
    idle sockets quickly when API_TIMEOUT=1).
    """
    import ftplib, io

    safe        = (hostname or "backup").replace("/", "-").replace("\\", "-").replace(" ", "_")
    export_name = f"api-backup-{safe}"
    rsc_name    = f"{export_name}.rsc"

    # Step 1 — check ROS version then trigger export
    logging.info("  Triggering /export file=%s ...", export_name)
    try:
        res = list(api.path("system", "resource"))
        ros_version = res[0].get("version", "") if res else ""
        logging.info("  ROS version: %s", ros_version)
        is_v7 = ros_version.startswith("7") or ros_version.startswith("8")
    except Exception:
        ros_version = ""
        is_v7 = False

    try:
        if is_v7:
            logging.info("  Using show-sensitive export (ROS v7+).")
            tuple(api("/export", **{"file": export_name, "show-sensitive": "yes"}))
        else:
            logging.info("  Using plain export (ROS v6 — secrets excluded by RouterOS).")
            tuple(api("/export", **{"file": export_name}))
    except Exception as exc:
        # Timeout is normal on large configs — the export still writes to flash
        # Continue and check if the file appeared anyway
        logging.debug("  /export command returned: %s (normal for file= exports — checking flash).", exc)

    # Step 2 — wait for file to appear (up to 15s)
    logging.info("  Waiting for export file to appear ...")
    matched = False
    for attempt in range(1, 46):  # wait up to 45s for large configs
        time.sleep(1)
        try:
            files = list(api.path("file"))
            if any(rsc_name in f.get("name", "") for f in files):
                logging.info("  File ready after %ds.", attempt)
                matched = True
                break
        except Exception:
            pass
    if not matched:
        logging.error("  Export file never appeared on router flash.")
        return ""  # caller will try SSH fallback

    # Step 2b — always open a fresh connection before querying /ip/service.
    # The /export timeout and repeated /file polls leave stale response data
    # in the librouteros socket buffer.  librouteros does not raise an exception
    # when this happens — it silently returns the buffered data (flash filenames)
    # as if it were the /ip/service response.  Unconditional reconnect is the
    # only reliable way to guarantee a clean socket before Step 3.
    try:
        api.close()
    except Exception:
        pass
    api = None
    _reconnect_creds = [working_cred] if working_cred else []
    for c in (credentials or []):
        if not any(c["username"] == x["username"] and c["password"] == x["password"]
                   for x in _reconnect_creds):
            _reconnect_creds.append(c)
    for cred in _reconnect_creds:
        try:
            api = connect(
                host=host,
                username=cred["username"],
                password=cred["password"],
                port=port,
                timeout=API_TIMEOUT,
            )
            logging.debug("  Fresh connection for FTP phase: %s.", cred["username"])
            break
        except Exception:
            pass
    svc = []
    if api is None:
        logging.warning("  Could not reconnect for FTP phase — FTP enable will be skipped.")
    else:
        try:
            svc = list(api.path("ip", "service"))
        except Exception as exc:
            logging.warning("  /ip/service query failed after reconnect: %s", exc)

    # Step 3 — enable FTP temporarily (svc already fetched in Step 2b)
    text = ""
    ftp_was_disabled = True
    ftp_entry_id     = None
    try:
        svc_names = list(dict.fromkeys(s.get("name") for s in (svc or [])))
        logging.info("  Services found: %s", svc_names)
        ftp_entry = next((s for s in svc if s.get("name") == "ftp"), None)
        if ftp_entry:
            ftp_entry_id     = ftp_entry.get(".id")
            ftp_was_disabled = ftp_entry.get("disabled", "true") in (True, "true")
            logging.info("  FTP service .id=%s  disabled=%s", ftp_entry_id, ftp_was_disabled)
            if ftp_was_disabled:
                logging.info("  Enabling FTP temporarily ...")
                api.path("ip", "service").update(**{".id": ftp_entry_id, "disabled": "false"})
                time.sleep(2)
                logging.info("  FTP enabled.")
        else:
            logging.warning("  No FTP service entry found in /ip/service.")
    except Exception as exc:
        logging.warning("  FTP enable error: %s", exc)

    # Step 4 — download via FTP; try the credential that worked for the API
    # session first, then fall back to the full list only if needed.
    _ftp_creds = [working_cred] if working_cred else []
    for c in (credentials or CREDENTIALS):
        if not any(c["username"] == x["username"] and c["password"] == x["password"]
                   for x in _ftp_creds):
            _ftp_creds.append(c)
    for cred in _ftp_creds:
        try:
            logging.info("  FTP attempt: %s@%s ...", cred["username"], host)
            buf = io.BytesIO()
            ftp = ftplib.FTP()
            ftp.connect(host, 21, timeout=10)
            ftp.login(cred["username"], cred["password"])
            ftp.retrbinary(f"RETR {rsc_name}", buf.write)
            ftp.quit()
            text = buf.getvalue().decode("utf-8", errors="replace")
            logging.info("  Downloaded via FTP (%d bytes).", len(text))
            break
        except Exception as exc:
            logging.info("  FTP failed (%s): %s", cred["username"], exc)

    # Step 5 — disable FTP again if we enabled it
    if ftp_was_disabled and ftp_entry_id:
        try:
            api.path("ip", "service").update(**{".id": ftp_entry_id, "disabled": "true"})
            logging.info("  FTP re-disabled.")
        except Exception as exc:
            logging.warning("  Could not re-disable FTP: %s", exc)

    # Step 6 — clean up export file from router flash
    try:
        files = list(api.path("file"))
        match = next((f for f in files if rsc_name in f.get("name", "")), None)
        if match:
            api.path("file").remove(match[".id"])
            logging.debug("  Removed %s from router flash.", rsc_name)
    except Exception as exc:
        logging.debug("  Could not remove export file: %s", exc)

    if not text:
        logging.error("  All export methods failed — no config retrieved.")

    return text, ros_version, api


def get_pppoe_secrets(api) -> str:
    """
    Pull /ppp/secret entries via API and return a commented block
    suitable for appending to a RouterOS .rsc backup file.
    Only called on v6 routers where /export omits passwords.
    """
    try:
        secrets = list(api.path("ppp", "secret"))
        if not secrets:
            return ""
        lines = [
            "",
            "# ---------------------------------------------------------------------------",
            "# PPPoE Secrets (appended by backup script — not output by ROS v6 /export)",
            "# ---------------------------------------------------------------------------",
        ]
        for s in secrets:
            name     = s.get("name", "")
            password = s.get("password", "")
            profile  = s.get("profile", "")
            service  = s.get("service", "")
            comment  = s.get("comment", "")
            caller   = s.get("caller-id", "")
            ip       = s.get("remote-address", "")
            disabled = s.get("disabled", "false")
            line = (
                f"/ppp secret add name={name} password={password}"
                f" profile={profile} service={service}"
            )
            if caller:
                line += f" caller-id={caller}"
            if ip:
                line += f" remote-address={ip}"
            if disabled == "true":
                line += " disabled=yes"
            if comment:
                line += f" comment=\"{comment}\""
            lines.append(line)
        lines.append("# ---------------------------------------------------------------------------")
        logging.info("  Appended %d PPPoE secrets to backup.", len(secrets))
        return "\n".join(lines) + "\n"
    except Exception as exc:
        logging.warning("  Could not retrieve PPPoE secrets: %s", exc)
        return ""


# ---------------------------------------------------------------------------
# CONFIG DIFF
# ---------------------------------------------------------------------------

# Compiled once at module level — reused by _strip_noise() on every diff
_VOLATILE_CISCO = re.compile(
    r'^(ntp clock-period\x08'
    r'|!\s*Last configuration change'
    r'|!\s*NVRAM config last updated'
    r'|Building configuration'
    r'|Current configuration\s*:)',
    re.IGNORECASE
)
_MIKROTIK_HDR = re.compile(
    r'^#\s*(Router|IP|Version|Exported)\s*:', re.IGNORECASE
)
_CISCO_HDR = re.compile(
    r'^!\s*(Backup:|Platform:|Saved:|-{5})', re.IGNORECASE
)

def _strip_noise(text: str, vendor: str) -> list:
    """
    Remove header block and volatile lines from a config so diffs only surface
    real configuration changes.

    Returns a sorted list of non-empty stripped lines (order-independent diff —
    avoids false positives from RouterOS reordering interface/route blocks).
    """
    lines = text.splitlines()
    result = []
    in_header = True
    for line in lines:
        s = line.rstrip()

        # Skip header block at the top of the file
        if in_header:
            if vendor == "mikrotik":
                if _MIKROTIK_HDR.match(s) or s.strip() in ("#", ""):
                    continue
            else:  # cisco
                if _CISCO_HDR.match(s) or s.strip() == "":
                    continue
            in_header = False

        # Skip volatile lines anywhere
        if vendor == "cisco" and _VOLATILE_CISCO.match(s):
            continue

        if s:
            result.append(s)

    return sorted(result)


def _compute_diff(latest_path: str, new_content: str, hostname: str,
                  vendor: str) -> dict:
    """
    Compare the existing latest backup against new_content.

    Returns:
        {
            "hostname": str,
            "status":   "new" | "changed" | "unchanged",
            "adds":     [str, ...],   lines present in new but not old
            "deletes":  [str, ...],   lines present in old but not new
        }
    """
    import difflib
    result = {"hostname": hostname, "status": "unchanged", "adds": [], "deletes": []}

    if not os.path.isfile(latest_path):
        result["status"] = "new"
        return result

    try:
        with open(latest_path, encoding="utf-8", errors="replace") as fh:
            old_text = fh.read()
    except Exception:
        result["status"] = "new"
        return result

    old_lines = _strip_noise(old_text,   vendor)
    new_lines = _strip_noise(new_content, vendor)

    if old_lines == new_lines:
        return result  # unchanged

    # Use set diff to find adds/deletes (avoids ordering noise)
    old_set = set(old_lines)
    new_set = set(new_lines)
    adds    = sorted(new_set - old_set)
    deletes = sorted(old_set - new_set)

    if adds or deletes:
        result["status"]  = "changed"
        result["adds"]    = adds
        result["deletes"] = deletes

    return result


def _check_version_change(hostname: str, current_version: str, backup_dir: str):
    """
    Compare current_version against the version recorded in the latest backup file.
    Logs a warning if the version has changed.
    """
    safe_name = hostname.replace("/", "-").replace("\\", "-").replace(" ", "_")
    # Look for latest .rsc or .cfg
    for ext in ("rsc", "cfg"):
        latest = os.path.join(backup_dir, f"{safe_name}.{ext}")
        if os.path.isfile(latest):
            try:
                with open(latest) as f:
                    head = f.read(512)
                # Mikrotik header: # Exported: ... (no version line) — version in content
                # Cisco header:    ! Platform: ...  Version: ...
                m = re.search(r"(?:Version)\s*[:\s]+([^\r\n]+)", head, re.IGNORECASE)
                if not m:
                    # Try Mikrotik style — version is in the /system resource export
                    m = re.search(r"software-id=.*?#.*?(\d+\.\d+[\w.]*)", head)
                if m:
                    prev_version = m.group(1).strip()
                    if prev_version and prev_version != current_version:
                        logging.warning(
                            "  VERSION CHANGE on %s: %s -> %s",
                            hostname, prev_version, current_version
                        )
                    else:
                        logging.debug("  Version unchanged: %s", current_version)
            except Exception:
                pass
            return


def save_backup(hostname: str, router_ip: str, content: str, backup_dir: str,
                version: str = ""):
    os.makedirs(backup_dir, exist_ok=True)
    # Sanitize hostname for use as filename
    safe_name = hostname.replace("/", "-").replace("\\", "-").replace(" ", "_") or router_ip
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    filename    = os.path.join(backup_dir, f"{safe_name}.rsc")
    filename_ts = os.path.join(backup_dir, f"{safe_name}_{ts}.rsc")

    header = "\n".join([
        f"# Router  : {hostname}",
        f"# IP      : {router_ip}",
        f"# Version : {version}" if version else "# Version : unknown",
        f"# Exported: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "#",
        "",
    ])

    full_content = header + content

    # Diff against existing latest BEFORE overwriting
    diff_result = _compute_diff(filename, full_content, hostname, "mikrotik")

    # Check for version change before overwriting latest
    if version:
        _check_version_change(hostname, version, backup_dir)

    # Write timestamped copy (never overwritten) and a latest copy
    with open(filename_ts, "w") as fh:
        fh.write(full_content)
    with open(filename, "w") as fh:
        fh.write(full_content)

    logging.info("  Saved -> %s", filename_ts)
    return filename_ts, diff_result

# ---------------------------------------------------------------------------
# EXCLUSION LIST
# ---------------------------------------------------------------------------

def load_excluded() -> dict:
    """Load excluded routers from file. Returns {ip: reason}."""
    if os.path.isfile(EXCLUDED_FILE):
        try:
            with open(EXCLUDED_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def save_excluded(excluded: dict):
    with open(EXCLUDED_FILE, "w") as f:
        json.dump(excluded, f, indent=2)


def load_removed() -> set:
    """Load permanently removed routers. Returns set of IPs."""
    if os.path.isfile(REMOVED_FILE):
        try:
            with open(REMOVED_FILE) as f:
                return set(json.load(f))
        except Exception:
            pass
    return set()


def save_removed(removed: set):
    with open(REMOVED_FILE, "w") as f:
        json.dump(sorted(removed), f, indent=2)


def load_cred_cache() -> dict:
    if os.path.isfile(CRED_CACHE_FILE):
        try:
            with open(CRED_CACHE_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_cred_cache(cache: dict):
    with open(CRED_CACHE_FILE, "w") as f:
        json.dump(cache, f, indent=2)


# Module-level in-memory cache — loaded once at startup, flushed once at end.
# Avoids a JSON read+write per device across a fleet of 80+ routers.
_CRED_CACHE: dict = load_cred_cache()
_CRED_CACHE_DIRTY: bool = False


def record_cred(ip: str, username: str, password: str = ""):
    """Record the last successful credential into the in-memory cache.
    Flushed to disk once at end of run by flush_cred_cache()."""
    global _CRED_CACHE_DIRTY
    entry = {"username": username, "password": password}
    if _CRED_CACHE.get(ip) != entry:
        _CRED_CACHE[ip] = entry
        _CRED_CACHE_DIRTY = True


def flush_cred_cache():
    """Write the in-memory credential cache to disk only if it changed this run."""
    global _CRED_CACHE_DIRTY
    if _CRED_CACHE_DIRTY:
        save_cred_cache(_CRED_CACHE)
        _CRED_CACHE_DIRTY = False


def prioritize_creds(ip: str, cred_list: list) -> list:
    """Return a copy of cred_list with the known-good credential for ip moved first."""
    cache = _CRED_CACHE
    entry = cache.get(ip)
    if not entry or not isinstance(entry, dict):
        return cred_list
    known_user = entry.get("username", "")
    known_pass = entry.get("password", "")
    match = next(
        (c for c in cred_list
         if c.get("username") == known_user and c.get("password") == known_pass),
        None
    )
    if match and cred_list.index(match) != 0:
        reordered = [match] + [c for c in cred_list if c is not match]
        logging.debug("  Using known-good credential for %s: %s", ip, known_user)
        return reordered
    return cred_list


def _ping(ip: str, timeout: float = 1.0) -> bool:
    """Return True if host responds to a single ICMP ping."""
    import platform, subprocess
    system = platform.system().lower()
    if system == "windows":
        cmd = ["ping", "-n", "1", "-w", str(int(timeout * 1000)), ip]
    else:
        cmd = ["ping", "-c", "1", "-W", str(max(1, int(timeout))), ip]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout + 2)
        return r.returncode == 0
    except Exception:
        return False


def prompt_readd(excluded: dict) -> dict:
    """
    After a backup run, ping every excluded device and print a status report.
    Devices that respond to ping are flagged — they failed backup but appear
    reachable, which warrants investigation.  No user input required.
    """
    if not excluded:
        return excluded

    W = 58
    print(f"\n  {'='*W}")
    print(f"  {'EXCLUDED DEVICES — POST-RUN STATUS':^{W}}")
    print(f"  {'='*W}")
    print(f"  {'IP':<20} {'Excluded since':<22} {'Ping'}")
    print(f"  {'-'*W}")

    # Ping all excluded IPs in parallel
    results = {}
    threads = []
    lock    = threading.Lock()

    def _check(ip):
        up = _ping(ip)
        with lock:
            results[ip] = up

    for ip in excluded:
        t = threading.Thread(target=_check, args=(ip,), daemon=True)
        t.start()
        threads.append(t)
    for t in threads:
        t.join(timeout=3)

    up_and_excluded = []
    for ip, reason in excluded.items():
        up   = results.get(ip, False)
        tag  = "\033[1;31mUP\033[0m  ← investigate" if up else "no response"
        print(f"  {ip:<20} {reason:<22} {tag}")
        if up:
            up_and_excluded.append(ip)

    print(f"  {'='*W}")

    if up_and_excluded:
        print()
        print("  !! WARNING: the following devices are EXCLUDED but appear REACHABLE:")
        for ip in up_and_excluded:
            print(f"       {ip}")
        print()
        print("  These devices responded to ping but failed backup.")
        print("  Possible causes: wrong credentials, API port blocked, SSH")
        print("  not enabled, or firewall ACL missing this host's IP.")
        print()
        print("  To retry them:")
        print(f"    python3 isp_backup.py --remove-exclusion {','.join(up_and_excluded)}")
        print()
    else:
        print()
        print("  All excluded devices are unreachable (ping: no response).")
        print("  To clear them when they come back online:")
        print('    python3 isp_backup.py --remove-exclusion "*"')
        print()

    return excluded

# ---------------------------------------------------------------------------
# EMAIL
# ---------------------------------------------------------------------------

def send_email(succeeded: list, failed: list, excluded: dict, type_changes: list = None, diff_results: list = None, debug: bool = False, email_to: list = None, attach_configs: bool = False):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        f"{EMAIL_SUBJECT}",
        f"Run time: {ts}",
        f"",
        f"Backed up:  {len(succeeded)}",
        f"Failed:     {len(failed)}",
        f"Excluded:   {len(excluded)}",
        f"",
    ]
    if succeeded:
        lines.append("SUCCESSFUL:")
        lines.append(f"  {'IP':<20s}  {'Vendor':<10s}  {'Version/Platform':<25s}  Hostname")
        lines.append(f"  {'-'*20}  {'-'*10}  {'-'*25}  {'-'*30}")
        for ip, hn, ver, path, vnd in succeeded:
            lines.append(f"  {ip:<20s}  {vnd:<10s}  {ver:<25s}  {hn}")
    if failed:
        lines.append("")
        lines.append("FAILED (excluded from next run):")
        for ip in failed:
            lines.append(f"  {ip}")
    if excluded:
        lines.append("")
        lines.append("CURRENTLY EXCLUDED:")
        for ip, reason in excluded.items():
            lines.append(f"  {ip:20s}  {reason}")
    if type_changes:
        lines.append("")
        lines.append("!! PLATFORM TYPE CHANGES DETECTED !!")
        lines.append(f"  {'Host':<18s}  {'Hostname':<30s}  {'Was':<15s}  Now")
        lines.append(f"  {'-'*18}  {'-'*30}  {'-'*15}  {'-'*15}")
        for ev in type_changes:
            lines.append(f"  {ev['host']:<18s}  {ev['hostname']:<30s}  {ev['old_type']:<15s}  {ev['new_type']}")
        lines.append("")
        lines.append("  CISCO_DEVICES has been updated automatically.")
        lines.append("  Verify the change is expected before next scheduled run.")
    # ── CONFIG CHANGES section ──────────────────────────────────────────────
    if diff_results:
        COL  = 56   # chars per column
        SEP  = "   "
        HDR  = f"  {'ADDED (+)':<{COL}}{SEP}REMOVED (-)"
        RULE = f"  {'-'*COL}{SEP}{'-'*COL}"

        notable = [d for d in diff_results if d["status"] in ("new", "changed")]
        if notable:
            lines.append("")
            lines.append(f"{'='*115}")
            lines.append(f"CONFIG CHANGES  ({len(notable)} of {len(diff_results)} device(s))")
            lines.append(f"{'='*115}")
            for d in notable:
                hn  = d["hostname"]
                st  = d["status"]
                lines.append("")
                if st == "new":
                    lines.append(f"  {hn}  [NEW — no previous backup for comparison]")
                else:
                    na, nd = len(d["adds"]), len(d["deletes"])
                    lines.append(f"  {hn}  [{na} add{'s' if na != 1 else ''}, {nd} removal{'s' if nd != 1 else ''}]")
                    lines.append(HDR)
                    lines.append(RULE)
                    adds    = [_l[:COL-1] + "…" if len(_l) > COL else _l for _l in d["adds"]]
                    deletes = [_l[:COL-1] + "…" if len(_l) > COL else _l for _l in d["deletes"]]
                    rows = max(len(adds), len(deletes))
                    for i in range(rows):
                        a = adds[i]    if i < len(adds)    else ""
                        r = deletes[i] if i < len(deletes) else ""
                        lines.append(f"  {a:<{COL}}{SEP}{r}")
    body = "\n".join(lines)

    # Always write last_email.txt regardless of SMTP_ENABLED
    try:
        with open(LAST_EMAIL_FILE, "w", encoding="utf-8") as lef:
            lef.write(f"Subject: {EMAIL_SUBJECT} - {len(succeeded)} OK / {len(failed)} failed\n")
            lef.write(f"From:    {EMAIL_FROM}\n")
            lef.write(f"To:      {', '.join(email_to if email_to else EMAIL_TO)}\n")
            lef.write(f"Sent:    {ts}\n")
            lef.write("" + "-" * 60 + "\n")
            lef.write(body)
        logging.info("Email body saved to %s.", LAST_EMAIL_FILE)
    except Exception as exc:
        logging.warning("Could not write last_email.txt: %s", exc)

    if not SMTP_ENABLED:
        logging.info("Email disabled — skipping send.")
        return

    # Resolve effective recipient list — CLI override takes precedence
    _recipients = email_to if email_to else EMAIL_TO

    # Build zip attachment if requested
    _zip_bytes = None
    _zip_name  = None
    if attach_configs and succeeded:
        import zipfile, io as _io
        _zip_buf  = _io.BytesIO()
        _zip_name = f"configs_{datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
        try:
            with zipfile.ZipFile(_zip_buf, "w", zipfile.ZIP_DEFLATED) as _zf:
                for _ip, _hn, _ver, _path, _vnd in succeeded:
                    if os.path.isfile(_path) and os.path.splitext(_path)[1] in (".rsc", ".cfg"):
                        _zf.write(_path, os.path.basename(_path))
            _zip_bytes = _zip_buf.getvalue()
            logging.info("  Zipped %d config(s) into %s (%d bytes).",
                         len(succeeded), _zip_name, len(_zip_bytes))
        except Exception as _ze:
            logging.warning("  Could not create config zip: %s", _ze)
            _zip_bytes = None

    try:
        msg = MIMEMultipart()
        msg["From"]    = EMAIL_FROM
        msg["To"]      = ", ".join(_recipients)
        msg["Subject"] = f"{EMAIL_SUBJECT} - {len(succeeded)} OK / {len(failed)} failed"
        msg.attach(MIMEText(body, "plain"))
        if _zip_bytes:
            _part = MIMEBase("application", "zip")
            _part.set_payload(_zip_bytes)
            _email_encoders.encode_base64(_part)
            _part.add_header("Content-Disposition", "attachment",
                             filename=_zip_name)
            msg.attach(_part)
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT) as srv:
            if debug:
                # Route SMTP debug output to smtp_debug.log
                import io as _io
                _dbg_buf = _io.StringIO()
                srv.set_debuglevel(2)
                # Monkey-patch print so smtplib debug lines go to the buffer
                import builtins as _builtins
                _real_print = _builtins.print
                def _capture_print(*args, **kwargs):
                    if args and isinstance(args[0], str) and args[0].startswith(("send:", "reply:", "connect:", "*")):
                        _dbg_buf.write(" ".join(str(a) for a in args) + "\n")
                    else:
                        _real_print(*args, **kwargs)
                _builtins.print = _capture_print
            if SMTP_PASSWORD:
                srv.starttls()
                srv.login(SMTP_USER, SMTP_PASSWORD)
            srv.sendmail(EMAIL_FROM, _recipients, msg.as_string())
            if debug:
                _builtins.print = _real_print
                _dbg_content = _dbg_buf.getvalue()
                try:
                    with open(EMAIL_DEBUG_LOG, "w", encoding="utf-8") as dlf:
                        dlf.write(f"SMTP debug log — {ts}\n")
                        dlf.write("-" * 60 + "\n")
                        dlf.write(_dbg_content)
                    logging.info("SMTP debug log written to %s.", EMAIL_DEBUG_LOG)
                except Exception as dexc:
                    logging.warning("Could not write smtp_debug.log: %s", dexc)
        logging.info("Email report sent to %s%s.", _recipients, " (with config zip)" if _zip_bytes else "")
    except Exception as exc:
        if debug:
            try:
                _builtins.print = _real_print
            except Exception:
                pass
            try:
                _dbg_content = _dbg_buf.getvalue()
                with open(EMAIL_DEBUG_LOG, "w", encoding="utf-8") as dlf:
                    dlf.write(f"SMTP debug log (FAILED) — {ts}\n")
                    dlf.write("-" * 60 + "\n")
                    dlf.write(_dbg_content)
                    dlf.write(f"\nERROR: {exc}\n")
                logging.info("SMTP debug log written to %s.", EMAIL_DEBUG_LOG)
            except Exception:
                pass
        logging.warning("Failed to send email: %s", exc)

# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# CISCO BACKUP
# ---------------------------------------------------------------------------

def _parse_cisco_version(show_ver: str, device_type: str) -> str:
    """Extract a short version string from show version output."""
    patterns = [
        r"Cisco IOS XR Software.*?Version\s+([\d.]+)",
        r"NX-OS.*?version\s+([\d.()A-Za-z]+)",
        r"Cisco Adaptive Security Appliance.*?Version\s+([\d.()]+)",
        r"Cisco IOS.*?Version\s+([\d.()A-Za-z]+),",
        r"Version\s+([\d.()A-Za-z]+)",
    ]
    for pat in patterns:
        m = re.search(pat, show_ver, re.IGNORECASE)
        if m:
            return m.group(1)
    return device_type


def _cisco_connect(host: str, port: int, cred: dict, device_type: str):
    """
    Attempt a single netmiko connection.
    If username+password auth fails, retries with password-only prompts
    from CISCO_PASSWORD_ONLY (for devices with VTY password auth).
    Raises on all failures.
    """
    # Standard username + password attempt
    try:
        conn = ConnectHandler(
            device_type = device_type,
            host        = host,
            port        = port,
            username    = cred["username"],
            password    = cred["password"],
            secret      = cred.get("secret", ""),
            timeout     = CISCO_TIMEOUT,
            fast_cli    = False,
        )
        if cred.get("secret"):
            try:
                conn.enable()
            except Exception:
                pass
        return conn
    except NetMikoAuthenticationException:
        pass  # fall through to password-only attempts

    # Password-only prompt fallback (no username field)
    last_exc = None
    for pw in CISCO_PASSWORD_ONLY:
        try:
            logging.debug("  Trying password-only auth @ %s with %s ...", host, pw)
            conn = ConnectHandler(
                device_type = device_type,
                host        = host,
                port        = port,
                username    = "",
                password    = pw,
                secret      = pw,
                timeout     = CISCO_TIMEOUT,
                fast_cli    = False,
            )
            logging.info("  Authenticated via password-only prompt.")
            return conn
        except Exception as exc:
            last_exc = exc
    raise last_exc


def _persist_cisco_device(host: str, detected_type: str, hostname: str):
    """
    Write or update this device in CISCO_DEVICES in the script file:
      - Blank device_type  -> fill it in, log INFO
      - Known device_type that CHANGED -> update it, log WARNING, return change event
      - Not in list yet    -> add it, log INFO
    Returns a change-event dict {host, hostname, old_type, new_type} if the
    recorded type changed, otherwise None.
    """
    script_path = os.path.join(_SCRIPT_DIR, os.path.basename(__file__))
    try:
        with open(script_path) as sf:
            src = sf.read()

        # Locate the CISCO_DEVICES block
        block_start = src.find("CISCO_DEVICES: list[dict] = [")
        block_end   = src.find("]", block_start)
        block       = src[block_start:block_end]
        existing    = re.findall(r'"host":\s*"([\d.]+)"', block)

        if host in existing:
            old_entry = re.search(
                rf'{{[^}}]*"host":\s*"{re.escape(host)}"[^}}]*}}',
                src
            )
            if not old_entry:
                return None
            entry_str = old_entry.group(0)
            m = re.search(r'"device_type":\s*"([^"]*)"', entry_str)
            recorded_type = m.group(1) if m else ""

            if recorded_type == "":
                # Blank — fill in detected type
                new_entry = entry_str.replace('"device_type": ""', f'"device_type": "{detected_type}"')
                src = src.replace(entry_str, new_entry, 1)
                with open(script_path, "w") as sf:
                    sf.write(src)
                logging.info("  Updated CISCO_DEVICES: %s device_type set to %s", host, detected_type)
                return None

            if recorded_type != detected_type:
                # Type changed — update and flag
                new_entry = re.sub(
                    r'"device_type":\s*"[^"]*"',
                    f'"device_type": "{detected_type}"',
                    entry_str
                )
                src = src.replace(entry_str, new_entry, 1)
                with open(script_path, "w") as sf:
                    sf.write(src)
                logging.warning(
                    "  PLATFORM TYPE CHANGE: %s (%s) was %s, now %s — CISCO_DEVICES updated.",
                    host, hostname, recorded_type, detected_type
                )
                return {
                    "host":     host,
                    "hostname": hostname,
                    "old_type": recorded_type,
                    "new_type": detected_type,
                }

            # Type matches recorded — confirmed in list
            logging.debug("  Confirmed: %s already in CISCO_DEVICES as %s.", host, recorded_type)
            return None

        # Not in list — add it (re-read from disk to avoid stale state)
        with open(script_path) as sf2:
            src2 = sf2.read()
        # Double-check it still isn't present after re-read
        block2_start = src2.find("CISCO_DEVICES: list[dict] = [")
        block2_end   = src2.find("\n]", block2_start) + 2
        existing2    = re.findall(r'"\"host\":\\s*\"([\\d.]+)\"', src2[block2_start:block2_end])
        existing2    = re.findall(r'"host":\s*"([\d.]+)"', src2[block2_start:block2_end])
        if host in existing2:
            logging.debug("  %s already in CISCO_DEVICES (concurrent write) — skipping.", host)
            return None
        marker    = "CISCO_DEVICES: list[dict] = ["
        insert_at = src2.find(marker) + len(marker)
        safe_name = hostname.replace('"', '').replace('\\', '')
        entry = f'\n    {{"host": "{host}", "port": 22, "name": "{safe_name}", "device_type": "{detected_type}"}},'
        src2  = src2[:insert_at] + entry + src2[insert_at:]
        with open(script_path, "w") as sf:
            sf.write(src2)
        logging.info("  Auto-saved %s (%s / %s) to CISCO_DEVICES.", host, hostname, detected_type)
        return None

    except Exception as exc:
        logging.warning("  Could not persist Cisco device to script: %s", exc)
        return None


def _persist_mikrotik_device(host: str, hostname: str):
    """
    Ensure host is present in the device fleet.
    When fleet.json exists, adds to fleet.json.
    Otherwise, attempts to edit the script source (legacy fallback).
    Safe to call after every successful backup -- exits silently
    if the IP is already present.  Returns True if a new entry was written.
    """
    import re as _re
    existing = [r["host"] for r in _build_routers()]
    if host in existing:
        logging.debug("  %s already in Mikrotik router list -- no update needed.", host)
        return False
    # Also check CISCO_DEVICES so we never add a Cisco IP to the Mikrotik list
    if host in [d["host"] for d in CISCO_DEVICES]:
        logging.debug("  %s is a Cisco device -- skipping Mikrotik persist.", host)
        return False

    # Prefer fleet.json when it exists
    if _FLEET_FROM_FILE or os.path.isfile(FLEET_FILE):
        try:
            fleet = _load_fleet() or {"mikrotik": [], "cisco": []}
            mt_list = fleet.get("mikrotik", [])
            mt_ips = [e["host"] if isinstance(e, dict) else e for e in mt_list]
            if host in mt_ips:
                logging.debug("  %s already in fleet.json.", host)
                return False
            mt_list.append(host)
            fleet["mikrotik"] = mt_list
            _save_fleet(fleet)
            logging.info("  Confirmed: %s (%s) added to fleet.json.", host, hostname or host)
            return True
        except Exception as exc:
            logging.warning("  Could not persist %s to fleet.json: %s", host, exc)
            return False

    # Legacy fallback: edit the script source
    script_path = os.path.join(_SCRIPT_DIR, os.path.basename(__file__))
    try:
        with open(script_path) as sf:
            _src = sf.read()

        marker = "# additional"
        if marker not in _src:
            logging.warning("  Could not locate additional list in script -- cannot persist %s.", host)
            return False

        line_start = _src.rfind("\n", 0, _src.find(marker)) + 1
        line_end   = _src.find("\n", _src.find(marker))
        old_line   = _src[line_start:line_end]
        ips        = _re.findall(r'"([\d.]+)"', old_line)

        if host in ips:
            logging.debug("  %s already in additional list.", host)
            return False

        ips.append(host)
        ip_str   = ", ".join(f'"{ip}"' for ip in ips)
        new_line = f'        [{ip_str}]               # additional'
        _src     = _src[:line_start] + new_line + _src[line_end:]
        with open(script_path, "w") as sf:
            sf.write(_src)
        logging.info("  Confirmed: %s (%s) added to Mikrotik additional list.", host, hostname or host)
        return True

    except Exception as exc:
        logging.warning("  Could not persist Mikrotik device %s: %s", host, exc)
        return False


def _persist_credential(username: str, password: str):
    """
    Prepend username/password to both lists in credentials.json if not already
    present.  Creates the file from current in-memory lists if it does not exist.
    """
    try:
        if os.path.isfile(CREDS_FILE):
            with open(CREDS_FILE) as cf:
                data = json.load(cf)
        else:
            # Seed from current in-memory state (already loaded from file)
            data = {
                "mikrotik": list(CREDENTIALS),
                "cisco":    list(CISCO_CREDENTIALS),
                "push_user":     PUSH_USER,
                "push_password": PUSH_PASSWORD,
                "push_group":    PUSH_GROUP,
            }

        changed = False
        new_mt = {"username": username, "password": password}
        new_cs = {"username": username, "password": password, "secret": ""}

        if not any(c.get("username") == username and c.get("password") == password
                   for c in data.get("mikrotik", [])):
            data.setdefault("mikrotik", []).insert(0, new_mt)
            logging.info("  Saved credential %s to credentials.json (mikrotik).", username)
            changed = True
        else:
            logging.info("  Credential %s already in mikrotik list.", username)

        if not any(c.get("username") == username and c.get("password") == password
                   for c in data.get("cisco", [])):
            data.setdefault("cisco", []).insert(0, new_cs)
            logging.info("  Saved credential %s to credentials.json (cisco).", username)
            changed = True
        else:
            logging.info("  Credential %s already in cisco list.", username)

        if changed:
            with open(CREDS_FILE, "w") as cf:
                json.dump(data, cf, indent=4)
    except Exception as exc:
        logging.warning("  Could not persist credential: %s", exc)


def get_export_ssh(host: str, hostname: str, credentials: list, ros_version: str = "") -> str:
    """
    Fallback: pull /export show-sensitive via netmiko SSH when the API
    file= method fails (low flash, filesystem issue, firmware quirk).
    Returns the export text or "" on failure.
    """
    if not NETMIKO_AVAILABLE:
        logging.warning("  netmiko not available — cannot attempt SSH export fallback.")
        return ""

    logging.info("  Attempting SSH /export fallback on %s ...", host)
    is_v7 = ros_version.startswith("7") or ros_version.startswith("8")
    cmd   = "/export show-sensitive" if is_v7 else "/export"

    for cred in credentials:
        try:
            conn = ConnectHandler(
                device_type = "mikrotik_routeros",
                host        = host,
                port        = 22,
                username    = cred["username"],
                password    = cred["password"],
                timeout     = 30,
                fast_cli    = False,
            )
            logging.info("  SSH export fallback authenticated as %s", cred["username"])
            output = conn.send_command(cmd, read_timeout=60, expect_string=r"#\s*$")
            conn.disconnect()
            if output and len(output.strip()) > 50:
                logging.info("  SSH export fallback succeeded (%d chars).", len(output))
                return output
            logging.warning("  SSH export fallback returned empty output.")
            return ""
        except Exception as exc:
            logging.debug("  SSH export fallback failed with %s: %s", cred["username"], exc)
            continue

    logging.error("  SSH export fallback exhausted all credentials on %s.", host)
    return ""



def backup_cisco(device: dict) -> tuple:
    """
    Connect to a Cisco device via SSH, pull running-config, save as .cfg.
    Returns ("ok", (host, hostname, version, path, "cisco")) or ("failed", host).
    """
    if not NETMIKO_AVAILABLE:
        logging.error("  netmiko not installed — cannot back up Cisco devices.")
        logging.error("  Run: pip install netmiko --break-system-packages")
        return ("failed", device["host"], [], None)

    host        = device["host"]
    port        = device.get("ssh_port", 22)  # never inherit API port
    forced_type = device.get("device_type", "").strip()
    _log_ctx.device = host  # tag all log output from this thread
    types_to_try = [forced_type] if forced_type else CISCO_DETECT_ORDER

    def _fingerprint(conn) -> str:
        """
        Run show version (and fallbacks) to determine platform.
        Returns a netmiko device_type string.
        """
        try:
            raw = conn.send_command_timing("show version", delay_factor=2)
        except Exception:
            raw = ""

        raw_l = raw.lower()

        if "ios xr" in raw_l:
            return "cisco_xr"
        if "nx-os" in raw_l or "nexus" in raw_l:
            return "cisco_nxos"
        if "adaptive security appliance" in raw_l or "cisco asa" in raw_l:
            return "cisco_asa"
        if "ios-xe" in raw_l or "ios xe" in raw_l:
            return "cisco_xe"
        if "cisco ios" in raw_l or "internetwork operating system" in raw_l:
            return "cisco_ios"

        # Try NX-OS specific command if show version was ambiguous
        try:
            nx = conn.send_command_timing("show system uptime", delay_factor=1)
            if "system uptime" in nx.lower():
                return "cisco_nxos"
        except Exception:
            pass

        return "cisco_ios"  # safe default for unknown Cisco

    last_exc    = None
    _type_changes = []  # collects {host, hostname, old_type, new_type} events
    for cred in prioritize_creds(host, CISCO_CREDENTIALS):
        # Step 1: connect with generic terminal_server type just to fingerprint
        probe_type = forced_type if forced_type else "terminal_server"
        try:
            logging.info("  SSH probe @ %s as %s ...", host, cred["username"])
            conn = _cisco_connect(host, port, cred, probe_type)
        except NetMikoAuthenticationException as exc:
            last_exc = exc
            logging.debug("  Auth failed for %s: %s", cred["username"], exc)
            continue
        except Exception as exc:
            last_exc = exc
            logging.debug("  Connect failed: %s", exc)
            continue

        record_cred(host, cred["username"], cred.get("password", ""))
        try:
            # Step 2: fingerprint the device from show version output
            if forced_type:
                dtype = forced_type
                logging.info("  Using forced device type: %s", dtype)
            else:
                dtype = _fingerprint(conn)
                logging.info("  Detected platform: %s", dtype)
            conn.disconnect()
        except Exception:
            dtype = "cisco_ios"

        # Persist detected type back to CISCO_DEVICES; collect any type-change event
        _type_change = _persist_cisco_device(host, dtype, device.get("name", host))
        if _type_change:
            _type_changes.append(_type_change)

        # Step 3: reconnect with correct device type
        try:
            conn = _cisco_connect(host, port, cred, dtype)
        except Exception as exc:
            last_exc = exc
            logging.debug("  Reconnect as %s failed: %s", dtype, exc)
            continue

        try:
            # Get version string
            try:
                ver_raw  = conn.send_command("show version", read_timeout=15)
                version  = _parse_cisco_version(ver_raw, dtype)
                platform = dtype
            except Exception:
                version  = "unknown"
                platform = dtype

            # Get hostname
            hostname = device.get("name", "").strip()
            if not hostname:
                try:
                    prompt   = conn.find_prompt()
                    hostname = prompt.strip("#>()").strip()
                except Exception:
                    hostname = host

            logging.info("  Connected: %s  platform: %s  version: %s", hostname, platform, version)

            # Pull running config
            logging.info("  Pulling running-config ...")
            config = conn.send_command("show running-config", read_timeout=60)
            conn.disconnect()

            if not config.strip():
                logging.warning("  running-config returned empty.")
                return ("failed", host, [], None)

            # Save
            os.makedirs(BACKUP_DIR, exist_ok=True)
            safe      = hostname.replace("/", "-").replace("\\", "-").replace(" ", "_")
            ts        = datetime.now().strftime("%Y%m%d-%H%M%S")
            fname_ts  = f"{safe}_{ts}.cfg"
            fname_lat = f"{safe}.cfg"
            path_ts   = os.path.join(BACKUP_DIR_CISCO, fname_ts)
            path_lat  = os.path.join(BACKUP_DIR_CISCO, fname_lat)

            header = (
                f"! Backup: {host}  hostname: {hostname}\n"
                f"! Platform: {platform}  Version: {version}\n"
                f"! Saved: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"! -------------------------------------------------------\n"
            )
            _check_version_change(hostname, version, BACKUP_DIR_CISCO)

            # Diff against existing latest BEFORE overwriting
            _cisco_diff = _compute_diff(path_lat, header + config, hostname, "cisco")

            with open(path_ts,  "w") as f:
                f.write(header + config)
            with open(path_lat, "w") as f:
                f.write(header + config)

            logging.info("  Saved -> %s", path_ts)
            return ("ok", (host, hostname, f"{platform} {version}", path_ts, "cisco"), _type_changes, _cisco_diff)

        except Exception as exc:
            last_exc = exc
            logging.debug("  Error after connect: %s", exc)
            try:
                conn.disconnect()
            except Exception:
                pass
            continue

    logging.error("  FAILED %s — all credentials exhausted. Last: %s", host, last_exc)
    return ("failed", host, [], None)


def _parse_backup_header(path: str) -> dict:
    """
    Read the first 512 bytes of a backup file and extract header fields.
    Returns dict with keys: hostname, ip, version, date  (all strings, may be empty).
    """
    result = {"hostname": "", "ip": "", "version": "", "date": ""}
    if not os.path.isfile(path):
        return result
    try:
        with open(path) as f:
            head = f.read(512)
        # Mikrotik .rsc headers
        for key, pat in [
            ("hostname", r"^# Router\s*:\s*(.+)"),
            ("ip",       r"^# IP\s*:\s*(.+)"),
            ("version",  r"^# Version\s*:\s*(.+)"),
            ("date",     r"^# Exported:\s*(.+)"),
        ]:
            m = re.search(pat, head, re.M)
            if m:
                result[key] = m.group(1).strip()
        # Cisco .cfg headers (overwrite if found)
        m = re.search(r"^! Backup:\s*(\S+)\s+hostname:\s*(.+)", head, re.M)
        if m:
            result["ip"]       = m.group(1).strip()
            result["hostname"] = m.group(2).strip()
        m = re.search(r"^! Platform:\s*.+?Version:\s*(.+)", head, re.M)
        if m:
            result["version"] = m.group(1).strip()
        m = re.search(r"^! Saved:\s*(.+)", head, re.M)
        if m:
            result["date"] = m.group(1).strip()
    except Exception:
        pass
    return result


def _find_latest_for_ip(ip: str) -> dict:
    """
    Scan both backup dirs for any .rsc/.cfg whose header IP matches.
    Returns parsed header dict, or empty dict if nothing found.
    """
    for bdir, ext in [(BACKUP_DIR_MIKROTIK, "rsc"), (BACKUP_DIR_CISCO, "cfg")]:
        if not os.path.isdir(bdir):
            continue
        for fname in os.listdir(bdir):
            if not fname.endswith(f".{ext}") or "_2026" in fname or "_2025" in fname:
                # skip timestamped archives — only read the "latest" copies
                continue
            info = _parse_backup_header(os.path.join(bdir, fname))
            if info["ip"] == ip:
                return info
    return {}


def _find_latest_for_name(name: str, ext: str, bdir: str) -> dict:
    """Look up a backup by safe hostname filename."""
    safe = name.replace("/", "-").replace("\\", "-").replace(" ", "_")
    path = os.path.join(bdir, f"{safe}.{ext}")
    return _parse_backup_header(path)


def show_list():
    """
    Print a columnar status table of all configured devices showing
    vendor, hostname, software version, last backup date, and credentials.
    """
    W_IP   = 18
    W_VND  = 12
    W_NAME = 36
    W_VER  = 24
    W_DATE = 20

    header = (
        f"  {'IP':<{W_IP}}  {'Vendor/Type':<{W_VND}}  {'Hostname':<{W_NAME}}  "
        f"{'Version':<{W_VER}}  {'Last Backup':<{W_DATE}}  Primary Credential"
    )
    sep = (
        f"  {'-'*W_IP}  {'-'*W_VND}  {'-'*W_NAME}  "
        f"{'-'*W_VER}  {'-'*W_DATE}  {'-'*25}"
    )

    rows = []

    cred_cache = _CRED_CACHE

    for r in ROUTERS:
        ip   = r["host"]
        info = _find_latest_for_ip(ip)
        known = cred_cache.get(ip)
        cred  = known["username"] if isinstance(known, dict) else (known or f"? ({CREDENTIALS[0]['username']} first)")
        rows.append((ip, "mikrotik", info.get("hostname",""), info.get("version",""), info.get("date",""), cred))

    for d in CISCO_DEVICES:
        ip    = d["host"]
        name  = d.get("name", "")
        dtype = d.get("device_type", "") or "auto-detect"
        info  = _find_latest_for_name(name, "cfg", BACKUP_DIR_CISCO) if name else _find_latest_for_ip(ip)
        known = cred_cache.get(ip)
        cred  = known["username"] if isinstance(known, dict) else (known or f"? ({CISCO_CREDENTIALS[0]['username']} first)")
        rows.append((ip, dtype, info.get("hostname","") or name, info.get("version",""), info.get("date",""), cred))

    rows.sort(key=lambda x: tuple(int(o) for o in x[0].split(".")))

    print()
    print(header)
    print(sep)
    for ip, vnd, name, ver, bdate, cred in rows:
        name  = (name[:W_NAME-1]  + "…") if len(name)  > W_NAME  else name
        ver   = (ver[:W_VER-1]    + "…") if len(ver)   > W_VER   else ver
        bdate = (bdate[:W_DATE-1] + "…") if len(bdate) > W_DATE  else bdate
        print(
            f"  {ip:<{W_IP}}  {vnd:<{W_VND}}  {name:<{W_NAME}}  "
            f"{ver:<{W_VER}}  {bdate:<{W_DATE}}  {cred}"
        )

    print()
    print(
        f"  {len(ROUTERS)} Mikrotik  |  {len(CISCO_DEVICES)} Cisco  |  "
        f"{len(CREDENTIALS)} Mikrotik creds  |  {len(CISCO_CREDENTIALS)} Cisco creds"
    )
    print()


# ---------------------------------------------------------------------------
# RESET UTILITIES
# ---------------------------------------------------------------------------

# _CREDS_TEMPLATE is defined above in the CREDENTIAL LOADER section
# and is written to credentials.json by --reset-all.


def _confirm(prompt: str) -> bool:
    """Print prompt and require the user to type YES to proceed."""
    print()
    print(prompt)
    answer = input("  Type YES to confirm, anything else to abort: ").strip()
    return answer == "YES"


def _delete_backup_dirs() -> int:
    """Delete all files in both backup directories. Returns total file count."""
    import glob
    count = 0
    for bdir in [BACKUP_DIR_MIKROTIK, BACKUP_DIR_CISCO]:
        if not os.path.isdir(bdir):
            continue
        for f in glob.glob(os.path.join(bdir, "*")):
            try:
                os.remove(f)
                count += 1
            except Exception as exc:
                print(f"  WARNING: could not delete {f}: {exc}")
    return count


def _delete_state_files() -> list:
    """Delete excluded_routers.json and device_credentials.json. Returns list of deleted paths."""
    deleted = []
    for path in [EXCLUDED_FILE, CRED_CACHE_FILE]:
        if os.path.isfile(path):
            try:
                os.remove(path)
                deleted.append(path)
            except Exception as exc:
                print(f"  WARNING: could not delete {path}: {exc}")
    return deleted


def _reset_script_credentials():
    """
    Write a blank credentials.json template.
    Contains the correct structure with placeholder values -- no real passwords.
    """
    with open(CREDS_FILE, "w") as cf:
        json.dump(_CREDS_TEMPLATE, cf, indent=4)
    print(f"  Wrote blank credentials template to {CREDS_FILE}")
    print(f"  Edit the file and fill in your credentials, or run --setup.")


def do_reset(level: str):
    """
    Execute a reset at the specified level: "state", "devices", or "all".
    Prints a summary of what will be affected and requires explicit confirmation.
    """
    import glob
    backup_files = (
        glob.glob(os.path.join(BACKUP_DIR_MIKROTIK, "*")) +
        glob.glob(os.path.join(BACKUP_DIR_CISCO, "*"))
    )
    state_files  = [p for p in [EXCLUDED_FILE, CRED_CACHE_FILE] if os.path.isfile(p)]
    has_fleet    = os.path.isfile(FLEET_FILE)
    has_creds    = os.path.isfile(CREDS_FILE)

    print()
    print(f"{'='*60}")
    if level == "state":
        print("  RESET STATE -- the following will be permanently deleted:")
        print(f"    {len(backup_files)} backup file(s) in {BACKUP_DIR_MIKROTIK} and {BACKUP_DIR_CISCO}")
        for p in state_files:
            print(f"    {p}")
        print("  fleet.json and credentials.json are NOT changed.")

    elif level == "devices":
        print("  RESET DEVICES -- the following will be permanently deleted/reset:")
        print(f"    {len(backup_files)} backup file(s)")
        for p in state_files:
            print(f"    {p}")
        if has_fleet:
            print(f"    {FLEET_FILE}")
        print("  credentials.json is NOT changed.")

    elif level == "all":
        print("  RESET ALL -- the following will be permanently deleted/reset:")
        print(f"    {len(backup_files)} backup file(s)")
        for p in state_files:
            print(f"    {p}")
        if has_fleet:
            print(f"    {FLEET_FILE}")
        if has_creds:
            print(f"    {CREDS_FILE} (will be replaced with blank template)")

    print(f"{'='*60}")

    if not _confirm("  This cannot be undone."):
        print("  Aborted.")
        return

    # ── Execute ──
    n = _delete_backup_dirs()
    print(f"  Deleted {n} backup file(s).")

    deleted = _delete_state_files()
    for p in deleted:
        print(f"  Deleted {p}.")

    if level in ("devices", "all"):
        if has_fleet:
            os.remove(FLEET_FILE)
            print(f"  Deleted {FLEET_FILE}.")

    if level == "all":
        _reset_script_credentials()
        print("  Credentials reset to blank template.")

    print()
    print("  Reset complete. Run --setup to reconfigure, or edit config files manually.")
    print()


# ---------------------------------------------------------------------------
# TMUX LAUNCHER
# ---------------------------------------------------------------------------

def _launch_tmux():
    """
    Spawn a tmux session with four panes split by device type:

        +----------------------+----------------------+
        |  MIKROTIK            |  CISCO               |
        |  tail | grep         |  tail | grep         |
        +----------------------+----------------------+
        |  RUNNER              |  MAIN / SUMMARY      |
        |  actual script       |  tail | grep main    |
        +----------------------+----------------------+

    All script output is tee'd to a temp log file; the three display
    panes grep that file for their device type.  The runner pane shows
    the raw interleaved stream as a fallback reference.
    """
    import re, shlex, shutil, subprocess, tempfile, os, sys

    if not shutil.which("tmux"):
        print("ERROR: tmux not found — install with: sudo apt install tmux")
        sys.exit(1)

    if os.environ.get("TMUX"):
        print("ERROR: already inside a tmux session — detach first (Ctrl-b d) "
              "then re-run with --tmux.")
        sys.exit(1)

    # ── Log file ──────────────────────────────────────────────────────────
    log_file = tempfile.mktemp(prefix="isp_backup_", suffix=".log")
    # Pre-create so tail -f can start immediately
    open(log_file, "w").close()

    # ── Build runner command (everything except --tmux) ───────────────────
    run_args  = [a for a in sys.argv[1:] if a != "--tmux"]
    runner    = " ".join(
        [shlex.quote(sys.executable), shlex.quote(os.path.abspath(__file__))]
        + [shlex.quote(a) for a in run_args]
    )
    runner_cmd = f"{runner} 2>&1 | tee {shlex.quote(log_file)}"

    # ── Build grep patterns from CISCO_DEVICES IP list ────────────────────
    cisco_ips = [d["host"] for d in CISCO_DEVICES]

    if cisco_ips:
        # Match log lines whose device tag is a known Cisco IP
        cisco_pat = "(" + "|".join(
            r"\[" + re.escape(ip) + r"[ \]]" for ip in cisco_ips
        ) + ")"
        # Mikrotik: has a device tag that is NOT a Cisco IP and NOT "main"
        excl_terms = [re.escape(ip) for ip in cisco_ips] + ["main"]
        mikrotik_excl = "(" + "|".join(excl_terms) + ")"
    else:
        cisco_pat     = r"\[NOCISCO"
        mikrotik_excl = r"main"

    mikrotik_cmd = (
        f"echo -e '\033[1;32mMIKROTIK\033[0m' && "
        f"tail -f {shlex.quote(log_file)} | grep -E '[[]' | grep -Ev {shlex.quote(mikrotik_excl)}"
    )
    cisco_cmd = (
        f"echo -e '\033[1;34mCISCO\033[0m' && "
        f"tail -f {shlex.quote(log_file)} | grep -E {shlex.quote(cisco_pat)}"
    )
    main_cmd = (
        f"echo -e '\033[1;33mSUMMARY\033[0m' && "
        f"tail -f {shlex.quote(log_file)} | grep -E '[[]main'"
    )

    session = "isp_backup"

    # ── Kill any stale session with the same name ─────────────────────────
    subprocess.run(["tmux", "kill-session", "-t", session],
                   capture_output=True)

    def tm(*args):
        result = subprocess.run(["tmux"] + list(args), capture_output=True)
        if result.returncode != 0:
            print(f"tmux error: {result.stderr.decode().strip()}")
            sys.exit(1)

    # ── Build session and layout ──────────────────────────────────────────
    # Step 1: new session, single pane (pane 0)
    tm("new-session", "-d", "-s", session, "-x", "220", "-y", "55")
    tm("rename-window", "-t", f"{session}:0", "ISP Backup")

    # Step 2: split pane 0 left/right → pane 0 (left), pane 1 (right)
    tm("split-window", "-t", f"{session}:0.0", "-h", "-p", "50")

    # Step 3: split left (pane 0) top/bottom → pane 0 (top-left), pane 2 (bottom-left)
    tm("split-window", "-t", f"{session}:0.0", "-v", "-p", "30")

    # Step 4: split right (pane 1) top/bottom → pane 1 (top-right), pane 3 (bottom-right)
    tm("split-window", "-t", f"{session}:0.1", "-v", "-p", "30")

    # Pane map after splits:
    #   0 = top-left    → MIKROTIK
    #   1 = top-right   → CISCO
    #   2 = bottom-left → RUNNER
    #   3 = bottom-right→ MAIN/SUMMARY

    # ── Send commands to each pane ────────────────────────────────────────
    tm("send-keys", "-t", f"{session}:0.0", mikrotik_cmd, "Enter")
    tm("send-keys", "-t", f"{session}:0.1", cisco_cmd,    "Enter")
    tm("send-keys", "-t", f"{session}:0.3", main_cmd,     "Enter")
    # Runner last — starts the actual backup
    tm("send-keys", "-t", f"{session}:0.2", runner_cmd,   "Enter")

    # Focus the runner pane on attach
    tm("select-pane", "-t", f"{session}:0.2")

    print(f"Launching tmux session '{session}' ... (log: {log_file})")
    print("  Ctrl-b arrow  — move between panes")
    print("  Ctrl-b z      — zoom a pane full-screen")
    print("  Ctrl-b d      — detach (session keeps running)")
    print()

    # Replace this process with tmux attach
    os.execvp("tmux", ["tmux", "attach-session", "-t", session])


# ---------------------------------------------------------------------------
# FIRST-RUN SETUP WIZARD  (--setup)
# Interactive walk-through that creates fleet.json and credentials.json.
# Designed so a new user can go from download to operational in one command.
# ---------------------------------------------------------------------------

def _setup_ask(prompt: str, default: str = "") -> str:
    """Prompt with optional default shown in brackets."""
    suffix = f" [{default}]" if default else ""
    try:
        answer = input(f"  {prompt}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\n\n  Setup aborted.")
        sys.exit(0)
    return answer or default


def _setup_ask_yn(prompt: str, default: bool = True) -> bool:
    """Yes/No prompt."""
    hint = "Y/n" if default else "y/N"
    answer = _setup_ask(f"{prompt} ({hint})", "y" if default else "n")
    return answer.lower() in ("y", "yes")


def _setup_parse_ips(raw: str) -> list:
    """
    Parse a flexible IP input string into a list of individual IPs.
    Supports:
      - Comma or space separated: 10.0.0.1, 10.0.0.2  10.0.0.3
      - CIDR notation: 10.0.0.0/24  (expands to 254 usable hosts)
                        172.16.0.0/23 (expands to 510 usable hosts)
      - Ranges: 10.0.0.1-24  (expands .1 through .24)
      - Subnets with dash: 192.168.1.100-110
      - Single host CIDR: 10.0.0.1/32
    """
    import ipaddress
    ips = []
    # Split on commas and whitespace
    tokens = re.split(r'[,\s]+', raw.strip())
    for token in tokens:
        if not token:
            continue
        # Check for CIDR notation: x.x.x.x/NN
        cidr_match = re.match(r'^(\d+\.\d+\.\d+\.\d+)/(\d+)$', token)
        if cidr_match:
            try:
                network = ipaddress.ip_network(token, strict=False)
                prefix = int(cidr_match.group(2))
                if prefix == 32:
                    # Single host
                    ips.append(cidr_match.group(1))
                elif prefix >= 31:
                    # Point-to-point, include both
                    for addr in network:
                        ips.append(str(addr))
                else:
                    # Normal subnet: skip network and broadcast addresses
                    for addr in network.hosts():
                        ips.append(str(addr))
                host_count = len(list(network.hosts())) if prefix < 31 else (1 if prefix == 32 else 2)
                print(f"    CIDR {token} expanded to {host_count} host(s)")
            except ValueError as exc:
                print(f"    (invalid CIDR notation: {token} -- {exc})")
            continue
        # Check for range: x.x.x.START-END
        range_match = re.match(r'^(\d+\.\d+\.\d+)\.(\d+)-(\d+)$', token)
        if range_match:
            prefix = range_match.group(1)
            start  = int(range_match.group(2))
            end    = int(range_match.group(3))
            for i in range(start, end + 1):
                ips.append(f"{prefix}.{i}")
            continue
        if re.match(r'^\d+\.\d+\.\d+\.\d+$', token):
            ips.append(token)
        else:
            # Skip invalid, but warn
            print(f"    (skipping unrecognized input: {token})")
    return ips


def _run_setup():
    """Interactive first-run setup wizard."""

    W = 60
    TL = "=" * W

    print(f"\n  {TL}")
    print(f"  {'ISP BACKUP -- FIRST-RUN SETUP':^{W}}")
    print(f"  {TL}")
    print(f"  This wizard will create the configuration files needed to")
    print(f"  run isp_backup.py against your network.")
    print(f"  {TL}\n")

    # Check for existing files
    has_fleet = os.path.isfile(FLEET_FILE)
    has_creds = os.path.isfile(CREDS_FILE)
    has_smtp  = os.path.isfile(SMTP_FILE)

    if has_fleet or has_creds:
        print(f"  Existing config files detected:")
        if has_fleet:
            print(f"    fleet.json       -- device lists")
        if has_creds:
            print(f"    credentials.json -- login credentials")
        if has_smtp:
            print(f"    smtp.json        -- email settings")
        print()
        if not _setup_ask_yn("Overwrite existing configuration?", default=False):
            print("  Setup cancelled. Existing files unchanged.")
            return

    # ── Step 1: Mikrotik devices ──────────────────────────────────────────
    print(f"\n  {'─'*W}")
    print(f"  STEP 1: MIKROTIK DEVICES (RouterOS API, port 8728)")
    print(f"  {'─'*W}")
    print(f"  Enter your Mikrotik router IPs. You can use:")
    print(f"    Individual IPs:  10.0.0.1, 10.0.0.2")
    print(f"    CIDR blocks:     10.0.0.0/24  (254 usable hosts)")
    print(f"                     172.16.0.0/23 (510 usable hosts)")
    print(f"    Ranges:          10.0.0.1-24  (expands .1 through .24)")
    print(f"    Mix them:        192.168.88.0/24, 10.0.0.1-10, 172.16.1.1")
    print(f"  Press Enter on an empty line when done.\n")

    mikrotik_ips = []
    while True:
        line = _setup_ask("Mikrotik IPs (or blank to finish)")
        if not line:
            break
        parsed = _setup_parse_ips(line)
        mikrotik_ips.extend(parsed)
        if parsed:
            print(f"    Added {len(parsed)} IP(s). Total so far: {len(mikrotik_ips)}")

    if mikrotik_ips:
        # Dedupe preserving order
        seen = set()
        deduped = []
        for ip in mikrotik_ips:
            if ip not in seen:
                seen.add(ip)
                deduped.append(ip)
        mikrotik_ips = deduped
        print(f"\n  Total Mikrotik devices: {len(mikrotik_ips)}")
    else:
        print(f"\n  No Mikrotik devices added. (You can add them later with single-target mode.)")

    # ── Step 2: Cisco / SSH devices ───────────────────────────────────────
    print(f"\n  {'─'*W}")
    print(f"  STEP 2: CISCO / SSH DEVICES (optional)")
    print(f"  {'─'*W}")
    print(f"  Enter Cisco switch/router IPs. Same format as above.")
    print(f"  These are backed up via SSH (netmiko). Skip if you only have Mikrotik.\n")

    cisco_devices = []
    if _setup_ask_yn("Do you have Cisco/SSH devices to add?", default=False):
        while True:
            line = _setup_ask("Cisco IPs (or blank to finish)")
            if not line:
                break
            parsed = _setup_parse_ips(line)
            for ip in parsed:
                dtype = _setup_ask(f"  Device type for {ip}", "cisco_ios")
                cisco_devices.append({
                    "host": ip,
                    "port": 22,
                    "name": "",
                    "device_type": dtype,
                })
            if parsed:
                print(f"    Added {len(parsed)} device(s). Total so far: {len(cisco_devices)}")

    if cisco_devices:
        print(f"\n  Total Cisco devices: {len(cisco_devices)}")

    # ── Step 3: Credentials ───────────────────────────────────────────────
    print(f"\n  {'─'*W}")
    print(f"  STEP 3: MIKROTIK CREDENTIALS")
    print(f"  {'─'*W}")
    print(f"  Enter username/password pairs for your Mikrotik routers.")
    print(f"  Multiple pairs are tried in order until one succeeds.")
    print(f"  The first pair is also used as the 'push user' -- the account")
    print(f"  the script creates on routers where it had to fall back.\n")

    mt_creds = []
    while True:
        u = _setup_ask("Mikrotik username (or blank to finish)")
        if not u:
            if not mt_creds:
                print("    At least one credential is required.")
                continue
            break
        p = _setup_ask(f"Password for {u}")
        mt_creds.append({"username": u, "password": p})
        print(f"    Added credential #{len(mt_creds)}: {u}")

    push_user     = mt_creds[0]["username"]
    push_password = mt_creds[0]["password"]
    push_group    = _setup_ask("Push user group", "full")

    print(f"\n  Push user: {push_user} (group: {push_group})")
    print(f"  This account will be auto-created on routers where a fallback credential was needed.")

    # ── Step 4: Cisco credentials (if applicable) ─────────────────────────
    cisco_creds = []
    cisco_pw_only = []
    if cisco_devices:
        print(f"\n  {'─'*W}")
        print(f"  STEP 4: CISCO CREDENTIALS")
        print(f"  {'─'*W}")
        print(f"  Enter username/password/enable-secret for Cisco devices.\n")

        if _setup_ask_yn("Use the same credentials as Mikrotik for Cisco?", default=True):
            for c in mt_creds:
                cisco_creds.append({"username": c["username"], "password": c["password"], "secret": ""})
            print(f"    Copied {len(cisco_creds)} credential(s) from Mikrotik list.")
        else:
            while True:
                u = _setup_ask("Cisco username (or blank to finish)")
                if not u:
                    if not cisco_creds:
                        print("    At least one credential is required for Cisco.")
                        continue
                    break
                p = _setup_ask(f"Password for {u}")
                s = _setup_ask(f"Enable secret for {u} (blank if none)", "")
                cisco_creds.append({"username": u, "password": p, "secret": s})

        if _setup_ask_yn("Do any Cisco devices use password-only auth (no username prompt)?", default=False):
            print(f"  Enter passwords tried on password-only VTY lines.\n")
            while True:
                pw = _setup_ask("Password-only entry (or blank to finish)")
                if not pw:
                    break
                cisco_pw_only.append(pw)
    else:
        # Need at least a stub for credentials.json schema
        cisco_creds = [{"username": "admin", "password": "", "secret": ""}]

    # ── Step 5: Email / SMTP (optional) ───────────────────────────────────
    print(f"\n  {'─'*W}")
    print(f"  STEP 5: EMAIL REPORTING (optional)")
    print(f"  {'─'*W}")
    print(f"  The script can email a backup report after each run.\n")

    smtp_config = None
    if _setup_ask_yn("Configure email reporting?", default=False):
        smtp_host = _setup_ask("SMTP server hostname", "smtp.gmail.com")
        smtp_port = int(_setup_ask("SMTP port", "587"))
        smtp_user = _setup_ask("SMTP username (email address)")
        smtp_pass = _setup_ask("SMTP password")
        smtp_from = _setup_ask("From address", smtp_user)
        smtp_to   = _setup_ask("Recipient address(es) (comma-separated)")
        smtp_subj = _setup_ask("Email subject line", "Router Backup Report")

        smtp_config = {
            "enabled":  True,
            "host":     smtp_host,
            "port":     smtp_port,
            "user":     smtp_user,
            "password": smtp_pass,
            "from":     smtp_from,
            "to":       [a.strip() for a in smtp_to.split(",")],
            "subject":  smtp_subj,
            "timeout":  15,
        }

    # ── Write files ───────────────────────────────────────────────────────
    print(f"\n  {'─'*W}")
    print(f"  WRITING CONFIGURATION FILES")
    print(f"  {'─'*W}")

    # fleet.json
    fleet_data = {
        "mikrotik": mikrotik_ips,
        "cisco": cisco_devices,
    }
    _save_fleet(fleet_data)
    print(f"  fleet.json       -- {len(mikrotik_ips)} Mikrotik, {len(cisco_devices)} Cisco device(s)")

    # credentials.json
    creds_data = {
        "mikrotik":           mt_creds,
        "cisco":              cisco_creds,
        "push_user":          push_user,
        "push_password":      push_password,
        "push_group":         push_group,
        "cisco_password_only": cisco_pw_only,
    }
    with open(CREDS_FILE, "w") as f:
        json.dump(creds_data, f, indent=2)
    print(f"  credentials.json -- {len(mt_creds)} Mikrotik, {len(cisco_creds)} Cisco credential(s)")

    # smtp.json
    if smtp_config:
        with open(SMTP_FILE, "w") as f:
            json.dump(smtp_config, f, indent=2)
        print(f"  smtp.json        -- email enabled -> {', '.join(smtp_config['to'])}")
    else:
        print(f"  smtp.json        -- skipped (email disabled)")

    # ── Summary ───────────────────────────────────────────────────────────
    print(f"\n  {TL}")
    print(f"  {'SETUP COMPLETE':^{W}}")
    print(f"  {TL}")
    print(f"\n  Files created in: {_SCRIPT_DIR}")
    print(f"\n  Next steps:")
    print(f"    python3 isp_backup.py --list       Review your device fleet")
    print(f"    python3 isp_backup.py --scanner    Scan for compromised routers")
    print(f"    python3 isp_backup.py              Run your first backup")
    print(f"\n  To add a new device later:")
    print(f"    python3 isp_backup.py 10.0.0.50              Auto-detect and save")
    print(f"    python3 isp_backup.py 10.0.0.50 --mikrotik   Force Mikrotik type")
    print(f"\n  To re-run setup:")
    print(f"    python3 isp_backup.py --setup")
    print()


# ---------------------------------------------------------------------------
# SECURITY SCANNER  (--scanner)
# Checks Mikrotik devices for known compromise indicators from CVE-2023-30799,
# TrickBot, Meris, SOCKS proxy botnets, and cryptomining campaigns.
# Uses the same credential fallback logic as backup mode.
# Reference: github.com/microsoft/routeros-scanner
# ---------------------------------------------------------------------------

_SCANNER_KNOWN_USERS = set()   # populated from credentials.json usernames at scan time

def _scanner_connect(host: str, port: int = API_PORT) -> tuple:
    """
    Connect to a Mikrotik device using credential fallback.
    Returns (api, username) on success, raises on total failure.
    """
    for cred in prioritize_creds(host, CREDENTIALS):
        try:
            api = connect(
                host     = host,
                username = cred["username"],
                password = cred["password"],
                port     = port,
                timeout  = 3,
            )
            record_cred(host, cred["username"], cred["password"])
            return api, cred["username"]
        except Exception:
            pass
    raise ConnectionError(f"All credentials failed for {host}")


def _scan_device(host: str, port: int = API_PORT) -> dict:
    """
    Run all compromise indicator checks on a single Mikrotik device.
    Returns a result dict with hostname, version, and a list of findings.
    Each finding is a dict: {severity: "critical"|"warning"|"info", check: str, detail: str}
    """
    result = {
        "host": host,
        "hostname": "",
        "version": "",
        "findings": [],
        "error": None,
    }

    def finding(severity, check, detail):
        result["findings"].append({"severity": severity, "check": check, "detail": detail})

    try:
        api, auth_user = _scanner_connect(host, port)
    except Exception as exc:
        result["error"] = str(exc)
        return result

    try:
        # ── Identity and version ──────────────────────────────────────────
        try:
            ident = list(api.path("system", "identity"))
            result["hostname"] = ident[0].get("name", "") if ident else ""
        except Exception:
            pass
        try:
            res = list(api.path("system", "resource"))
            if res:
                result["version"] = res[0].get("version", "")
                arch = res[0].get("architecture-name", "")
                # Check if version is vulnerable to CVE-2023-30799
                ver_str = result["version"].split(" ")[0] if result["version"] else ""
                try:
                    parts = ver_str.split(".")
                    major = int(parts[0]) if parts else 0
                    minor = int(parts[1]) if len(parts) > 1 else 0
                    patch = int(parts[2]) if len(parts) > 2 else 0
                    if major == 6 and (minor < 49 or (minor == 49 and patch < 7)):
                        finding("critical", "CVE-2023-30799",
                                f"RouterOS {ver_str} is vulnerable to privilege escalation "
                                f"(fixed in 6.49.7+). Upgrade immediately.")
                    elif major < 6:
                        finding("critical", "Outdated firmware",
                                f"RouterOS {ver_str} is severely outdated. Multiple known CVEs.")
                except (ValueError, IndexError):
                    pass
        except Exception:
            pass

        # ── 1. SOCKS proxy ────────────────────────────────────────────────
        try:
            socks = list(api.path("ip", "socks"))
            for s in socks:
                enabled = s.get("enabled", "false")
                if enabled in (True, "true"):
                    socks_port = s.get("port", "1080")
                    finding("critical", "SOCKS proxy enabled",
                            f"SOCKS proxy is ENABLED on port {socks_port}. "
                            f"This is a primary indicator of botnet compromise (TrickBot, Meris, 2025 SOCKS botnet). "
                            f"If you did not enable this, the device is almost certainly compromised.")
                else:
                    finding("info", "SOCKS proxy", "Disabled (clean).")
        except TrapError:
            finding("info", "SOCKS proxy", "Not available on this version.")
        except Exception as exc:
            finding("warning", "SOCKS proxy", f"Could not query: {exc}")

        # ── 2. Web proxy ──────────────────────────────────────────────────
        try:
            proxy = list(api.path("ip", "proxy"))
            for p in proxy:
                enabled = p.get("enabled", "false")
                if enabled in (True, "true"):
                    finding("warning", "Web proxy enabled",
                            f"HTTP proxy is enabled (port {p.get('port', '8080')}). "
                            f"Cryptomining campaigns inject malicious error.html via web proxy. "
                            f"Check /file for error.html if you did not enable this.")
                else:
                    finding("info", "Web proxy", "Disabled (clean).")
        except TrapError:
            finding("info", "Web proxy", "Not available on this version.")
        except Exception as exc:
            finding("warning", "Web proxy", f"Could not query: {exc}")

        # ── 3. Scheduled tasks ────────────────────────────────────────────
        try:
            schedulers = list(api.path("system", "scheduler"))
            suspicious_keywords = [
                "fetch", "url=", "http://", "https://", "ftp://",
                "mikrotik.php", "error.html", ".rsc", "wget",
                "/tool", "script=", "resolve", "dns-update",
            ]
            for sched in schedulers:
                name    = sched.get("name", "(unnamed)")
                on_event = sched.get("on-event", "")
                on_event_lower = on_event.lower()
                is_suspicious = any(kw.lower() in on_event_lower for kw in suspicious_keywords)
                if is_suspicious:
                    # Show first 200 chars of the on-event to avoid flooding
                    snippet = on_event[:200].replace("\n", " ").replace("\r", " ")
                    finding("critical", f"Suspicious scheduler: {name}",
                            f"Contains keywords associated with known exploits. "
                            f"on-event: {snippet}{'...' if len(on_event) > 200 else ''}")
                else:
                    finding("info", f"Scheduler: {name}", "No suspicious keywords detected.")
        except Exception as exc:
            finding("warning", "Schedulers", f"Could not query: {exc}")

        # ── 4. System scripts ─────────────────────────────────────────────
        try:
            scripts = list(api.path("system", "script"))
            for script in scripts:
                name   = script.get("name", "(unnamed)")
                source = script.get("source", "")
                source_lower = source.lower()
                suspicious_script_kw = [
                    "fetch", "http://", "https://", "ftp://",
                    "mikrotik.php", "error.html", ".rsc",
                    "resolve", "dns-update",
                ]
                hits = [kw for kw in suspicious_script_kw if kw.lower() in source_lower]
                if hits:
                    snippet = source[:200].replace("\n", " ").replace("\r", " ")
                    finding("warning", f"Script with external refs: {name}",
                            f"Keywords: {', '.join(hits)}. "
                            f"Source: {snippet}{'...' if len(source) > 200 else ''}")
        except Exception as exc:
            finding("warning", "Scripts", f"Could not query: {exc}")

        # ── 5. User accounts ──────────────────────────────────────────────
        try:
            users = list(api.path("user"))
            for user in users:
                uname = user.get("name", "")
                group = user.get("group", "")
                if uname.lower() in ("service", "svc", "support", "root"):
                    finding("critical", f"Suspicious user: {uname}",
                            f"User '{uname}' (group: {group}) matches known malware user patterns. "
                            f"If you did not create this account, the device is likely compromised.")
                elif uname not in _SCANNER_KNOWN_USERS and uname != "admin":
                    finding("warning", f"Unknown user: {uname}",
                            f"User '{uname}' (group: {group}) is not in credentials.json. "
                            f"Verify this is a legitimate account.")
                else:
                    finding("info", f"User: {uname}", f"Known account (group: {group}).")
        except Exception as exc:
            finding("warning", "Users", f"Could not query: {exc}")

        # ── 6. Files on flash ─────────────────────────────────────────────
        try:
            files = list(api.path("file"))
            suspicious_exts = (".php", ".html", ".sh", ".py", ".elf")
            for f in files:
                fname = f.get("name", "")
                fsize = f.get("size", "")
                if any(fname.lower().endswith(ext) for ext in suspicious_exts):
                    finding("critical", f"Suspicious file: {fname}",
                            f"File '{fname}' (size: {fsize}) has a suspicious extension. "
                            f"Common in cryptomining (error.html) and botnet infections (.php, .elf). "
                            f"Investigate and remove if not recognized.")
        except Exception as exc:
            finding("warning", "Files", f"Could not query: {exc}")

        # ── 7. L2TP clients ──────────────────────────────────────────────
        try:
            l2tp = list(api.path("interface", "l2tp-client"))
            for client in l2tp:
                name = client.get("name", "")
                if name.lower() in ("lvpn", "l2tp-vpn") or name.startswith("l2tp"):
                    finding("critical", f"Suspicious L2TP client: {name}",
                            f"L2TP client '{name}' matches known Meris botnet indicator (especially 'lvpn'). "
                            f"If you did not create this, the device is compromised.")
                else:
                    finding("info", f"L2TP client: {name}", "Present. Verify this is expected.")
        except TrapError:
            pass  # no L2TP package
        except Exception as exc:
            finding("warning", "L2TP clients", f"Could not query: {exc}")

        # ── 8. DNS static entries ─────────────────────────────────────────
        try:
            dns_static = list(api.path("ip", "dns", "static"))
            if dns_static:
                for entry in dns_static:
                    name    = entry.get("name", "")
                    address = entry.get("address", "")
                    finding("warning", f"DNS static: {name}",
                            f"Static DNS entry: {name} -> {address}. "
                            f"DNS cache poisoning is a known attack vector. "
                            f"Verify this entry is intentional.")
            else:
                finding("info", "DNS static", "No static DNS entries (clean).")
        except Exception as exc:
            finding("warning", "DNS static", f"Could not query: {exc}")

        # ── 9. Firewall — port 5678 rule ─────────────────────────────────
        try:
            fw_filter = list(api.path("ip", "firewall", "filter"))
            for rule in fw_filter:
                dst_port = str(rule.get("dst-port", ""))
                action   = rule.get("action", "")
                if "5678" in dst_port and action in ("accept", "passthrough"):
                    chain   = rule.get("chain", "")
                    comment = rule.get("comment", "")
                    finding("critical", "Firewall: port 5678 open",
                            f"Firewall rule allows port 5678 (chain={chain}, action={action}). "
                            f"Port 5678 (MikroTik Neighbor Discovery) is abused for remote access. "
                            f"Comment: {comment or '(none)'}. Remove unless intentional.")
            if not fw_filter:
                finding("warning", "Firewall filter",
                        "No firewall filter rules at all. Management interfaces are unprotected "
                        "on the WAN side. This is a significant security risk.")
        except Exception as exc:
            finding("warning", "Firewall filter", f"Could not query: {exc}")

        # ── 10. NAT redirect rules ───────────────────────────────────────
        try:
            nat_rules = list(api.path("ip", "firewall", "nat"))
            for rule in nat_rules:
                action  = rule.get("action", "")
                to_port = str(rule.get("to-ports", ""))
                chain   = rule.get("chain", "")
                dst_port = str(rule.get("dst-port", ""))
                comment = rule.get("comment", "")
                if action == "redirect" and chain == "dstnat":
                    # Redirect rules in dstnat are used for traffic hijacking
                    finding("warning", f"NAT redirect: port {dst_port} -> {to_port}",
                            f"dstnat redirect rule detected. TrickBot and cryptomining campaigns "
                            f"use redirect rules to intercept HTTP traffic. "
                            f"Comment: {comment or '(none)'}. Verify this is intentional.")
        except Exception as exc:
            finding("warning", "NAT rules", f"Could not query: {exc}")

        # ── 11. IP services exposure ─────────────────────────────────────
        try:
            services = list(api.path("ip", "service"))
            for svc in services:
                name     = svc.get("name", "")
                disabled = svc.get("disabled", "true")
                port_val = svc.get("port", "")
                address  = svc.get("address", "")
                if disabled in (False, "false"):
                    if not address:
                        # Service enabled with no address restriction = open to all
                        if name in ("winbox", "www", "www-ssl", "api", "api-ssl", "ssh", "telnet", "ftp"):
                            finding("warning", f"Service unrestricted: {name}",
                                    f"Service '{name}' is enabled on port {port_val} with no "
                                    f"IP restriction (address field empty). Consider restricting "
                                    f"to management subnets via /ip/service address= field.")
        except Exception as exc:
            finding("warning", "IP services", f"Could not query: {exc}")

        # ── 12. Packet sniffer ───────────────────────────────────────────
        try:
            sniffer = list(api.path("tool", "sniffer"))
            for s in sniffer:
                running = s.get("running", "false")
                if running in (True, "true"):
                    streaming_server = s.get("streaming-server", "")
                    finding("critical", "Packet sniffer RUNNING",
                            f"The packet sniffer is actively running "
                            f"(streaming to: {streaming_server or 'local'}). "
                            f"If you did not start this, traffic is being exfiltrated.")
        except TrapError:
            pass
        except Exception as exc:
            finding("warning", "Packet sniffer", f"Could not query: {exc}")

    except Exception as exc:
        result["error"] = f"Scan error: {exc}"
    finally:
        try:
            api.close()
        except Exception:
            pass

    return result


def run_scanner(target_ips: list = None):
    """
    Run the security scanner against the specified IPs (or the full Mikrotik fleet).
    Prints a per-device report with findings grouped by severity.
    """
    # Build known-user set from credentials.json
    for cred in CREDENTIALS:
        _SCANNER_KNOWN_USERS.add(cred.get("username", ""))
    _SCANNER_KNOWN_USERS.add(PUSH_USER)

    # Build device list
    if target_ips:
        devices = [{"host": ip, "port": API_PORT} for ip in target_ips]
    else:
        _removed = load_removed()
        _excluded = load_excluded()
        devices = [r for r in ROUTERS
                   if r["host"] not in _removed and r["host"] not in _excluded]

    if not devices:
        print("  No devices to scan.")
        return

    print(f"\n  {'='*60}")
    print(f"  {'MIKROTIK SECURITY SCANNER':^60}")
    print(f"  {'='*60}")
    print(f"  Scanning {len(devices)} device(s) for compromise indicators ...")
    print(f"  Reference: CVE-2023-30799, TrickBot, Meris, SOCKS botnets")
    print(f"  {'='*60}\n")

    results = []
    with ThreadPoolExecutor(max_workers=THREADS) as pool:
        futures = {pool.submit(_scan_device, d["host"], d.get("port", API_PORT)): d for d in devices}
        for future in as_completed(futures):
            res = future.result()
            results.append(res)
            # Print inline status
            host = res["host"]
            hostname = res["hostname"] or "-"
            if res["error"]:
                print(f"  ✗  {host:<20}  {hostname:<30}  ERROR: {res['error']}")
            else:
                crit = sum(1 for f in res["findings"] if f["severity"] == "critical")
                warn = sum(1 for f in res["findings"] if f["severity"] == "warning")
                if crit:
                    status = f"!! {crit} CRITICAL, {warn} warning(s)"
                elif warn:
                    status = f"   {warn} warning(s)"
                else:
                    status = "   CLEAN"
                print(f"  {'!!' if crit else '✓ '} {host:<20}  {hostname:<30}  {res['version']:<14}  {status}")

    # Sort by severity (critical first)
    results.sort(key=lambda r: (
        -sum(1 for f in r.get("findings", []) if f["severity"] == "critical"),
        -sum(1 for f in r.get("findings", []) if f["severity"] == "warning"),
        r["host"],
    ))

    # Detailed report
    total_crit = sum(1 for r in results for f in r.get("findings", []) if f["severity"] == "critical")
    total_warn = sum(1 for r in results for f in r.get("findings", []) if f["severity"] == "warning")
    total_err  = sum(1 for r in results if r.get("error"))
    total_clean = sum(1 for r in results
                      if not r.get("error")
                      and not any(f["severity"] in ("critical", "warning") for f in r.get("findings", [])))

    print(f"\n  {'='*60}")
    print(f"  SCAN SUMMARY")
    print(f"  {'='*60}")
    print(f"  Devices scanned : {len(results)}")
    print(f"  Clean           : {total_clean}")
    print(f"  Warnings        : {total_warn} finding(s) across fleet")
    print(f"  Critical        : {total_crit} finding(s) across fleet")
    print(f"  Unreachable     : {total_err}")
    print(f"  {'='*60}")

    # Print detailed findings for devices with issues
    devices_with_issues = [r for r in results
                          if any(f["severity"] in ("critical", "warning") for f in r.get("findings", []))]

    if devices_with_issues:
        print(f"\n  {'─'*60}")
        print(f"  DETAILED FINDINGS")
        print(f"  {'─'*60}")

        for res in devices_with_issues:
            host     = res["host"]
            hostname = res["hostname"] or "-"
            version  = res["version"] or "-"
            print(f"\n  ┌─ {host}  ({hostname})  ROS {version}")

            # Critical first, then warnings
            for severity in ("critical", "warning"):
                findings = [f for f in res["findings"] if f["severity"] == severity]
                for f in findings:
                    icon = "!!" if severity == "critical" else " ?"
                    print(f"  │  {icon}  [{severity.upper():8s}]  {f['check']}")
                    # Word-wrap detail at ~70 chars
                    detail = f["detail"]
                    while detail:
                        chunk = detail[:72]
                        detail = detail[72:]
                        print(f"  │     {chunk}")

            print(f"  └{'─'*59}")

    # Remediation summary
    if total_crit > 0:
        print(f"\n  {'='*60}")
        print(f"  RECOMMENDED ACTIONS")
        print(f"  {'='*60}")
        print(f"  1. Isolate any device with CRITICAL findings immediately")
        print(f"  2. Disable SOCKS proxy:   /ip socks set enabled=no")
        print(f"  3. Disable web proxy:     /ip proxy set enabled=no")
        print(f"  4. Remove suspicious schedulers/scripts/users/files")
        print(f"  5. Remove L2TP client 'lvpn' if present")
        print(f"  6. Remove firewall rules allowing port 5678")
        print(f"  7. Update RouterOS to latest stable (6.49.17+ or 7.x)")
        print(f"  8. Change all passwords and rotate credentials")
        print(f"  9. Run /system/device-mode/update to clear config flag")
        print(f"  10. Restrict management interfaces: /ip service set [find] address=<mgmt_subnet>")
        print(f"  {'='*60}")

    print()
    flush_cred_cache()


def _print_preflight(routers: list, excluded: dict, only_mikrotik: bool,
                     only_cisco: bool, single_target: bool,
                     attach_configs: bool, cli_email_to, timeout: int = 2):
    """
    Print a pre-execution summary table, then wait `timeout` seconds.
    The user can press Enter to start immediately or Ctrl-C to abort.
    Returns True to proceed, raises SystemExit on abort.
    """
    import threading

    mikrotik_count = sum(1 for r in routers if r.get("vendor") != "cisco")
    cisco_count    = sum(1 for r in routers if r.get("vendor") == "cisco")
    excl_count     = len(excluded)

    # Gather unique subnets
    subnets = {}
    for r in routers:
        ip    = r["host"]
        parts = ip.split(".")
        key   = ".".join(parts[:3]) + ".0/24"
        subnets[key] = subnets.get(key, 0) + 1

    smtp = _load_smtp()
    email_enabled  = smtp.get("enabled", False)
    email_to       = cli_email_to or smtp.get("to", [])

    W  = 54
    HL = "-" * W
    TL = "=" * W

    def row(label, value, warn=False):
        marker = " !" if warn else "  "
        print(f"  {marker} {label:<28} {str(value)}")

    print()
    print("  " + TL)
    print(f"  {'ISP BACKUP — PRE-FLIGHT SUMMARY':^{W}}")
    print("  " + TL)

    # Mode
    if single_target:
        mode = "single target"
    elif only_mikrotik:
        mode = "Mikrotik only"
    elif only_cisco:
        mode = "Cisco only"
    else:
        mode = "full run (all devices)"
    row("Mode", mode)
    print("  " + HL)

    # Device counts
    row("Total devices queued", len(routers))
    row("  Mikrotik / RouterOS",  mikrotik_count)
    row("  Cisco / SSH",          cisco_count)
    if excl_count:
        row("Excluded (skipped)", excl_count, warn=True)
    print("  " + HL)

    # Subnets
    print(f"  {'Subnets':}")
    for subnet, count in sorted(subnets.items()):
        print(f"      {subnet:<22} {count:>3} device(s)")
    print("  " + HL)

    # Output
    row("Backup dir (Mikrotik)", BACKUP_DIR_MIKROTIK)
    row("Backup dir (Cisco)",    BACKUP_DIR_CISCO)
    row("Attach configs (zip)",  "yes" if attach_configs else "no")
    print("  " + HL)

    # Email
    row("Email reporting", "enabled" if email_enabled else "DISABLED", warn=not email_enabled)
    if email_enabled and email_to:
        for addr in email_to:
            row("  Recipient", addr)
    print("  " + TL)
    print()

    # Timed countdown — Ctrl-C to abort, otherwise auto-proceeds.
    try:
        for remaining in range(timeout, 0, -1):
            print(f"\r  Starting in {remaining}s — Ctrl-C to abort ... ",
                  end="", flush=True)
            time.sleep(1)
        print("\r  Starting ...                                                 ")
        print()
    except KeyboardInterrupt:
        print("\n\n  Aborted.")
        raise SystemExit(0)


def _resolve_log_level() -> int:
    """
    Resolve the effective logging level from CLI flags.

    -v flags (increasing verbosity):
      --v      CRITICAL  (least verbose — fatal errors only)
      --vv     ERROR
      --vvv    WARNING
      --vvvv   INFO      (default when no flag given)
      --vvvvv  DEBUG     (most verbose)

    Named flags: --critical  --error  --warning  --info  --debug
    Named flags take precedence over -v flags if both are present.

    No flag → default output mode (progress/scroll), logging at WARNING
    so routine INFO noise is suppressed.
    """
    args = sys.argv[1:]
    named = {
        "--critical": logging.CRITICAL,
        "--error":    logging.ERROR,
        "--warning":  logging.WARNING,
        "--info":     logging.INFO,
        "--debug":    logging.DEBUG,
    }
    for flag, level in named.items():
        if flag in args:
            return level
    v_map = {
        "--v":     logging.CRITICAL,
        "--vv":    logging.ERROR,
        "--vvv":   logging.WARNING,
        "--vvvv":  logging.INFO,
        "--vvvvv": logging.DEBUG,
    }
    for flag in ("--vvvvv", "--vvvv", "--vvv", "--vv", "--v"):
        if flag in args:
            return v_map[flag]
    # No verbosity flag — suppress to WARNING so default mode shows clean output
    return logging.WARNING


def main():
    _log_level = _resolve_log_level()
    _explicit_verbosity = any(f in sys.argv for f in (
        "--v", "--vv", "--vvv", "--vvvv", "--vvvvv",
        "--debug", "--info", "--warning", "--error", "--critical",
    ))
    _progress_mode = "--progress" in sys.argv
    # Default mode (no verbosity flag): show clean per-device scroll or
    # progress bar only — suppress log noise to WARNING.
    _quiet_mode = not _explicit_verbosity

    logging.basicConfig(
        level   = _log_level,
        format  = "%(asctime)s %(levelname)-8s [%(device)-18s] %(message)s",
        datefmt = "%H:%M:%S",
    )
    # Attach thread-context filter to the root handler
    for _h in logging.root.handlers:
        _h.addFilter(_DeviceLogFilter())
    # Always suppress paramiko transport handshake chatter
    logging.getLogger("paramiko").setLevel(logging.WARNING)
    logging.getLogger("paramiko.transport").setLevel(logging.WARNING)

    # --tmux: launch split-pane tmux session and hand off
    if "--tmux" in sys.argv:
        _launch_tmux()  # does not return — exec()s into tmux

    # --help / -h: print module docstring and exit
    if "--help" in sys.argv or "-h" in sys.argv:
        print(__doc__)
        sys.exit(0)

    # --reset-*: destructive reset operations — handle before anything else
    def _get_flag_early(flag):
        """Return the value token after `flag` in sys.argv, or None."""
        for _fi, _fa in enumerate(sys.argv):
            if _fa == flag and _fi + 1 < len(sys.argv):
                return sys.argv[_fi + 1]
        return None

    if "--reset-all" in sys.argv:
        do_reset("all")
        sys.exit(0)
    if "--reset-devices" in sys.argv:
        do_reset("devices")
        sys.exit(0)
    if "--reset-state" in sys.argv:
        do_reset("state")
        sys.exit(0)

    # --setup: interactive first-run wizard
    if "--setup" in sys.argv:
        _run_setup()
        sys.exit(0)

    # --remove-router: permanently remove IPs from the fleet and exit
    if "--remove-router" in sys.argv:
        _rr_raw = _get_flag_early("--remove-router") or ""
        _rr_ips = [ip.strip() for ip in _rr_raw.split(",") if ip.strip()]
        if not _rr_ips:
            print("ERROR: --remove-router requires at least one IP address.")
            print("  Example: python3 isp_backup.py --remove-router 198.51.100.2,203.0.113.10")
            sys.exit(1)
        _removed_set = load_removed()
        _excl_set    = load_excluded()
        _added   = []
        _already = []
        for ip in _rr_ips:
            if ip in _removed_set:
                _already.append(ip)
            else:
                _removed_set.add(ip)
                _added.append(ip)
            # Also clear from exclusion list if present
            _excl_set.pop(ip, None)
        save_removed(_removed_set)
        save_excluded(_excl_set)
        if _added:
            print(f"Permanently removed from fleet ({len(_added)}):")
            for ip in _added:
                print(f"  {ip}")
        if _already:
            print(f"Already removed (no change):")
            for ip in _already:
                print(f"  {ip}")
        remaining_removed = sorted(_removed_set)
        print(f"\nTotal permanently removed: {len(remaining_removed)}")
        if remaining_removed:
            for ip in remaining_removed:
                print(f"  {ip}")
        sys.exit(0)

    # --remove-exclusion: remove one or more IPs from the exclusion list and exit
    if "--remove-exclusion" in sys.argv:
        _remove_ips = [a.strip() for a in (_get_flag_early("--remove-exclusion") or "").split(",") if a.strip()]
        if not _remove_ips:
            print("ERROR: --remove-exclusion requires an IP address argument.")
            print("  Example: python3 isp_backup.py --remove-exclusion 198.51.100.2")
            sys.exit(1)
        _excl = load_excluded()
        if _remove_ips == ["*"]:
            _removed = list(_excl.keys())
            _excl.clear()
            save_excluded(_excl)
            if _removed:
                print(f"Cleared all exclusions ({len(_removed)}):")
                for _ip in _removed:
                    print(f"  {_ip}")
            else:
                print("Exclusion list was already empty.")
        else:
            _removed, _not_found = [], []
            for _ip in _remove_ips:
                if _ip in _excl:
                    del _excl[_ip]
                    _removed.append(_ip)
                else:
                    _not_found.append(_ip)
            if _removed:
                save_excluded(_excl)
                print(f"Removed from exclusion list: {chr(10).join('  ' + ip for ip in _removed)}")
            if _not_found:
                print(f"Not in exclusion list (no change): {chr(10).join('  ' + ip for ip in _not_found)}")
            remaining = list(_excl.keys())
            print(f"\nCurrently excluded ({len(remaining)}): {chr(44).join(remaining) if remaining else 'none'}")
        sys.exit(0)

    # --list: show device/credential/backup status table and exit
    if "--list" in sys.argv:
        show_list()
        sys.exit(0)

    # --scanner: run security scanner and exit
    if "--scanner" in sys.argv:
        _scanner_raw = _get_flag_early("--scanner")
        if _scanner_raw:
            _scanner_ips = [ip.strip() for ip in _scanner_raw.split(",") if ip.strip()]
        else:
            _scanner_ips = None  # None = scan full fleet
        run_scanner(target_ips=_scanner_ips)
        sys.exit(0)

    # Flags
    # ── Unknown argument detection ──────────────────────────────────────────
    _KNOWN_FLAGS = {
        "--help", "-h", "--list",
        "--mikrotik-only", "--cisco-only",
        "--cisco", "--nosave", "--save",
        "--password", "--username",
        "--debug-email",
        "--email-to", "--attach-configs",
        "--mikrotik", "--tmux",
        "--reset-state", "--reset-devices", "--reset-all",
        "--remove-exclusion",
        "--v", "--vv", "--vvv", "--vvvv", "--vvvvv",
        "--debug", "--info", "--warning", "--error", "--critical",
        "--progress", "--retry", "--remove-router", "--scanner",
        "--setup",
    }
    _VALUED_FLAGS = {"--password", "--username", "--email-to", "--remove-exclusion", "--retry", "--remove-router", "--scanner"}  # each consumes the next token
    _unknown = []
    _i = 1
    while _i < len(sys.argv):
        _arg = sys.argv[_i]
        if _arg.startswith("-"):
            if _arg not in _KNOWN_FLAGS:
                _unknown.append(_arg)
            elif _arg in _VALUED_FLAGS:
                _i += 1  # skip the value token
        _i += 1
    if _unknown:
        sep = ", "
        print(f"\nERROR: Unknown argument(s): {sep.join(_unknown)}")
        print(__doc__)
        sys.exit(1)
    # ─────────────────────────────────────────────────────────────────────────

    single_target  = len(sys.argv) > 1 and not sys.argv[1].startswith("--")
    save_target    = "--save"         in sys.argv
    no_save        = "--nosave"       in sys.argv
    is_cisco       = "--cisco"        in sys.argv
    is_mikrotik    = "--mikrotik"     in sys.argv
    only_mikrotik  = "--mikrotik-only" in sys.argv
    only_cisco     = "--cisco-only"   in sys.argv
    debug_email    = "--debug-email"   in sys.argv
    attach_configs = "--attach-configs" in sys.argv
    if only_mikrotik and only_cisco:
        logging.error("--mikrotik-only and --cisco-only are mutually exclusive.")
        sys.exit(1)
    if is_cisco and is_mikrotik:
        logging.error("--cisco and --mikrotik are mutually exclusive.")
        sys.exit(1)

    # --username / --password  (optional runtime credential injection)
    def _get_flag(flag):
        """Return value after --flag VALUE, or None."""
        for i, a in enumerate(sys.argv):
            if a == flag and i + 1 < len(sys.argv):
                return sys.argv[i + 1]
            if a.startswith(flag + "="):
                return a.split("=", 1)[1]
        return None

    cli_password  = _get_flag("--password")
    cli_username  = _get_flag("--username") or PUSH_USER
    _email_to_raw = _get_flag("--email-to")
    cli_email_to  = [a.strip() for a in _email_to_raw.split(",")] if _email_to_raw else None
    _retry_raw     = _get_flag("--retry")
    retry_ips      = [ip.strip() for ip in _retry_raw.split(",") if ip.strip()] if _retry_raw else []

    if cli_password:
        # Prepend to in-memory credential lists so it is tried first
        new_cred       = {"username": cli_username, "password": cli_password}
        new_cisco_cred = {"username": cli_username, "password": cli_password, "secret": ""}
        CREDENTIALS.insert(0, new_cred)
        CISCO_CREDENTIALS.insert(0, new_cisco_cred)
        logging.info("CLI credential injected: %s (will be saved to lists)", cli_username)
        # Persist to script file
        _persist_credential(cli_username, cli_password)

    if retry_ips:
        # ── Retry mode: run a mini-fleet of specific IPs ──────────────────
        if is_cisco:
            retry_vendor = "cisco"
        elif is_mikrotik:
            retry_vendor = "mikrotik"
        else:
            retry_vendor = "auto"

        # Remove from exclusion list so they can succeed this run
        excluded = load_excluded()
        _cleared = [ip for ip in retry_ips if ip in excluded]
        for ip in _cleared:
            del excluded[ip]
        if _cleared:
            save_excluded(excluded)
            logging.info("Cleared %d IP(s) from exclusion list: %s", len(_cleared), _cleared)

        routers = [{"host": ip, "port": API_PORT, "vendor": retry_vendor}
                   for ip in retry_ips]
        _vendor_label = f" (forced {retry_vendor})" if retry_vendor != "auto" else " (auto-detect)"
        print(f"  Retrying {len(routers)} device(s){_vendor_label}:")
        for _r in routers:
            print(f"    {_r['host']}")
        print()

    elif single_target:
        target_ip = next(a for a in sys.argv[1:] if not a.startswith("--"))

        save_target = not no_save          # save by default unless --nosave

        if is_cisco:
            vendor = "cisco"
        elif is_mikrotik:
            vendor = "mikrotik"            # explicit Mikrotik override
        elif is_rfc1918(target_ip):
            vendor = "cisco"               # RFC1918 → SSH first by default
        else:
            vendor = "mikrotik"            # public IP → Mikrotik only, no SSH

        routers = [{"host": target_ip, "port": API_PORT, "vendor": vendor}]

        _rfc = "(RFC1918 — SSH first" + (", saving" if save_target else ", not saving") + ")" if is_rfc1918(target_ip) and not is_cisco and not is_mikrotik else ""
        _mt_override = "(RFC1918 — Mikrotik override)" if is_mikrotik and is_rfc1918(target_ip) else ""
        _pub = "(public IP — Mikrotik only)" if not is_rfc1918(target_ip) and not is_cisco else ""
        logging.info("Single target mode: %s  vendor=%s  %s%s%s%s",
                     target_ip, vendor,
                     _rfc, _mt_override, _pub,
                     "  [will save]" if save_target else "")
        excluded = {}

        if save_target:
            if _FLEET_FROM_FILE or os.path.isfile(FLEET_FILE):
                # ── Save to fleet.json ────────────────────────────────────
                fleet = _load_fleet() or {"mikrotik": [], "cisco": []}
                if vendor == "cisco":
                    existing = [d["host"] if isinstance(d, dict) else d for d in fleet.get("cisco", [])]
                    if target_ip in existing:
                        logging.info("  %s already in fleet.json cisco list.", target_ip)
                    else:
                        fleet.setdefault("cisco", []).append({
                            "host": target_ip, "port": 22, "name": "", "device_type": ""
                        })
                        _save_fleet(fleet)
                        logging.info("  %s permanently added to fleet.json cisco list.", target_ip)
                else:
                    existing = [d["host"] if isinstance(d, dict) else d for d in fleet.get("mikrotik", [])]
                    if target_ip in existing:
                        logging.info("  %s already in fleet.json mikrotik list.", target_ip)
                    else:
                        fleet.setdefault("mikrotik", []).append(target_ip)
                        _save_fleet(fleet)
                        logging.info("  %s permanently added to fleet.json mikrotik list.", target_ip)
            else:
                # ── Save to script source (legacy, no fleet.json) ─────────
                script_path = os.path.join(_SCRIPT_DIR, os.path.basename(__file__))
                with open(script_path) as sf:
                    src = sf.read()

                if vendor == "cisco":
                    # Add to CISCO_DEVICES list
                    existing_cisco = [d["host"] for d in CISCO_DEVICES]
                    if target_ip in existing_cisco:
                        logging.info("  %s already in CISCO_DEVICES.", target_ip)
                    else:
                        old_mark = "CISCO_DEVICES: list[dict] = _load_cisco_from_fleet() or ["
                        insert_at = src.find(old_mark) + len(old_mark)
                        entry = f'\n    {{"host": "{target_ip}", "port": 22, "name": "", "device_type": ""}},'
                        src = src[:insert_at] + entry + src[insert_at:]
                        with open(script_path, "w") as sf:
                            sf.write(src)
                        logging.info("  %s permanently added to CISCO_DEVICES.", target_ip)
                else:
                    # Add to Mikrotik additional list
                    existing_ips = [r["host"] for r in _build_routers()]
                    if target_ip in existing_ips:
                        logging.info("  %s is already in the router list.", target_ip)
                    else:
                        marker = "# additional"
                        if marker in src:
                            line_start = src.rfind("\n", 0, src.find(marker)) + 1
                            line_end   = src.find("\n", src.find(marker))
                            old_line   = src[line_start:line_end]
                            ips = re.findall(r'"([\d.]+)"', old_line)
                            if target_ip not in ips:
                                ips.append(target_ip)
                                ip_str   = ", ".join(f'"{ip}"' for ip in ips)
                                new_line = f'        [{ip_str}]               # additional'
                                src = src[:line_start] + new_line + src[line_end:]
                                with open(script_path, "w") as sf:
                                    sf.write(src)
                                logging.info("  %s permanently added to router list.", target_ip)
                            else:
                                logging.info("  %s already in additional list.", target_ip)
                        else:
                            logging.warning("  Could not locate additional list in script.")
    else:
        # Load and skip excluded devices
        excluded = load_excluded()
        if excluded:
            logging.info("Skipping %d excluded device(s): %s", len(excluded), list(excluded.keys()))
        # Mikrotik list uses auto-detect; CISCO_DEVICES force cisco SSH
        _removed = load_removed()
        mikrotik = [dict(r, vendor="auto")  for r in ROUTERS       if r["host"] not in excluded and r["host"] not in _removed]
        cisco    = [dict(d, vendor="cisco") for d in CISCO_DEVICES if d["host"] not in excluded and d["host"] not in _removed]
        if only_mikrotik:
            routers = mikrotik
        elif only_cisco:
            routers = cisco
        else:
            routers = mikrotik + cisco
        filter_note = " [mikrotik only]" if only_mikrotik else " [cisco only]" if only_cisco else ""
        logging.info("Backing up %d devices (%d Mikrotik/auto, %d Cisco/forced)%s ...",
                     len(routers), len(mikrotik) if not only_cisco else 0,
                     len(cisco) if not only_mikrotik else 0, filter_note)

    # Pre-flight summary + timed countdown (skip for single-target --nosave reads)
    if not (single_target and no_save) and not retry_ips:
        _print_preflight(
            routers, excluded,
            only_mikrotik=only_mikrotik, only_cisco=only_cisco,
            single_target=single_target,
            attach_configs=attach_configs, cli_email_to=cli_email_to,
        )

    os.makedirs(BACKUP_DIR_MIKROTIK, exist_ok=True)
    os.makedirs(BACKUP_DIR_CISCO,    exist_ok=True)
    succeeded = []
    failed    = []

    def backup_one(router: dict):
        """
        Auto-detect device type:
          1. Try Mikrotik RouterOS API (port 8728)
          2. If that fails, fall back to Cisco SSH
        vendor="cisco" skips the API probe entirely.
        """
        host   = router["host"]
        vendor = router.get("vendor", "auto")
        _log_ctx.device = host  # tag all log output from this thread

        # Forced Cisco — skip API probe
        if vendor == "cisco":
            logging.info("Connecting to %s (forced Cisco SSH) ...", host)
            return backup_cisco(router)

        # Try Mikrotik API first — single fast probe, no retries
        port = router.get("port", API_PORT)
        logging.info("Connecting to %s (probing Mikrotik API) ...", host)
        api = None
        for cred in prioritize_creds(host, CREDENTIALS):
            try:
                api = get_api(host, cred["username"], cred["password"], port)
                logging.info("  Detected: Mikrotik  authenticated as: %s", cred["username"])
                record_cred(host, cred["username"], cred["password"])
                working_cred = cred
                if cred["username"] != PUSH_USER:
                    push_user(api, host)
                break
            except Exception:
                pass

        if api is not None:
            # API connected — it's a Mikrotik
            try:
                hostname = get_hostname(api)
                logging.info("  Detected: Mikrotik  identity: %s", hostname or "(none)")
                logging.info("  Running /export ...")
                result = get_export(api, hostname, host, CREDENTIALS, API_PORT,
                                    working_cred=working_cred)
                export_content, ros_version, api = result if result else ("", "", api)
                if not export_content.strip():
                    logging.warning("  API export empty — trying SSH /export fallback ...")
                    export_content = get_export_ssh(host, hostname,
                                                    prioritize_creds(host, CREDENTIALS),
                                                    ros_version)
                if not export_content.strip():
                    logging.error("  Both API and SSH export failed on %s — skipping.", host)
                    return ("failed", host, [], None)
                # v6 omits passwords — append them from API
                is_v6 = ros_version and not (ros_version.startswith("7") or ros_version.startswith("8"))
                if is_v6:
                    logging.info("  ROS v6 detected — fetching PPPoE secrets via API ...")
                    export_content += get_pppoe_secrets(api)
                path, _mt_diff = save_backup(hostname or host, host, export_content, BACKUP_DIR_MIKROTIK, version=ros_version)
                _persist_mikrotik_device(host, hostname)
                return ("ok", (host, hostname, ros_version, path, "mikrotik"), [], _mt_diff)
            except Exception as exc:
                logging.error("  Mikrotik export error on %s: %s", host, exc)
                return ("failed", host, [], None)
            finally:
                try:
                    api.close()
                except Exception:
                    pass
        else:
            if vendor == "mikrotik":
                # Public IP forced Mikrotik — no SSH fallback
                logging.error("  Mikrotik API probe failed on %s — no SSH fallback.", host)
                return ("failed", host, [], None)
            if is_rfc1918(host):
                # RFC1918 auto-detect — API timed out under load.
                # Retry once with a longer timeout before trying Cisco.
                logging.info("  API probe timed out on RFC1918 %s — retrying with extended timeout ...", host)
                api2 = None
                for cred in prioritize_creds(host, CREDENTIALS):
                    try:
                        api2 = connect(
                            host     = host,
                            username = cred["username"],
                            password = cred["password"],
                            port     = port,
                            timeout  = 8,
                        )
                        record_cred(host, cred["username"], cred["password"])
                        working_cred = cred
                        break
                    except Exception:
                        pass
                if api2 is not None:
                    logging.info("  Retry succeeded — Mikrotik confirmed on %s", host)
                    try:
                        hostname = get_hostname(api2)
                        result = get_export(api2, hostname, host, CREDENTIALS, API_PORT,
                                            working_cred=working_cred)
                        export_content, ros_version, api2 = result if result else ("", "", api2)
                        if not export_content.strip():
                            logging.warning("  RFC1918 retry API export empty — trying SSH fallback ...")
                            export_content = get_export_ssh(host, hostname,
                                                            prioritize_creds(host, CREDENTIALS),
                                                            ros_version)
                        if not export_content.strip():
                            logging.error("  Both API and SSH export failed on %s — skipping.", host)
                            return ("failed", host, [], None)
                        is_v6 = ros_version and not (ros_version.startswith("7") or ros_version.startswith("8"))
                        if is_v6:
                            export_content += get_pppoe_secrets(api2)
                        path, _mt_diff = save_backup(hostname or host, host, export_content, BACKUP_DIR_MIKROTIK, version=ros_version)
                        _persist_mikrotik_device(host, hostname)
                        return ("ok", (host, hostname, ros_version, path, "mikrotik"), [], _mt_diff)
                    except Exception as exc:
                        logging.error("  Mikrotik export error on retry %s: %s", host, exc)
                        return ("failed", host, [], None)
                    finally:
                        try:
                            api2.close()
                        except Exception:
                            pass
                else:
                    # Both API attempts failed — try Cisco as last resort
                    logging.info("  RFC1918 API retry failed on %s — trying Cisco SSH ...", host)
                    return backup_cisco(router)
            # Public IP auto — try Cisco SSH
            logging.info("  No Mikrotik API response on %s — trying Cisco SSH ...", host)
            return backup_cisco(router)

    _log_ctx.device = "main"
    lock         = threading.Lock()
    type_changes = []  # aggregated across all Cisco futures
    diff_results = []  # one entry per device that was backed up

    _total   = len(routers)
    _done    = 0
    _bar_width = 40

    def _print_progress(done, total, last_line=""):
        """Render an in-place progress bar."""
        pct  = done / total if total else 1
        fill = int(_bar_width * pct)
        bar  = "█" * fill + "░" * (_bar_width - fill)
        tail = last_line[:50].ljust(50) if last_line else "".ljust(50)
        print(f"\r  [{bar}] {done:>3}/{total}  {tail}", end="", flush=True)

    if _progress_mode:
        _print_progress(0, _total)

    with ThreadPoolExecutor(max_workers=THREADS) as pool:
        futures = {pool.submit(backup_one, r): r for r in routers}
        for future in as_completed(futures):
            result = future.result()
            # Result tuples:
            #   ok  -> (status, data, type_changes, diff_result)
            #   fail-> (status, ip,   [],            None)
            status = result[0]
            data   = result[1]
            with lock:
                if status == "ok":
                    succeeded.append(data)
                else:
                    failed.append(data)
                if len(result) > 2 and result[2]:
                    type_changes.extend(result[2])
                if len(result) > 3 and result[3] is not None:
                    diff_results.append(result[3])
                _done += 1
                # Default mode: per-device scroll line
                if _quiet_mode and not _progress_mode:
                    if status == "ok":
                        _ip, _hn, _ver, _path, _vnd = data
                        _tag = "✓"
                        _label = f"{_tag}  {_ip:<20}  {_vnd:<10}  {(_hn or "-"):<30}  {_ver or "-"}"
                    else:
                        _tag = "✗"
                        _label = f"{_tag}  {data:<20}  FAILED"
                    print(_label)
                elif _progress_mode:
                    _last = data[0] if status == "ok" else data
                    _print_progress(_done, _total, _last)

    if _progress_mode:
        print()  # newline after progress bar

    # Sort results by IP address
    succeeded.sort(key=lambda x: tuple(int(o) for o in x[0].split(".")))
    failed.sort(key=lambda x: tuple(int(o) for o in x.split(".")) if x.replace(".","").isdigit() else (0,))

    # Save newly failed routers to exclusion list (never in single-target or vendor-filtered mode)
    full_run = not single_target and not only_mikrotik and not only_cisco and not retry_ips
    if full_run and failed:
        for ip in failed:
            excluded[ip] = f"failed {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        save_excluded(excluded)
        logging.info("Excluded %d router(s) from next run.", len(failed))

    # Summary
    print(f"\n{'='*50}")
    print(f"  Completed : {len(succeeded)} backed up, {len(failed)} failed")
    print(f"  Excluded  : {len(excluded)} router(s) skipped this run")
    print(f"  Output dir: {os.path.abspath(BACKUP_DIR)}/mikrotik  |  /cisco")
    print(f"{'='*50}")
    if succeeded:
        print("\n  Successful:")
        print(f"    {'IP':<20s}  {'Vendor':<10s}  {'Hostname':<40s}  {'Version/Platform':<25s}  File")
        print(f"    {'-'*20}  {'-'*10}  {'-'*40}  {'-'*25}  {'-'*30}")
        for ip, hn, ver, path, vnd in succeeded:
            print(f"    {ip:<20s}  {vnd:<10s}  {hn:<40s}  {ver:<25s}  {os.path.basename(path)}")
    if failed:
        print("\n  Failed (excluded from next run):")
        for ip in failed:
            print(f"    {ip}")
    if type_changes:
        print("\n  !! PLATFORM TYPE CHANGES DETECTED !!")
        for ev in type_changes:
            print(f"    {ev['host']}  {ev['hostname']}  {ev['old_type']} -> {ev['new_type']}")
    print()

    # Send email report
    if not single_target:
        send_email(succeeded, failed, excluded, type_changes=type_changes, diff_results=diff_results, debug=debug_email, email_to=cli_email_to, attach_configs=attach_configs)

    # Flush credential cache to disk once (was held in memory during threaded run)
    flush_cred_cache()

    # Prompt to re-add excluded routers (full run only)
    if full_run:
        _removed_fleet = load_removed()
        if _removed_fleet:
            print(f"  Permanently removed from fleet: {len(_removed_fleet)} device(s)")
            print(f"  To restore: delete or edit removed_routers.json")
        excluded = prompt_readd(excluded)


if __name__ == "__main__":
    main()
