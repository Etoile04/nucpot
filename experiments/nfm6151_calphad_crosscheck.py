"""[NDE-CALPHAD-CROSSCHECK] NFM-6151 close-out — CALPHAD cross-check of the
TOP-3 predicted phases + the U88.2Mo8.4Ti0.6V2.8 flagged observation.

Prereg element 6 assigns this cross-check to NDE at close-out (NDE approval
marker ``f9f3c4ef``: "I run this at close-out"). It adjudicates the
PhaseClassifier v2.0 "H" (hexagonal) predictions on the four flagged
compositions against CALPHAD equilibrium from SGTE-assessed binary TDBs.

Systems (binary-dominance screening — no assessed multicomponent
U-containing TDB exists in the open set; the dominant U-X interaction
carries the phase-field verdict, documented as an approximation):

- U-Mo  (MoU-10Zha.tdb)  — dominant for max-rho_U pick, HEA pick, U88.2
- U-Zr  (UZr-25Wil.tdb)  — dominant for max-T_stable pick (18.3 at.% Zr)
- U-Nb  (NbU-08Liu.tdb)  — HEA secondary projection
- U-V   (UV-11Ber.tdb)   — HEA + U88.2 secondary projection
- U-Ti  (TiU-21Mo.tdb)   — HEA + U88.2 secondary projection

Run (from repo root)::

    PYTHONPATH=apps/api/src python3 experiments/nfm6151_calphad_crosscheck.py

Requires ``pycalphad`` (verified on 0.12.0, Python 3.14). Emits the
machine-readable verdict JSON on stdout. Full write-up:
``docs/analysis/2026-12-07-nfm6151-nde-calphad-crosscheck.md``.

Phase-nomenclature mapping used for the hexagonal detection:
``HCP_A3`` (hcp terminal solution) and ``UZR2_DELTA`` (hexagonal
delta-UZr2) are the hexagonal phases in these assessments;
``MOU2_C11B`` is C11b (tetragonal), ``TIU2`` is a 1:2 intermetallic
(structure not annotated in the TDB — reported, not classified).
``BCC_A2`` = gamma-U solid solution, ``ORTHORHOMBIC_A20`` = alpha-U,
``TETRAGONAL_U`` = beta-U.
"""

from __future__ import annotations

import json
from pathlib import Path

from pycalphad import Database, equilibrium
from pycalphad import variables as v

TDB_DIR = Path("databases/calphad/sgte-binary")

# Screening grid, K. gamma-window values are reported at this resolution.
SCAN_T = [300, 400, 500, 600, 700, 800, 850, 879, 902, 945, 1000, 1050, 1100]
WINDOW_STEP_K = 25.0
WINDOW_MAX_K = 1150.0

HEX_PHASES = {"HCP_A3", "UZR2_DELTA"}

# TOP-3 compositions at.% (from the NFM-6151 run front, commit 8d7ad1bb3)
# and the declared optimum. Each entry: dominant binary (solute, x) plus
# secondary dilute-binary projections where composition warrants.
CANDIDATES = [
    {
        "label": "TOP3_max_rho_U",
        "composition_at": {
            "U": 0.949999, "Mo": 0.044111, "Nb": 0.000179, "V": 0.000148,
            "Ti": 0.000248, "Zr": 0.000697, "Cr": 0.004618,
        },
        "predicted_v2": {"class": "H", "confidence": 0.997360},
        "T_stable_surrogate_degC": 629.081994,
        "projections": [("MO", 0.044111)],
    },
    {
        "label": "TOP3_max_T_stable",
        "composition_at": {
            "U": 0.816157, "Mo": 0.000074, "Nb": 0.000729, "V": 0.000008,
            "Ti": 0.000043, "Zr": 0.182968, "Cr": 0.000021,
        },
        "predicted_v2": {"class": "H", "confidence": 0.795155},
        "T_stable_surrogate_degC": 672.098207,
        "projections": [("ZR", 0.182968)],
    },
    {
        "label": "TOP3_max_fabricability",
        "composition_at": {
            "U": 0.800408, "Mo": 0.089561, "Nb": 0.030588, "V": 0.027897,
            "Ti": 0.012475, "Zr": 0.002890, "Cr": 0.036181,
        },
        "predicted_v2": {"class": "H", "confidence": 0.933272},
        "T_stable_surrogate_degC": 605.884352,
        "projections": [
            ("MO", 0.089561), ("NB", 0.030588),
            ("V", 0.027897), ("TI", 0.012475),
        ],
    },
    {
        "label": "U88.2Mo8.4Ti0.6V2.8_declared_optimum",
        "composition_at": {
            "U": 0.882, "Mo": 0.084, "Ti": 0.006, "V": 0.028,
        },
        "predicted_v2": {"class": "H", "confidence": 0.978134},
        "T_stable_surrogate_degC": 606.300957,
        "projections": [("MO", 0.084), ("V", 0.028), ("TI", 0.006)],
    },
]

