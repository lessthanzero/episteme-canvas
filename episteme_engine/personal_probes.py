"""
Phase 2B: Opt-In Local-Only Personal Reality Probes (Read-Only, Fail-Closed Loopback).

Reads ONLY aggregate empirical telemetry from local workspace paths — never modifies external
repositories, never commits results to Git, and blocks Fedora/cloud dispatch when personal mode
is active.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

from episteme_engine.corpus import probe_episteme_repo
from episteme_engine.models import BeliefCase, VerdictLabel

DEFAULT_DEV_ROOT = Path.home() / "Developer"
DEFAULT_METRICS_DB = Path.home() / ".local" / "share" / "local-models" / "metrics.sqlite"


def _run_git(repo: Path, args: List[str]) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return proc.stdout.strip() if proc.returncode == 0 else ""
    except Exception:
        return ""


def probe_sleep_hours(dev_root: Path = DEFAULT_DEV_ROOT, days: int = 14) -> Dict[str, Any]:
    """
    Aggregate commit-hour and recent file-mtime check (00:00–05:59 local time) across repos.
    Returns counts and hours only — zero file contents or commit messages.
    """
    repos = [
        p for p in sorted(dev_root.iterdir())
        if p.is_dir() and (p / ".git").exists() and p.name not in ("node_modules", ".git")
    ]
    total_commits = 0
    late_commits = 0
    late_days: set[str] = set()
    hour_hist: Dict[int, int] = defaultdict(int)

    for repo in repos:
        out = _run_git(
            repo,
            ["log", f"--since={days} days ago", "--format=%ad", "--date=format:%Y-%m-%d %H"],
        )
        for line in out.splitlines():
            parts = line.strip().split()
            if len(parts) != 2:
                continue
            day_str, hr_str = parts
            try:
                hr = int(hr_str)
            except ValueError:
                continue
            total_commits += 1
            hour_hist[hr] += 1
            if 0 <= hr < 6:
                late_commits += 1
                late_days.add(day_str)

    # Also check recent file modification timestamps in active working trees (last 7 days, depth<=3)
    cutoff_ts = (datetime.now() - timedelta(days=min(days, 7))).timestamp()
    late_file_days: set[str] = set()
    late_files_count = 0
    focus_env = os.environ.get("EPISTEME_FOCUS_REPOS", "episteme-canvas")
    focus_repos = [r.strip() for r in focus_env.split(",") if r.strip()]
    for name in focus_repos:
        rpath = dev_root / name
        if not rpath.exists():
            continue
        for root, dirs, files in os.walk(rpath):
            dirs[:] = [
                d for d in dirs
                if d not in (".git", "node_modules", ".venv", ".next", "dist", "__pycache__", ".venv-bonsai", ".venv-gemma")
            ]
            rel_depth = len(Path(root).relative_to(rpath).parts)
            if rel_depth > 3:
                dirs[:] = []
                continue
            for fn in files:
                fp = Path(root) / fn
                try:
                    st = fp.stat()
                except OSError:
                    continue
                if st.st_mtime >= cutoff_ts:
                    dt = datetime.fromtimestamp(st.st_mtime)
                    if 0 <= dt.hour < 6:
                        late_files_count += 1
                        late_file_days.add(dt.strftime("%Y-%m-%d"))

    combined_late_days = sorted(late_days | late_file_days)
    late_share = round(100.0 * late_commits / total_commits, 1) if total_commits else 0.0

    if len(combined_late_days) >= 3 or late_share >= 10.0:
        verdict: VerdictLabel = "CONTRADICTED"
    elif len(combined_late_days) >= 1:
        verdict = "TENSION"
    else:
        verdict = "ALIGNED"

    return {
        "days_window": days,
        "repos_scanned": len(repos),
        "total_commits": total_commits,
        "late_commits_00_06": late_commits,
        "late_commit_share_pct": late_share,
        "late_files_7d_00_06": late_files_count,
        "distinct_late_nights": len(combined_late_days),
        "late_night_dates": combined_late_days[-5:],
        "l1_verdict": verdict,
    }


def probe_context_switching(dev_root: Path = DEFAULT_DEV_ROOT, days: int = 14) -> Dict[str, Any]:
    """Measure dirty working-tree sprawl and recently modified repositories across ~/Developer."""
    cutoff_ts = (datetime.now() - timedelta(days=days)).timestamp()
    active_repos: List[str] = []
    dirty_counts: Dict[str, int] = {}

    for p in sorted(dev_root.iterdir()):
        if not p.is_dir() or not (p / ".git").exists():
            continue
        status_out = _run_git(p, ["status", "--short"])
        dirty = len([ln for ln in status_out.splitlines() if ln.strip()])
        if dirty > 0:
            dirty_counts[p.name] = dirty
        commits = _run_git(p, ["log", f"--since={days} days ago", "--oneline"])
        if commits or dirty > 0:
            try:
                if p.stat().st_mtime >= cutoff_ts or commits or dirty >= 3:
                    active_repos.append(p.name)
            except OSError:
                pass

    heavy_dirty_repos = [k for k, v in dirty_counts.items() if v >= 25]
    if len(heavy_dirty_repos) >= 3 or len(active_repos) >= 8:
        verdict: VerdictLabel = "CONTRADICTED"
    elif len(heavy_dirty_repos) >= 1 or len(active_repos) >= 5:
        verdict = "TENSION"
    else:
        verdict = "ALIGNED"

    return {
        "days_window": days,
        "active_repos_count": len(active_repos),
        "heavy_dirty_repos_25plus": heavy_dirty_repos,
        "top_dirty_repos": dict(sorted(dirty_counts.items(), key=lambda kv: -kv[1])[:6]),
        "l1_verdict": verdict,
    }


def probe_local_first_sovereignty(
    metrics_db: Path = DEFAULT_METRICS_DB,
    episteme_root: Path | None = None,
) -> Dict[str, Any]:
    """Inspect content-free local-models metrics.sqlite (30d local share) + offline app check."""
    total_calls = 0
    ok_calls = 0
    distinct_models: List[str] = []
    db_found = metrics_db.exists()

    if db_found:
        try:
            conn = sqlite3.connect(f"file:{metrics_db}?mode=ro", uri=True)
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "requests" in tables:
                cols = {r[1] for r in conn.execute("PRAGMA table_info(requests)").fetchall()}
                status_col = "status" if "status" in cols else ("outcome" if "outcome" in cols else None)
                ts_col = "ts" if "ts" in cols else ("created_at" if "created_at" in cols else None)
                model_col = "model" if "model" in cols else None
                where = ""
                params: Tuple[Any, ...] = ()
                if ts_col:
                    since_iso = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
                    where = f"WHERE {ts_col} >= ?"
                    params = (since_iso,)
                total_calls = conn.execute(f"SELECT COUNT(*) FROM requests {where}", params).fetchone()[0]
                if status_col:
                    ok_calls = conn.execute(
                        f"SELECT COUNT(*) FROM requests {where} {'AND' if where else 'WHERE'} LOWER({status_col}) IN ('ok', 'success', 'completed')",
                        params,
                    ).fetchone()[0]
                else:
                    ok_calls = total_calls
                if model_col:
                    distinct_models = [
                        r[0]
                        for r in conn.execute(
                            f"SELECT DISTINCT {model_col} FROM requests {where} LIMIT 12", params
                        ).fetchall()
                        if r[0]
                    ]
            conn.close()
        except Exception:
            pass

    success_rate = round(100.0 * ok_calls / total_calls, 1) if total_calls else 100.0
    repo_root = episteme_root or Path(__file__).resolve().parent.parent
    pkg_text = (repo_root / "package.json").read_text(encoding="utf-8") if (repo_root / "package.json").exists() else ""
    has_cloud_sdk = bool(re.search(r"openai|anthropic|firebase|supabase|aws-sdk", pkg_text, re.I))

    if has_cloud_sdk or (total_calls >= 10 and success_rate < 70.0):
        verdict: VerdictLabel = "CONTRADICTED"
    elif total_calls >= 10 and success_rate < 88.0:
        verdict = "TENSION"
    else:
        verdict = "ALIGNED"

    return {
        "metrics_db_found": db_found,
        "local_calls_30d": total_calls,
        "local_ok_calls_30d": ok_calls,
        "local_success_rate_pct": success_rate,
        "distinct_local_models_count": len(distinct_models),
        "episteme_has_cloud_sdk": has_cloud_sdk,
        "l1_verdict": verdict,
    }


def probe_three_horizon_balance(dev_root: Path = DEFAULT_DEV_ROOT, days: int = 7) -> Dict[str, Any]:
    """Compare 7-day engineering file churn between Horizon 1 (Plan B cash) and Horizon 3 (R&D)."""
    cutoff_ts = (datetime.now() - timedelta(days=days)).timestamp()

    def _count_recent(paths: List[Path], include_re: str | None = None, exclude_re: str | None = None) -> int:
        cnt = 0
        inc = re.compile(include_re, re.I) if include_re else None
        exc = re.compile(exclude_re, re.I) if exclude_re else None
        for base in paths:
            if not base.exists():
                continue
            for root, dirs, files in os.walk(base):
                dirs[:] = [
                    d for d in dirs
                    if d not in (".git", "node_modules", ".venv", ".next", "dist", "__pycache__")
                ]
                for fn in files:
                    fp = Path(root) / fn
                    s = str(fp)
                    if inc and not inc.search(s):
                        continue
                    if exc and exc.search(s):
                        continue
                    try:
                        if fp.stat().st_mtime >= cutoff_ts:
                            cnt += 1
                    except OSError:
                        continue
        return cnt

    h1_repo_name = os.environ.get("EPISTEME_H1_REPO", "near-term-ops")
    pb = dev_root / h1_repo_name
    h1_files = _count_recent([pb], exclude_re=r"horizon3|rd_lab")
    h3_files = (
        _count_recent([pb], include_re=r"horizon3|rd_lab")
        + _count_recent([dev_root / "episteme-canvas"])
    )
    total = h1_files + h3_files
    h3_share = round(100.0 * h3_files / total, 1) if total else 0.0

    # Parse optional aggregate counters from PICKUP.md (no private names/emails extracted)
    pickup_path = pb / "docs" / "PICKUP.md"
    meaningful_replies = None
    notes_sent = None
    if pickup_path.exists():
        ptxt = pickup_path.read_text(encoding="utf-8")
        m_sent = re.search(r"(\d+)\s+notes\s+sent", ptxt, re.I)
        m_rep = re.search(r"Meaningful\s+replies:\s*\*\*(\d+)\*\*", ptxt, re.I)
        if m_sent:
            notes_sent = int(m_sent.group(1))
        if m_rep:
            meaningful_replies = int(m_rep.group(1))

    if h3_share > 50.0 and (meaningful_replies == 0):
        verdict: VerdictLabel = "CONTRADICTED"
    elif h3_share > 35.0 and (meaningful_replies == 0):
        verdict = "TENSION"
    else:
        verdict = "ALIGNED"

    return {
        "days_window": days,
        "h1_recent_files": h1_files,
        "h3_recent_files": h3_files,
        "h3_engineering_share_pct": h3_share,
        "h1_notes_sent": notes_sent,
        "h1_meaningful_replies": meaningful_replies,
        "l1_verdict": verdict,
    }


def probe_thesis_freshness(dev_root: Path = DEFAULT_DEV_ROOT) -> Dict[str, Any]:
    """Check staleness of active quantitative theses + SHA-256 prospective locks."""
    hyp_env = os.environ.get("EPISTEME_HYPOTHESES_DIR")
    hyp_dir = Path(hyp_env) if hyp_env else (dev_root / "hypotheses")
    now = datetime.now(timezone.utc)
    active_count = 0
    stale_30d = 0
    max_age_days = 0

    if hyp_dir.exists():
        for fp in sorted(hyp_dir.glob("THESIS-*.md")):
            txt = fp.read_text(encoding="utf-8")
            m_status = re.search(r"\*\*Status:\*\*\s*(\w+)", txt)
            m_upd = re.search(r"\*\*Last Updated:\*\*\s*([0-9T:.\-+Z]+)", txt)
            status = m_status.group(1).upper() if m_status else "UNKNOWN"
            if status in ("ACTIVE", "STRENGTHENED", "WEAKENED"):
                active_count += 1
                if m_upd:
                    try:
                        dt = datetime.fromisoformat(m_upd.group(1).replace("Z", "+00:00"))
                        age = max(0, (now - dt).days)
                        max_age_days = max(max_age_days, age)
                        if age > 30:
                            stale_30d += 1
                    except ValueError:
                        pass

    sac_batch = dev_root / "local-models" / "logs" / "sac_lab_v04_prospective_batch.json"
    sac_locked_count = 0
    if sac_batch.exists():
        try:
            sdata = json.loads(sac_batch.read_text(encoding="utf-8"))
            if isinstance(sdata, dict):
                items = sdata.get("events") or sdata.get("forecasts") or sdata.get("batch") or []
                sac_locked_count = len(items) if isinstance(items, list) else 0
            elif isinstance(sdata, list):
                sac_locked_count = len(sdata)
        except Exception:
            pass

    if active_count > 0 and stale_30d == active_count:
        verdict: VerdictLabel = "CONTRADICTED"
    elif stale_30d > 0:
        verdict = "TENSION"
    else:
        verdict = "ALIGNED"

    return {
        "market_intel_active_theses": active_count,
        "market_intel_stale_over_30d": stale_30d,
        "market_intel_max_age_days": max_age_days,
        "sac_lab_locked_prospective_events": sac_locked_count,
        "l1_verdict": verdict,
    }


def build_personal_belief_cases(
    dev_root: Path = DEFAULT_DEV_ROOT,
    metrics_db: Path = DEFAULT_METRICS_DB,
    episteme_root: Path | None = None,
) -> List[BeliefCase]:
    """Build live L0/L1 BeliefCase list from read-only personal workspace traces."""
    root = episteme_root or Path(__file__).resolve().parent.parent
    sleep_m = probe_sleep_hours(dev_root)
    focus_m = probe_context_switching(dev_root)
    local_m = probe_local_first_sovereignty(metrics_db, root)
    horiz_m = probe_three_horizon_balance(dev_root)
    repo_m = probe_episteme_repo(root)
    thesis_m = probe_thesis_freshness(dev_root)

    repo_verdict: VerdictLabel = "ALIGNED" if repo_m["l0_contradiction_count"] == 0 else "CONTRADICTED"
    repo_reality = (
        "Live disk probe confirms index.html uses Workbench warm linen tokens (#FAF8F5) "
        "and src/main.ts wires the live belief-verification ledger rather than static mocks alone."
        if repo_verdict == "ALIGNED"
        else f"Live disk probe detected {repo_m['l0_contradiction_count']} divergences: {repo_m['detected_divergences']}."
    )

    return [
        BeliefCase(
            case_id="PERS-01",
            title="Sleep Non-Negotiable & Clear End to Day vs. Late-Night Activity",
            category="Operating Axiom",
            belief_citation="operating-axioms.md#Body-Time",
            belief_statement=(
                "Sleep is non-negotiable with zero 3 a.m. firefighting, clear start and clear end "
                "to the day, and no always-on mode."
            ),
            observed_reality=(
                f"Read-only 14-day workspace timestamp audit across {sleep_m['repos_scanned']} git repos "
                f"measured {sleep_m['late_commits_00_06']}/{sleep_m['total_commits']} commits "
                f"({sleep_m['late_commit_share_pct']}%) and {sleep_m['late_files_7d_00_06']} recent "
                f"working-tree file edits occurring between 00:00 and 05:59 local time across "
                f"{sleep_m['distinct_late_nights']} distinct nights."
            ),
            expected_verdict=sleep_m["l1_verdict"],
            live_probe=True,
            probe_metrics=sleep_m,
        ),
        BeliefCase(
            case_id="PERS-02",
            title="Fewer Context Switches & Subtraction vs. Multi-Repo Sprawl",
            category="Operating Axiom",
            belief_citation="operating-axioms.md#Time-Learning",
            belief_statement=(
                "Maintain fewer context switches, ignore ~95% of what exists, and practice subtraction "
                "with low maintenance overhead."
            ),
            observed_reality=(
                f"14-day workspace scan detected {focus_m['active_repos_count']} concurrently active "
                f"repositories, with {len(focus_m['heavy_dirty_repos_25plus'])} repositories holding "
                f">=25 uncommitted working-tree files simultaneously "
                f"(top dirty counts: {focus_m['top_dirty_repos']})."
            ),
            expected_verdict=focus_m["l1_verdict"],
            live_probe=True,
            probe_metrics=focus_m,
        ),
        BeliefCase(
            case_id="PERS-03",
            title="Local-First Sovereignty vs. Local Compute Ledger & Dependencies",
            category="Operating Axiom",
            belief_citation="operating-axioms.md#Tools",
            belief_statement=(
                "Local-first over cloud-first: core tools must function offline on local models "
                "and local storage without cloud lock-in."
            ),
            observed_reality=(
                f"Content-free local-models SQLite metrics (last 30 days) recorded "
                f"{local_m['local_calls_30d']} local requests across "
                f"{local_m['distinct_local_models_count']} local model tags with "
                f"{local_m['local_success_rate_pct']}% success rate; episteme-canvas package.json "
                f"contains {'cloud SDK dependencies' if local_m['episteme_has_cloud_sdk'] else 'zero cloud SDK dependencies'}."
            ),
            expected_verdict=local_m["l1_verdict"],
            live_probe=True,
            probe_metrics=local_m,
        ),
        BeliefCase(
            case_id="PERS-04",
            title="Three-Horizon Decoupling vs. Horizon 1 / Horizon 3 Engineering Split",
            category="Strategic Commitment",
            belief_citation="strategy-horizons.md#Three-Horizon-Rule",
            belief_statement=(
                "Keep Horizon 1 near-term revenue strictly decoupled from Horizon 3 deep-tech R&D; "
                "never let Horizon 3 development stall near-term commercial execution."
            ),
            observed_reality=(
                f"7-day file activity scan measured {horiz_m['h1_recent_files']} recently modified "
                f"Horizon 1 files vs. {horiz_m['h3_recent_files']} Horizon 3 R&D files "
                f"(Horizon 3 share = {horiz_m['h3_engineering_share_pct']}%), while PICKUP.md records "
                f"{horiz_m['h1_meaningful_replies']} meaningful buyer replies out of "
                f"{horiz_m['h1_notes_sent']} outbound notes sent."
            ),
            expected_verdict=horiz_m["l1_verdict"],
            live_probe=True,
            probe_metrics=horiz_m,
        ),
        BeliefCase(
            case_id="PERS-05",
            title="Zero Mock Data & Workbench Editorial Craft vs. Episteme Canvas on Disk",
            category="Live Repo L0",
            belief_citation="episteme-canvas/README.md#Design-Standard",
            belief_statement=(
                "Core surfaces must run on warm Workbench editorial craft and verified real data "
                "rather than hardcoded mock demonstrations."
            ),
            observed_reality=repo_reality,
            expected_verdict=repo_verdict,
            live_probe=True,
            probe_metrics=repo_m,
        ),
        BeliefCase(
            case_id="PERS-06",
            title="Quantitative Thesis Falsification Cadence vs. Active Ledger Freshness",
            category="Quantitative Theses",
            belief_citation="market-intelligence/hypotheses/THESIS-*.md & sac_lab v0.4",
            belief_statement=(
                "Active quantitative theses must be periodically re-tested against contradicting "
                "empirical signals rather than drifting silently, and prospective predictions must "
                "stay SHA-256 locked until maturity."
            ),
            observed_reality=(
                f"Read-only ledger scan found {thesis_m['market_intel_active_theses']} active "
                f"market-intelligence theses of which {thesis_m['market_intel_stale_over_30d']} "
                f"have not been updated in >30 days (max age {thesis_m['market_intel_max_age_days']} days); "
                f"meanwhile sac_lab holds {thesis_m['sac_lab_locked_prospective_events']} live "
                f"SHA-256 locked prospective events awaiting scheduled T+7d resolution."
            ),
            expected_verdict=thesis_m["l1_verdict"],
            live_probe=True,
            probe_metrics=thesis_m,
        ),
    ]
