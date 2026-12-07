"""[CONFIRMATORY-RUN] NFM-6151 — first promotion-track gated confirmatory run.

Third gated confirmatory run on the FULL 7-element problem and the **first
promotion-track** run: all prior gated runs (NFM-5480 → NFM-5625 →
NFM-5754) were deliberately non-promotion (d′ scope). Convergence is the
NFM-5625 condition (a′) resampling-null rule, binding successor to the
NFM-5480 floored-relative rule for ≥3-objective gated runs. Phase-detail
surrogate is Petrov **PhaseClassifier v2.0** (v1.0.0 superseded/archaeological
per NFM-6104) loaded through the locked 8-feature v2.0 schema — never through
the evaluator's 12-feature ``predict_phase_batch`` path, which would silently
degrade to 0.5 on schema mismatch.

Prereg revision ``6e116e1bb5886c8c9ec6c08a03afa108f8a3add0dda79433740c8e21f218c4cc``
on the NFM-6151 thread, approved by NDE marker comment
``f9f3c4ef-3aa5-48e9-bdb3-537ab79080b5`` (2026-12-07T08:55Z, own identity
fe09f6ec-1998-46a0-96af-f0b26e79abdf) — APPROVED AS WRITTEN, seed 42 binding.
The prereg block below is embedded from the approved revision; do not edit
without a new [PREREG-APPROVED].

Run (from repo root)::

    PYTHONPATH=apps/api/src python3 experiments/nfm6151_promotion_run.py

Emits a machine-readable results JSON on stdout.

"""

