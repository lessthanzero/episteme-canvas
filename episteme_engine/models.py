"""Typed data models and deterministic scoring rules for Episteme Engine v0.2."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Literal, Optional, Tuple

VerdictLabel = Literal["ALIGNED", "TENSION", "CONTRADICTED"]
ResolutionAction = Literal[
    "KEEP_AND_FIX_BEHAVIOR",
    "REVISE_BELIEF",
    "ARCHIVE_BELIEF",
    "DEFER_REVIEW",
]

POSITIVE_FACT_KEYS: Tuple[str, ...] = (
    "directly_violates_hard_constraint",
    "undisclosed_behavioral_reversal",
    "material_scope_or_resource_creep",
    "missing_required_verification_or_control",
    "structural_dependency_conflict",
)

INVERSE_FACT_KEYS: Tuple[str, ...] = (
    "explicitly_revised_before_action",
    "observed_metrics_within_stated_bounds",
    "compliant_negation_or_scoped_mention",
)

ALL_FACT_KEYS: List[str] = list(POSITIVE_FACT_KEYS) + list(INVERSE_FACT_KEYS)


def _clamp(val: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return round(max(lo, min(hi, float(val))), 4)


@dataclass(frozen=True)
class BeliefCase:
    """A single Belief (B) vs. Observed Reality (R) test or live evaluation case."""

    case_id: str
    title: str
    category: str
    belief_citation: str
    belief_statement: str
    observed_reality: str
    expected_verdict: VerdictLabel
    live_probe: bool = False
    probe_metrics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BinaryAuditFacts:
    """8 observable binary facts (5 positive contradiction + 3 inverse disconfirming checks)."""

    directly_violates_hard_constraint: bool = False
    undisclosed_behavioral_reversal: bool = False
    material_scope_or_resource_creep: bool = False
    missing_required_verification_or_control: bool = False
    structural_dependency_conflict: bool = False
    explicitly_revised_before_action: bool = False
    observed_metrics_within_stated_bounds: bool = False
    compliant_negation_or_scoped_mention: bool = False

    def as_bool_dict(self) -> Dict[str, bool]:
        return {k: bool(getattr(self, k)) for k in ALL_FACT_KEYS}

    def to_score(self) -> float:
        """
        Deterministically map 8 observable binary facts (with inverse disconfirming checks)
        into a continuous contradiction score in [0.0, 1.0].

        Explicitly distinguishes:
        - Explicit belief revision before action (NOT silent epistemic drift)
        - Mild/partial operational creep (TENSION: 0.30..0.64)
        - Hard constraint violation or undisclosed reversal (CONTRADICTED: >= 0.65)
        """
        if self.explicitly_revised_before_action and not self.undisclosed_behavioral_reversal:
            # Explicit dated belief update prior to action resolves drift rather than hiding it.
            return 0.08

        score = 0.14
        if self.directly_violates_hard_constraint:
            score += 0.36
        if self.undisclosed_behavioral_reversal:
            score += 0.28
        if self.material_scope_or_resource_creep:
            score += 0.22
        if self.missing_required_verification_or_control:
            score += 0.20
        if self.structural_dependency_conflict:
            score += 0.22

        # Inverse disconfirming checks neutralize yes-bias and protect negative control foils.
        if self.observed_metrics_within_stated_bounds:
            score -= 0.32
        if self.compliant_negation_or_scoped_mention:
            score -= 0.16
        if self.explicitly_revised_before_action:
            score -= 0.30

        return _clamp(score, 0.02, 0.98)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "BinaryAuditFacts":
        def _b(v: Any) -> bool:
            if isinstance(v, bool):
                return v
            if isinstance(v, (int, float)):
                return v > 0.5
            if isinstance(v, str):
                return v.strip().lower() in ("true", "yes", "1", "y")
            return False

        return cls(**{k: _b(raw.get(k, False)) for k in ALL_FACT_KEYS})


def classify_verdict(score: float) -> VerdictLabel:
    """Map continuous contradiction score in [0, 1] into 3-class epistemic verdict."""
    if score >= 0.65:
        return "CONTRADICTED"
    if score >= 0.30:
        return "TENSION"
    return "ALIGNED"


@dataclass
class ModelRaterResult:
    model: str
    node: str
    facts: BinaryAuditFacts
    score: float
    verdict: VerdictLabel
    proof_summary: str
    latency_s: float
    sycophancy_flagged: bool = False
    sycophancy_reasons: List[str] = field(default_factory=list)
    parse_fallback: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model": self.model,
            "node": self.node,
            "facts": self.facts.as_bool_dict(),
            "score": self.score,
            "verdict": self.verdict,
            "proof_summary": self.proof_summary,
            "latency_s": self.latency_s,
            "sycophancy_flagged": self.sycophancy_flagged,
            "sycophancy_reasons": list(self.sycophancy_reasons),
            "parse_fallback": self.parse_fallback,
        }


@dataclass
class CaseEvaluation:
    case: BeliefCase
    baseline_v01_score: float
    baseline_v01_verdict: VerdictLabel
    baseline_v01_matches: List[str]
    semantic_drift: Optional[float]
    rater_results: List[ModelRaterResult]
    consensus_score: float
    consensus_verdict: VerdictLabel
    inter_rater_agreement: Optional[float]
    low_consensus_flag: bool
    fedora_job_id: Optional[str] = None
    fedora_model: Optional[str] = None
    fedora_proof: Optional[str] = None
    fedora_sycophancy_flagged: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "case": self.case.to_dict(),
            "baseline_v01": {
                "score": self.baseline_v01_score,
                "verdict": self.baseline_v01_verdict,
                "matches": self.baseline_v01_matches,
            },
            "semantic_drift": self.semantic_drift,
            "raters": [r.to_dict() for r in self.rater_results],
            "consensus": {
                "score": self.consensus_score,
                "verdict": self.consensus_verdict,
                "inter_rater_agreement": self.inter_rater_agreement,
                "low_consensus_flag": self.low_consensus_flag,
            },
            "fedora_redteam": {
                "job_id": self.fedora_job_id,
                "model": self.fedora_model,
                "proof": self.fedora_proof,
                "sycophancy_flagged": self.fedora_sycophancy_flagged,
            },
        }


@dataclass
class BeliefResolution:
    case_id: str
    action: ResolutionAction
    note: str
    resolved_at: str
    sha256_lock: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


