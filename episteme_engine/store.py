"""
Append-only SQLite WAL Belief Ledger & SHA-256 JSON Exporter for Episteme Engine v0.2.

Default DB location: ~/.local/share/episteme-canvas/episteme.db (strictly outside Git).
Override with EPISTEME_DB_PATH or --db for isolated tests.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from episteme_engine import __version__
from episteme_engine.models import BeliefResolution, CaseEvaluation, ResolutionAction

DEFAULT_DB_PATH = Path.home() / ".local" / "share" / "episteme-canvas" / "episteme.db"

SCHEMA = """
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS audit_runs (
    run_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    engine_version TEXT NOT NULL,
    mode TEXT NOT NULL,
    models_json TEXT NOT NULL,
    case_count INTEGER NOT NULL,
    dataset_sha256 TEXT NOT NULL,
    summary_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS case_evaluations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    expected_verdict TEXT NOT NULL,
    baseline_v01_score REAL NOT NULL,
    baseline_v01_verdict TEXT NOT NULL,
    semantic_drift REAL,
    consensus_score REAL NOT NULL,
    consensus_verdict TEXT NOT NULL,
    inter_rater_agreement REAL,
    low_consensus_flag INTEGER NOT NULL,
    payload_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_evals_run_case ON case_evaluations(run_id, case_id);

CREATE TABLE IF NOT EXISTS fedora_jobs (
    job_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    model TEXT NOT NULL,
    submitted_at TEXT NOT NULL,
    status TEXT NOT NULL,
    output_text TEXT,
    sycophancy_flagged INTEGER NOT NULL DEFAULT 0,
    fetched_at TEXT
);

CREATE TABLE IF NOT EXISTS belief_resolutions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL,
    action TEXT NOT NULL,
    note TEXT NOT NULL,
    resolved_at TEXT NOT NULL,
    sha256_lock TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_resolutions_case ON belief_resolutions(case_id);
"""


def resolve_db_path(explicit: Optional[Path] = None) -> Path:
    if explicit is not None:
        return explicit
    env = os.environ.get("EPISTEME_DB_PATH")
    if env:
        return Path(env)
    return DEFAULT_DB_PATH


def init_db(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def compute_sha256(obj: Any) -> str:
    canonical = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def persist_audit_run(
    run_id: str,
    mode: str,
    models: List[str],
    evaluations: List[CaseEvaluation],
    summary: Dict[str, Any],
    db_path: Optional[Path] = None,
) -> str:
    """Persist full audit run & per-case evaluations into SQLite WAL; returns dataset_sha256."""
    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    eval_dicts = [e.to_dict() for e in evaluations]
    dataset_sha = compute_sha256(eval_dicts)

    conn = init_db(db_path)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO audit_runs (
            run_id, created_at, engine_version, mode, models_json,
            case_count, dataset_sha256, summary_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            created_at,
            __version__,
            mode,
            json.dumps(models),
            len(evaluations),
            dataset_sha,
            json.dumps(summary),
        ),
    )

    for ev in evaluations:
        cur.execute(
            """
            INSERT INTO case_evaluations (
                run_id, case_id, expected_verdict, baseline_v01_score,
                baseline_v01_verdict, semantic_drift, consensus_score,
                consensus_verdict, inter_rater_agreement, low_consensus_flag, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                ev.case.case_id,
                ev.case.expected_verdict,
                ev.baseline_v01_score,
                ev.baseline_v01_verdict,
                ev.semantic_drift,
                ev.consensus_score,
                ev.consensus_verdict,
                ev.inter_rater_agreement,
                1 if ev.low_consensus_flag else 0,
                json.dumps(ev.to_dict()),
            ),
        )
        if ev.fedora_job_id:
            cur.execute(
                """
                INSERT OR REPLACE INTO fedora_jobs (
                    job_id, run_id, case_id, model, submitted_at, status, output_text, sycophancy_flagged
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ev.fedora_job_id,
                    run_id,
                    ev.case.case_id,
                    ev.fedora_model or "local-qwen25-7b-abliterated:latest",
                    created_at,
                    "completed" if ev.fedora_proof else "submitted",
                    ev.fedora_proof,
                    1 if ev.fedora_sycophancy_flagged else 0,
                ),
            )

    conn.commit()
    conn.close()
    return dataset_sha


def record_resolution(
    case_id: str,
    action: ResolutionAction,
    note: str,
    db_path: Optional[Path] = None,
) -> BeliefResolution:
    """Append an explicit dated human resolution to the WAL ledger."""
    resolved_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sha_lock = compute_sha256(
        {"case_id": case_id, "action": action, "note": note, "resolved_at": resolved_at}
    )
    conn = init_db(db_path)
    conn.execute(
        """
        INSERT INTO belief_resolutions (case_id, action, note, resolved_at, sha256_lock)
        VALUES (?, ?, ?, ?, ?)
        """,
        (case_id, action, note, resolved_at, sha_lock),
    )
    conn.commit()
    conn.close()
    return BeliefResolution(
        case_id=case_id,
        action=action,
        note=note,
        resolved_at=resolved_at,
        sha256_lock=sha_lock,
    )


def list_resolutions(
    case_id: Optional[str] = None, db_path: Optional[Path] = None
) -> List[BeliefResolution]:
    conn = init_db(db_path)
    cur = conn.cursor()
    if case_id:
        rows = cur.execute(
            "SELECT case_id, action, note, resolved_at, sha256_lock FROM belief_resolutions WHERE case_id = ? ORDER BY id ASC",
            (case_id,),
        ).fetchall()
    else:
        rows = cur.execute(
            "SELECT case_id, action, note, resolved_at, sha256_lock FROM belief_resolutions ORDER BY id ASC"
        ).fetchall()
    conn.close()
    return [
        BeliefResolution(
            case_id=r[0], action=r[1], note=r[2], resolved_at=r[3], sha256_lock=r[4]
        )
        for r in rows
    ]


def list_pending_fedora_jobs(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    conn = init_db(db_path)
    rows = conn.execute(
        "SELECT job_id, run_id, case_id, model, submitted_at, status, output_text, sycophancy_flagged FROM fedora_jobs ORDER BY submitted_at DESC"
    ).fetchall()
    conn.close()
    return [
        {
            "job_id": r[0],
            "run_id": r[1],
            "case_id": r[2],
            "model": r[3],
            "submitted_at": r[4],
            "status": r[5],
            "output_text": r[6],
            "sycophancy_flagged": bool(r[7]),
        }
        for r in rows
    ]


def update_fedora_job_result(
    job_id: str,
    status: str,
    output_text: Optional[str],
    sycophancy_flagged: bool,
    db_path: Optional[Path] = None,
) -> None:
    fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn = init_db(db_path)
    conn.execute(
        """
        UPDATE fedora_jobs
        SET status = ?, output_text = ?, sycophancy_flagged = ?, fetched_at = ?
        WHERE job_id = ?
        """,
        (status, output_text, 1 if sycophancy_flagged else 0, fetched_at, job_id),
    )
    conn.commit()
    conn.close()


def export_audit_json(
    out_path: Path,
    run_id: str,
    dataset_sha256: str,
    models: List[str],
    evaluations: List[CaseEvaluation],
    summary: Dict[str, Any],
    resolutions: List[BeliefResolution],
) -> None:
    """Export versioned JSON report ready for CLI inspection or Workbench UI."""
    payload = {
        "schema_version": __version__,
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dataset_sha256": dataset_sha256,
        "models": models,
        "summary": summary,
        "evaluations": [e.to_dict() for e in evaluations],
        "resolutions": [r.to_dict() for r in resolutions],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


VALID_VERDICTS = {"ALIGNED", "TENSION", "CONTRADICTED"}


def validate_report_payload(payload: Dict[str, Any]) -> List[str]:
    """Validate an exported BeliefAuditReport dict against the UI/engine contract.

    Returns a list of human-readable violation strings (empty list means valid).
    """
    errors: List[str] = []
    if not isinstance(payload, dict):
        return ["Root payload must be a JSON object."]

    for req_key in (
        "schema_version",
        "run_id",
        "generated_at",
        "dataset_sha256",
        "models",
        "summary",
        "evaluations",
        "resolutions",
    ):
        if req_key not in payload:
            errors.append(f"Missing top-level key: {req_key}")

    evals = payload.get("evaluations")
    if not isinstance(evals, list):
        errors.append("evaluations must be a list.")
        return errors

    for idx, ev in enumerate(evals):
        if not isinstance(ev, dict):
            errors.append(f"evaluations[{idx}] must be an object.")
            continue
        case = ev.get("case") or {}
        cid = case.get("case_id", f"index-{idx}")
        for ck in ("case_id", "title", "belief_citation", "belief_statement", "observed_reality"):
            if not isinstance(case.get(ck), str) or not case.get(ck):
                errors.append(f"{cid}: missing or non-string case.{ck}")

        sd = ev.get("semantic_drift")
        if sd is not None and not isinstance(sd, (int, float)):
            errors.append(f"{cid}: semantic_drift must be number or null, got {type(sd).__name__}")

        cons = ev.get("consensus") or {}
        cv = cons.get("verdict")
        if cv not in VALID_VERDICTS:
            errors.append(f"{cid}: consensus.verdict={cv!r} not in {sorted(VALID_VERDICTS)}")
        cs = cons.get("score")
        if not isinstance(cs, (int, float)) or not (0.0 <= float(cs) <= 1.0):
            errors.append(f"{cid}: consensus.score must be in [0, 1], got {cs!r}")

        raters = ev.get("raters")
        if not isinstance(raters, list):
            errors.append(f"{cid}: raters must be a list")
        else:
            for r_idx, r in enumerate(raters):
                if not isinstance(r, dict):
                    errors.append(f"{cid}: raters[{r_idx}] must be an object")
                    continue
                if r.get("verdict") not in VALID_VERDICTS:
                    errors.append(f"{cid}: raters[{r_idx}].verdict={r.get('verdict')!r} invalid")
                if not isinstance(r.get("facts"), dict):
                    errors.append(f"{cid}: raters[{r_idx}].facts must be an object")
                if not isinstance(r.get("latency_s"), (int, float)):
                    errors.append(f"{cid}: raters[{r_idx}].latency_s must be numeric")
                if not isinstance(r.get("proof_summary"), str):
                    errors.append(f"{cid}: raters[{r_idx}].proof_summary must be a string")

    return errors


def load_audit_run_payload(
    run_id: str, db_path: Optional[Path] = None
) -> Optional[Dict[str, Any]]:
    """Reconstruct a full BeliefAuditReport payload from SQLite WAL by run_id."""
    conn = init_db(db_path)
    cur = conn.cursor()
    row = cur.execute(
        "SELECT run_id, created_at, engine_version, models_json, dataset_sha256, summary_json FROM audit_runs WHERE run_id = ?",
        (run_id,),
    ).fetchone()
    if not row:
        conn.close()
        return None
    eval_rows = cur.execute(
        "SELECT payload_json FROM case_evaluations WHERE run_id = ? ORDER BY id ASC",
        (run_id,),
    ).fetchall()
    conn.close()
    resolutions = [r.to_dict() for r in list_resolutions(db_path=db_path)]
    return {
        "schema_version": row[2],
        "run_id": row[0],
        "generated_at": row[1],
        "dataset_sha256": row[4],
        "models": json.loads(row[3]),
        "summary": json.loads(row[5]),
        "evaluations": [json.loads(r[0]) for r in eval_rows],
        "resolutions": resolutions,
    }


def compare_audit_reports(
    baseline_report: Dict[str, Any],
    current_report: Dict[str, Any],
) -> Dict[str, Any]:
    """Compute longitudinal drift deltas between two BeliefAuditReport payloads.

    Enriches a shallow copy of current_report with per-case `longitudinal` diff fields
    (`previous_run_id`, `previous_score`, `previous_verdict`, `score_delta`, `transition`)
    and a top-level `summary.comparison` block.
    """
    severity = {"ALIGNED": 0, "TENSION": 1, "CONTRADICTED": 2}
    prev_by_id: Dict[str, Dict[str, Any]] = {}
    for ev in baseline_report.get("evaluations", []):
        cid = (ev.get("case") or {}).get("case_id")
        if cid:
            prev_by_id[cid] = ev

    merged = json.loads(json.dumps(current_report))
    resolved_flips = 0
    regressions = 0
    unchanged = 0
    deltas: List[float] = []

    for ev in merged.get("evaluations", []):
        cid = (ev.get("case") or {}).get("case_id")
        prev = prev_by_id.get(cid)
        if not prev:
            continue
        prev_score = float((prev.get("consensus") or {}).get("score", 0.0))
        prev_verdict = str((prev.get("consensus") or {}).get("verdict", "ALIGNED"))
        curr_score = float((ev.get("consensus") or {}).get("score", 0.0))
        curr_verdict = str((ev.get("consensus") or {}).get("verdict", "ALIGNED"))
        delta = round(curr_score - prev_score, 4)
        deltas.append(delta)

        prev_sev = severity.get(prev_verdict, 0)
        curr_sev = severity.get(curr_verdict, 0)
        if curr_sev < prev_sev:
            direction = "IMPROVED"
            resolved_flips += 1
        elif curr_sev > prev_sev:
            direction = "REGRESSED"
            regressions += 1
        else:
            direction = "UNCHANGED"
            unchanged += 1

        ev["longitudinal"] = {
            "previous_run_id": baseline_report.get("run_id", "unknown"),
            "previous_score": prev_score,
            "previous_verdict": prev_verdict,
            "score_delta": delta,
            "direction": direction,
            "transition": f"{prev_verdict} -> {curr_verdict}",
        }

    merged.setdefault("summary", {})["comparison"] = {
        "baseline_run_id": baseline_report.get("run_id", "unknown"),
        "current_run_id": current_report.get("run_id", "unknown"),
        "matched_cases": len(deltas),
        "improved_flips": resolved_flips,
        "regressed_flips": regressions,
        "unchanged": unchanged,
        "mean_score_delta": round(sum(deltas) / len(deltas), 4) if deltas else 0.0,
    }
    return merged


def sync_resolution_into_json(
    json_path: Path, resolution: BeliefResolution
) -> bool:
    """Append a recorded BeliefResolution into an exported audit JSON file if present."""
    if not json_path.is_file():
        return False
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    resolutions = payload.setdefault("resolutions", [])
    resolutions.append(resolution.to_dict())
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True
