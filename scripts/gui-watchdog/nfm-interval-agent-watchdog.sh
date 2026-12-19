#!/usr/bin/env bash
# nfm-interval-agent-watchdog.sh — gui-domain interval-agent reviver.
# Re-provisioned durably by NFM-5885 (2026-11-07); original 10-07 version was
# removed 10-28 per the NFM-5784 ruling (comment 35206d90, close-out 2c19a7aa).
#
# Contract (consumer: ROOT system watchdog com.nfm.watchdogd, section 2 of
# /usr/local/lib/nfm-watchdog/nfm-system-watchdogd.sh): that watchdog reads
# ~/Library/Logs/nfm-interval-agent-watchdog.log every 60s and kickstarts
# gui/501/com.nfm.interval-agent-watchdog when the log is MISSING or >360s
# stale (WATCHDOG_STALE). This service must therefore stay REGISTERED and
# keep its log fresh; it re-kicks registered gui-domain StartInterval agents
# whose own logs have gone stale.
#
# Design deltas vs the removed 10-07 version (lessons encoded):
#   - Fire-and-exit (plist StartInterval=120), NOT a KeepAlive never-exit
#     loop: on 10-27 the long-lived loop wedged mid-iteration invisibly
#     (NFM-5784). launchd re-fire + the system watchdog's log-staleness
#     kickstart covers death of this service.
#   - Registration-gated: a label is kickstarted ONLY if it is currently
#     registered in gui/501. com.nfm.5267-eval-sampler is a retired
#     fire-once boot label (unregistered; "sampler complete — retiring") —
#     kickstarting it was the exact churn class (13,656 failed kickstarts)
#     that got the 10-07 reviver removed. It is deliberately not in the
#     monitored set; do not re-add it unless it becomes a recurring cadence.
#   - Cooldown-capped: at most one kickstart per label per 30 min, state in
#     Application Support (no kickstart storms against a broken agent).
#   - Boot-durable: the plist lives in ~/Library/LaunchAgents/ (NFM-5745
#     lesson — ad-hoc bootstrap alone is not reboot-durable).
#
# Monitored set (label:max_age:log):
#   site-monitor   900s  ~/Library/Logs/nfm-site-monitor.log   (its own
#     documented dead-line: verdict line every 300s, >15min = blind)
#   7892-sentinel  900s  ~/Library/Logs/nfm-7892-sentinel.log  (300s cadence)
#   3443-poll     3600s  ~/Library/Logs/nfm-3443-poll.log     (1200s cadence)

set -uo pipefail

GUI_UID=501
LOG="$HOME/Library/Logs/nfm-interval-agent-watchdog.log"
STATE_DIR="$HOME/Library/Application Support/nfm-interval-agent-watchdog"
KICK_COOLDOWN=1800        # at most one kickstart per label per 30 min
DRY_RUN="${NFM_IAW_DRY_RUN:-0}"

AGENTS=(
  "com.nfm.site-monitor:900:$HOME/Library/Logs/nfm-site-monitor.log"
  "com.nfm.7892-sentinel:900:$HOME/Library/Logs/nfm-7892-sentinel.log"
  "com.nfm.3443-poll:3600:$HOME/Library/Logs/nfm-3443-poll.log"
)

ts() { date -u +"%Y-%m-%dT%H:%M:%SZ"; }

# stat dialect probe: GNU accepts `-c` (linux CI, batch1-ci ubuntu-latest);
# BSD lacks `-c` (macOS host). GNU `-f` does NOT error — it prints a full
# filesystem report and exits 0, so a `||` fallback chain cannot work.
if stat -c %s / >/dev/null 2>&1; then
  ST_SIZE=(-c %s); ST_MTIME=(-c %Y)
else
  ST_SIZE=(-f %z); ST_MTIME=(-f %m)
fi

mkdir -p "$STATE_DIR" "$HOME/Library/Logs" || exit 0
touch "$LOG" || exit 0

# Trim log beyond ~512KB (keep last 400 lines).
if (( $(stat "${ST_SIZE[@]}" "$LOG") > 524288 )); then
  tail -n 400 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
fi

kicked=0; failed=0
for entry in "${AGENTS[@]}"; do
  label="${entry%%:*}"; rest="${entry#*:}"
  max_age="${rest%%:*}"; log_path="${rest#*:}"
  state_file="$STATE_DIR/$label.last-kick"

  # Registration gate: never touch unregistered/retired labels (NFM-5784).
  if ! launchctl print "gui/$GUI_UID/$label" >/dev/null 2>&1; then
    continue
  fi

  age=-1
  [[ -f "$log_path" ]] && age=$(( $(date +%s) - $(stat "${ST_MTIME[@]}" "$log_path") ))
  if (( age < 0 || age > max_age )); then
    now=$(date +%s)
    last=0
    [[ -f "$state_file" ]] && last=$(cat "$state_file" 2>/dev/null || echo 0)
    if (( now - last > KICK_COOLDOWN )); then
      if [[ "$DRY_RUN" == "1" ]]; then
        echo "[$(ts)] DRY_RUN $label log ${age}s — would kickstart" >> "$LOG"
        continue
      fi
      echo "$now" > "$state_file"
      if launchctl kickstart -k "gui/$GUI_UID/$label" >> "$LOG" 2>&1; then
        echo "[$(ts)] $label log ${age}s (> ${max_age}s) — kickstarted" >> "$LOG"
        kicked=$((kicked+1))
      else
        echo "[$(ts)] $label log ${age}s — kickstart FAILED" >> "$LOG"
        failed=$((failed+1))
      fi
    fi
  fi
done

echo "[$(ts)] tick ok kicked=$kicked failed=$failed" >> "$LOG"
exit 0