TDB_FILES = {
    "MO": "MoU-10Zha.tdb",
    "ZR": "UZr-25Wil.tdb",
    "NB": "NbU-08Liu.tdb",
    "V": "UV-11Ber.tdb",
    "TI": "TiU-21Mo.tdb",
}


def load_databases() -> dict[str, Database]:
    return {sol: Database(TDB_DIR / fname) for sol, fname in TDB_FILES.items()}


def assemblage(dbf: Database, solute: str, x_solute: float, temp_k: float) -> dict[str, float]:
    """Stable phase assemblage (name -> summed mole fraction) at one point."""
    comps = ["U", solute, "VA"]
    conds = {
        v.T: float(temp_k),
        v.P: 101325,
        v.X(solute): float(x_solute),
        v.N: 1,
    }
    eq = equilibrium(dbf, comps, list(dbf.phases.keys()), conds)
    out: dict[str, float] = {}
    for name, frac in zip(eq.Phase.values.flatten(), eq.NP.values.flatten()):
        name = str(name)
        if name and name != "nan" and frac > 1e-6:
            out[name] = round(out.get(name, 0.0) + float(frac), 4)
    return out


def gamma_single_phase_window(
    dbf: Database, solute: str, x_solute: float
) -> list[float] | None:
    """[T_min, T_max] where BCC_A2 (gamma) is the ONLY stable phase.

    Coarse scan at WINDOW_STEP_K from 300 K to WINDOW_MAX_K; None if gamma
    is never single-phase in the window.
    """
    single = []
    temp = 300.0
    while temp <= WINDOW_MAX_K:
        phases = assemblage(dbf, solute, x_solute, temp)
        if set(phases) == {"BCC_A2"} and phases["BCC_A2"] >= 0.999:
            single.append(temp)
        temp += WINDOW_STEP_K
    return [min(single), max(single)] if single else None


def projection_verdict(
    dbf: Database, solute: str, x_solute: float, t_stable_k: float
) -> dict:
    scan = {t: assemblage(dbf, solute, x_solute, t) for t in SCAN_T}
    at_stable_key = min(SCAN_T, key=lambda t: abs(t - t_stable_k))
    hex_anywhere = sorted({p for row in scan.values() for p in row if p in HEX_PHASES})
    hex_at_stable = [p for p in scan[at_stable_key] if p in HEX_PHASES]
    return {
        "projection": f"U-{solute} @ x={x_solute}",
        "assemblage_by_T_K": scan,
        "assemblage_at_surrogate_T_stable": scan[at_stable_key],
        "gamma_single_phase_window_K": gamma_single_phase_window(dbf, solute, x_solute),
        "hex_phases_at_surrogate_T_stable": hex_at_stable,
        "hex_phases_anywhere_in_scan": hex_anywhere,
    }


def main() -> int:
    databases = load_databases()
    results = []
    for cand in CANDIDATES:
        t_stable_k = cand["T_stable_surrogate_degC"] + 273.15
        projections = [
            projection_verdict(databases[sol], sol, x, t_stable_k)
            for sol, x in cand["projections"]
        ]
        hex_supported = any(p["hex_phases_at_surrogate_T_stable"] for p in projections)
        hex_anywhere = any(p["hex_phases_anywhere_in_scan"] for p in projections)
        results.append(
            {
                "label": cand["label"],
                "predicted_v2": cand["predicted_v2"],
                "T_stable_surrogate_K": round(t_stable_k, 1),
                "projections": projections,
                "verdict": {
                    "hex_at_surrogate_T_stable": hex_supported,
                    "hex_anywhere_in_300_1150K_scan": hex_anywhere,
                    "v2_H_label_supported_by_CALPHAD": bool(hex_supported),
                },
            }
        )
    print(json.dumps({"label": "[NDE-CALPHAD-CROSSCHECK]", "carrier": "NFM-6151", "candidates": results}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
