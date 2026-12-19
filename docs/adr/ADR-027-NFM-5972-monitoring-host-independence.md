# ADR-027 — Detection and paging must be host-independent (monitoring monoculture remediation)

| Field | Value |
| --- | --- |
| **Status** | ACCEPTED — CTO ruling draft 2026-11-12 (NFM-5972 thread, R1–R6); delivery verified live 2026-11-20 (R1–R4) and 2026-12-04 (R5–R6); finalized by CPO 2026-12-06 per Operator close-out reassignment. Draft carried the working label "ADR-026", which collides with the in-repo ADR-026 (NFM-5950 repo-form, merged 2026-11-17) — final number ADR-027 assigned at materialization. |
| **Date** | 2026-11-12 (draft) / 2026-12-06 (final) |
| **Author** | CTO (ruling draft) · CPO (delivery finalization) · Operator (close-out reassignment 2026-12-06) |
| **Source issues** | NFM-5972 (parent) · NFM-5971 (RCA) · NFM-5973 (R1–R4) · NFM-5974 + NFM-5976 (R5–R6) |

## 1. Context

Three host-down episodes in six days on wenjiedeMac-Studio: 11-07 (~10.4h stale window), 11-11 (two down-events, NFM-5948 episode), 11-12 01:05Z (~12.2h total blindness). The host carried prod (docker compose), edge (cloudflared), and 100% of detection (site-monitor GUI agent, watchdogd system daemon, provider canary, and the Paperclip control plane itself). Any host-level fault removed the service and every alarm simultaneously; the NFM-5876 fail-closed design cannot fire when the sentinel itself is down.

NFM-5971 RCA (closed 11-12, folded 12-04): two-layer failure — (1) kernel watchdog panic 01:04:30Z ("no checkins from watchdogd in 90 seconds"), (2) panic reboot stalled at the FileVault pre-boot screen with zero userspace ~12.2h until manual unlock. Watchdogd's Docker-recovery leg was additionally GUI-session-dependent (`open -a Docker` → RBS-5/launchd-125 headless).

## 2. Decision (R1–R6 as ruled and as delivered)

- **R1 — Off-host prober.** A prober outside the prod host polls `https://nucpot.dpdns.org/api/v1/health` at ≤60s cadence, never on the Mac. **Delivered (NFM-5973):** z203-side prober, 45s design cadence; 31s real detection under sanctioned dark.
- **R2 — Out-of-band paging.** The failure notification must not transit the Mac; a Paperclip comment is NOT a valid page path. **Delivered (NFM-5973):** DOWN page fires via hermes (exit=0) with zero Mac-resident component — proven live 11-20 (stop 21:39:26.640Z → INCIDENT-OPEN → DOWN page 21:41:31Z → RECOVERED 21:44:32Z).
- **R3 — Sustained-dark gating + recovery notice + documented pause switch.** **Delivered (NFM-5973):** incident state machine (6 consecutive fails vs 3-fail threshold), RECOVERED notice, sanctioned dark-window gate (gate held OPEN under fault; risky direction never occurred).
- **R4 — Probe re-homeable via config.** z203 is the first home, not a hardcode — the requirement is "not the Mac". **Delivered (NFM-5973 AC4).**
- **R5 — Headless-safe supervision.** Watchdog/Docker recovery must work on a no-login boot; scope covers the unattended boot path (CTO addendum 11-12 citing the RCA). **Delivered (NFM-5974/5976):** user-domain launchd one-shot revival; R-Δ1 wedge-invariant (launch ≤16s after down-detection, no >120s silence, ticks resume at exact 60s) held in TWO real no-login windows on 12-04 (12:30:40–55Z out-of-window reboot; 13:25:28–44Z in-slot controlled reboot → 23 containers healthy 13:29:36Z).
- **R6 — Power policy for an unattended always-on server.** **Delivered (NFM-5974/5976):** accepted `pmset` state disksleep 0 / sleep 0 / womp 1 / autorestartatconnect 1 / autorestart 0, held through a live controlled reboot.

## 3. Delivery-vs-draft deltas (folded at finalization)

- **D1 — R-Δ3 steps 4–6 UNHELD.** The validation ladder's remaining steps were lifted per the pre-registered rule (unhold `d22ccfc0` 11-29; CTO RULING `99a39497` hold condition) because re-staged §1 passed R-Δ1 twice in real no-login windows on 12-04. Steps 4–6 (apply → in-slot validation → verify/close) were executed inside the 12-04 slot on hardened tip `ee600bd03`.
- **D2 — Power-key platform fact.** `autorestart` × `autorestartatconnect` are mutually exclusive on this build (three operator tests); final state = legacy key 0 + effective key 1. The "both = 1" runbook target is unreachable; folded into `Documents/nfm5976-runbooks/07-D2-2026-11-12T14:44.md` with a do-not-"fix" guard.
- **D3 — Standing probe window retired.** The synthetic-dark standing window retired on first AC2 evidence (11-20, accept-gap verdict `620d330f`: the 4m16s dark recorded as a noted gap vs the ≥5min floor — substance exercised at 2× margin, deviation failed safe). Revival leg parked as NFM-6040.
- **D4 — Bounded residual.** Boot→revival first-tick ~8min and unpinned boot-grace routed to the RE/SRE review lane (`fc44d54f` on 5976) — tracked outside this ADR.

## 4. Residual risk (accepted, explicitly NOT fixed by this ADR)

The Paperclip control plane itself remains single-host. The CTO ruling deferred control-plane host-independence until D2 window A proved the replica lane; that condition is now satisfied (cut-over 11-14/15). A fresh charter card should be raised by the board — do not fold it into NFM-5972.

## 5. Evidence index

- NFM-5973: first-pass AC1/AC3/AC4/AC5 `2aabe211` (11-12); AC2 accept-gap `620d330f` + execution `248d5733` (11-20); health_check 7/7.
- NFM-5974: completion gate 12-04 14:58Z (R-Δ1 ×2, watchdogd v3 60s cadence, pmset re-read, 23 containers, evidence dir `Documents/nfm5976-runbooks/evidence-20261204T130125Z/`, 11 files sha-pinned).
- NFM-5971: RCA 14:10Z 11-12 + 12-04 fold-back (FV dwell ≈1min vs incident 12.2h; power-key mutual exclusion).
- Post-close liveness 12-06: watchdogd gates NOFIRE s1_clean at 08:01–08:02Z; `/api/v1/health` ok, deploy_sha `b553a094`.
