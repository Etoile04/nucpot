# NFM-6151 — first promotion-track gated confirmatory run (full 7-element NSGA-II) — 2026-12-07

```prereg
ref: NFM-6151
```

Third gated confirmatory run on the full 7-element problem and the **first
promotion-track** run: all prior gated runs ([NFM-5480](/NFM/issues/NFM-5480)
→ [NFM-5625](/NFM/issues/NFM-5625) → [NFM-5754](/NFM/issues/NFM-5754)) were
deliberately non-promotion (d′ scope). Convergence is evaluated under the
**NFM-5625 condition (a′) resampling-null rule**
`GD(front@N−10, final front) ≤ RMS NN-spacing of the final front` — the
binding successor to NFM-5480 (a) for ≥3-objective gated runs. The
phase-detail surrogate is Petrov **PhaseClassifier v2.0** (v1.0.0
superseded/archaeological per NFM-6104, cited nowhere). Evidence packaging
follows the [NFM-6009](/NFM/issues/NFM-6009) G56 ruling spec: floors stay
**wired and live** (g1–g7), candidates reported against them across the
**full front**, never lifted.

## Gate lineage (dual-check gate, NFM-5312 / NFM-5320)

- Prereg document revision `6e116e1b` (full
  `6e116e1bb5886c8c9ec6c08a03afa108f8a3add0dda79433740c8e21f218c4cc`) on the
  NFM-6151 thread — the 7-element prereg form of the NFM-5618 lineage
  (objectives / constraints / algorithm / seed / convergence / acceptance +
  promotion-evidence and STOP-scope elements).
- NDE approval: `[PREREG-APPROVED]` marker comment
  `f9f3c4ef-3aa5-48e9-bdb3-537ab79080b5` posted from NDE own identity
  (`fe09f6ec-1998-46a0-96af-f0b26e79abdf`), 2026-12-07T08:55Z — **approved
  as written, seed 42 binding**, element-by-element ✔ on all 7 elements.
- Local strict verify, pre-push:
  `python3 scripts/check_prereg.py --strict --verify --approver fe09f6ec-1998-46a0-96af-f0b26e79abdf experiments/nfm6151_promotion_run.py docs/analysis/2026-12-07-nfm6151-first-promotion-track-gated-confirmatory-run.md`
  → PASS (1 scan / 0 warn / 0 fail ×2 artifacts; result recorded on the
  NFM-6151 thread).
- CI live-fire: prereg-gate workflow on push of the commit carrying this
  file — run link recorded on the NFM-6151 thread
  (`.github/workflows/prereg-gate.yml`, fires on push and pull_request).
