# NFM-6151 — NDE close-out CALPHAD cross-check of the TOP-3 predicted phases (+ U88.2 adjudication) — 2026-12-07

Carrier: [NFM-6151](/NFM/issues/NFM-6151), prereg element 6 close-out item
assigned to NDE (approval marker `f9f3c4ef`: "I run this at close-out").
Adjudicates the PhaseClassifier **v2.0** "H" (hexagonal) phase predictions on
the run's TOP-3 picks and the U88.2Mo8.4Ti0.6V2.8 flagged observation against
**CALPHAD equilibrium**. Companion to the run results doc
(`2026-12-07-nfm6151-first-promotion-track-gated-confirmatory-run.md`,
commit `8d7ad1bb3`); the run's acceptance scorecard is unchanged by this
cross-check — see §Verdict summary.

## Method

Binary-dominance screening: no assessed multicomponent U-containing TDB
exists in the open set, so each composition is evaluated in the U-X binary
projection(s) of its dominant solute(s). The dominant U-X interaction carries
the phase-field verdict; the approximation is documented, not hidden.

- Engine: pycalphad 0.12.0 (Python 3.14), point equilibrium, 1 atm.
- Scan grid: 300–1150 K at 25 K (+ the surrogate's own T_stable point).
- Hexagonal detection: `HCP_A3` (hcp terminal solution) and `UZR2_DELTA`
  (hexagonal δ-UZr₂) are the hexagonal phases in these assessments;
  `MOU2_C11B` is C11b (tetragonal); `TIU2` is a 1:2 intermetallic whose
  structure the TDB does not annotate (reported, not classified).
  `BCC_A2` = γ-U solid solution · `ORTHORHOMBIC_A20` = α-U ·
  `TETRAGONAL_U` = β-U.
- Class mapping used for v2.0: `{"H": 0, "M": 1}` per
  `apps/api/src/nfm_db/ml/data_pipeline.py:148` (independently verified —
  the harness's mapping is correct).

### Database provenance (vendored at `databases/calphad/sgte-binary/`, sha256 recorded)

| File | System | Assessment (filename-encoded) | sha256 (first 12) |
|------|--------|-------------------------------|-------------------|
| `MoU-10Zha.tdb` | U-Mo | 10Zha | `dd7e1234616d` |
| `UZr-25Wil.tdb` | U-Zr | 25Wil | `82222cb1e306` |
| `NbU-08Liu.tdb` | U-Nb | 08Liu | `5357c3b05f77` |
| `UV-11Ber.tdb`  | U-V  | 11Ber | `282ca0ed79da` |
| `TiU-21Mo.tdb`  | U-Ti | 21Mo  | `0468f8a21aea` |

Retrieved from the open SGTE-binary mirror
(`odinzen/hephaestus-mqmqa-public`, `web/orchid/sgte-binary/`, `main`,
2026-12-07); assessments are identified by the mirror's
system-year-firstauthor filename convention — treat as the citation key.
No U-Cr assessment is present in the mirror (the HEA pick's 3.6 at.% Cr is
outside assessed coverage — documented gap).

## Results

Equilibrium assemblage **at the surrogate's own T_stable point** (γ = `BCC_A2`):

| Composition (dominant projection) | v2.0 label | Equilibrium at claimed T_stable | γ single-phase limit (scan res. 25 K) | Hexagonal phase in 300–1150 K |
|---|---|---|---|---|
| max ρ_U: U-4.41Mo | **H @ 0.997** | α 82.2% + γ 17.8% (two-phase) | ≥ 1025 K (752 °C) | **none** |
| max T_stable: U-18.3Zr | **H @ 0.795** | α 67.8% + γ 32.3% (two-phase) | ≥ 975 K (702 °C) | **δ-UZr₂ + hcp α-Zr — but only at T ≲ 880 K (607 °C)**, i.e. the LOW-T field, opposite end from the claimed γ window |
| max fab: HEA U80-Mo9-Nb3-V2.8-Ti1.2 (4 projections) | **H @ 0.933** | α + γ two-phase in every projection (γ 2.6–44.9% at 879 K) | 975–1050 K (702–777 °C) | **none** (U-Mo/Nb/V/Ti all hex-free) |
| U88.2Mo8.4Ti0.6V2.8 (U-Mo projection) | **H @ 0.978** | α 59.1% + γ 40.9% (two-phase) | ≥ 975 K (702 °C) | **none** |

Full assemblage tables: emit via
`PYTHONPATH=apps/api/src python3 experiments/nfm6151_calphad_crosscheck.py`
(machine-readable JSON; the script refuses nothing — deterministic, no seed).

## Verdict summary

1. **The v2.0 "H" predictions are contradicted by CALPHAD equilibrium on all
   four compositions at their claimed stability temperatures.** No hexagonal
   phase is stable anywhere in 300–1150 K for the three Mo-bearing
   projections (U-Mo's only hcp phase is the Mo-rich terminal — inaccessible
   at U-rich compositions). The one genuine hexagonal field (δ-UZr₂ for the
   Zr pick) lives at T ≲ 607 °C — the opposite end of the temperature axis
   from that pick's own 672 °C γ-stability claim, and inside a two-phase
   α+δ assemblage that v2.0's own label space would call "M", not "H".

2. **Root cause — label-space, not calibration:** v2.0's binary label space
   {H, M} cannot express the phase class that actually matters for this
   fuel-alloy problem — γ (BCC_A2) identity and the γ/α+γ field position.
   For U-rich compositions the classifier is forced into a ternary-wrong
   choice between "hexagonal" and "multi-phase"; confident H output at
   0.93–0.997 on U-rich γ-lean compositions is a label-space artifact, not a
   physical identification. This is consistent with the artifact's honest
   M-recall of 0.3151: the model was never expressively capable of the
   question the promotion package asks it to annotate.

3. **Run acceptance is unaffected.** The objectives (ρ_U physical-feature
   path, TempPredictor T_stable, fabricability composite) do not flow
   through v2.0 — front, floors, convergence, feasibility, runtime, and the
   NFM-5618 determinism identity all stand as filed. What the cross-check
   demotes is the **phase-detail narrative layer**: v2.0 phase labels are
   fit for reporting only and must not be cited as phase identity anywhere
   in a promotion/dispatch argument.

4. **ADR-021 floor: passed as specified, with a filed caveat.** The
   full-front confidence sweep (0/200 low-confidence, min 0.683) remains
   green as an ADR-021 artifact — but the cross-check demonstrates that
   confidence measures self-assurance, not correctness: the front's
   highest-confidence phase annotations are wrong in their physical claims.
   For promotion purposes the floor should be read as a calibration proxy
   only; physical correctness requires the CALPHAD gate (below).

5. **g6 floor evidence survives the conservative reading.** CALPHAD puts
   every surrogate-claimed T_stable point (579.5–672 °C across the front) in
   the two-phase α+γ field with γ fractions 26–45% present — i.e. γ is
   substantially present at every claimed temperature, all comfortably above
   the 500 °C role-spec floor, and single-phase γ limits (702–777 °C) sit
   above every front member's claimed value. Under both the "γ present" and
   the strict "single-phase γ" readings, the g6 margin conclusion (min
   +79.5 °C vs floor) holds; under the strict reading the floor margins are
   even larger than filed. g5 (ρ_U) is physical-path and untouched.

6. **U88.2Mo8.4Ti0.6V2.8 adjudication (flagged observation):** the 申报书
   γ-stabilization claim is a **metastability (retention-kinetics) claim**,
   not decidable by equilibrium CALPHAD: equilibrium at 606 °C is α+γ
   two-phase (γ ≈ 41%), single-phase γ limit ≈ 702 °C in the U-Mo
   projection. Equilibrium thermodynamics therefore supports "γ-lean alloy
   with substantial γ at 606 °C", not "full γ at 606 °C"; settling the 申报书
   claim requires quench-rate/kinetics evidence the current package does not
   contain. The surrogate's H @ 0.978 carries **no evidential weight either
   way** — no hexagonal phase exists at any temperature in the projection.
   Flagged-observation status (non-gated) is unchanged, as the prereg
   specified.

## Recommendations to the promotion/dispatch disposition (prereg element 7 — decision belongs to NDE/CTO)

- The optimization-surface evidence (front quality, floors, convergence,
  feasibility, runtime, determinism) is promotion-grade and now
  domain-cross-checked on its floor semantics.
- NDE position: the promotion track may proceed **only with** (a) v2.0
  phase labels demoted to reporting-only (never cited as phase identity),
  (b) the CALPHAD cross-check adopted as a **standing promotion gate** for
  any phase-identity-adjacent claim (as NFM-6009 already specified), and
  (c) a v3 classifier work item with a γ-aware label space
  (γ / α+γ / intermetallic / hexagonal …) and CALPHAD-anchored training
  labels — routed to the model owner (Petrov) as a follow-up, not a
  blocker for this run.
- No architecture-level concern with the run itself; CTO owns the dispatch
  decision per prereg scope.

## Reproduction

From the repo root (commit carrying this file):

```bash
pip install pycalphad   # verified on 0.12.0
PYTHONPATH=apps/api/src python3 experiments/nfm6151_calphad_crosscheck.py
```

Databases are vendored at `databases/calphad/sgte-binary/` (sha256s in
§Database provenance) — no download step.
