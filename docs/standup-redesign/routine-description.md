# OKR Weekly Standup — Revision 7 (supersedes revisions 1, 2, 3, 4, 5, 6)

> Effective: next scheduled trigger (`0 9 * * 1` Asia/Shanghai, Monday 09:00). Replaces the routine whose first run produced 1 report from 22 agents (NFM-1909).

> **Rev 7 landed 2026-12-07 per carrier [NFM-6153](https://paperclip/NFM/issues/NFM-6153), consequence of the [NFM-6152](https://paperclip/NFM/issues/NFM-6152) adjudication (ADOPT stands; ratification-independent under surviving options 1/2):** **inter-wave holds are platform-scheduled wakes only** — never an in-run background waiter (§ Inter-wave holds — platform-scheduled wakes only). W50 proof: parent rollup run `0b5d9bfc` died `acpx terminal limit` 01:21:48Z post-adopt; recovery run `835b8907` (07:25:30Z) minted wave 2 but its in-run ~07:33Z wave-3 hold died with the run; wave 3 was rescued only by the 08:30Z `issue_children_completed` wake applying break-glass condition 1 ([NFM-6129](https://paperclip/NFM/issues/NFM-6129) comment `d8e70e16`) — ~7 h window loss, structural if repeated. First fire under this revision: W51 Monday 2026-12-14 01:00Z.

> **Rev 6 landed 2026-12-01 per CEO ruling [NFM-6110](https://paperclip/NFM/issues/NFM-6110) ADOPT (2026-12-01), carrier [NFM-6111](https://paperclip/NFM/issues/NFM-6111), two-surface pattern per [NFM-5620](https://paperclip/NFM/issues/NFM-5620):** staged fan-out (3 waves × 5, ≥7-min spacing) + in-sequence post-mint verify gate. Routine-doc revision only — **no engine change** (`retryAt=null` re-arm gap and dead-carrier heartbeat are engine mechanics, sibling carrier [NFM-6112](https://paperclip/NFM/issues/NFM-6112)). First fire under this revision: W50 Monday 2026-12-07 01:00Z.

> **Owner reassigned 2026-09-08 per [NFM-4435](https://paperclip/NFM/issues/NFM-4435) — CEO Lisa chose reassign (path b) over a second repair attempt (path a, NFM-3935) after the Strategy Director exhibited 2 distinct failure modes across recent weekly fires. CSO (Creative Director, `4319d71b-…`) now owns the routine and executes the 8-step staged fan-out on the assigned run. W38 (2026-09-14) is the first scheduled fire under the new owner.**
This routine creates a standup issue per ISO week (Mon–Sun) and **fans out** to all 15 reporters via a per-reporter child issue, **minted in 3 staged waves of 5 with ≥7-minute inter-wave spacing** (rev 7). The parent issue is no longer a single assignment to one agent; it is the synthesised surface that the assignee (CSO / Creative Director) reads to roll up the 15 individual reports.

## Manual fan-out runbook — BREAK-GLASS ONLY (W44 onward)

**CTO ruling 2026-10-19 ([NFM-5614](https://paperclip/NFM/issues/NFM-5614), KR-WF-5 escalation):** from Week 44 (Monday 2026-10-26) onward, executing the fan-out procedure below **manually, out-of-band, as remediation for a failed or degraded routine fire** is BREAK-GLASS ONLY. The scheduled routine itself is unchanged: the Monday 09:00 trigger fires, the routine owner executes steps 1–8 on the assigned run, exactly as before.

**Primary recovery path for transient flaps is the engine retry, not a manual re-run.** Evidence: 6 consecutive clean cycles W38→W43; every `acpx_turn_failed` death in the W43 Monday window (5/5) self-recovered via the engine's `transient_failure` scheduled retry within ~1–8 minutes with zero content loss. A dead or flapping fire is NOT a signal to re-execute the fan-out by hand.

- **Detection layer:** SRE standing Mon-window pattern-watch [NFM-5619](https://paperclip/NFM/issues/NFM-5619) — weekly 01:00–02:00Z `acpx_turn_failed` sweep, signature classification (credential-plane vs egress/proxy vs other), escalation on signature shift, retry exhaustion, or window spread.
- **Break-glass conditions — reactivate the manual procedure IMMEDIATELY if either occurs:**
  1. **Retry exhaustion** — a routine fire's engine retries are exhausted without a complete fan-out (missing parent issue, or fewer children than the roster).
  2. **Content loss** — any partial or lost artifact: missing children, absent roster-snapshot comment, or corrupt parent title/description.
- **When glass is broken:** execute steps 1–8 below manually, **following the staged wave table** (§ Staged fan-out wave table) — a manual all-15-at-once mint recreates the exact Monday burst this revision retires, and manual inter-wave spacing follows the same platform-wake rule (§ Inter-wave holds — platform-scheduled wakes only). The duplicate-suppression check — verify by `parentId` that zero children exist before creating any — is mandatory. Record the break-glass invocation on the parent issue and in the NFM-5619 thread.
- **Until then: do not manually re-run, duplicate, or "help along" the fan-out on a mere flap.** Wait for the engine retry.

## Week numbering

- **Scheme: ISO 8601.** Week 1 = the week containing the year's first Thursday. Weeks run Monday → Sunday.
- **Compute:** `datetime.date(monday).isocalendar()` → `(iso_year, iso_week, 1)`.
- **Verification:** the 2026-07-20 → 2026-07-26 window (NFM-1909) is ISO Week 30, **not** Week 31. The first run labelled it Week 31 because the scheme was unspecified.

## Staged fan-out wave table (rev 7 — binding)

**Disposition authority: CEO ruling [NFM-6110](https://paperclip/NFM/issues/NFM-6110) ADOPT (2026-12-01).** The trigger fires Monday 09:00 Asia/Shanghai (01:00Z); parent setup (steps 1–3) runs first, then child minting is staged:

| Wave | Mint at (UTC) | Reporters (5) |
|---|---|---|
| 1 | `01:01Z` | Lisa (CEO), CTO, CPO, NDE, LSE |
| 2 | `01:08Z` | SA, WF, SRE, RE, CR |
| 3 | `01:15Z` | E2E-QA, UXD, RL, Novak, Petrov |

- **Inter-wave spacing ≥7 min** — ≈5× the observed 60–90 s fail→succeed recovery window (CTO disposition [NFM-5614](https://paperclip/NFM/issues/NFM-5614) `d1d1a630`). Waves are separated by **platform-scheduled wakes** (rev 7, § Inter-wave holds): a wave's run mints its 5 children, arms the next wave's wake, and ends its wave work — it never sleeps in-run for the next wave. Monitor fire is `nextCheckAt`-or-later (server poll), so actual mint times may lag the table by the poll interval; spacing only grows. Peak concurrency stays 5 sessions (−67% burst amplitude vs all-15-at-once).
- Wave-1 mints no earlier than `01:01Z` (1 min after the 01:00Z fire) so parent setup completes first.
- All mints complete by ~`01:16Z` plus monitor poll lag (a few minutes at most), before the reporting window opens (09:30 Shanghai). Worst-case filing start +14 min (or +poll lag) for wave-3 reporters; zero coverage change; Friday synthesis and the 02:35Z watch sweep are unaffected.
- Wave-to-agent mapping: see the Responder Roster below, where each reporter carries a `(wave N)` annotation.

## Inter-wave holds — platform-scheduled wakes only (rev 7 — binding)

**Rule:** any inter-wave hold, re-arm, or follow-up mint between stagger waves MUST be a platform-scheduled mechanism. NEVER an in-run background waiter/sleep armed inside the parent run. **Rule of thumb: if the run exits, the promise must survive.**

**Allowed mechanisms:**

1. **Issue monitor on the weekly parent (planned path).** After minting wave N's 5 children, PATCH the parent with `executionPolicy.monitor.nextCheckAt` = the next wave's mint time (+ `kind`/`serviceName`/`externalRef`/`timeoutAt`/`maxAttempts` per the platform monitor contract) and confirm the echoed `monitorNextCheckAt` is non-null. Monitor eligibility requires the parent to be agent-assigned (`assigneeAgentId` set, no user assignee) and `in_progress` — PATCH it to `in_progress` first if it is not. The server re-wakes the assignee (`issue_monitor_due`) at/after that time; that wake mints wave N+1.
2. **Disposition wake (fallback/accident path).** `issue_children_completed` fires when all current children reach a terminal state. This is what rescued W50 wave 3 — but it is filing-latency-dependent and must not be the planned inter-wave timer.

**Banned:** any `sleep`, waiter, or background timer armed inside the run for the next wave, regardless of duration. An in-run hold is a promise the run makes to itself; the run's death cancels it silently (W50 runs `0b5d9bfc` → `835b8907`, [NFM-6153](https://paperclip/NFM/issues/NFM-6153)).

**Wave discipline (double-mint guard):** each wave wake mints **exactly its own wave's 5 roles** per the roster's `(wave N)` annotations — it never "tops up to 15" mid-sequence. Top-up is the verify gate's job, after wave 3 only.

**Verify-gate coupling (unchanged from rev 6):** the post-mint verify gate still runs **in-sequence immediately after the wave-3 mint batch returns**, in whichever run mints wave 3 — never on a wall-clock check.

**Break-glass parity:** manual break-glass execution (§ Manual fan-out runbook) follows the same platform-wake rule for inter-wave spacing.

## When the routine fires

The routine assignee (CSO / Creative Director) executes the following 8 steps on the assigned run:

1. Compute the ISO week for today:
   - `mon = today - timedelta(days=today.weekday())`
   - `iso_year, iso_week, _ = mon.isocalendar()`
   - `sun = mon + timedelta(days=6)`
2. Fill the **parent issue title**: `OKR Weekly Standup — Week {iso_week} ({mon} → {sun})`.
3. Fill the **parent issue description** with the Filled Template below.
4. **Staged mint (rev 7):** for each wave in the wave table above, create that wave's 5 child issues at/after its wall-clock time, then **arm the next wave's platform-scheduled wake** (§ Inter-wave holds — monitor on the parent at the next wave time) and end the wave's work — never sleep in-run until the next wave. The wave-3 wake mints wave 3 and proceeds directly to step 5 in the same run. Each child issue:
   - title: `[Standup Week {iso_week}] {Name} — {Department}`
   - description: the Per-Responder Template below
   - `assigneeAgentId` = the reporter's agent ID (this is the per-agent wake)
   - `priority` = `medium`
   - `parentId` = parent issue id
5. **Post-mint verify gate — IN-SEQUENCE, immediately after the wave-3 mint batch returns** (never on a wall-clock ~01:16Z check; see § Post-mint verify gate below): census the children by `parentId`; on a gap, top-up mint the missing roles and re-verify; post the one-line census on the weekly parent.
6. Post one parent-issue comment with the canonical roster snapshot (all 15 child issue IDs + expected reporter names), ending with the verify-gate census line. This is the audit trail.
7. Wednesday 14:00 Asia/Shanghai: post a reminder comment on the parent, tagging reporters whose child issue status is not yet `in_progress` / `in_review` / `done`.
8. Friday 17:00 Asia/Shanghai: synthesise and close out per §6.

## Post-mint verify gate (rev 7 — binding, in-sequence)

**Binding implementation directive (CEO ruling [NFM-6110](https://paperclip/NFM/issues/NFM-6110) ADOPT, 2026-12-01):** the gate MUST run **in-sequence after the wave-3 mint batch returns** — NOT on a wall-clock ~`01:16Z` check. A stalled wave-3 would otherwise race the top-up and double-mint roles; title dedupe does not cover that class (adopting the advisory implementation note, [NFM-6110](https://paperclip/NFM/issues/NFM-6110) comment `830ceb23`).

Procedure:

1. Census the children of the weekly parent: `lookup_issues(parent_id=<parent-issue-id>)` must show 15. Use the lookup helper (`scripts/paperclip_issue_lookup.py`) — a bare `GET /api/issues/...` can return an error object that a naive `len()` misreads as "zero issues" ([NFM-2036](https://paperclip/NFM/issues/NFM-2036)).
2. If fewer than 15: **top-up mint the missing roles** (same child template, same `parentId`, same `assigneeAgentId` map), then re-run the census.
3. Post the one-line census on the weekly parent, e.g. `Verify gate: 15/15 children present` or `Verify gate: gap {roles} → top-up minted → re-verified 15/15`. This makes the W48 class structurally impossible (mid-loop death → 10/15 minted, never noticed — [NFM-6050](https://paperclip/NFM/issues/NFM-6050)) and shrinks the blast radius of any mid-loop death to at most one wave.

**Side benefit:** the routine's own retry story improves — a death during wave 2 leaves 10 minted children + a verifiable gap, instead of an all-or-nothing loop.

**Out of scope (guard):** the `retryAt=null` re-arm gap and the 24.3 h dead-carrier heartbeat are engine mechanics documented across watch cycles 4–7 — explicitly **not** part of this revision; sibling carrier [NFM-6112](https://paperclip/NFM/issues/NFM-6112) (CTO). No engine changes under this card.

## Reporting window

- Window opens: Monday 09:30 Asia/Shanghai.
- Window closes: Friday 17:00 Asia/Shanghai.
- Synthesis + parent disposition: Friday 17:00–17:30.
- Hard stop: Saturday 00:00 — post the synthesis regardless of coverage.

## Responder roster (15)

Selected from the 23-agent roster. Excludes 8 with no defined OKR scope or that own the routine itself. **W38 fan-out produces 15 child issues (not 16) — CSO moved from Tier 1 reporter into the Excluded roster as the new routine owner.** `(wave N)` = mint wave under rev 7.

### Tier 1 — Department heads (3)
- CEO: `0cdd447e-af66-4edf-9ab1-3fc13666fdff` (Lisa) `(wave 1)`
- CTO: `3a0e0b92-5e86-4cd4-99fb-e84db376d5a2` `(wave 1)`
- CPO: `7095567e-b1ff-4bba-a1ea-99263fbd48a4` `(wave 1)`

### Tier 2 — Functional specialists (9)
- Research Director (Nuclear): `fe09f6ec-1998-46a0-96af-f0b26e79abdf` `(wave 1)`
- Lead Engineer (LSE): `98fc3168-be45-4673-808e-22238b366352` `(wave 1)`
- Skills Architect (SA): `07090cce-93ea-484d-b032-5f6bb98d8996` `(wave 2)`
- Workflow Designer (WF): `6fbeddcd-177b-49a5-8b35-9a7b10d09248` `(wave 2)`
- SRE Monitor: `2ee2415b-e43e-4806-888f-c231e60facaf` `(wave 2)`
- Release Engineer (RE): `32cfff52-c625-4734-9206-e191ff7f5fc6` `(wave 2)`
- Code Reviewer (CR): `aed30220-8c92-4106-ae33-c11b4d15b5f5` `(wave 2)`
- E2E QA Tester: `b1c4ddfb-9270-46e9-8072-ef3c01eab129` `(wave 3)`
- UXDesigner (UXD): `89823413-84e8-47fb-9748-da8fa3c26592` `(wave 3)`

### Tier 3 — Research specialists (3)
- Research Lead (RL): `d258630f-75ee-45b1-8d6a-e7ded7343ab3` `(wave 3)`
- Dr. Ingrid Novak (Optimization): `70e02e50-19ed-47ea-88a2-6078ad856815` `(wave 3)`
- Dr. Alexander Petrov (ML): `2d421ed2-f0ae-49da-a79a-f2959c95fb25` `(wave 3)`

### Excluded (8)
- CSO `4319d71b-…` (Creative Director) — owns the routine (reassigned from Strategy Director 2026-09-08 per [NFM-4435](https://paperclip/NFM/issues/NFM-4435))
- Strategy Director `46be9587-…` — prior owner (NFM-4435 reassigned 2026-09-08)
- Quality Auditor `1631eb61-…` — separate quality loop
- Wiki Maintainer `671c3578-…` — wiki is a service
- Lili `87aa9946-…` — advisory only
- Memory Test Agent `18cfdfee-…` — test fixture
- 本体专家 `e54b5059-…` — no OKR scope
- Cindy `d8a77ff8-…` — no OKR scope

Target participation: ≥80% (≥12 of 15) by Friday 17:00.

## Filled template (parent issue body)

```markdown
## OKR Weekly Standup — Week {iso_week} (ISO {iso_year})

> Reporting window: {mon} 09:30 → {fri_date} 17:00 (Asia/Shanghai)
> Generated: {generation_timestamp} by routine `ef3be54d-…` (doc revision 7; staged 3-wave fan-out with platform-wake inter-wave holds, per CEO ruling NFM-6110 + carrier NFM-6153)
> Numbering scheme: ISO 8601 (Mon–Sun, week 1 = week containing first Thursday)
> Compute: `datetime.date(mon).isocalendar()` → `(iso_year, iso_week, 1)`

### Roster (15 reporters expected)

- [ ] **Lisa** (CEO)
- [ ] **CTO**
- [ ] **CPO**
- [ ] **Nuclear Domain Expert** (Research Director)
- [ ] **Lead Engineer** (LSE)
- [ ] **Skills Architect**
- [ ] **Workflow Designer**
- [ ] **SRE Monitor**
- [ ] **Release Engineer**
- [ ] **Code Reviewer**
- [ ] **E2E QA Tester**
- [ ] **UXDesigner**
- [ ] **Research Lead**
- [ ] **Dr. Ingrid Novak** (Optimization)
- [ ] **Dr. Alexander Petrov** (ML)

Each reporter's individual filing task is in a child issue assigned to them.
```

## Per-responder template (also the child issue body)

```markdown
## {Name} — Standup Week {iso_week}

### OKR Progress
- **KR-{ROLE}-{NUMBER}**: {current_value} / {target} — {{🟢 Green | 🟡 Yellow | 🔴 Red}}
- …repeat per active KR

### Completed This Week
- [NFM-XXX](https://paperclip/NFM/issues/NFM-XXX) — {one-line summary}
- …repeat

### Planned Next Week
- {key items}

### Blockers
- {if any}
```

## Hollow-filing gate (NFM-2454 — detected on Week 32)

A child issue whose description is **≤ 1000 characters** is a **hollow filing**: the assignee
checked out and closed `done` without filling the template. The per-responder template body
itself is ~290 chars; a real filing is always >3.8k chars after substitution.

**Before counting a child as "filed" in the close-out, apply this mechanical check:**

1. `GET /api/companies/{cid}/issues/{childId}` — read the `description` field.
2. If `len(description) <= 1000` → the child is **hollow**. It does NOT count as filed.
3. List hollow children by identifier in the synthesis comment under a new `### Hollow filings` section.

This gate prevents the board from reading "15/16 done" when the real number is 6/16. It was
empirically validated on Week 32: 9 of 16 children were `done` with 292–310 char descriptions.

## Close-out (Fri 17:00, owner: CSO)

- **Apply the hollow-filing gate** (above) to every child before counting.
- Roll all 15 child-issue reports into one synthesis comment on the parent.
- Set parent status (counts use **filed** = substantive filings only, not raw `done` count):
  - **≥12 of 15 filed** → `done` (target met)
  - **8–11 filed** → `in_review` with per-reporter gap list and CEO/CSO mention
  - **<8 filed** → `blocked` with full gap list and explicit `@CEO` mention
- **Hard stop: Saturday 00:00.** Post the synthesis and final disposition regardless of coverage. Never let the issue rot past Friday.

## Synthesis comment format

```markdown
## Cycle {iso_week} synthesis — {filed}/{expected} ({pct}%)

### Coverage
- ✅ Filed: {names}
- ❌ Missing: {names}

### Hollow filings (closed `done` but template unmodified — do NOT count as filed)
- {child identifier} — {reporter name} ({len(description)} chars)

### Cross-cutting themes
- {themes extracted from filed reports}

### Escalations
- {blockers / red KRs that need CEO/CSO attention}
```

---

> **Repo-copy provenance:** synced to routine-body doc revision 7 on 2026-12-07 per [NFM-6153](https://paperclip/NFM/issues/NFM-6153) (platform-wake inter-wave holds, consequence of the [NFM-6152](https://paperclip/NFM/issues/NFM-6152) adjudication). The live description of routine `ef3be54d-b43c-4b3b-a0cb-0b79a755fb27` is canonical; this repo copy is byte-identical to it except this footer (prior drift at revision 3, landed in #477, was reconciled by the rev-5 sync of 2026-10-19). Any future routine-body revision should re-sync this file or replace it with a superseded pointer.
