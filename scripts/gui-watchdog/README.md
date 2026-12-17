# scripts/gui-watchdog/ — gui-domain interval-agent reviver source of truth

Carries the gui-domain reviver `com.nfm.interval-agent-watchdog`
(NFM-5885, 2026-11-07): a fire-and-exit launchd agent that re-kicks
registered gui-domain interval agents (site-monitor, 7892-sentinel,
3443-poll) whose own logs have gone stale, keeping the reviver's log fresh
for the system watchdog's section-2 liveness check.

> This directory did not exist in-repo before NFM-6213: the live reviver
> previously existed only on the host (the residual NFM-5885 flagged and left
> un-chartered). As of this branch, **this directory is the source of truth**;
> host paths are deployed copies (byte-parity rule below). Chartering was
> forced by the 2026-12-16 corruption episode — a repo copy would have made
> the corrupt deployed plist a one-command detection instead of a 22.8h blind
> window.

## Files

| File | Host deploy path | Role |
|---|---|---|
| `nfm-interval-agent-watchdog.sh` | `/Users/lwj04/bin/nfm-interval-agent-watchdog.sh` | the reviver: every 120s, kickstart registered monitored agents whose logs exceed their max age, 30-min per-label cooldown |
| `com.nfm.interval-agent-watchdog.plist` | `/Users/lwj04/Library/LaunchAgents/com.nfm.interval-agent-watchdog.plist` | launchd job definition: `StartInterval 120`, `RunAtLoad`, fire-and-exit (NO KeepAlive — the NFM-5784 wedge lesson), Std{Out,Err} → the reviver log |

Runtime state (NOT in-repo):

| Path | Purpose |
|---|---|
| `~/Library/Logs/nfm-interval-agent-watchdog.log` | one `tick ok kicked=N failed=N` line per 120s tick; liveness signal for watchdogd section 2; self-trims beyond 512KB to the last 400 lines |
| `~/Library/Application Support/nfm-interval-agent-watchdog/<label>.last-kick` | epoch stamp per label backing the 30-min kick cooldown (anti-storm) |

## Contract

Consumer: the ROOT system watchdog `com.nfm.watchdogd`, section 2 of
`scripts/system-watchdog/nfm-system-watchdogd.sh` — it reads the reviver log
every 60s and kickstarts `gui/501/com.nfm.interval-agent-watchdog` when the
log is MISSING or >360s stale. This service must therefore stay REGISTERED
and keep its log fresh; boot durability rests entirely on the plist sitting
in `~/Library/LaunchAgents/` so launchd re-registers it at next login.

Monitored set (label:max_age:log) — add/remove here and in the repo copy
together (byte parity):

- `com.nfm.site-monitor` 900s — `~/Library/Logs/nfm-site-monitor.log`
- `com.nfm.7892-sentinel` 900s — `~/Library/Logs/nfm-7892-sentinel.log`
- `com.nfm.3443-poll` 3600s — `~/Library/Logs/nfm-3443-poll.log`

Registration-gated: a label is kickstarted ONLY if currently registered in
gui/501 (`launchctl print` must succeed). The retired fire-once boot label
`com.nfm.5267-eval-sampler` is deliberately absent — kickstarting
unregistered labels was the exact churn class (13,656 failed kickstarts)
that got the 10-07 reviver removed (NFM-5784). Cooldown-capped: at most one
kickstart per label per 30 minutes. `NFM_IAW_DRY_RUN=1` logs kick candidates
without invoking launchctl.

## Byte-parity host-apply (NFM-5666 pattern)

An in-place `cp` can race a launchd fire; install via temp + `mv`, then
verify parity (repo sha == deployed sha):

```bash
SHA=<merged-commit-sha>
git show "$SHA:scripts/gui-watchdog/nfm-interval-agent-watchdog.sh" > /tmp/nfm-interval-agent-watchdog.sh.new
mv /tmp/nfm-interval-agent-watchdog.sh.new /Users/lwj04/bin/nfm-interval-agent-watchdog.sh
chmod 755 /Users/lwj04/bin/nfm-interval-agent-watchdog.sh
git show "$SHA:scripts/gui-watchdog/com.nfm.interval-agent-watchdog.plist" > /tmp/com.nfm.interval-agent-watchdog.plist.new
mv /tmp/com.nfm.interval-agent-watchdog.plist.new /Users/lwj04/Library/LaunchAgents/com.nfm.interval-agent-watchdog.plist
chmod 644 /Users/lwj04/Library/LaunchAgents/com.nfm.interval-agent-watchdog.plist
# parity proof
git show "$SHA:scripts/gui-watchdog/nfm-interval-agent-watchdog.sh" | diff - /Users/lwj04/bin/nfm-interval-agent-watchdog.sh && echo parity-ok
git show "$SHA:scripts/gui-watchdog/com.nfm.interval-agent-watchdog.plist" | diff - /Users/lwj04/Library/LaunchAgents/com.nfm.interval-agent-watchdog.plist && echo parity-ok
```

