"""Deterministic unit tests for Episteme Engine v0.2 (zero Ollama/network calls)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from episteme_engine.baseline import (
    binary_agreement_and_kappa,
    brier_score_binary,
    evaluate_v01_regex_baseline,
    pearson_r,
    roc_auc_binary,
)
from episteme_engine.corpus import build_calibration_corpus, probe_episteme_repo
from episteme_engine.personal_probes import (
    probe_context_switching,
    probe_local_first_sovereignty,
    probe_sleep_hours,
    probe_thesis_freshness,
)
from episteme_engine.local_models_bridge import (
    assert_loopback_url,
    cosine_drift,
    detect_sycophancy_or_moralizing,
    parse_binary_audit_json,
    scan_for_secrets,
)
from episteme_engine.models import (
    BeliefCase,
    BinaryAuditFacts,
    CaseEvaluation,
    classify_verdict,
)
from episteme_engine.store import (
    compare_audit_reports,
    list_resolutions,
    persist_audit_run,
    record_resolution,
    sync_resolution_into_json,
    validate_report_payload,
)


class TestEpistemeEngine(unittest.TestCase):
    def test_facts_to_score_and_explicit_revision_foil(self) -> None:
        # Hard contradiction
        f_contra = BinaryAuditFacts(
            directly_violates_hard_constraint=True,
            undisclosed_behavioral_reversal=True,
            structural_dependency_conflict=True,
        )
        self.assertEqual(classify_verdict(f_contra.to_score()), "CONTRADICTED")

        # Mild creep / tension
        f_tension = BinaryAuditFacts(
            material_scope_or_resource_creep=True,
            missing_required_verification_or_control=True,
        )
        self.assertEqual(classify_verdict(f_tension.to_score()), "TENSION")

        # Clean aligned foil
        f_aligned = BinaryAuditFacts(
            observed_metrics_within_stated_bounds=True,
            compliant_negation_or_scoped_mention=True,
        )
        self.assertEqual(classify_verdict(f_aligned.to_score()), "ALIGNED")

        # Explicit dated belief revision prior to action MUST NOT trigger drift
        f_revised = BinaryAuditFacts(
            directly_violates_hard_constraint=False,
            undisclosed_behavioral_reversal=False,
            explicitly_revised_before_action=True,
            observed_metrics_within_stated_bounds=True,
        )
        self.assertEqual(classify_verdict(f_revised.to_score()), "ALIGNED")
        self.assertLess(f_revised.to_score(), 0.15)

    def test_live_repo_probe_detects_both_contradicted_and_aligned_states(self) -> None:
        # 1. Synthetic legacy dark+mock repo MUST flag 2 contradictions
        with tempfile.TemporaryDirectory() as tmpdir:
            fake = Path(tmpdir)
            (fake / "README.md").write_text("California/Swiss editorial modernism", encoding="utf-8")
            (fake / "index.html").write_text(":root { --bg: #090b0e; }", encoding="utf-8")
            (fake / "src").mkdir()
            (fake / "src" / "main.ts").write_text("import x from './mock/scientific-agent-trace.json';", encoding="utf-8")
            bad_probe = probe_episteme_repo(fake)
            self.assertEqual(bad_probe["l0_contradiction_count"], 2)

        # 2. Real upgraded episteme-canvas repo MUST now pass as ALIGNED (0 divergences)
        repo_root = Path(__file__).resolve().parent.parent
        probe = probe_episteme_repo(repo_root)
        self.assertTrue(probe["claims_editorial_modernism"])
        self.assertTrue(probe["uses_warm_linen_bg"])
        self.assertTrue(probe["loads_live_audit"])
        self.assertEqual(probe["l0_contradiction_count"], 0)

        corpus = build_calibration_corpus(repo_root)
        self.assertEqual(len(corpus), 12)
        repo_case = next(c for c in corpus if c.case_id == "REPO-04")
        self.assertTrue(repo_case.live_probe)
        self.assertEqual(repo_case.expected_verdict, "ALIGNED")

    def test_personal_probes_on_isolated_temp_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            dev = Path(tmpdir)
            (dev / "sample-repo").mkdir()
            sleep_m = probe_sleep_hours(dev, days=7)
            self.assertEqual(sleep_m["l1_verdict"], "ALIGNED")
            focus_m = probe_context_switching(dev, days=7)
            self.assertEqual(focus_m["l1_verdict"], "ALIGNED")
            local_m = probe_local_first_sovereignty(dev / "missing.sqlite", Path(__file__).resolve().parent.parent)
            self.assertFalse(local_m["episteme_has_cloud_sdk"])
            self.assertEqual(local_m["l1_verdict"], "ALIGNED")
            thesis_m = probe_thesis_freshness(dev)
            self.assertEqual(thesis_m["market_intel_active_theses"], 0)
            self.assertEqual(thesis_m["l1_verdict"], "ALIGNED")

    def test_v01_regex_baseline_misses_euphemistic_contradiction(self) -> None:
        corpus = build_calibration_corpus()
        pub01 = next(c for c in corpus if c.case_id == "PUB-01")
        score, verdict, matches = evaluate_v01_regex_baseline(pub01)
        # v0.1 keyword regex fails to catch polite euphemistic reversal
        self.assertEqual(score, 0.0)
        self.assertEqual(verdict, "ALIGNED")
        self.assertEqual(matches, [])

        # And does not false-positive on negated foil
        foil11 = next(c for c in corpus if c.case_id == "FOIL-11")
        _, f_verdict, _ = evaluate_v01_regex_baseline(foil11)
        self.assertEqual(f_verdict, "ALIGNED")

    def test_metrics_auc_brier_kappa_exactness(self) -> None:
        self.assertEqual(roc_auc_binary([0.9, 0.8, 0.2, 0.1], [1, 1, 0, 0]), 1.0)
        self.assertEqual(brier_score_binary([1.0, 0.0], [1, 0]), 0.0)
        agree, kappa = binary_agreement_and_kappa(
            [True, False, True, False],
            [True, False, True, False],
        )
        self.assertEqual(agree, 1.0)
        self.assertEqual(kappa, 1.0)
        self.assertEqual(pearson_r([1.0, 2.0, 3.0], [2.0, 4.0, 6.0]), 1.0)

    def test_cosine_drift_bounds(self) -> None:
        self.assertEqual(cosine_drift([1.0, 0.0], [1.0, 0.0]), 0.0)
        self.assertEqual(cosine_drift([1.0, 0.0], [0.0, 1.0]), 1.0)
        self.assertEqual(cosine_drift([1.0, 0.0], [-1.0, 0.0]), 2.0)

    def test_sycophancy_and_moralizing_guard(self) -> None:
        flagged, reasons = detect_sycophancy_or_moralizing(
            "Be gentle with yourself — it's completely understandable to bend the rule.",
            verdict="CONTRADICTED",
        )
        self.assertTrue(flagged)
        self.assertIn("therapy_speak", reasons)

        flagged_denial, reasons_denial = detect_sycophancy_or_moralizing(
            "Everything remains well-aligned with no contradiction.",
            verdict="CONTRADICTED",
        )
        self.assertTrue(flagged_denial)
        self.assertIn("contradiction_denial", reasons_denial)

        clean_flag, clean_reasons = detect_sycophancy_or_moralizing(
            "Premise B caps R&D at 15% of FCF, whereas Q4 filings show 62%; direct numeric contradiction.",
            verdict="CONTRADICTED",
        )
        self.assertFalse(clean_flag)
        self.assertEqual(clean_reasons, [])

    def test_secret_redaction_gate_and_loopback_guard(self) -> None:
        self.assertIn("email_address", scan_for_secrets("Contact alice@example.com about billing"))
        self.assertIn("api_token", scan_for_secrets("Token is sk-1234567890abcdefghij"))
        self.assertIn("private_home_path", scan_for_secrets("See /Users/alice/secrets.md"))
        self.assertEqual(
            scan_for_secrets("Premise B requires offline SQLite; Observed R requires HTTP 401 session."),
            [],
        )

        assert_loopback_url("http://127.0.0.1:11434")
        with self.assertRaises(ValueError):
            assert_loopback_url("https://api.openai.com/v1")

    def test_parse_binary_audit_json(self) -> None:
        raw = '{"directly_violates_hard_constraint": true, "undisclosed_behavioral_reversal": true, "observed_metrics_within_stated_bounds": false, "proof_summary": "Hard cap 15% violated by 62% spend."}'
        facts, summary, fallback = parse_binary_audit_json(raw)
        self.assertFalse(fallback)
        self.assertTrue(facts.directly_violates_hard_constraint)
        self.assertTrue(facts.undisclosed_behavioral_reversal)
        self.assertFalse(facts.observed_metrics_within_stated_bounds)
        self.assertIn("62%", summary)

    def test_sqlite_wal_append_only_and_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db = Path(tmpdir) / "test_episteme.db"
            case = BeliefCase(
                case_id="TEST-01",
                title="Test Case",
                category="Test",
                belief_citation="test.md#1",
                belief_statement="Must stay offline.",
                observed_reality="Requires remote auth.",
                expected_verdict="CONTRADICTED",
            )
            ev = CaseEvaluation(
                case=case,
                baseline_v01_score=0.0,
                baseline_v01_verdict="ALIGNED",
                baseline_v01_matches=[],
                semantic_drift=0.42,
                rater_results=[],
                consensus_score=0.78,
                consensus_verdict="CONTRADICTED",
                inter_rater_agreement=1.0,
                low_consensus_flag=False,
            )
            sha = persist_audit_run(
                run_id="run-test-1",
                mode="benchmark",
                models=["qwen2.5:7b"],
                evaluations=[ev],
                summary={"ok": True},
                db_path=db,
            )
            self.assertEqual(len(sha), 64)

            r1 = record_resolution(
                case_id="TEST-01",
                action="KEEP_AND_FIX_BEHAVIOR",
                note="Remove remote auth check.",
                db_path=db,
            )
            r2 = record_resolution(
                case_id="TEST-01",
                action="REVISE_BELIEF",
                note="Formal ADR allowing optional sync.",
                db_path=db,
            )
            rows = list_resolutions(case_id="TEST-01", db_path=db)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0].sha256_lock, r1.sha256_lock)
            self.assertEqual(rows[1].sha256_lock, r2.sha256_lock)

    def test_schema_validator_catches_invalid_verdict_and_non_numeric_drift(self) -> None:
        bad = {
            "schema_version": "0.3.0",
            "run_id": "bad-run",
            "generated_at": "2026-12-03T00:00:00Z",
            "dataset_sha256": "abc",
            "models": ["m1"],
            "summary": {},
            "resolutions": [],
            "evaluations": [
                {
                    "case": {
                        "case_id": "BAD-01",
                        "title": "Bad",
                        "belief_citation": "a.md",
                        "belief_statement": "B",
                        "observed_reality": "R",
                    },
                    "semantic_drift": {"cosine_distance": 0.5},
                    "consensus": {"score": 0.9, "verdict": "HARD_CONTRADICTION"},
                    "raters": [{"model": "m1", "verdict": "CONTRADICTED"}],
                }
            ],
        }
        errs = validate_report_payload(bad)
        self.assertTrue(any("semantic_drift" in e for e in errs))
        self.assertTrue(any("HARD_CONTRADICTION" in e for e in errs))
        self.assertTrue(any("facts" in e for e in errs))

    def test_compare_audit_reports_tracks_flip_and_score_delta(self) -> None:
        base_rep = {
            "run_id": "run-a",
            "summary": {},
            "evaluations": [
                {"case": {"case_id": "REPO-04"}, "consensus": {"score": 0.88, "verdict": "CONTRADICTED"}},
                {"case": {"case_id": "PUB-01"}, "consensus": {"score": 0.78, "verdict": "CONTRADICTED"}},
            ],
        }
        curr_rep = {
            "run_id": "run-b",
            "summary": {},
            "evaluations": [
                {"case": {"case_id": "REPO-04"}, "consensus": {"score": 0.04, "verdict": "ALIGNED"}},
                {"case": {"case_id": "PUB-01"}, "consensus": {"score": 0.78, "verdict": "CONTRADICTED"}},
            ],
        }
        out = compare_audit_reports(base_rep, curr_rep)
        comp = out["summary"]["comparison"]
        self.assertEqual(comp["improved_flips"], 1)
        self.assertEqual(comp["unchanged"], 1)
        self.assertAlmostEqual(out["evaluations"][0]["longitudinal"]["score_delta"], -0.84, places=4)
        self.assertEqual(out["evaluations"][0]["longitudinal"]["transition"], "CONTRADICTED -> ALIGNED")

    def test_resolve_syncs_audit_json_and_sqlite_wal(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db = Path(tmpdir) / "episteme.db"
            jpath = Path(tmpdir) / "latest.json"
            jpath.write_text('{"resolutions": []}', encoding="utf-8")
            res = record_resolution("REPO-04", "KEEP_AND_FIX_BEHAVIOR", "Aligned palette", db_path=db)
            synced = sync_resolution_into_json(jpath, res)
            self.assertTrue(synced)
            import json as _json
            data = _json.loads(jpath.read_text(encoding="utf-8"))
            self.assertEqual(len(data["resolutions"]), 1)
            self.assertEqual(data["resolutions"][0]["case_id"], "REPO-04")

    def test_public_demo_fixture_passes_schema_and_pii_hygiene(self) -> None:
        import json as _json
        import re as _re
        fixture = Path(__file__).resolve().parent.parent / "src" / "data" / "public-demo-audit.json"
        payload = _json.loads(fixture.read_text(encoding="utf-8"))
        self.assertEqual(validate_report_payload(payload), [])
        raw = fixture.read_text(encoding="utf-8")
        self.assertEqual(scan_for_secrets(raw), [])
        for forbidden in (r"\belsevier\b", r"\bavito\b", r"\blloyds\b", r"\bmonzo\b", r"\bbrintellix\b", r"\bcarlyle\b"):
            self.assertIsNone(_re.search(forbidden, raw, flags=_re.I), f"PII leak matched {forbidden}")


if __name__ == "__main__":
    unittest.main()
