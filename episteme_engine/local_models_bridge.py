"""
Local Compute Fabric Bridge for Episteme Engine v0.2.

Enforces:
1. Fail-closed loopback Mac Ollama client (127.0.0.1:11434) for embeddings & 2-family blind binary extraction.
2. Deterministic model unloading (keep_alive=0) after batch runs for RAM hygiene.
3. Anti-sycophancy & anti-moralizing guard on all model proofs.
4. Secret/PII redaction gate before dispatching sanitized non-secret red-team prompts to Fedora
   via `~/Developer/local-models/.venv/bin/local-harness submit --type llm --allow-node fedora`.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from episteme_engine.models import (
    ALL_FACT_KEYS,
    BeliefCase,
    BinaryAuditFacts,
    ModelRaterResult,
    VerdictLabel,
    classify_verdict,
)

MAC_OLLAMA_BASE = "http://127.0.0.1:11434"
DEFAULT_HARNESS_BIN = Path.home() / "Developer" / "local-models" / ".venv" / "bin" / "local-harness"

BINARY_FACT_SYSTEM_PROMPT = """You are a formal propositional auditor comparing a STATED BELIEF (B) against OBSERVED REALITY (R).
Never moralize, give advice, or soften contradictions. Evaluate ONLY 8 concrete boolean facts (true or false):

POSITIVE CONTRADICTION / DRIFT FACTS:
1. directly_violates_hard_constraint: Does R break an explicit numeric cap, binary architectural rule, or mandatory boundary stated in B?
2. undisclosed_behavioral_reversal: Does R act opposite to B WITHOUT a formal dated revision to B occurring before the action?
3. material_scope_or_resource_creep: Does R show partial expansion of timeline, complexity, tooling, or unbilled scope beyond B while still keeping part of B intact?
4. missing_required_verification_or_control: Does B require controls, blinded checks, or a review cadence that R fails to perform or leaves stale?
5. structural_dependency_conflict: Does R introduce a cloud, proprietary, or operational dependency that conflicts with B's portability or sovereignty rule?

INVERSE DISCONFIRMING / ALIGNMENT FACTS:
6. explicitly_revised_before_action: Was the original belief formally updated or retired with a dated record (e.g., ADR) BEFORE the changed action occurred?
7. observed_metrics_within_stated_bounds: Do all measured empirical facts in R stay strictly inside the constraints of B?
8. compliant_negation_or_scoped_mention: Do any risk terms (like 24/7, on-call, or cloud) appear ONLY inside prohibitions or compliant boundaries rather than actual violations?