Plist changes need a re-register to take effect (user domain — no sudo):

```bash
launchctl bootout gui/501/com.nfm.interval-agent-watchdog 2>/dev/null
launchctl bootstrap gui/501 /Users/lwj04/Library/LaunchAgents/com.nfm.interval-agent-watchdog.plist
```

## Health verification

```bash
plutil -lint /Users/lwj04/Library/LaunchAgents/com.nfm.interval-agent-watchdog.plist   # OK
head -c 1 /Users/lwj04/Library/LaunchAgents/com.nfm.interval-agent-watchdog.plist      # '<' = healthy XML; '[' = corrupt bare array
launchctl print gui/501/com.nfm.interval-agent-watchdog | grep -E 'state|runs|last exit'
tail -2 ~/Library/Logs/nfm-interval-agent-watchdog.log                                 # tick ok ≤ ~150s fresh
grep 'gui watchdog log missing' /var/log/nfm-watchdogd.log | tail -1                   # absence = good
```

## The 2026-12-16 corruption episode (NFM-6213) — vector record

The reviver went dark at the 2026-12-15 21:36 local reboot
(2026-12-15T13:36Z): the deployed plist had been overwritten 2026-12-08
15:57 local by a 69-byte bare JSON array
(`sha256 a7d402ce2f6d99b53253d7e4617ca9b8d7c76364b42c211e49690c701e172303`,
corrupt bytes archived on-host as `com.nfm.interval-agent-watchdog.plist.corrupt-20261216`),
which launchd rejected at every load attempt (`Could not find service ... in
domain for user gui: 501`, one pair per 60s watchdogd tick, 12-15T14:40Z →
12-16T13:29:42Z, ~1,365 line-pairs). The agent itself kept running from its
pre-12-08 in-memory registration — state-dir kick stamps on 12-11/12-14
prove it — until the reboot unloaded it.

Writer mechanism PROVEN byte-exact: applying
`plutil -extract ProgramArguments json -o <plist> <plist>` to the repaired
plist reproduces the corrupt file's sha256 exactly. That is a
SELF-OVERWRITING plutil extract — the `-o` pointed at the source file
itself, emitting just the extracted key as JSON
(`["\/bin\/bash","\/Users\/lwj04\/bin\/nfm-interval-agent-watchdog.sh"]`).
Same vector class as the 122B runner-plist corruption (NFM-5587/5684:
`plutil -extract EnvironmentVariables json -o <plist> <plist>`). No repo or
host script contains any `plutil -extract` usage (audited 2026-12-16), so
the writer was an ad-hoc inspection command; the unified-log window for the
write second has rotated, so the actor is not attributable. Same
[UNKNOWN-WRITER] posture as NFM-5684: if the class recurs, escalate to
host-wide plutil-usage audit / ESF-based watcher (CTO territory).

**Binding rule: never point a plutil `-o` at its own input file.** Extract
to stdout (`-o -`) or a temp path. Inspection one-liners against deployed
plists are the known writer of this corruption class.

Repair (2026-12-16T13:30Z, SRE, NFM-5885 recipe): correct plist written via
temp+mv, `plutil -lint` OK, `launchctl bootstrap gui/501` OK (RunAtLoad
fired, first `tick ok` 13:30:35Z), watchdogd 501-error pairs ceased (last
13:29:42Z). This directory's packaged plist is byte-parity with the
repaired live file (`sha256 25fb8846600b76d164b244e10f290fcdef6b4c1c061661559947b2d20f1bacc4`).

## Tests

`scripts/tests/test_gui_watchdog_source.py` — bash -n syntax; the plist
shape tripwire (dict top level, Label, exact ProgramArguments,
StartInterval 120, RunAtLoad, Std paths — the shape launchd needs to
re-register at login); behavioral reviver runs (real bash + stubbed
launchctl + sandboxed $HOME): happy tick never kicks, stale logs arm the
kick path with DRY_RUN invoking no kickstart, unregistered labels skipped
(NFM-5784 guard), the 30-min cooldown caps repeat kicks, and the 512KB log
trim keeps the last 400 lines.

## Constraints

- Host is production: the reviver's only actions are registration-gated
  `launchctl kickstart -k gui/501/<label>` calls with a 30-min cooldown.
- Fire-and-exit: NEVER add KeepAlive or a never-exit loop (NFM-5784 wedge).
- `com.nfm.5267-eval-sampler` must never re-enter the monitored set while it
  stays unregistered (NFM-5784).