# prereg
# carrier: NFM-6151
# label: CONFIRMATORY
# objectives: 3 objectives, pymoo minimization sense — f1 = -rho_U (U density g/cm3, physical-feature path); f2 = -T_stable (gamma-phase stability temperature degC, TempPredictor surrogate batch-predict on the origin/main default artifact temp_predictor_v01.joblib — unchanged lineage surface); f3 = -fabricability (composite score in [0,1] = 0.5*config_entropy/13.4 + 0.5*B/V-window proximity, center 11.75, half-width 5.0); definitions identical to the NDE-approved NFM-5618 prereg revision 31e1bcb0 (validated form unchanged across NFM-5480 -> NFM-5625 -> NFM-5754)
# constraints: 7 inequality constraints (G <= 0 feasible) exactly as implemented in nsga2_problem._compute_constraints on main (PR #1471 = f58c9e527, NFM-5481): g1: 0.80 - x_U (U >= 80 at.%); g2: x_U - 0.95 (U <= 95 at.%); g3: max_solute - 0.20 (each solute <= 20 at.%); g4: max(8.0 - B/V, B/V - 18.0); g5: 16.0 - rho_U (role-spec density floor); g6: 500.0 - T_stable (role-spec temperature floor); g7: max(2 - n_elements, n_elements - 6) with presence = atomic fraction strictly > 0.005 and U counted when x_U > 0.005 (CR NFM-5484 semantics); structural boundary: FULL 7-element problem — 6 solute variables (Mo, Nb, V, Ti, Zr, Cr) with xl = 0.0 and xu = 0.20 each, x_U = 1 - sum(solutes); floors g5-g7 (NFM-6009 G56 ruling) and the ADR-021 surrogate-confidence floor (LOW_CONFIDENCE_THRESHOLD = 0.6, schemas/design.py, v3.2 LOESO provenance) remain PROMOTION GATES, not search constraints — wired and live, candidates reported against them, never lifted (prior-run posture preserved)
# algorithm: NSGA-II (pymoo) — population 200, generations 100, SBX(prob=0.9, eta=15.0), PM(eta=20.0), LHS sampling, eliminate_duplicates=True — operator config identical to NFM-5474/NFM-5618 and the NFM-5058 S2 golden harness for comparability; phase-detail surrogate = Petrov PhaseClassifier v2.0 (models/phase_classifier_v2.0.joblib + sibling _metrics.json; honest macro-F1 0.6770 / M-recall 0.3151, Sprint-4 dual criterion PASS; v1.0.0 superseded/archaeological per NFM-6104 and cited nowhere) loaded through the locked 8-feature v2.0 schema (feature_engineering.compute_ml_features, NFM-1757) — never through the 12-feature evaluator predict_phase_batch path, which would silently degrade to 0.5 on schema mismatch; load-time fail-loud verification (artifact version, feature-schema equality vs ML_FEATURE_NAMES, finite proba) BEFORE the run; NOT the v3.3 surface (cb8b292d3 not on origin/main at run start, re-verified 2026-12-07); sentinel condition: if Petrov v3.3 lands on main before run start, rerun the wrap sentinels (apps/api/tests/test_optimizer_wrap.py + surrogate activation smoke) BEFORE the run and STOP on red
# seed: 42
# convergence: (a-prime) resampling-null form, binding successor to NFM-5480 (a) for >=3-objective gated runs per the NFM-5625 adjudication: GD(front@N-10, final front) <= RMS NN-spacing of the final front, N = 100 fixed, both sides in per-axis min-max normalized objective space (ranges from the final population — normalization identical to NFM-5474/NFM-5618); cites NFM-5625 verdict 48b3fe8c and docs/analysis/2026-10-19-nfm5618-second-gated-confirmatory-run-full7.md §Adjudication; no grandfathering on this form (NFM-5625 condition (c-prime)); HV trajectory reported as descriptive evidence only
# acceptance: (1) Pareto front >= 10 non-dominated solutions; (2) 100% feasibility across the FULL front (G <= 0 verified for every front member); (3) resampling-null convergence criterion (a-prime) met — any breach is a filed deviation routed to NDE, never self-adjudicated; (4) wall-clock reported against the 60 s §5.3 target — breach is a filed deviation, not silent pass; (5) no degeneracy stop-rule fired per working rule 6: front < 10, T_stable axis normalized span < 1e-12, HV plateau before generation 20, fabricability pinned at a score boundary for > 50% of the front, surrogate fell back to synthetic (evaluator._use_ml_surrogate + _temp_model, evaluated AFTER the run) => STOP, investigate constraint tightness / surrogate degeneracy, file diagnosis, never silently accept; (6) promotion evidence package: full-front floor-margin report for g5-g7 (not TOP-3-only) + ADR-021 confidence/low_confidence flags across the full front + TOP-3 compositions with v2.0 phase-prediction detail + U88.2Mo8.4Ti0.6V2.8 reproduction check as FLAGGED OBSERVATION (not an acceptance gate, NFM-5754 precedent); scope: promotion-GATED evidence run — the dispatch/promotion decision belongs to NDE/CTO post-evidence; this run does NOT self-adjudicate promotion

from __future__ import annotations

import hashlib
import importlib.util
import json
import platform
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

_HARNESS_PATH = Path("experiments/nfm5618_confirmatory_full7.py")
_SPEC = importlib.util.spec_from_file_location("nfm5618", _HARNESS_PATH)
nfm5618 = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(nfm5618)  # main() is __main__-guarded

import joblib  # noqa: E402

from nfm_db.ml.feature_engineering import (  # noqa: E402
    ML_FEATURE_NAMES,
    batch_compute_ml_features,
)
from nfm_db.schemas.design import LOW_CONFIDENCE_THRESHOLD  # noqa: E402

POP_SIZE = nfm5618.POP_SIZE
N_GEN = nfm5618.N_GEN
SEED = 42
RUNTIME_TARGET_S = nfm5618.RUNTIME_TARGET_S
PHASE_V2_PATH = Path("models/phase_classifier_v2.0.joblib")
TEMP_V01_PATH = Path("apps/api/models/temp_predictor_v01.joblib")

PREREG_REVISION = "6e116e1bb5886c8c9ec6c08a03afa108f8a3add0dda79433740c8e21f218c4cc"
APPROVAL_MARKER_COMMENT = "f9f3c4ef-3aa5-48e9-bdb3-537ab79080b5"

OBJECTIVE_NAMES = ("rho_U", "T_stable", "fabricability")
SOLUTE_NAMES = nfm5618.SOLUTE_NAMES

