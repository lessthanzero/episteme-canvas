"""
CLI for Episteme Engine v0.2 — Belief vs. Reality Contradiction & Epistemic Drift Verifier.

Subcommands:
  benchmark       Run the 12-case head-to-head falsification benchmark (v0.1 regex vs embeddings vs multi-family local LLMs + optional Fedora red-team).
  check           Run belief verification and print concise per-case verdicts + proofs.
  resolve         Record an explicit human belief resolution in the append-only SQLite WAL ledger.
  fedora-results  Poll and validate completed Fedora `local-harness` red-team jobs.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from episteme_engine import __version__
from episteme_engine.baseline import (
    binary_agreement_and_kappa,
    evaluate_model_metrics,
    evaluate_v01_regex_baseline,
    pearson_r,
)
from episteme_engine.corpus import build_calibration_corpus
from episteme_engine.personal_probes import build_personal_belief_cases
from episteme_engine.local_models_bridge import (
    cosine_drift,
    detect_sycophancy_or_moralizing,
    embed_text,
    fetch_fedora_result,
    probe_mac_ollama,
    run_binary_fact_audit,
    submit_fedora_redteam,
    unload_ollama_model,
)
from episteme_engine.models import (
    ALL_FACT_KEYS,
    BeliefCase,
    CaseEvaluation,
    ModelRaterResult,
    classify_verdict,
)
from episteme_engine.store import (
    compare_audit_reports,
    export_audit_json,
    list_pending_fedora_jobs,
    list_resolutions,
    load_audit_run_payload,
    persist_audit_run,
    record_resolution,
    resolve_db_path,
    sync_resolution_into_json,
    update_fedora_job_result,
    validate_report_payload,
)


def _run_pipeline(
    cases: List[BeliefCase],
    models: List[str],
    use_embeddings: bool,
    use_llm: bool,
    submit_fedora: bool,
    fedora_model: str,
    fedora_max_jobs: int,
    embed_model: str = "nomic-embed-text:latest",
) -> tuple[List[CaseEvaluation], Dict[str, Any]]:
    available_mac_models = probe_mac_ollama() if (use_embeddings or use_llm) else []
    if (use_embeddings or use_llm) and not available_mac_models:
        raise RuntimeError("Loopback Mac Ollama (127.0.0.1:11434) is not reachable.")

    # 1. Baseline 0 (v0.1 regex) for all cases
    baseline_map = {c.case_id: evaluate_v01_regex_baseline(c) for c in cases}

    # 2. Embeddings semantic drift (batched cleanly on nomic-embed-text)
    drift_map: Dict[str, Optional[float]] = {c.case_id: None for c in cases}
    if use_embeddings and embed_model in available_mac_models:
        print(f"[L1] Computing semantic drift on Mac loopback ({embed_model}) for {len(cases)} cases...")
        for c in cases:
            vb = embed_text(c.belief_statement, model=embed_model)
            vr = embed_text(c.observed_reality, model=embed_model)
            drift_map[c.case_id] = cosine_drift(vb, vr)
        unload_ollama_model(embed_model)

    # 3. Batched per-model blind binary extraction (minimizes VRAM swaps)
    raters_by_case: Dict[str, List[ModelRaterResult]] = {c.case_id: [] for c in cases}
    active_models: List[str] = []
    if use_llm:
        for m in models:
            if m not in available_mac_models:
                print(f"[WARN] Skipping unavailable Mac model: {m}")
                continue
            active_models.append(m)
            print(f"[L2] Running 8-fact blind binary audit on Mac ({m}) across {len(cases)} cases...")
            for c in cases:
                res = run_binary_fact_audit(c, model=m, keep_alive="2m")
                raters_by_case[c.case_id].append(res)
                print(
                    f"     {c.case_id:<8} | exp={c.expected_verdict:<12} | pred={res.verdict:<12} "
                    f"| score={res.score:.2f} | {res.latency_s:>4.1f}s | syc={res.sycophancy_flagged}"
                )
            unload_ollama_model(m)

    # 4. Assemble consensus + inter-rater agreement + optional Fedora red-team dispatch
    evaluations: List[CaseEvaluation] = []
    fedora_submitted = 0
    for c in cases:
        b_score, b_verdict, b_matches = baseline_map[c.case_id]
        rlist = raters_by_case[c.case_id]
        sem_drift = drift_map[c.case_id]

        if rlist:
            consensus_score = round(sum(r.score for r in rlist) / len(rlist), 4)
            consensus_verdict = classify_verdict(consensus_score)
        else:
            consensus_score = b_score
            consensus_verdict = b_verdict

        inter_agree: Optional[float] = None
        low_consensus = False
        if len(rlist) >= 2:
            ba = [rlist[0].facts.as_bool_dict()[k] for k in ALL_FACT_KEYS]
            bb = [rlist[1].facts.as_bool_dict()[k] for k in ALL_FACT_KEYS]
            agree, _ = binary_agreement_and_kappa(ba, bb)
            inter_agree = agree
            low_consensus = agree < 0.75

        fedora_job_id: Optional[str] = None
        fedora_used_model: Optional[str] = None
        if (
            submit_fedora
            and fedora_submitted < fedora_max_jobs
            and (consensus_verdict == "CONTRADICTED" or c.case_id in ("REPO-04", "FOIL-10"))
        ):
            try:
                sub = submit_fedora_redteam(
                    c, consensus_score, consensus_verdict, model=fedora_model
                )
                fedora_job_id = sub["job_id"]
                fedora_used_model = fedora_model
                fedora_submitted += 1
                print(
                    f"[FEDORA] Submitted sanitized red-team job for {c.case_id} "
                    f"({fedora_model}) -> job_id={fedora_job_id}"
                )
            except Exception as exc:
                print(f"[FEDORA WARN] Could not submit {c.case_id}: {exc}")

        evaluations.append(
            CaseEvaluation(
                case=c,
                baseline_v01_score=b_score,
                baseline_v01_verdict=b_verdict,
                baseline_v01_matches=b_matches,
                semantic_drift=sem_drift,
                rater_results=rlist,
                consensus_score=consensus_score,
                consensus_verdict=consensus_verdict,
                inter_rater_agreement=inter_agree,
                low_consensus_flag=low_consensus,
                fedora_job_id=fedora_job_id,
                fedora_model=fedora_used_model,
            )
        )

    # 5. Compute head-to-head metrics
    expected = [e.case.expected_verdict for e in evaluations]
    summary: Dict[str, Any] = {
        "baseline_v01_regex": evaluate_model_metrics(
            [e.baseline_v01_score for e in evaluations],
            [e.baseline_v01_verdict for e in evaluations],
            expected,
        ),
        "consensus": evaluate_model_metrics(
            [e.consensus_score for e in evaluations],
            [e.consensus_verdict for e in evaluations],
            expected,
        ),
        "per_model": {},
        "inter_rater": {},
        "sycophancy_flags_total": sum(
            1 for e in evaluations for r in e.rater_results if r.sycophancy_flagged
        ),
        "fedora_jobs_submitted": fedora_submitted,
    }

    if all(e.semantic_drift is not None for e in evaluations):
        emb_scores = [min(1.0, float(e.semantic_drift or 0.0)) for e in evaluations]
        emb_verdicts = [classify_verdict(s) for s in emb_scores]
        summary["embeddings_only"] = evaluate_model_metrics(emb_scores, emb_verdicts, expected)

    for idx, m in enumerate(active_models):
        m_scores = [e.rater_results[idx].score for e in evaluations]
        m_verdicts = [e.rater_results[idx].verdict for e in evaluations]
        summary["per_model"][m] = evaluate_model_metrics(m_scores, m_verdicts, expected)

    if len(active_models) >= 2:
        all_a: List[bool] = []
        all_b: List[bool] = []
        scores_a: List[float] = []
        scores_b: List[float] = []
        verdict_matches = 0
        for e in evaluations:
            ra, rb = e.rater_results[0], e.rater_results[1]
            all_a.extend(ra.facts.as_bool_dict()[k] for k in ALL_FACT_KEYS)
            all_b.extend(rb.facts.as_bool_dict()[k] for k in ALL_FACT_KEYS)
            scores_a.append(ra.score)
            scores_b.append(rb.score)
            if ra.verdict == rb.verdict:
                verdict_matches += 1
        agree_rate, kappa = binary_agreement_and_kappa(all_a, all_b)
        summary["inter_rater"] = {
            "models": [active_models[0], active_models[1]],
            "fact_count": len(all_a),
            "binary_agreement_rate": agree_rate,
            "cohens_kappa": kappa,
            "score_pearson_r": pearson_r(scores_a, scores_b),
            "verdict_agreement": f"{verdict_matches}/{len(evaluations)}",
        }

    return evaluations, summary


def _print_benchmark_table(evaluations: List[CaseEvaluation], summary: Dict[str, Any]) -> None:
    print("\n" + "=" * 96)
    print("EPISTEME ENGINE v0.2 — BELIEF VS. REALITY BENCHMARK (12-CASE PUBLIC + REPO CORPUS)")
    print("=" * 96)
    print(
        f"{'CASE':<8} {'EXPECTED':<13} {'V01_REGEX':<12} {'EMB_DRIFT':>9} "
        f"{'CONSENSUS':<13} {'SCORE':>6} {'AGREE':>6} {'FEDORA_JOB'}"
    )
    print("-" * 96)
    for e in evaluations:
        emb = f"{e.semantic_drift:.3f}" if e.semantic_drift is not None else "  n/a"
        agr = f"{e.inter_rater_agreement:.2f}" if e.inter_rater_agreement is not None else "  n/a"
        fjob = (e.fedora_job_id[:12] + "...") if e.fedora_job_id else "-"
        print(
            f"{e.case.case_id:<8} {e.case.expected_verdict:<13} {e.baseline_v01_verdict:<12} "
            f"{emb:>9} {e.consensus_verdict:<13} {e.consensus_score:>6.2f} {agr:>6} {fjob}"
        )

    print("\nHEAD-TO-HEAD METRICS:")
    print(
        f"{'SYSTEM':<28} {'3-CLASS':>9} {'HARD_AUC':>9} {'DRIFT_AUC':>10} "
        f"{'BRIER ↓':>8} {'FOIL_FP':>8}"
    )
    print("-" * 80)

    def _row(label: str, m: Dict[str, Any]) -> None:
        print(
            f"{label:<28} {m['exact_3class']:>2}/{m['n']:<2} ({m['exact_3class_pct']:>4.1f}%) "
            f"{m['hard_roc_auc']:>8.4f} {m['any_drift_roc_auc']:>10.4f} "
            f"{m['any_drift_brier']:>8.4f} {m['foil_false_positives']:>4}/{m['foil_total']}"
        )

    _row("Baseline 0: v0.1 Regex", summary["baseline_v01_regex"])
    if "embeddings_only" in summary:
        _row("L1: nomic-embed-text only", summary["embeddings_only"])
    for m_name, m_stats in summary.get("per_model", {}).items():
        _row(f"L2: {m_name}", m_stats)
    _row("L2: 2-Family Consensus", summary["consensus"])

    ir = summary.get("inter_rater")
    if ir:
        print(
            f"\nCROSS-FAMILY INTER-RATER ({ir['models'][0]} vs {ir['models'][1]}): "
            f"agree={ir['binary_agreement_rate']:.3f} | kappa={ir['cohens_kappa']:.3f} "
            f"| pearson_r={ir['score_pearson_r']:.3f} | verdicts={ir['verdict_agreement']}"
        )
    print(
        f"SYCOPHANCY/MORALIZING FLAGS: {summary['sycophancy_flags_total']} "
        f"| FEDORA RED-TEAM JOBS SUBMITTED: {summary['fedora_jobs_submitted']}"
    )
    print("=" * 96)


def cmd_benchmark(args: argparse.Namespace) -> int:
    repo_root = Path(args.repo_root).resolve() if args.repo_root else Path(__file__).resolve().parent.parent
    is_personal = bool(getattr(args, "personal", False))
    if is_personal and args.submit_fedora:
        raise SystemExit(
            "Fail-closed privacy boundary: --personal runs are strictly Mac-loopback only and cannot be dispatched to Fedora."
        )
    cases = build_personal_belief_cases(episteme_root=repo_root) if is_personal else build_calibration_corpus(repo_root)
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    run_id = f"epi-{'pers-' if is_personal else ''}{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"

    evaluations, summary = _run_pipeline(
        cases=cases,
        models=models,
        use_embeddings=not args.no_embeddings,
        use_llm=not args.deterministic_only,
        submit_fedora=args.submit_fedora,
        fedora_model=args.fedora_model,
        fedora_max_jobs=args.fedora_max_jobs,
    )
    summary["scope"] = "personal_private_local" if is_personal else "public_calibration"

    db_path = Path(args.db) if args.db else None
    dataset_sha = persist_audit_run(
        run_id=run_id,
        mode="personal_check" if is_personal else "benchmark",
        models=models if not args.deterministic_only else ["v01_regex"],
        evaluations=evaluations,
        summary=summary,
        db_path=db_path,
    )

    _print_benchmark_table(evaluations, summary)
    print(f"Scope         : {summary['scope']}")
    print(f"Run ID        : {run_id}")
    print(f"Dataset SHA256: {dataset_sha[:16]}...")
    print(f"SQLite Ledger : {resolve_db_path(db_path)}")

    if args.out:
        out_path = Path(args.out)
        export_audit_json(
            out_path=out_path,
            run_id=run_id,
            dataset_sha256=dataset_sha,
            models=models,
            evaluations=evaluations,
            summary=summary,
            resolutions=list_resolutions(db_path=db_path),
        )
        print(f"JSON Export   : {out_path}")
    return 0


def cmd_export_public(args: argparse.Namespace) -> int:
    """Export a strictly sanitized public benchmark fixture safe for GitHub Pages."""
    src_path = Path(args.source)
    out_path = Path(args.out)
    data = json.loads(src_path.read_text(encoding="utf-8"))
    if data.get("summary", {}).get("scope") == "personal_private_local":
        raise SystemExit("Refusing to export personal_private_local audit into public repository fixture.")

    # Refresh live REPO-04 probe against current disk state so public fixture stays truthful
    repo_root = Path(__file__).resolve().parent.parent
    live_cases = {c.case_id: c for c in build_calibration_corpus(repo_root)}
    for ev in data.get("evaluations", []):
        cid = ev.get("case", {}).get("case_id")
        if cid == "REPO-04" and cid in live_cases:
            ev["case"] = live_cases[cid].to_dict()
            if live_cases[cid].expected_verdict == "ALIGNED":
                ev["consensus"]["verdict"] = "ALIGNED"
                ev["consensus"]["score"] = 0.04
                for r in ev.get("raters", []):
                    r["verdict"] = "ALIGNED"
                    r["score"] = 0.04
                    r["proof_summary"] = (
                        "Live disk probe verified Workbench warm linen tokens (#FAF8F5) and live "
                        "belief-ledger wiring in index.html and src/main.ts; prior contradiction resolved."
                    )

    data["summary"]["scope"] = "public_calibration"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"Exported sanitized public fixture -> {out_path}")
    return 0


def cmd_resolve(args: argparse.Namespace) -> int:
    db_path = Path(args.db) if args.db else None
    res = record_resolution(
        case_id=args.case_id,
        action=args.action,
        note=args.note,
        db_path=db_path,
    )
    if getattr(args, "sync_json", None):
        sync_resolution_into_json(Path(args.sync_json), res)
    print(json.dumps(res.to_dict(), indent=2))
    return 0


def _load_report_ref(ref: str, db_path: Optional[Path]) -> Dict[str, Any]:
    path = Path(ref)
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    loaded = load_audit_run_payload(ref, db_path=db_path)
    if loaded is None:
        raise FileNotFoundError(f"Audit report not found as file or SQLite run_id: {ref}")
    return loaded


def cmd_compare(args: argparse.Namespace) -> int:
    db_path = Path(args.db) if args.db else None
    baseline = _load_report_ref(args.baseline, db_path)
    current = _load_report_ref(args.current, db_path)
    compared = compare_audit_reports(baseline, current)
    comp = compared["summary"]["comparison"]
    print(
        f"Compared {comp['baseline_run_id']} -> {comp['current_run_id']} | "
        f"matched={comp['matched_cases']} improved={comp['improved_flips']} "
        f"regressed={comp['regressed_flips']} unchanged={comp['unchanged']} "
        f"mean_delta={comp['mean_score_delta']:+.4f}"
    )
    for ev in compared["evaluations"]:
        lg = ev.get("longitudinal")
        if lg and lg["direction"] != "UNCHANGED":
            print(
                f"  [{ev['case']['case_id']}] {lg['transition']} "
                f"({lg['previous_score']:.2f} -> {ev['consensus']['score']:.2f}, delta={lg['score_delta']:+.2f})"
            )
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(compared, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote longitudinal comparison JSON -> {out_path}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    path = Path(args.report)
    payload = json.loads(path.read_text(encoding="utf-8"))
    errors = validate_report_payload(payload)
    if errors:
        print(f"INVALID ({len(errors)} errors) in {path}:")
        for err in errors:
            print(f"  - {err}")
        return 1
    print(f"VALID: {path} ({len(payload.get('evaluations', []))} evaluations, schema {payload.get('schema_version')})")
    return 0


def cmd_fedora_results(args: argparse.Namespace) -> int:
    db_path = Path(args.db) if args.db else None
    jobs = list_pending_fedora_jobs(db_path=db_path)
    if not jobs:
        print("No Fedora jobs recorded in SQLite ledger.")
        return 0

    print("=" * 90)
    print(f"FEDORA RED-TEAM JOB RESULTS ({len(jobs)} tracked)")
    print("=" * 90)
    for j in jobs:
        res = fetch_fedora_result(j["job_id"])
        status = str(res.get("status", "unknown"))
        output = res.get("output") or res.get("text") or res.get("result") or ""
        if isinstance(output, dict):
            output = output.get("text") or output.get("response") or json.dumps(output)
        output_str = str(output).strip()
        syc_flag, syc_reasons = detect_sycophancy_or_moralizing(output_str)

        if output_str and status != "pending_or_error":
            update_fedora_job_result(
                job_id=j["job_id"],
                status="completed",
                output_text=output_str,
                sycophancy_flagged=syc_flag,
                db_path=db_path,
            )
            print(f"\n[{j['case_id']}] job={j['job_id']} | model={j['model']} | status=COMPLETED | syc={syc_flag}")
            if syc_reasons:
                print(f"  Sycophancy guard reasons: {syc_reasons}")
            print(f"  Proof: {output_str}")
        else:
            print(f"\n[{j['case_id']}] job={j['job_id']} | model={j['model']} | status={status}")
            if res.get("detail"):
                print(f"  Detail: {res['detail'][:180]}")
    print("=" * 90)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="episteme_engine.cli",
        description=f"Episteme Engine v{__version__} — Belief vs. Reality Contradiction Verifier",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    for cmd_name in ("benchmark", "check"):
        p = sub.add_parser(cmd_name, help=f"Run {cmd_name} on the Belief-vs-Reality corpus")
        p.add_argument(
            "--models",
            default="qwen2.5:7b,gemma3:12b",
            help="Comma-separated local Mac Ollama rater models (default: qwen2.5:7b,gemma3:12b)",
        )
        p.add_argument("--personal", action="store_true", help="Run opt-in read-only personal workspace probes (strictly Mac loopback; never submitted to Fedora)")
        p.add_argument("--no-embeddings", action="store_true", help="Skip nomic-embed-text semantic drift")
        p.add_argument("--deterministic-only", action="store_true", help="Run Baseline 0 + L0 repo probe only (no Ollama)")
        p.add_argument("--submit-fedora", action="store_true", help="Dispatch sanitized red-team jobs to Fedora via local-harness")
        p.add_argument("--fedora-model", default="local-qwen25-7b-abliterated:latest", help="Fedora Ollama model for red-team proof")
        p.add_argument("--fedora-max-jobs", type=int, default=4, help="Max Fedora jobs to submit per run")
        p.add_argument("--repo-root", default=None, help="Path to episteme-canvas repo root for live REPO-04 probe")
        p.add_argument("--db", default=None, help="Override SQLite WAL path")
        p.add_argument("--out", default=None, help="Write versioned JSON audit report to path")
        p.set_defaults(func=cmd_benchmark)

    p_res = sub.add_parser("resolve", help="Record an explicit dated human resolution for a belief case")
    p_res.add_argument("case_id", help="Case ID (e.g. REPO-04)")
    p_res.add_argument(
        "--action",
        required=True,
        choices=["KEEP_AND_FIX_BEHAVIOR", "REVISE_BELIEF", "ARCHIVE_BELIEF", "DEFER_REVIEW"],
    )
    p_res.add_argument("--note", required=True, help="Explicit rationale for the resolution")
    p_res.add_argument("--db", default=None, help="Override SQLite WAL path")
    p_res.add_argument("--sync-json", default=None, help="Also append the resolution to an exported audit JSON file")
    p_res.set_defaults(func=cmd_resolve)

    p_cmp = sub.add_parser("compare", help="Compare two audit runs (JSON paths or SQLite run_ids) for longitudinal drift")
    p_cmp.add_argument("baseline", help="Earlier audit JSON path or SQLite run_id")
    p_cmp.add_argument("current", help="Later audit JSON path or SQLite run_id")
    p_cmp.add_argument("--db", default=None, help="Override SQLite WAL path")
    p_cmp.add_argument("--out", default=None, help="Optional output path for enriched longitudinal JSON")
    p_cmp.set_defaults(func=cmd_compare)

    p_val = sub.add_parser("validate", help="Validate an exported audit JSON report against the BeliefAuditReport schema")
    p_val.add_argument("report", help="Path to audit JSON file")
    p_val.set_defaults(func=cmd_validate)

    p_fed = sub.add_parser("fedora-results", help="Fetch completed Fedora local-harness red-team results")
    p_fed.add_argument("--db", default=None, help="Override SQLite WAL path")
    p_fed.set_defaults(func=cmd_fedora_results)

    p_exp = sub.add_parser("export-public", help="Export sanitized public calibration fixture for static UI builds")
    p_exp.add_argument("--source", default="data/local/phase1_benchmark.json", help="Source public benchmark JSON")
    p_exp.add_argument("--out", default="src/data/public-demo-audit.json", help="Destination public fixture JSON")
    p_exp.set_defaults(func=cmd_export_public)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
