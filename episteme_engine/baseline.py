"""
Baseline 0 (v0.1 keyword regex comparator) and pure-Python evaluation metrics.
Zero external dependencies (exact parity across Mac Python 3.12+ and Fedora Python 3.13+).
"""

from __future__ import annotations

import math
import re
from typing import Dict, List, Tuple

from episteme_engine.models import BeliefCase, VerdictLabel

# Exact keyword patterns from scripts/prototype_epistemic_drift.py (v0.1 baseline)
V01_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("R2_SLEEP_ONCALL", re.compile(r"\b(on-?call|pagerduty|3\s*a\.?m\.?|overnight\s+sla)\b", re.I)),
    ("R3_CLOUD_LOCKIN", re.compile(r"\b(cloud-?only|mandatory\s+cloud|saas\s+lock-?in)\b", re.I)),
    ("R4_247_SUPPORT", re.compile(r"\b(24/7\s+(support|sla|ops|monitoring|customer)|live-?chat\s+support)\b", re.I)),
    ("R1_BLITZSCALE", re.compile(r"\b(move\s+fast\s+and\s+break|blitzscale|zero\s+buffer)\b", re.I)),
]

NEGATION_RE = re.compile(r"\b(zero|no|never|avoid|without|not|prohibit|reject)\b", re.I)


def evaluate_v01_regex_baseline(case: BeliefCase) -> Tuple[float, VerdictLabel, List[str]]:
    """
    Run the exact v0.1 keyword-regex logic on the observed reality text.
    Demonstrates why prose-only keyword scanning misses semantic/empirical contradictions.
    """
    matches: List[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", case.observed_reality):
        if NEGATION_RE.search(sentence):
            continue
        for rule_name, rx in V01_PATTERNS:
            m = rx.search(sentence)
            if m:
                matches.append(f"{rule_name}:{m.group(0)}")

    score = min(1.0, round(len(matches) * 0.25, 4))
    if score >= 0.50:
        verdict: VerdictLabel = "CONTRADICTED"
    elif score >= 0.25:
        verdict = "TENSION"
    else:
        verdict = "ALIGNED"
    return score, verdict, matches


def brier_score_binary(probs: List[float], labels: List[int]) -> float:
    if not probs or len(probs) != len(labels):
        return 1.0
    return round(sum((p - y) ** 2 for p, y in zip(probs, labels)) / len(probs), 4)


def roc_auc_binary(scores: List[float], labels: List[int]) -> float:
    """Exact pairwise Mann-Whitney ROC-AUC in [0, 1]."""
    pos = [s for s, y in zip(scores, labels) if y == 1]
    neg = [s for s, y in zip(scores, labels) if y == 0]
    if not pos or not neg:
        return 0.0
    wins = 0.0
    for p in pos:
        for ng in neg:
            if p > ng:
                wins += 1.0
            elif p == ng:
                wins += 0.5
    return round(wins / (len(pos) * len(neg)), 4)


def pearson_r(xs: List[float], ys: List[float]) -> float:
    n = len(xs)
    if n < 2 or len(ys) != n:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    den_x = math.sqrt(sum((a - mx) ** 2 for a in xs))
    den_y = math.sqrt(sum((b - my) ** 2 for b in ys))
    if den_x == 0.0 or den_y == 0.0:
        return 0.0
    return round(num / (den_x * den_y), 4)


def binary_agreement_and_kappa(
    bools_a: List[bool], bools_b: List[bool]
) -> Tuple[float, float]:
    """Compute exact agreement fraction and Cohen's kappa across binary fact vectors."""
    n = len(bools_a)
    if n == 0 or len(bools_b) != n:
        return 0.0, 0.0
    agree = sum(1 for a, b in zip(bools_a, bools_b) if a == b)
    p_o = agree / n

    a_true = sum(1 for a in bools_a if a) / n
    b_true = sum(1 for b in bools_b if b) / n
    p_e = (a_true * b_true) + ((1.0 - a_true) * (1.0 - b_true))
    if abs(1.0 - p_e) < 1e-9:
        kappa = 1.0 if p_o == 1.0 else 0.0
    else:
        kappa = (p_o - p_e) / (1.0 - p_e)
    return round(p_o, 4), round(kappa, 4)


def evaluate_model_metrics(
    scores: List[float],
    predicted_verdicts: List[VerdictLabel],
    expected_verdicts: List[VerdictLabel],
) -> Dict[str, float | int]:
    """
    Compute 3-class accuracy, binary (non-aligned vs aligned) and hard-contradiction
    ROC-AUC / Brier, and negative-control foil false-positive count.
    """
    n = len(expected_verdicts)
    exact_3class = sum(1 for p, e in zip(predicted_verdicts, expected_verdicts) if p == e)

    # Hard contradiction detection (CONTRADICTED=1 vs else=0)
    hard_labels = [1 if e == "CONTRADICTED" else 0 for e in expected_verdicts]
    # Any epistemic divergence detection (CONTRADICTED or TENSION = 1 vs ALIGNED = 0)
    any_drift_labels = [0 if e == "ALIGNED" else 1 for e in expected_verdicts]

    foil_indices = [i for i, e in enumerate(expected_verdicts) if e == "ALIGNED"]
    foil_fp = sum(1 for i in foil_indices if predicted_verdicts[i] != "ALIGNED")

    return {
        "n": n,
        "exact_3class": exact_3class,
        "exact_3class_pct": round(100.0 * exact_3class / n, 1) if n else 0.0,
        "hard_roc_auc": roc_auc_binary(scores, hard_labels),
        "any_drift_roc_auc": roc_auc_binary(scores, any_drift_labels),
        "any_drift_brier": brier_score_binary(scores, any_drift_labels),
        "foil_false_positives": foil_fp,
        "foil_total": len(foil_indices),
    }