- Sentinel (prereg algorithm key, STOP-on-red): Petrov v3.3 `cb8b292d3`
  **not** on origin/main at run start (2026-12-07). Re-verified at run start
  per the prereg clause: local ancestry check
  (`git merge-base --is-ancestor` → green) **and** live `gh api` branch read
  confirming origin/main @ `6abc475ce` — identical to NDE's approval-time
  verification ~1 h earlier. Wrap sentinels
  (`apps/api/tests/test_optimizer_wrap.py`) not rerun: the prereg requires a
  rerun only if `cb8b292d3` lands (it did not), and the optimization surface
  carries no commit since `f58c9e527` (#1471) — the exact commit both the
  NFM-5618 run and this prereg pin.

## Run configuration

| Parameter | Value |
|-----------|-------|
| Algorithm | NSGA-II (pymoo 0.6.2) |
| Population × generations | 200 × 100 (fixed N = 100) |
| Seed | 42 (binding) |
| Crossover / mutation | SBX(prob=0.9, eta=15.0) / PM(eta=20.0) |
| Sampling | LHS, eliminate_duplicates=True |
| Boundary | Full 7-element: Mo/Nb/V/Ti/Zr/Cr free, xl=0.0, xu=0.20 each; x_U = 1 − Σ solutes |
| Constraints | g1–g7 exactly as `nsga2_problem._compute_constraints` on main (PR #1471 = `f58c9e527`, NFM-5481) |
| T_stable surrogate | TempPredictor, origin/main default artifact `temp_predictor_v01.joblib` (unchanged lineage surface; sha256 `362362c6…`) |
| Phase-detail surrogate | **PhaseClassifier v2.0** (`models/phase_classifier_v2.0.joblib`, sha256 `56411637…` + sidecar metrics sha256 `87380813…`), loaded through the locked 8-feature v2.0 schema (`feature_engineering.compute_ml_features`, NFM-1757) — **not** through the evaluator's 12-feature `predict_phase_batch` path, which would silently degrade to 0.5 on schema mismatch; load-time fail-loud verification (version, schema equality vs `ML_FEATURE_NAMES`, finite-proba smoke) executed BEFORE the run |
| ADR-021 floor | `LOW_CONFIDENCE_THRESHOLD = 0.6` (`schemas/design.py`; provenance ADR-021 §3 v3.2 LOESO; NDE co-sign NFM-5054 comment `9a30b943`) — promotion gate, not a search constraint |
| Environment | Python 3.14.2, pymoo 0.6.2, numpy 2.4.2, sklearn 1.9.0, macOS 27.2.1 arm64 |

Operator config identical to NFM-5474 / NFM-5618 / NFM-5058 S2 golden
harness for comparability.

## Headline results

- **20,000 evaluations, wall-clock 0.844 s** (§5.3 target 60 s — met at
  1.4% of budget; surrogate batch path).
- **Pareto front: 200/200 non-dominated solutions** (entire final
  population; expected for a 3-objective pop-200 NSGA-II with diversity
  preservation; not among the stop-rules).
- **100% feasibility across the FULL front**, re-verified explicitly:
  `G ≤ 0` for every one of the 200 front members (feasibility fraction 1.0).
- Axis spans on the front: ρ_U 16.413202–18.713200 g/cm³, T_stable
  579.521495–672.098207 °C, fabricability 0.282899–0.743165.
- Surrogate-active self-check AFTER the run (`evaluator._use_ml_surrogate`
  and `evaluator._temp_model is not None`) → **true**; no
  `surrogate_fell_back_to_synthetic` stop-rule.
- v2.0 phase-detail path verified pre-run (fail-loud loader): artifact
  version `v2.0`, feature schema identical to the locked
  `ML_FEATURE_NAMES`, finite smoke proba.

## Convergence — NFM-5625 condition (a′) resampling-null rule

| Quantity | Value |
|----------|-------|
| GD(front@gen-90, final front), normalized | **0.036996** |
| RMS NN-spacing of final front, normalized | **0.042432** |
| Ratio GD / NN-RMS | **0.872** |
| Criterion `GD ≤ NN-RMS` | **MET** |

Read: the gen-90 → gen-100 displacement is **0.87 × the population's own
sampling noise floor** — the same ratio (0.87) the NFM-5625 adjudication
measured on the identical seed-42 trajectory, i.e. resampling churn between
two adjacent samples of one stationary front, not drift. No grandfathering
invoked (NFM-5625 condition (c′)): the (a′) form passes on its own terms.

Determinism cross-check: the search surface is unchanged since `f58c9e527`
(#1471) and the config/seed are pinned, so this run reproduces the
NFM-5618 filed trajectory **bit-identically** — the 200-row front is
multiset-identical at 6 dp to NFM-5618's appendix, and the HV trajectory is
identical (see below). The same front that UNMET the predecessor absolute
secondary (`GD 0.0370 > 0.01`, filed deviation in NFM-5618, adjudicated
converged in NFM-5625) **PASSES the successor (a′) rule as written** — the
dimensional miscalibration the adjudication identified is resolved by the
rule change exactly as ruled.

HV trajectory (descriptive only, not a criterion; normalized per-axis from
the final population, reference point 1.1× per-axis worst):

| Gen | 10 | 20 | 30 | 40 | 50 | 60 | 70 | 80 | 90 | 100 |
|-----|------|------|------|------|------|------|------|------|------|------|
| HV | 0.650957 | 0.712559 | 0.732659 | 0.738535 | 0.738406 | 0.746099 | 0.741143 | 0.750044 | 0.749585 | 0.745767 |

## Full-front floor-margin report (g5–g7, promotion evidence — not TOP-3-only)

Margins across all 200 front members (`margin = −G`, feasible at ≥ 0):

| Gate | Min margin (worst point on front) | Median | Max |
|------|------|------|------|
| g5: ρ_U ≥ 16.0 g/cm³ | **+0.413202** g/cm³ | +1.646714 | +2.713200 |
| g6: T_stable ≥ 500 °C | **+79.521495** °C | +131.909458 | +172.098207 |
| g7: element count ∈ [2, 6] | **0.000** (boundary-active) | +1.0 | +2.0 |

Supplementary (g1–g4, same convention):

| Gate | Min margin | Median | Max |
|------|------|------|------|
| g1: U ≥ 80 at.% | +0.000102 | +0.049175 | +0.149999 |
| g2: U ≤ 95 at.% | +0.000001 (U pushed to ceiling) | +0.100825 | +0.149898 |
| g3: solute ≤ 20 at.% | +0.017032 | +0.107531 | +0.180717 |
| g4: B/V ∈ [8.0, 18.0] | +0.625291 | +2.141014 | +3.810523 |

Notes, per the NFM-6009 semantics: the floors stay **wired and live** as
g1–g7 search constraints (never lifted); every front member satisfies all
seven; g7's minimum margin of exactly 0 is the 6-element members sitting on
the element-count ceiling — boundary-active and feasible (`G = 0`), not a
violation. Worst full-front points: ρ_U ≥ 16.41 and T_stable ≥ 579.52.

## ADR-021 surrogate-confidence floor (full front, PhaseClassifier v2.0)

| Quantity | Value |
|----------|-------|
| Threshold | 0.6 (`low_confidence` iff confidence < 0.6) |
| Full-front confidence min | **0.683020** |
| Median / max | 0.936716 / 0.997360 |
| Low-confidence points | **0 / 200** |

The entire front clears the ADR-021 floor — the v2.0 phase predictions are
not in the low-confidence regime anywhere on the front. Model-card cite
(honest metrics, sidecar sha256 `87380813…`): macro-F1 0.6770 / M-recall
0.3151, Sprint-4 dual criterion PASS; v1.0.0 (leakage artifact, macro-F1
0.9995) superseded/archaeological per NFM-6104 and cited nowhere.

## TOP-3 (max per objective, v2.0 phase-prediction detail)

| Criterion | U | Mo | Nb | V | Ti | Zr | Cr | n>0.005 | ρ_U (g/cm³) | T_stable (°C) | Fab | P(H) | P(M) | conf | low |
|-----------|------|------|------|------|------|------|------|------|--------|--------|------|------|------|------|-----|
| max ρ_U | 0.949999 | 0.044111 | 0.000179 | 0.000148 | 0.000248 | 0.000697 | 0.004618 | 2 | 18.713200 | 629.081994 | 0.388305 | 0.997360 | 0.002640 | 0.997 | no |
| max T_stable | 0.816157 | 0.000074 | 0.000729 | 0.000008 | 0.000043 | 0.182968 | 0.000021 | 2 | 16.528407 | 672.098207 | 0.337455 | 0.795155 | 0.204845 | 0.795 | no |
| max fabricability | 0.800408 | 0.089561 | 0.030588 | 0.027897 | 0.012475 | 0.002890 | 0.036181 | 6 | 17.414475 | 605.884352 | 0.743165 | 0.933272 | 0.066728 | 0.933 | no |

(H = hexagonal, M = multi/two-phase; class mapping derived from the v2.0
model card's per-class recall rows. Physical sanity, consistent with the
lineage: the max-T_stable pick is Zr-dominated (18.3 at.% Zr); the max-ρ_U
pick pushes U to the 0.95 ceiling (g2 boundary-active); the max-fabricability
pick is a 6-element HEA. All three TOP-3 picks are v2.0-predicted **H** at
confidence ≥ 0.795 — relevant input for the NDE CALPHAD cross-check of
TOP-3 predicted phases, which the prereg assigns to NDE at close-out.)

## Reproduction check — U88.2Mo8.4Ti0.6V2.8 (FLAGGED OBSERVATION, not an acceptance gate)

[NFM-5754](/NFM/issues/NFM-5754) precedent: the 申报书 declared optimum is
checked and reported, never gated.

| Quantity | Value |
|----------|-------|
| Feasible (all g1–g7) | yes |
| ρ_U / T_stable / fabricability | 18.155813 g/cm³ / 606.300957 °C / 0.558504 |
| Notable margins | g5 +2.156 g/cm³ · g6 +106.30 °C · g1 +0.082 · g2 +0.068 |
| Dominated by any front point | **no** |
| Nearest-front distance (normalized) | **0.060940** ≈ 1.44 × the front's own NN-spacing (0.042432) |
| v2.0 phase prediction | **P(H) 0.978134**, confidence 0.978, low_confidence no |

Reading: the declared optimum is feasible, sits 1.4 front-spacings off the
sampled front manifold, and is not dominated by any discovered point — close
to the front but **not reproduced as a front member**. The 申报书's
γ-stabilization claim is **not supported on this surrogate surface**: v2.0
predicts the H class at 0.978 confidence, and the TempPredictor T_stable of
606.3 °C — while clearing the 500 °C floor with margin — does not by itself
evidence γ-phase identity. This observation is routed to NDE together with
the TOP-3 rows for the close-out CALPHAD cross-check; no acceptance weight
is placed on it either way.

## Acceptance scorecard (prereg acceptance key)

| # | Criterion (prereg) | Observed | Verdict |
|---|--------------------|----------|---------|
| 1 | Pareto front ≥ 10 non-dominated | 200 | **PASS** |
| 2 | 100% feasibility across the FULL front | 1.0 (G ≤ 0 re-verified per member) | **PASS** |
| 3 | Convergence (a′): GD(front@N−10, final) ≤ NN-RMS(final) | 0.036996 ≤ 0.042432 | **PASS** |
| 4 | Runtime vs 60 s §5.3 target | 0.844 s | **PASS** |
| 5 | No degeneracy stop-rule fired | `stop_rules_fired: []` (front size, T_stable span 1.0 normalized, no gen-20 plateau, no fabricability pinning, surrogate active) | **PASS** |
| 6 | Promotion evidence package complete | full-front g5–g7 margins + full-front ADR-021 + v2.0 re-cite + TOP-3 with phase detail + U88.2 reproduction (flagged) | **PASS** (CALPHAD item pending on NDE per prereg — see below) |

## Promotion evidence package status (prereg element 6)

- [x] Full-front floor-margin report g5–g7 (not TOP-3-only) — §above.
- [x] 100% feasibility across the full front, explicitly re-verified.
- [x] Surrogate support re-cite: v2.0 model card (artifact sha256s recorded;
      honest 0.6770 / 0.3151, Sprint-4 dual criterion PASS; v1.0.0
      superseded per NFM-6104, cited nowhere) + ADR-021 floor report.
- [ ] **NDE-run CALPHAD cross-check of TOP-3 predicted phases — assigned to
      NDE at close-out per the prereg** (NDE approval comment: "I run this
      at close-out"). Pending on NDE.
- [x] U88.2Mo8.4Ti0.6V2.8 reproduction check — delivered as a flagged
      observation (not an acceptance gate).
- Scope: this is a **promotion-gated evidence run**. The
  dispatch/promotion decision belongs to NDE/CTO post-evidence and is NOT
  self-adjudicated anywhere in this document.

## Follow-ups

- NDE: research/methodology review of this run + the close-out CALPHAD
  cross-check of TOP-3 predicted phases (and the flagged U88.2 observation).
- NDE/CTO: promotion/dispatch disposition post-evidence (prereg element 7).
- No engine changes proposed: the search surface is unchanged and the
  criterion layer now matches the NFM-5625 successor rule.

## Reproduction

From the repo root of worktree branch `NFM-6129-okr-weekly-standup` at the
commit carrying this file:

```bash
PYTHONPATH=apps/api/src python3 experiments/nfm6151_promotion_run.py
```

Emits the machine-readable results JSON on stdout (label
`[CONFIRMATORY-RUN]`, carrier NFM-6151, prereg revision `6e116e1b…` and
approval marker `f9f3c4ef…` embedded; the script refuses to run without the
marker, and the v2.0 loader fails loud BEFORE the run on any
version/schema mismatch). Deterministic: seed 42, fixed operator config;
front multiset-identical to the NFM-5618 filed appendix. Gate evidence:
strict local verify (command in §Gate lineage) and the prereg-gate CI run
triggered by this commit's push.

## Appendix — full Pareto front (200 rows, 6 dp)

Columns: rho_U (g/cm3), T_stable (degC), fabricability — maximization sense.

```
17.4145	605.884	0.743165
16.5284	672.098	0.337455
18.3607	654.248	0.282899
18.0038	579.521	0.652579
16.4132	665.711	0.392972
18.7132	629.082	0.388305
16.4303	663.334	0.40117
17.9292	657.857	0.310049
18.3535	651.553	0.302541
17.1697	662	0.357346
18.1672	591.528	0.588572
18.42	621.005	0.470614
16.7128	658.62	0.42404
17.1983	641.673	0.528128
17.5098	603.905	0.731156
17.3181	663.852	0.347095
17.7273	659.962	0.31844
16.4719	665.105	0.396227
18.1191	587.487	0.593256
18.6897	631.906	0.385708
16.9316	661.654	0.394692
16.5895	667.812	0.36286
17.5906	603.14	0.716339
17.8271	597.634	0.672018
16.7582	642.627	0.532406
17.5489	662.781	0.325634
17.3757	642.468	0.483577
17.3463	640.192	0.486211
16.5515	666.592	0.382565
17.1375	631.913	0.609564
17.1524	635.829	0.579498
17.8147	595.619	0.680871
17.5298	611.573	0.674331
17.7179	593.012	0.698645
18.3995	605.129	0.508782
17.3975	607.913	0.737563
18.1403	621.677	0.474279
18.5254	623.716	0.450281
17.5397	661.306	0.328838
18.4998	622.82	0.455359
17.8463	594.666	0.677068
17.964	613.62	0.564328
17.9809	581.588	0.659806
17.799	593.882	0.691551
18.377	608.714	0.518548
16.5778	668.95	0.364237
17.6848	612.224	0.653536
16.7515	647.71	0.505614
17.022	634.08	0.605877
17.6323	640.909	0.467177
17.0649	653.119	0.435713
17.7471	601.228	0.685475
17.3452	624.093	0.582263
18.473	617.488	0.477637
17.536	603.123	0.728001
18.664	629.56	0.404287
16.7778	643.573	0.527064
17.2732	613.282	0.710702
17.3143	666.496	0.322
18.0739	588.907	0.615153
18.4452	632.254	0.414776
17.9832	581.627	0.65917
16.7953	647.98	0.499942
16.654	649.155	0.499766
16.5311	669.2	0.364879
17.6193	615.603	0.648543
18.1529	655.981	0.298213
17.4625	645.197	0.42034
16.6798	670.931	0.340758
16.673	670.221	0.342969
17.8968	584.08	0.667505
17.8474	590.635	0.68151
18.0114	582.24	0.649933
17.7153	609.445	0.640063
16.6834	655.307	0.445264
17.0979	652.263	0.436804
17.0878	632.618	0.614343
17.7075	625.483	0.521921
17.4416	631.348	0.541622
16.4925	666.079	0.387554
18.0391	627.988	0.45826
17.6578	660.522	0.332144
17.335	643.156	0.464969
17.051	637.188	0.561384
17.2421	628.317	0.600469
17.8372	602.163	0.647881
18.3021	644.974	0.353267
17.9989	589.742	0.642832
18.0938	584.346	0.619882
17.0391	636.313	0.577926
18.0156	592.073	0.621247
18.2778	596.767	0.552851
16.7903	642.052	0.529503
17.742	600.543	0.691713
18.4351	625.232	0.451025
18.1687	627.631	0.464863
17.5033	659.639	0.340485
18.5566	628.206	0.418079
16.9813	640.366	0.546395
18.6079	626.469	0.426782
16.9472	639.201	0.569463
17.5707	602.687	0.717475
17.4918	605.765	0.723435
16.8402	641.176	0.537227
17.585	614.906	0.661364
17.4758	656.691	0.377008
18.2997	653.941	0.292506
17.763	604.693	0.663046
17.4599	611.104	0.700577
16.9022	648.764	0.453959
18.2871	653.693	0.294197
18.5341	631.188	0.410686
16.6119	666.511	0.381529
17.6703	601.623	0.705374
16.8897	638.948	0.575862
18.3684	609.643	0.512705
17.4805	657.43	0.370315
17.8675	637.098	0.407238
16.7306	665.536	0.380718
18.4813	641.258	0.334704
18.3239	620.148	0.480436
16.5183	671.488	0.342945
16.5191	667.616	0.375031
18.6575	633.61	0.383367
16.9065	645.491	0.480057
17.2874	612.965	0.707195
18.1841	609.084	0.534774
17.4397	605.313	0.740134
17.305	639.853	0.511038
17.9432	610.473	0.590717
18.5085	619.72	0.460959
16.6643	648.402	0.498559
16.8098	648.671	0.496382
16.6658	669.382	0.349105
18.3345	605.757	0.525764
18.4409	637.833	0.368576
16.881	639.734	0.553365
17.4955	649.858	0.398525
18.2457	655.264	0.293161
18.5895	626.302	0.430712
18.3604	653.59	0.287195
17.6357	659.24	0.34373
18.1287	656.812	0.298193
17.234	664.678	0.35015
17.787	635.098	0.443669
17.8042	614.505	0.604598
18.0277	586.201	0.6321
17.2515	614.398	0.672458
17.5688	616.546	0.65077
17.1236	634.353	0.594398
17.0949	654.886	0.41314
18.2861	596.262	0.549482
18.0499	583.886	0.634973
16.8583	646.625	0.488702
18.0445	657.172	0.305816
18.5659	619.423	0.440897
18.2302	597.99	0.552149
17.9113	614.159	0.572986
17.1582	636.489	0.573595
17.8629	607.566	0.623518
18.1135	590.812	0.599161
18.0253	583.241	0.63639
18.2004	599.153	0.56765
16.8294	647.029	0.510003
18.3127	624.362	0.459503
17.2168	630.176	0.616346
18.5503	632.704	0.403915
17.8041	618.842	0.57662
16.818	645.629	0.514616
18.4092	618.257	0.476132
17.2767	650.687	0.429943
17.3443	612.281	0.719498
16.6922	662.297	0.397141
17.693	660.718	0.318926
18.0048	586.794	0.632335
17.8912	647.197	0.386392
17.2664	644.487	0.494883
16.9912	630.861	0.623929
18.1474	586.976	0.596935
16.519	668.431	0.371404
17.9705	622.513	0.524075
16.5123	665.933	0.388876
18.0523	595.416	0.597977
17.7547	601.331	0.683063
18.405	616.91	0.481615
16.9619	654.415	0.429296
18.0467	611.517	0.558755
18.4921	615.734	0.476033
16.871	651.135	0.47131
17.7392	598.201	0.694644
18.5095	626.122	0.44085
16.6982	668.463	0.353208
16.8393	656.098	0.432623
18.0552	583.291	0.630938
18.1896	598.577	0.571444
18.4828	617.689	0.475804
16.835	646.383	0.494567
17.3422	660.403	0.352178
16.9983	646.582	0.478502
18.1186	599.956	0.570625
```
