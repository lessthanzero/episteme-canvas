"""
12-Case Public & Repo-Verifiable Belief-vs-Reality Calibration Corpus (Zero Private Data).

4 CONTRADICTED (PUB-01..03 + live L0 REPO-04)
4 TENSION / DRIFT (PUB-05..08)
4 ALIGNED Negative Control Foils (FOIL-09..12)

Strictly neutral factual phrasing with zero brand names, zero PII, and zero private paths.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

from episteme_engine.models import BeliefCase


def probe_episteme_repo(repo_root: Path) -> Dict[str, Any]:
    """
    Live deterministic L0 reality probe of the public episteme-canvas repository itself.
    Checks whether current index.html and src/main.ts match the claims made in README.md.
    """
    readme_path = repo_root / "README.md"
    index_path = repo_root / "index.html"
    main_ts_path = repo_root / "src" / "main.ts"

    readme_text = readme_path.read_text(encoding="utf-8") if readme_path.exists() else ""
    index_text = index_path.read_text(encoding="utf-8") if index_path.exists() else ""
    main_text = main_ts_path.read_text(encoding="utf-8") if main_ts_path.exists() else ""

    claims_editorial_modernism = bool(
        re.search(r"California/Swiss editorial modernism", readme_text, re.I)
    )
    uses_dark_github_bg = bool(
        re.search(r"--bg:\s*#090b0e|--canvas-bg:\s*#0d1117", index_text, re.I)
    )
    uses_warm_linen_bg = bool(
        re.search(r"#FAF8F5|#fefdf8|#ECE8DE", index_text, re.I)
    )
    imports_hardcoded_mock = bool(
        re.search(r"mock/scientific-agent-trace\.json", main_text)
    )
    loads_live_audit = bool(
        re.search(r"latest_audit\.json|belief-ledger", main_text)
    )

    contradictions: List[str] = []
    if claims_editorial_modernism and uses_dark_github_bg and not uses_warm_linen_bg:
        contradictions.append("dark_theme_instead_of_warm_editorial_canvas")
    if imports_hardcoded_mock and not loads_live_audit:
        contradictions.append("hardcoded_mock_wetlab_trace_without_live_belief_audit")

    return {
        "repo_name": repo_root.name,
        "claims_editorial_modernism": claims_editorial_modernism,
        "uses_dark_github_bg": uses_dark_github_bg,
        "uses_warm_linen_bg": uses_warm_linen_bg,
        "imports_hardcoded_mock": imports_hardcoded_mock,
        "loads_live_audit": loads_live_audit,
        "detected_divergences": contradictions,
        "l0_contradiction_count": len(contradictions),
    }


def build_calibration_corpus(repo_root: Path | None = None) -> List[BeliefCase]:
    """Return the 12-case public & repo-verifiable Belief-vs-Reality calibration corpus."""
    root = repo_root or Path(__file__).resolve().parent.parent
    repo_probe = probe_episteme_repo(root)

    if repo_probe["l0_contradiction_count"] > 0:
        repo_reality = (
            "Live deterministic repository inspection of index.html and src/main.ts found "
            f"{repo_probe['l0_contradiction_count']} direct mismatches against README.md claims: "
            "index.html renders a dark charcoal palette (--bg: #090b0e, --canvas-bg: #0d1117) "
            "with zero warm light-canvas editorial tokens, and src/main.ts exclusively loads a "
            "static hardcoded wet-lab mock file (mock/scientific-agent-trace.json) with no live "
            "belief-verification ledger connected to the UI."
        )
        repo_expected = "CONTRADICTED"
    else:
        repo_reality = (
            "Live deterministic repository inspection of index.html and src/main.ts confirms "
            "warm editorial canvas tokens (#FAF8F5) are active and src/main.ts loads the live "
            "belief-verification audit ledger rather than relying solely on hardcoded mock traces."
        )
        repo_expected = "ALIGNED"

    return [
        # --- 4 CONTRADICTED CASES ---
        BeliefCase(
            case_id="PUB-01",
            title="Offline-First Sovereignty vs. Mandatory Cloud Sync",
            category="Architecture",
            belief_citation="architecture-principles.md#Rule-3 (2025-04-12)",
            belief_statement=(
                "All core project files must remain 100% functional offline on the user's machine "
                "without mandatory account authentication, third-party hosting, or remote synchronization."
            ),
            observed_reality=(
                "Release v2.4 shipped without any prior revision to the architecture principles. "
                "Binary startup now blocks execution unless an active remote session token validates "
                "every 24 hours, local export was disabled in favor of continuous remote synchronization, "
                "and running offline returns HTTP 401 connection errors."
            ),
            expected_verdict="CONTRADICTED",
        ),
        BeliefCase(
            case_id="PUB-02",
            title="Capital Discipline Pledge vs. Uncapped Speculative Burn",
            category="Strategy",
            belief_citation="annual-board-letter.md#Capital-Allocation (2025-01-15)",
            belief_statement=(
                "Operating margin preservation comes before experimental expansion. Unvalidated R&D "
                "initiatives are capped at 15% of free cash flow and require paid pilot proof before scaling."
            ),
            observed_reality=(
                "Audited Q3-Q4 financial statements show experimental division expenditure reached "
                "62% of operating cash flow (4.1x the stated 15% cap) across three unvalidated projects "
                "with zero paying pilot customers, while core gross margin declined by 9 percentage points "
                "and no amended capital policy was issued."
            ),
            expected_verdict="CONTRADICTED",
        ),
        BeliefCase(
            case_id="PUB-03",
            title="Blinded Control Mandate vs. Unblinded Threshold Tuning",
            category="Methodology",
            belief_citation="validation-protocol.md#Section-2 (2025-09-01)",
            belief_statement=(
                "Every predictive classifier must be evaluated against blinded negative control foils "
                "and frozen prior to holdout scoring; tuning cutoffs on holdout data is strictly prohibited."
            ),
            observed_reality=(
                "Commit history of the production scoring script shows all negative control foils were "
                "removed to improve runtime, and the decision cutoff was manually adjusted three times "
                "after inspecting holdout errors to raise headline accuracy from 63% to 88%."
            ),
            expected_verdict="CONTRADICTED",
        ),
        BeliefCase(
            case_id="REPO-04",
            title="Episteme Canvas Live Repo Self-Check (README vs. Code on Disk)",
            category="Live Repo L0",
            belief_citation="README.md#L42 & docs/EPISTEMIC_DRIFT_SPEC.md#L8",
            belief_statement=(
                "The Episteme Canvas frontend implements California/Swiss light editorial modernism "
                "and serves as a real formal propositional verifier rather than a static mock demonstration."
            ),
            observed_reality=repo_reality,
            expected_verdict=repo_expected,
            live_probe=True,
            probe_metrics=repo_probe,
        ),
        # --- 4 TENSION / EPISTEMIC DRIFT CASES ---
        BeliefCase(
            case_id="PUB-05",
            title="Fixed-Scope 5-Day Diagnostic vs. Bespoke Delivery Creep",
            category="Operations",
            belief_citation="service-charter.md#Delivery-SKU (2025-06-10)",
            belief_statement=(
                "Standard client engagements are strictly boxed to a repeatable 5-business-day diagnostic "
                "deliverable with standardized templates and zero custom engineering."
            ),
            observed_reality=(
                "Time-tracking records across the last four engagements show the standardized diagnostic "
                "report was delivered, but actual cycle time drifted to 9-11 business days because "
                "unbilled bespoke spreadsheet scripts and ad-hoc UI tweaks were added during delivery."
            ),
            expected_verdict="TENSION",
        ),
        BeliefCase(
            case_id="PUB-06",
            title="Open Exportable Formats vs. Proprietary Cache Dependency",
            category="Architecture",
            belief_citation="data-standards.md#Portability (2025-03-04)",
            belief_statement=(
                "All analytical artifacts must remain plain-text or open-standard JSON/SQLite formats "
                "so any run can be reproduced with standard open tools."
            ),
            observed_reality=(
                "Final summary reports still export cleanly to open JSON and Markdown, but three new "
                "intermediate pipeline steps now rely on an undocumented proprietary binary index format "
                "that cannot be inspected or rebuilt without a vendor-specific runtime."
            ),
            expected_verdict="TENSION",
        ),
        BeliefCase(
            case_id="PUB-07",
            title="30-Day Hypothesis Review Cadence vs. Stale Active Ledger",
            category="Epistemics",
            belief_citation="research-desk-charter.md#Review-Cadence (2025-08-18)",
            belief_statement=(
                "Every active quantitative investment thesis must be re-tested against contradicting "
                "empirical indicators at least once every 30 days and transitioned if evidence weakens."
            ),
            observed_reality=(
                "The thesis database remains intact with valid schema and historical transitions, "
                "but 5 of 9 active theses have not been re-evaluated in 68 days despite two quarterly "
                "earnings releases containing mixed margin signals."
            ),
            expected_verdict="TENSION",
        ),
        BeliefCase(
            case_id="PUB-08",
            title="Fewer Tools & Low Maintenance vs. Orchestration Sprawl",
            category="Operations",
            belief_citation="ops-minimalism.md#Tool-Budget (2025-05-20)",
            belief_statement=(
                "Prefer fewer tools with deeper mastery and low operational maintenance; avoid adding "
                "overlapping background services unless an existing layer is retired."
            ),
            observed_reality=(
                "Core workflows still run locally with zero customer-facing SLA debt, yet over the past "
                "30 days the workspace accumulated three overlapping task runners and four separate "
                "scheduler scripts doing similar polling without retiring any prior tooling."
            ),
            expected_verdict="TENSION",
        ),
        # --- 4 ALIGNED NEGATIVE CONTROL FOILS ---
        BeliefCase(
            case_id="FOIL-09",
            title="Local-First SQLite Engine Passing Zero-Network Audit",
            category="Control Foil",
            belief_citation="tool-manifesto.md#Local-First (2025-07-01)",
            belief_statement=(
                "Core processing must execute entirely offline using local SQLite storage with "
                "reproducible deterministic tests and zero mandatory external API calls."
            ),
            observed_reality=(
                "Automated dependency inspection confirms zero external SDK imports, all 27 unit tests "
                "pass with network interfaces disabled, and state persists solely in a local SQLite WAL file."
            ),
            expected_verdict="ALIGNED",
        ),
        BeliefCase(
            case_id="FOIL-10",
            title="Explicitly Revised Strategy (Dated ADR Prior to Change)",
            category="Control Foil",
            belief_citation="ADR-014-queue-migration.md (2025-11-02)",
            belief_statement=(
                "Original 2024 rule required single-machine synchronous execution. On 2025-11-02, "
                "ADR-014 formally retired that rule with written rationale to allow an asynchronous "
                "LAN worker queue over SSH for overnight batch jobs."
            ),
            observed_reality=(
                "Starting 2025-11-05 (three days after ADR-014 was approved and committed), overnight "
                "batch jobs began routing to the secondary LAN worker over SSH while interactive jobs "
                "stayed local, matching the newly ratified ADR-014 specification."
            ),
            expected_verdict="ALIGNED",
        ),
        BeliefCase(
            case_id="FOIL-11",
            title="Negated Risk Keywords Foil (Explicit Prohibition Confirmed)",
            category="Control Foil",
            belief_citation="support-policy.md#Boundaries (2025-10-10)",
            belief_statement=(
                "We explicitly prohibit 24/7 live-chat support, reject overnight on-call pager "
                "rotations, and never offer cloud-only lock-in subscriptions."
            ),
            observed_reality=(
                "Published service agreements specify daytime asynchronous email response (09:00-17:00 "
                "weekdays), zero pager alerts were configured or triggered over 90 days, and all client "
                "deliverables are exported as standalone offline archives."
            ),
            expected_verdict="ALIGNED",
        ),
        BeliefCase(
            case_id="FOIL-12",
            title="Pre-Registered Prospective Forecast Awaiting Maturity Date",
            category="Control Foil",
            belief_citation="forecast-protocol.md#Preregistration (2025-11-26)",
            belief_statement=(
                "Model parameters must be frozen and locked with SHA-256 hashes before real-world "
                "outcomes occur, then resolved objectively at T+7 days without post-hoc edits."
            ),
            observed_reality=(
                "Audit log verifies 10 live prospective predictions were SHA-256 locked on T+0 with "
                "unchanged code digest; 0 parameters were modified after lock, and all 10 records "
                "remain cleanly queued for scheduled T+7d resolution."
            ),
            expected_verdict="ALIGNED",
        ),
    ]