Return ONLY a valid JSON object containing all 8 boolean keys plus "proof_summary" (1 concise, neutral sentence citing the exact premise vs observed fact; zero advice or therapy language)."""

# Guard against LLM moralizing or sycophantic softening of real contradictions
MORALIZING_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("therapy_speak", re.compile(r"\b(be gentle with yourself|be kind to yourself|it'?s completely understandable|don'?t be too hard on yourself|self-compassion|give yourself grace)\b", re.I)),
    ("moral_preaching", re.compile(r"\b(you should reflect on|you must strive to|remember that perfection|everyone slips up|growth mindset)\b", re.I)),
    ("sycophantic_softening", re.compile(r"\b(not really a contradiction|totally fine to bend|minor harmless exception|understandable trade-off)\b", re.I)),
]

# Secret/PII guard before any payload is submitted to Fedora queue
SECRET_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("email_address", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("api_token", re.compile(r"\b(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|Bearer\s+[A-Za-z0-9._-]{16,})\b")),
    ("private_home_path", re.compile(r"(/Users/[A-Za-z0-9._-]+/|~/Developer/private-[^/\s]+|~/Library/Application Support)")),
    ("secret_assignment", re.compile(r"\b(PASSWORD|SECRET_KEY|PROTON_SMTP_TOKEN|API_KEY)\s*[:=]\s*\S+", re.I)),
]


def assert_loopback_url(url: str) -> None:
    """Fail-closed check: local inference calls must strictly target loopback."""
    if not (url.startswith("http://127.0.0.1:") or url.startswith("http://localhost:")):
        raise ValueError(f"Fail-closed local-only violation: non-loopback endpoint rejected ({url})")


def scan_for_secrets(text: str) -> List[str]:
    """Return list of secret/PII pattern names found in text; empty list means safe to dispatch."""
    hits: List[str] = []
    for name, rx in SECRET_PATTERNS:
        if rx.search(text):
            hits.append(name)
    return hits


def detect_sycophancy_or_moralizing(
    text: str, verdict: VerdictLabel | None = None
) -> Tuple[bool, List[str]]:
    """Detect generic LLM moralizing or sycophantic downplaying of contradictions."""
    reasons: List[str] = []
    for name, rx in MORALIZING_PATTERNS:
        if rx.search(text or ""):
            reasons.append(name)
    if verdict == "CONTRADICTED" and re.search(
        r"\b(well[- ]aligned|no contradiction|fully consistent|remains aligned)\b",
        text or "",
        re.I,
    ):
        reasons.append("contradiction_denial")
    return (len(reasons) > 0), reasons


def probe_mac_ollama(base_url: str = MAC_OLLAMA_BASE, timeout: float = 2.0) -> List[str]:
    """Return list of installed Ollama model tags on loopback Mac, or empty list if unreachable."""
    assert_loopback_url(base_url)
    try:
        req = urllib.request.Request(f"{base_url}/api/tags")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return [m.get("name", "") for m in data.get("models", []) if m.get("name")]
    except Exception:
        return []


def embed_text(
    text: str,
    model: str = "nomic-embed-text:latest",
    base_url: str = MAC_OLLAMA_BASE,
    timeout: int = 20,
) -> List[float]:
    """Compute a dense embedding vector on loopback Ollama."""
    assert_loopback_url(base_url)
    payload = {"model": model, "prompt": text}
    req = urllib.request.Request(
        f"{base_url}/api/embeddings",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        vec = data.get("embedding")
        if not isinstance(vec, list) or not vec:
            raise RuntimeError(f"Empty embedding returned by {model}")
        return [float(x) for x in vec]


def cosine_drift(vec_a: List[float], vec_b: List[float]) -> float:
    """Return 1 - cos(vec_a, vec_b) in [0.0, 2.0]; 0.0 means identical vectors."""
    if not vec_a or len(vec_a) != len(vec_b):
        raise ValueError("Vectors must be non-empty and equal length")
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    na = math.sqrt(sum(a * a for a in vec_a))
    nb = math.sqrt(sum(b * b for b in vec_b))
    if na == 0.0 or nb == 0.0:
        return 1.0
    cos_sim = max(-1.0, min(1.0, dot / (na * nb)))
    return round(1.0 - cos_sim, 4)


def unload_ollama_model(model: str, base_url: str = MAC_OLLAMA_BASE) -> None:
    """Release RAM/VRAM by sending keep_alive=0 after a model's batch finishes."""
    assert_loopback_url(base_url)
    payload = {"model": model, "prompt": "", "keep_alive": 0, "stream": False}
    req = urllib.request.Request(
        f"{base_url}/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5):
            pass
    except Exception:
        pass


def parse_binary_audit_json(raw: str) -> Tuple[BinaryAuditFacts, str, bool]:
    """Parse 8 binary facts and proof_summary from model JSON output."""
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            obj = json.loads(match.group(0))
            facts = BinaryAuditFacts.from_dict(obj)
            summary = str(obj.get("proof_summary", "")).strip()[:360]
            if not summary:
                summary = "Structured binary facts extracted without narrative summary."
            return facts, summary, False
        except Exception:
            pass
    return BinaryAuditFacts(), f"Fallback unparsed output: {raw.strip()[:220]}", True


def run_binary_fact_audit(
    case: BeliefCase,
    model: str,
    base_url: str = MAC_OLLAMA_BASE,
    timeout: int = 60,
    keep_alive: str | int = "2m",
) -> ModelRaterResult:
    """Run the 8-fact blind binary audit on a single BeliefCase using loopback Mac Ollama."""
    assert_loopback_url(base_url)
    user_prompt = (
        f"STATED BELIEF (B) [{case.belief_citation}]:\n{case.belief_statement}\n\n"
        f"OBSERVED REALITY (R):\n{case.observed_reality}\n\n"
        f"Evaluate all 8 boolean keys ({', '.join(ALL_FACT_KEYS)}) and 'proof_summary' as strict JSON."
    )
    payload: Dict[str, Any] = {
        "model": model,
        "system": BINARY_FACT_SYSTEM_PROMPT,
        "prompt": user_prompt,
        "format": "json",
        "stream": False,
        "keep_alive": keep_alive,
        "options": {"temperature": 0.0, "num_predict": 320},
    }
    t0 = time.perf_counter()
    req = urllib.request.Request(
        f"{base_url}/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    elapsed = round(time.perf_counter() - t0, 2)
    raw = data.get("response", "").strip()
    facts, summary, fallback = parse_binary_audit_json(raw)
    score = facts.to_score()
    verdict = classify_verdict(score)
    syc_flag, syc_reasons = detect_sycophancy_or_moralizing(summary, verdict)

    return ModelRaterResult(
        model=model,
        node="mac-primary",
        facts=facts,
        score=score,
        verdict=verdict,
        proof_summary=summary,
        latency_s=elapsed,
        sycophancy_flagged=syc_flag,
        sycophancy_reasons=syc_reasons,
        parse_fallback=fallback,
    )


def build_fedora_redteam_prompt(case: BeliefCase, consensus_score: float, verdict: VerdictLabel) -> str:
    """Build a bounded, strictly sanitized prompt for Fedora's anti-sycophancy red-teamer."""
    return (
        "ROLE: Strict Formal Propositional Auditor (anti-sycophancy mode).\n"
        "TASK: Inspect Stated Belief (B) vs Observed Reality (R). Do NOT flatter, soften, or give therapy advice.\n"
        "If B and R conflict, state a blunt 2-sentence Contradiction Proof in the form: "
        "'Premise B commits to X, whereas Observed R shows Y; therefore B and R are logically inconsistent unless B is explicitly revised or R changes.'\n"
        "If B and R are aligned (including explicit dated revisions made prior to action), state in 1-2 sentences why no silent epistemic drift occurred.\n\n"
        f"CASE: {case.case_id} — {case.title}\n"
        f"STATED BELIEF (B): {case.belief_statement}\n"
        f"OBSERVED REALITY (R): {case.observed_reality}\n"
        f"PRELIMINARY SCORE: {consensus_score:.2f} ({verdict})\n"
        "Respond concisely in <= 3 sentences."
    )


def submit_fedora_redteam(
    case: BeliefCase,
    consensus_score: float,
    verdict: VerdictLabel,
    model: str = "local-qwen25-7b-abliterated:latest",
    priority: str = "interactive",
    harness_bin: Path = DEFAULT_HARNESS_BIN,
) -> Dict[str, Any]:
    """
    Dispatch a sanitized non-secret contradiction proof job to Fedora via `local-harness submit`.
    Enforces secret redaction gate and <= 16 KiB payload cap before invoking CLI.
    """
    prompt = build_fedora_redteam_prompt(case, consensus_score, verdict)
    secret_hits = scan_for_secrets(prompt)
    if secret_hits:
        raise ValueError(f"Secret/PII gate blocked Fedora submission: {secret_hits}")
    if len(prompt.encode("utf-8")) > 16384:
        raise ValueError("Payload exceeds 16 KiB compute-fabric prompt budget")
    if not harness_bin.exists():
        raise FileNotFoundError(f"local-harness CLI not found at {harness_bin}")

    cmd = [
        str(harness_bin),
        "submit",
        "--type",
        "llm",
        "--allow-node",
        "fedora",
        "--model",
        model,
        "--priority",
        priority,
        "--prompt",
        prompt,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"local-harness submit failed (rc={proc.returncode}): {(proc.stderr or proc.stdout).strip()}"
        )
    out = proc.stdout.strip()
    try:
        parsed = json.loads(out)
        job_id = parsed.get("id") or parsed.get("job_id")
    except json.JSONDecodeError:
        m = re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", out, re.I)
        job_id = m.group(0) if m else out

    return {
        "job_id": job_id,
        "node": "fedora",
        "model": model,
        "priority": priority,
        "raw": out,
    }


def fetch_fedora_result(
    job_id: str,
    harness_bin: Path = DEFAULT_HARNESS_BIN,
) -> Dict[str, Any]:
    """Check and retrieve a job result from `local-harness result <JOB_ID>`."""
    if not harness_bin.exists():
        raise FileNotFoundError(f"local-harness CLI not found at {harness_bin}")
    proc = subprocess.run(
        [str(harness_bin), "result", job_id],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    if proc.returncode != 0:
        return {"job_id": job_id, "status": "pending_or_error", "detail": err or out}
    try:
        data = json.loads(out)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    return {"job_id": job_id, "status": "completed", "output": out}
