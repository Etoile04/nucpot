"""NFM-6213 — scripts/gui-watchdog source-of-truth + corruption-class regression.

On 2026-12-16T13:21Z an SRE census found com.nfm.interval-agent-watchdog (the
gui-domain reviver) dark since the 2026-12-15 reboot: the deployed plist had
been overwritten (2026-12-08 15:57 local) by a 69-byte bare JSON array, and
launchd rejected it at every load attempt, so the reboot-durable re-register
NFM-5885 rested on never happened. Byte-exact reproduction (sha256
a7d402ce...) proves the writer mechanism: a `plutil -extract
ProgramArguments json -o <plist> <plist>` SELF-OVERWRITE — the same vector
class that produced the 122B runner-plist corruption (NFM-5587/5684).

The packaged files in scripts/gui-watchdog/ are byte-parity sources of truth
for the deployed host copies. Every invariant below is behavioral — real bash
against a stubbed launchctl inside a sandboxed $HOME — except the plist shape
assertions, which pin the corruption tripwire (top level must be a dict,
never a bare array):

  1. bash -n syntax on the packaged script
  2. plist: dict top level + Label / ProgramArguments / StartInterval /
     RunAtLoad / Standard{Out,Error}Path — the exact shape launchd needs to
     re-register the agent at next login
  3. a happy tick writes "tick ok kicked=0 failed=0" and never kickstarts
  4. stale monitored logs arm the kick path; DRY_RUN logs the candidate and
     calls NO launchctl kickstart
  5. unregistered labels are skipped entirely (the NFM-5784 churn guard)
  6. the 30-minute per-label cooldown caps repeat kicks (anti-storm)
  7. the >512KB log trim keeps the last 400 lines

Runs against the repo files only — no root, no live host access, no real
launchd invocations.
"""

from __future__ import annotations

import os
import plistlib
import shlex
import subprocess
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "gui-watchdog" / "nfm-interval-agent-watchdog.sh"
PLIST = REPO_ROOT / "scripts" / "gui-watchdog" / "com.nfm.interval-agent-watchdog.plist"

MONITORED_LABELS = [
    "com.nfm.site-monitor",
    "com.nfm.7892-sentinel",
    "com.nfm.3443-poll",
]
STALE_AGE_SECONDS = 4000  # stale for every monitored max_age (900/900/3600)
FRESH_AGE_SECONDS = 10

STUB_LAUNCHCTL = """#!/bin/bash
echo "launchctl $*" >> "$CALLS_LOG"
case "$1" in
  print) exit $STUB_PRINT_RC ;;
  kickstart) exit $STUB_KICK_RC ;;
  *) exit 0 ;;
esac
"""


def _make_launchctl_stub(tmp_path: Path, print_rc: int, kick_rc: int) -> Path:
    """Install a stubbed launchctl that records every invocation."""
    stub_dir = tmp_path / "stub-bin"
    stub_dir.mkdir()
    calls_log = tmp_path / "calls.log"
    calls_log.write_text("")
    stub = stub_dir / "launchctl"
    body = (
        f"CALLS_LOG={shlex.quote(str(calls_log))}\n"
        f"STUB_PRINT_RC={print_rc}\n"
        f"STUB_KICK_RC={kick_rc}\n" + STUB_LAUNCHCTL
    )
    stub.write_text(body)
    stub.chmod(0o755)
    return stub_dir


def _make_sandbox_home(tmp_path: Path, ages_by_label: dict[str, int | None]) -> Path:
    """Build a sandboxed $HOME carrying the monitored agents' logs.

    ages_by_label maps label -> log age in seconds; None means the log file
    is absent (the log-missing branch).
    """
    home = tmp_path / "home"
    logs_dir = home / "Library" / "Logs"
    logs_dir.mkdir(parents=True)
    now = time.time()
    for label in MONITORED_LABELS:
        log_file = logs_dir / f"nfm-{label[len('com.nfm.') :]}.log"
        age = ages_by_label.get(label, FRESH_AGE_SECONDS)
        if age is not None:
            log_file.write_text("")
            os.utime(log_file, (now - age, now - age))
    return home