# 申报书 declared optimum U88.2Mo8.4Ti0.6V2.8 (at.% → fractions).
REPRODUCTION_X = np.array([[0.084, 0.0, 0.028, 0.006, 0.0, 0.0]])
REPRODUCTION_LABEL = "U88.2Mo8.4Ti0.6V2.8"

CONSTRAINT_NAMES = (
    "g1_U_ge_80",
    "g2_U_le_95",
    "g3_solute_le_20",
    "g4_bv_window",
    "g5_rho_U_floor",
    "g6_T_stable_floor",
    "g7_element_count_window",
)


def sha256_of(path: Path) -> str:
    """SHA-256 of a file, streamed."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_phase_v2() -> dict[str, Any]:
    """Load + verify the v2.0 phase artifact. Fail loud on any mismatch.

    The evaluator's own ``predict_phase_batch`` would swallow a schema
    mismatch and return a constant 0.5 — exactly the silent-degradation
    species working rule 6 forbids. This loader verifies version, feature
    schema, and a finite-proba smoke prediction BEFORE the run starts.
    """
    raw = joblib.load(PHASE_V2_PATH)
    if not isinstance(raw, dict) or raw.get("version") != "v2.0":
        raise SystemExit(
            json.dumps({"fatal": f"phase artifact is not v2.0: {PHASE_V2_PATH}"})
        )
    artifact_features = tuple(raw["feature_names"])
    if artifact_features != tuple(ML_FEATURE_NAMES):
        raise SystemExit(
            json.dumps(
                {
                    "fatal": (
                        "phase v2.0 feature schema mismatch: artifact "
                        f"{artifact_features} vs locked ML_FEATURE_NAMES "
                        f"{tuple(ML_FEATURE_NAMES)}"
                    )
                }
            )
        )
    model = raw["model"]
    smoke = model.predict_proba(
        np.zeros((1, len(ML_FEATURE_NAMES)), dtype=np.float64)
    )
    if not np.all(np.isfinite(smoke)):
        raise SystemExit(
            json.dumps({"fatal": "phase v2.0 smoke proba is non-finite"})
        )
    metrics_path = PHASE_V2_PATH.with_name("phase_classifier_v2.0_metrics.json")
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    if metrics.get("version") != "v2.0":
        raise SystemExit(
            json.dumps({"fatal": "phase v2.0 metrics sidecar version mismatch"})
        )
    return {
        "model": model,
        "metrics": metrics,
        "artifact_sha256": sha256_of(PHASE_V2_PATH),
        "metrics_sha256": sha256_of(metrics_path),
    }


def phase_v2_row(
    phase: dict[str, Any],
    composition: dict[str, float],
) -> dict[str, Any]:
    """v2.0 phase-prediction detail for one composition with ADR-021 flags.

    Binary classes: 0 = H (hexagonal), 1 = M (multi/two-phase); the mapping
    is derived from the model card's per-class recall rows (H = row 0,
    M = row 1 in confusion_matrix [[2872, 79], [537, 247]]).
    """
    features = batch_compute_ml_features([composition])
    proba = phase["model"].predict_proba(
        features[list(ML_FEATURE_NAMES)].to_numpy(dtype=np.float64)
    )[0]
    p_h, p_m = float(proba[0]), float(proba[1])
    confidence = max(p_h, p_m)
    metrics = phase["metrics"]
    return {
        "P_H": round(p_h, 6),
        "P_M": round(p_m, 6),
        "predicted_class": "H" if p_h >= p_m else "M",
        "confidence": round(confidence, 6),
        "low_confidence": bool(confidence < LOW_CONFIDENCE_THRESHOLD),
        "model_version": "v2.0",
        "threshold": LOW_CONFIDENCE_THRESHOLD,
        "threshold_provenance": (
            "ADR-021 (docs/adr/ADR-021-NFM-5057-surrogate-confidence-in-"
            "optimize-response.md §3) + schemas/design.py "
            "LOW_CONFIDENCE_THRESHOLD; NDE co-sign NFM-5054 comment 9a30b943"
        ),
        "model_card_cite": {
            "macro_f1": metrics["acceptance_criteria"]["sprint_bars"][0][
                "model_macro_f1"
            ],
            "M_recall": metrics["acceptance_criteria"]["sprint_bars"][0][
                "model_M_recall"
            ],
            "dual_criterion_verdict": metrics["acceptance_criteria"][
                "sprint_bars"
            ][0]["verdict"],
        },
    }


def nn_rms(points: np.ndarray) -> float:
    """RMS nearest-neighbour spacing of a normalized point set (NFM-5625)."""
    d2 = (
        np.sum(points**2, axis=1)[:, None]
        + np.sum(points**2, axis=1)[None, :]
        - 2.0 * points @ points.T
    )
    dist = np.sqrt(np.maximum(d2, 0.0))
    np.fill_diagonal(dist, np.inf)
    nn = dist.min(axis=1)
    return float(np.sqrt(np.mean(nn**2)))


def front_g_matrix(
    result: Any,
    problem: Any,
    front_x: np.ndarray,
) -> np.ndarray:
    """Constraint matrix for the front, from the run when present."""
    try:
        g = result.opt.get("G")
        if g is not None:
            matrix = np.asarray(g, dtype=np.float64)
            if matrix.shape == (front_x.shape[0], len(CONSTRAINT_NAMES)):
                return matrix
    except Exception:  # noqa: BLE001 — fall through to recompute
        pass
    out: dict[str, Any] = {}
    problem._evaluate(front_x, out)
    return np.asarray(out["G"], dtype=np.float64)


def top3_rows(
    front_positive: np.ndarray,
    front_x: np.ndarray,
    phase: dict[str, Any],
) -> list[dict[str, Any]]:
    """TOP-3 picks (max per objective) with v2.0 phase detail + ADR-021 flags."""
    picks = {
        "max_rho_U": int(np.argmax(front_positive[:, 0])),
        "max_T_stable": int(np.argmax(front_positive[:, 1])),
        "max_fabricability": int(np.argmax(front_positive[:, 2])),
    }
    rows: list[dict[str, Any]] = []
    for label, idx in picks.items():
        comp = nfm5618.composition_of(front_x[idx])
        row: dict[str, Any] = {
            "criterion": label,
            "composition_at": comp,
            "n_elements_gt_0p005": int(sum(1 for v in comp.values() if v > 0.005)),
            "rho_U_g_cm3": round(float(front_positive[idx][0]), 6),
            "T_stable_degC": round(float(front_positive[idx][1]), 6),
            "fabricability": round(float(front_positive[idx][2]), 6),
            "phase_prediction_v2": phase_v2_row(phase, comp),
        }
        rows.append(row)
    return rows


def reproduction_row(
    problem: Any,
    front_positive: np.ndarray,
    front_norm: np.ndarray,
    fmin: np.ndarray,
    fmax: np.ndarray,
    phase: dict[str, Any],
) -> dict[str, Any]:
    """U88.2Mo8.4Ti0.6V2.8 reproduction check — flagged observation ONLY.

    Evaluated through the same problem path as the search, located in the
    normalized objective space against the final front, and screened by the
    v2.0 phase classifier. Not an acceptance gate (NFM-5754 precedent).
    """
    out: dict[str, Any] = {}
    problem._evaluate(REPRODUCTION_X, out)
    f_min_sense = np.asarray(out["F"], dtype=np.float64)[0]
    g = np.asarray(out["G"], dtype=np.float64)[0]
    f_positive = -f_min_sense
    repro_norm = nfm5618.normalize(f_min_sense.reshape(1, -1), fmin, fmax)[0]
    d = np.sqrt(np.sum((front_norm - repro_norm) ** 2, axis=1))
    dominated_by_front = bool(
        np.any(
            np.all(front_positive >= f_positive, axis=1)
            & np.any(front_positive > f_positive, axis=1)
        )
    )
    comp = nfm5618.composition_of(REPRODUCTION_X[0])
    return {
        "label": REPRODUCTION_LABEL,
        "note": "FLAGGED OBSERVATION — not an acceptance gate (NFM-5754 precedent)",
        "composition_at": comp,
        "feasible": bool(np.all(g <= 0.0)),
        "g_margins": {
            name: round(float(-g[i]), 6) for i, name in enumerate(CONSTRAINT_NAMES)
        },
        "rho_U_g_cm3": round(float(f_positive[0]), 6),
        "T_stable_degC": round(float(f_positive[1]), 6),
        "fabricability": round(float(f_positive[2]), 6),
        "nearest_front_distance_normalized": round(float(d.min()), 6),
        "front_nn_rms_normalized": round(nn_rms(front_norm), 6),
        "dominated_by_a_front_point": dominated_by_front,
        "phase_prediction_v2": phase_v2_row(phase, comp),
    }


def main() -> int:
    if APPROVAL_MARKER_COMMENT == "PENDING-NDE-APPROVAL":
        print(
            json.dumps(
                {
                    "fatal": "run not authorized — fill APPROVAL_MARKER_COMMENT "
                    "with the NDE [PREREG-APPROVED] marker comment id first "
                    "(prereg rev " + PREREG_REVISION[:12] + ")"
                }
            )
        )
        return 2

    phase = load_phase_v2()  # fail-loud BEFORE the run

    problem = nfm5618.NuclearFuelOptimizationProblem(use_ml_surrogate=True)
    recorder = nfm5618.GenerationRecorder()
    algorithm = nfm5618.NSGA2(
        pop_size=POP_SIZE,
        crossover=nfm5618.SBX(prob=0.9, eta=15.0),
        mutation=nfm5618.PM(eta=20.0),
        sampling=nfm5618.LHS(),
        eliminate_duplicates=True,
    )
    started = time.perf_counter()
    result = nfm5618.minimize(
        problem,
        algorithm,
        ("n_gen", N_GEN),
        seed=SEED,
        verbose=False,
        callback=recorder,
    )
    wall_s = time.perf_counter() - started
    eval_count = problem.eval_count

    if result.opt is None or len(result.opt) == 0:
        print(json.dumps({"fatal": "NSGA-II produced no feasible solutions"}))
        return 1

    front = np.asarray(result.opt.get("F"), dtype=np.float64)
    front_x = np.asarray(result.opt.get("X"), dtype=np.float64)
    final_pop_f = recorder.history_f[-1]
    fmin = final_pop_f.min(axis=0)
    fmax = final_pop_f.max(axis=0)

    traj = nfm5618.hypervolume_trajectory(recorder.history_f, fmin, fmax)
    plateau = nfm5618.evaluate_plateau(traj)
    front_norm = nfm5618.normalize(front, fmin, fmax)

    # (a′) resampling-null convergence: GD(front@N-10, final) <= NN-RMS(final).
    gen90_front = nfm5618.non_dominated_front(recorder.history_f[N_GEN - 11])
    gd90 = nfm5618.generational_distance(
        nfm5618.normalize(gen90_front, fmin, fmax), front_norm
    )
    spacing = nn_rms(front_norm)

    front_g = front_g_matrix(result, problem, front_x)
    feasible_all = bool(np.all(front_g <= 0.0))

    front_positive = -front
    stop_rules = nfm5618.evaluate_stop_rules(front, front_norm, plateau)

    # Surrogate-active self-check, evaluated AFTER the run (per protocol;
    # _temp_model populates lazily on first use).
    evaluator = problem._ml_evaluator
    surrogate_active = bool(
        evaluator is not None
        and evaluator._use_ml_surrogate
        and evaluator._temp_model is not None
    )
    if not surrogate_active:
        stop_rules.append("surrogate_fell_back_to_synthetic")

    # Full-front v2.0 confidence sweep — ADR-021 floor report (not TOP-3 only).
    comps = problem._build_compositions(front_x)
    front_proba = phase["model"].predict_proba(
        batch_compute_ml_features(comps)[list(ML_FEATURE_NAMES)].to_numpy(
            dtype=np.float64
        )
    )
    front_conf = np.maximum(front_proba[:, 0], front_proba[:, 1])
    n_low = int(np.sum(front_conf < LOW_CONFIDENCE_THRESHOLD))

    g_margins = -front_g
    floor_report = {
        name: {
            "min": round(float(g_margins[:, i].min()), 6),
            "median": round(float(np.median(g_margins[:, i])), 6),
            "max": round(float(g_margins[:, i].max()), 6),
        }
        for i, name in enumerate(CONSTRAINT_NAMES)
    }

    results = {
        "label": "[CONFIRMATORY-RUN]",
        "carrier": "NFM-6151",
        "track": "promotion-gated evidence run — dispatch/promotion decision "
        "belongs to NDE/CTO post-evidence",
        "prereg_revision": PREREG_REVISION,
        "approval_marker_comment": APPROVAL_MARKER_COMMENT,
        "config": {
            "pop_size": POP_SIZE,
            "n_gen": N_GEN,
            "seed": SEED,
            "temp_surrogate": "origin/main default artifact "
            "temp_predictor_v01.joblib (unchanged lineage surface)",
            "phase_detail_surrogate": "Petrov PhaseClassifier v2.0 via locked "
            "8-feature schema (compute_ml_features); v1.0.0 superseded, cited "
            "nowhere",
            "boundary": "full 7-element (Mo/Nb/V/Ti/Zr/Cr free, xl=0.0, "
            "xu=0.20 each)",
            "convergence_rule": "NFM-5625 (a′) resampling-null: "
            "GD(front@N-10, final) <= NN-RMS(final front)",
        },
        "environment": {
            "python": sys.version.split()[0],
            "pymoo": __import__("pymoo").__version__,
            "numpy": np.__version__,
            "sklearn": __import__("sklearn").__version__,
            "platform": platform.platform(),
        },
        "artifact_provenance": {
            "phase_classifier_v2_joblib_sha256": phase["artifact_sha256"],
            "phase_classifier_v2_metrics_sha256": phase["metrics_sha256"],
            "temp_predictor_v01_sha256": sha256_of(TEMP_V01_PATH),
            "phase_metrics_macro_f1": phase["metrics"]["cv_macro_avg_f1"],
            "phase_metrics_M_recall": phase["metrics"][
                "per_class_recall_overall"
            ]["M"],
        },
        "wall_seconds": round(wall_s, 3),
        "runtime_target_s": RUNTIME_TARGET_S,
        "surrogate_active": surrogate_active,
        "evaluations": eval_count,
        "pareto_front_size": int(front.shape[0]),
        "full_front_feasible": feasible_all,
        "feasibility_fraction": round(
            float(np.mean(np.all(front_g <= 0.0, axis=1))), 6
        ),
        "floor_margins_full_front": floor_report,
        "per_axis_spans": {
            name: {
                "min": round(float(front_positive[:, i].min()), 6),
                "max": round(float(front_positive[:, i].max()), 6),
            }
            for i, name in enumerate(OBJECTIVE_NAMES)
        },
        "hv_trajectory_every10_descriptive": [
            round(traj[i], 6) for i in range(9, N_GEN, 10)
        ],
        "convergence_a_prime": {
            "gd_gen90_vs_final": round(gd90, 6),
            "final_front_nn_rms": round(spacing, 6),
            "ratio_gd_over_nn_rms": round(gd90 / spacing, 4) if spacing else None,
            "criterion_met": bool(gd90 <= spacing),
            "rule": "NFM-5625 (a′); cites verdict 48b3fe8c; no grandfathering",
        },
        "stop_rules_fired": stop_rules,
        "adr021_full_front": {
            "threshold": LOW_CONFIDENCE_THRESHOLD,
            "n_points": int(front.shape[0]),
            "n_low_confidence": n_low,
            "confidence_min": round(float(front_conf.min()), 6),
            "confidence_median": round(float(np.median(front_conf)), 6),
            "confidence_max": round(float(front_conf.max()), 6),
        },
        "top3": top3_rows(front_positive, front_x, phase),
        "reproduction_check": reproduction_row(
            problem, front_positive, front_norm, fmin, fmax, phase
        ),
        "front_positive_6dp": [
            [round(float(v), 6) for v in row] for row in front_positive
        ],
    }
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