def _run_reviver(home: Path, stub_dir: Path, dry_run: bool) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["HOME"] = str(home)
    env["PATH"] = f"{stub_dir}:{env.get('PATH', '')}"
    env["BASH_ENV"] = "/dev/null"
    env["NFM_IAW_DRY_RUN"] = "1" if dry_run else "0"
    return subprocess.run(
        ["/bin/bash", str(SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _reviver_log(home: Path) -> str:
    return (home / "Library" / "Logs" / "nfm-interval-agent-watchdog.log").read_text()


def test_script_is_valid_bash() -> None:
    result = subprocess.run(
        ["/bin/bash", "-n", str(SCRIPT)], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr


def test_plist_shape_pins_corruption_tripwire() -> None:
    raw = PLIST.read_bytes()
    assert raw[:1] == b"<", "plist must stay XML — a leading '[' is the corrupt bare-array form"
    with PLIST.open("rb") as handle:
        data = plistlib.load(handle)
    assert isinstance(data, dict), (
        "top level must be a dict — the 12-08 corruption was a bare array"
    )
    assert data["Label"] == "com.nfm.interval-agent-watchdog"
    assert data["ProgramArguments"] == [
        "/bin/bash",
        "/Users/lwj04/bin/nfm-interval-agent-watchdog.sh",
    ]
    assert data["StartInterval"] == 120
    assert data["RunAtLoad"] is True
    log_path = "/Users/lwj04/Library/Logs/nfm-interval-agent-watchdog.log"
    assert data["StandardOutPath"] == log_path
    assert data["StandardErrorPath"] == log_path


def test_happy_tick_writes_ok_line_and_never_kicks(tmp_path: Path) -> None:
    home = _make_sandbox_home(tmp_path, {})
    stub_dir = _make_launchctl_stub(tmp_path, print_rc=0, kick_rc=0)
    result = _run_reviver(home, stub_dir, dry_run=False)
    assert result.returncode == 0, result.stderr
    assert _reviver_log(home).strip().endswith("tick ok kicked=0 failed=0")
    calls = (tmp_path / "calls.log").read_text()
    assert calls.count("launchctl print") == len(MONITORED_LABELS)
    assert "kickstart" not in calls


def test_stale_logs_dry_run_never_kickstarts(tmp_path: Path) -> None:
    home = _make_sandbox_home(tmp_path, {label: STALE_AGE_SECONDS for label in MONITORED_LABELS})
    stub_dir = _make_launchctl_stub(tmp_path, print_rc=0, kick_rc=0)
    result = _run_reviver(home, stub_dir, dry_run=True)
    assert result.returncode == 0, result.stderr
    log_text = _reviver_log(home)
    for label in MONITORED_LABELS:
        assert f"DRY_RUN {label}" in log_text
    assert log_text.strip().endswith("tick ok kicked=0 failed=0")
    assert "kickstart" not in (tmp_path / "calls.log").read_text()


def test_unregistered_labels_are_skipped(tmp_path: Path) -> None:
    home = _make_sandbox_home(tmp_path, {label: STALE_AGE_SECONDS for label in MONITORED_LABELS})
    stub_dir = _make_launchctl_stub(tmp_path, print_rc=1, kick_rc=0)
    result = _run_reviver(home, stub_dir, dry_run=False)
    assert result.returncode == 0, result.stderr
    lines = _reviver_log(home).strip().splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("[") and lines[0].endswith("tick ok kicked=0 failed=0")
    calls = (tmp_path / "calls.log").read_text()
    assert "kickstart" not in calls


def test_cooldown_caps_repeat_kicks(tmp_path: Path) -> None:
    home = _make_sandbox_home(tmp_path, {label: STALE_AGE_SECONDS for label in MONITORED_LABELS})
    stub_dir = _make_launchctl_stub(tmp_path, print_rc=0, kick_rc=0)
    first = _run_reviver(home, stub_dir, dry_run=False)
    assert first.returncode == 0, first.stderr
    assert "kickstarted" in _reviver_log(home)
    calls = (tmp_path / "calls.log").read_text()
    assert calls.count("launchctl kickstart") == len(MONITORED_LABELS)
    state_dir = home / "Library" / "Application Support" / "nfm-interval-agent-watchdog"
    for label in MONITORED_LABELS:
        assert (state_dir / f"{label}.last-kick").exists()

    second = _run_reviver(home, stub_dir, dry_run=False)
    assert second.returncode == 0, second.stderr
    tail = _reviver_log(home).strip().splitlines()[-1]
    assert tail.endswith("tick ok kicked=0 failed=0")
    calls_after = (tmp_path / "calls.log").read_text()
    assert calls_after.count("launchctl kickstart") == len(MONITORED_LABELS)


def test_log_trim_keeps_last_400_lines(tmp_path: Path) -> None:
    home = _make_sandbox_home(tmp_path, {})
    stub_dir = _make_launchctl_stub(tmp_path, print_rc=0, kick_rc=0)
    reviver_log = home / "Library" / "Logs" / "nfm-interval-agent-watchdog.log"
    filler = "".join(f"filler {i:04d} " + "x" * 1000 + "\n" for i in range(600))
    reviver_log.write_text(filler)
    assert reviver_log.stat().st_size > 524288  # over the trim threshold
    result = _run_reviver(home, stub_dir, dry_run=False)
    assert result.returncode == 0, result.stderr
    lines = reviver_log.read_text().splitlines()
    assert len(lines) == 401  # 400 trimmed tail + the fresh ok line
    assert lines[0] == "filler 0200 " + "x" * 1000
    assert lines[-1].endswith("tick ok kicked=0 failed=0")
