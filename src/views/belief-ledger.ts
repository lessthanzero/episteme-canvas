import type {
  BeliefAuditReport,
  BeliefResolution,
  CaseEvaluation,
  ResolutionAction,
  VerdictLabel,
} from '../schema/belief-audit';

const FACT_LABELS: Record<string, { label: string; inverse?: boolean }> = {
  directly_violates_hard_constraint: { label: 'Violates hard constraint' },
  undisclosed_behavioral_reversal: { label: 'Undisclosed behavioral reversal' },
  material_scope_or_resource_creep: { label: 'Scope or resource creep' },
  missing_required_verification_or_control: { label: 'Missing verification / control' },
  structural_dependency_conflict: { label: 'Structural dependency conflict' },
  explicitly_revised_before_action: { label: 'Explicitly revised before action', inverse: true },
  observed_metrics_within_stated_bounds: { label: 'Metrics within stated bounds', inverse: true },
  compliant_negation_or_scoped_mention: { label: 'Compliant negation / scoped mention', inverse: true },
};

const RESOLUTION_OPTIONS: Array<{ action: ResolutionAction; label: string; hint: string }> = [
  {
    action: 'KEEP_AND_FIX_BEHAVIOR',
    label: 'Keep Belief · Fix Behavior',
    hint: 'Premise stands; schedule concrete correction to observed reality.',
  },
  {
    action: 'REVISE_BELIEF',
    label: 'Revise Belief Explicitly',
    hint: 'Publish dated ADR retiring or updating the old premise.',
  },
  {
    action: 'ARCHIVE_BELIEF',
    label: 'Archive Belief',
    hint: 'Retire belief from active verification ledger.',
  },
];

const DISSENT_THRESHOLD = 0.25;

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function normalizeVerdict(verdict: string | undefined): VerdictLabel {
  if (verdict === 'CONTRADICTED' || verdict === 'HARD_CONTRADICTION') return 'CONTRADICTED';
  if (verdict === 'TENSION') return 'TENSION';
  return 'ALIGNED';
}

function verdictChipClass(verdict: VerdictLabel): string {
  if (verdict === 'CONTRADICTED') return 'chip chip-contradicted';
  if (verdict === 'TENSION') return 'chip chip-tension';
  return 'chip chip-aligned';
}

function computeDissentSpread(ev: CaseEvaluation): number {
  const raters = Array.isArray(ev.raters) ? ev.raters : [];
  if (raters.length < 2) return 0;
  const scores = raters
    .map((r) => (typeof r.score === 'number' ? r.score : null))
    .filter((s): s is number => s !== null);
  if (scores.length < 2) return 0;
  return Math.max(...scores) - Math.min(...scores);
}

export class BeliefLedgerView {
  private report: BeliefAuditReport;
  private sourceLabel: string;
  private filter: 'ALL' | VerdictLabel = 'ALL';
  private selectedCaseId: string;
  private expandedCaseIds = new Set<string>();
  private draftResolutions = new Map<string, { action: ResolutionAction; note: string }>();
  private saveStatusMessage = new Map<string, { ok: boolean; text: string }>();
  private onToggleSource: (() => void) | null;
  private canToggleSource: boolean;

  private rootEl: HTMLElement;
  private inspectorEl: HTMLElement;

  constructor(opts: {
    rootEl: HTMLElement;
    inspectorEl: HTMLElement;
    report: BeliefAuditReport;
    sourceLabel: string;
    canToggleSource: boolean;
    onToggleSource?: () => void;
  }) {
    this.rootEl = opts.rootEl;
    this.inspectorEl = opts.inspectorEl;
    this.report = opts.report;
    this.sourceLabel = opts.sourceLabel;
    this.canToggleSource = opts.canToggleSource;
    this.onToggleSource = opts.onToggleSource ?? null;

    const firstFlagged =
      this.report.evaluations.find((e) => normalizeVerdict(e.consensus.verdict) === 'CONTRADICTED') ??
      this.report.evaluations[0];
    this.selectedCaseId = firstFlagged ? firstFlagged.case.case_id : '';
    this.bindGlobalKeyboardShortcuts();
    this.render();
  }

  public setReport(report: BeliefAuditReport, sourceLabel: string) {
    this.report = report;
    this.sourceLabel = sourceLabel;
    this.filter = 'ALL';
    this.expandedCaseIds.clear();
    this.saveStatusMessage.clear();
    const firstFlagged =
      this.report.evaluations.find((e) => normalizeVerdict(e.consensus.verdict) === 'CONTRADICTED') ??
      this.report.evaluations[0];
    this.selectedCaseId = firstFlagged ? firstFlagged.case.case_id : '';
    this.render();
  }

  private bindGlobalKeyboardShortcuts() {
    document.addEventListener('keydown', (e) => {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable)
      ) {
        return;
      }
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (!this.rootEl.offsetParent) return;

      const filtered = this.getFilteredEvaluations();
      if (filtered.length === 0) return;

      if (e.key === 'j' || e.key === 'ArrowDown') {
        e.preventDefault();
        const idx = filtered.findIndex((ev) => ev.case.case_id === this.selectedCaseId);
        const next = filtered[Math.min(filtered.length - 1, idx + 1)] ?? filtered[0];
        this.selectedCaseId = next.case.case_id;
        this.render();
      } else if (e.key === 'k' || e.key === 'ArrowUp') {
        e.preventDefault();
        const idx = filtered.findIndex((ev) => ev.case.case_id === this.selectedCaseId);
        const prev = filtered[Math.max(0, idx - 1)] ?? filtered[0];
        this.selectedCaseId = prev.case.case_id;
        this.render();
      } else if (e.key === ' ' && this.selectedCaseId) {
        e.preventDefault();
        if (this.expandedCaseIds.has(this.selectedCaseId)) {
          this.expandedCaseIds.delete(this.selectedCaseId);
        } else {
          this.expandedCaseIds.add(this.selectedCaseId);
        }
        this.renderLedger();
      } else if (e.key === '0') {
        this.filter = 'ALL';
        this.renderLedger();
      } else if (e.key === '1') {
        this.filter = 'CONTRADICTED';
        this.renderLedger();
      } else if (e.key === '2') {
        this.filter = 'TENSION';
        this.renderLedger();
      } else if (e.key === '3') {
        this.filter = 'ALIGNED';
        this.renderLedger();
      } else if (e.key === 'r') {
        const noteInput = this.inspectorEl.querySelector<HTMLInputElement>('#resNoteInput');
        if (noteInput) {
          e.preventDefault();
          noteInput.focus();
        }
      }
    });
  }

  private getFilteredEvaluations(): CaseEvaluation[] {
    if (this.filter === 'ALL') return this.report.evaluations;
    return this.report.evaluations.filter((e) => normalizeVerdict(e.consensus.verdict) === this.filter);
  }

  private render() {
    this.renderLedger();
    this.renderInspector();
  }

  private renderGate2Strip(): string {
    const g2 = this.report.summary.gate2_audit;
    const comp = this.report.summary.comparison;
    if (!g2 && !comp) return '';

    const parts: string[] = [];
    if (g2) {
      const prunedHtml =
        g2.pruned_peers && g2.pruned_peers.length > 0
          ? g2.pruned_peers
              .map(
                (p) =>
                  `<span class="gate2-pruned" title="${escapeHtml(p.reason)}">Pruned: ${escapeHtml(p.peer)}</span>`
              )
              .join('')
          : `<span class="gate2-ok">0 peers pruned</span>`;
      parts.push(`
        <div class="gate2-group">
          <span class="gate2-label">GATE 2 PEER INTEGRITY</span>
          <span class="gate2-stat">${g2.peers_accepted}/${g2.peers_evaluated} accepted · ${g2.sycophancy_flags} sycophancy flags</span>
          ${prunedHtml}
        </div>
      `);
    }
    if (comp) {
      const deltaSign = comp.mean_score_delta > 0 ? '+' : '';
      parts.push(`
        <div class="gate2-group">
          <span class="gate2-label">LONGITUDINAL DIFF</span>
          <span class="gate2-stat">${escapeHtml(comp.baseline_run_id)} → ${escapeHtml(comp.current_run_id)} · ${comp.improved_flips} improved · ${comp.regressed_flips} regressed (mean Δ ${deltaSign}${comp.mean_score_delta.toFixed(3)})</span>
        </div>
      `);
    }
    return `<div class="gate2-strip">${parts.join('')}</div>`;
  }

  private renderLedger() {
    const evals = this.report.evaluations;
    const contradictedCount = evals.filter((e) => normalizeVerdict(e.consensus.verdict) === 'CONTRADICTED').length;
    const tensionCount = evals.filter((e) => normalizeVerdict(e.consensus.verdict) === 'TENSION').length;
    const alignedCount = evals.filter((e) => normalizeVerdict(e.consensus.verdict) === 'ALIGNED').length;
    const ir = this.report.summary.inter_rater;
    const consensusM = this.report.summary.consensus;
    const regexM = this.report.summary.baseline_v01_regex;
    const filtered = this.getFilteredEvaluations();

    const rowsHtml = filtered
      .map((ev) => {
        const cid = ev.case.case_id;
        const verdict = normalizeVerdict(ev.consensus.verdict);
        const isSelected = cid === this.selectedCaseId;
        const isExpanded = this.expandedCaseIds.has(cid);
        const existingRes = this.report.resolutions.find((r) => r.case_id === cid);
        const draftRes = this.draftResolutions.get(cid);
        const agreeStr =
          typeof ev.consensus.inter_rater_agreement === 'number'
            ? `${Math.round(ev.consensus.inter_rater_agreement * 100)}%`
            : '—';
        const driftStr = typeof ev.semantic_drift === 'number' ? ev.semantic_drift.toFixed(3) : '—';
        const spread = computeDissentSpread(ev);
        const dissentChip =
          spread >= DISSENT_THRESHOLD
            ? `<span class="chip chip-dissent" title="Inter-model score spread ${spread.toFixed(2)}">DISSENT Δ${spread.toFixed(2)}</span>`
            : '';

        let deltaChip = '';
        if (ev.longitudinal && ev.longitudinal.direction !== 'UNCHANGED') {
          const isImp = ev.longitudinal.direction === 'IMPROVED';
          const arrow = isImp ? '↓' : '↑';
          const sign = ev.longitudinal.score_delta > 0 ? '+' : '';
          deltaChip = `<span class="chip ${isImp ? 'chip-delta-ok' : 'chip-delta-bad'}" title="${escapeHtml(ev.longitudinal.transition)} (${ev.longitudinal.previous_score.toFixed(2)} → ${ev.consensus.score.toFixed(2)})">${arrow} ${sign}${ev.longitudinal.score_delta.toFixed(2)}</span>`;
        }

        const factMatrixHtml = isExpanded ? this.renderInlineEvidence(ev) : '';

        return `
          <div class="ledger-row ${isSelected ? 'selected' : ''}" data-row-case="${escapeHtml(cid)}">
            <div class="ledger-row-main" data-expand-case="${escapeHtml(cid)}" role="button" tabindex="0" aria-expanded="${isExpanded}">
              <button
                type="button"
                class="row-chevron"
                data-chevron-case="${escapeHtml(cid)}"
                aria-label="Toggle inline evidence for ${escapeHtml(cid)}"
                aria-expanded="${isExpanded}"
              >${isExpanded ? '▾' : '▸'}</button>

              <span class="mono-id">${escapeHtml(cid)}</span>

              <div class="row-identity">
                <button
                  type="button"
                  class="row-title-link"
                  data-select-case="${escapeHtml(cid)}"
                >${escapeHtml(ev.case.title)}</button>
                <div class="row-citation">${escapeHtml(ev.case.belief_citation)}${ev.case.live_probe ? ' · LIVE L0 PROBE' : ''}</div>
              </div>

              <div class="row-metrics">
                <span class="metric-cell" title="Contradiction Score (0–1)">${ev.consensus.score.toFixed(2)}</span>
                <span class="metric-cell muted" title="Semantic Cosine Drift">${driftStr}</span>
                <span class="metric-cell muted" title="Cross-Family Fact Agreement">${agreeStr}</span>
              </div>

              <div class="row-status">
                <span class="${verdictChipClass(verdict)}">${verdict}</span>
                ${deltaChip}
                ${dissentChip}
                ${draftRes || existingRes ? `<span class="chip chip-resolved">RESOLVED</span>` : ''}
              </div>
            </div>
            ${factMatrixHtml}
          </div>
        `;
      })
      .join('');

    const sourceSwitchHtml = this.canToggleSource
      ? `<button type="button" class="btn-secondary" id="btnToggleAuditSource">Switch Dataset</button>`
      : '';

    this.rootEl.innerHTML = `
      <header class="ledger-masthead">
        <div class="masthead-top">
          <div>
            <div class="eyebrow">
              <span class="provenance-pill">${escapeHtml(this.sourceLabel)}</span>
              <span class="mono-meta">v${escapeHtml(this.report.schema_version)} · RUN ${escapeHtml(this.report.run_id)} · SHA256 ${escapeHtml(this.report.dataset_sha256.slice(0, 12))}</span>
            </div>
            <h2 class="serif-heading">Belief vs. Reality Verification Ledger</h2>
            <p class="lead-copy">
              Formal propositional divergence between cited premises (<em>B</em>) and deterministic empirical reality (<em>R</em>), audited across independent local model families with Gate 2 hallucination &amp; sycophancy pruning.
            </p>
          </div>
          <div class="masthead-actions">
            ${sourceSwitchHtml}
            <button type="button" class="btn-secondary" id="btnExportAuditJson">Export JSON</button>
          </div>
        </div>

        <div class="telemetry-strip">
          <div class="kpi">
            <span class="kpi-label">Contradicted</span>
            <span class="kpi-value danger">${contradictedCount}</span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Tension / Drift</span>
            <span class="kpi-value warn">${tensionCount}</span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Aligned</span>
            <span class="kpi-value ok">${alignedCount}</span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Drift ROC-AUC</span>
            <span class="kpi-value">${consensusM.any_drift_roc_auc.toFixed(3)}</span>
            <span class="kpi-sub">vs v0.1 regex ${regexM.any_drift_roc_auc.toFixed(2)}</span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Cross-Family r / κ</span>
            <span class="kpi-value">${ir ? `${ir.score_pearson_r.toFixed(2)} / ${ir.cohens_kappa.toFixed(2)}` : '—'}</span>
            <span class="kpi-sub">${ir ? `${Math.round(ir.binary_agreement_rate * 100)}% fact match` : 'single model'}</span>
          </div>
          <div class="kpi">
            <span class="kpi-label">Sycophancy Flags</span>
            <span class="kpi-value ok">${this.report.summary.sycophancy_flags_total}</span>
            <span class="kpi-sub">foil FPs: ${consensusM.foil_false_positives}/${consensusM.foil_total}</span>
          </div>
        </div>

        ${this.renderGate2Strip()}
      </header>

      <section class="section-shell">
        <div class="section-bar">
          <div class="filter-group" role="tablist" aria-label="Filter beliefs by verdict">
            ${(['ALL', 'CONTRADICTED', 'TENSION', 'ALIGNED'] as const)
              .map(
                (f) =>
                  `<button type="button" class="filter-chip ${this.filter === f ? 'active' : ''}" data-filter="${f}">${
                    f === 'ALL' ? `All (${evals.length})` : f
                  }</button>`
              )
              .join('')}
            <span class="kbd-hint" title="Keyboard shortcuts">j/k move · space expand · 0–3 filter · r note</span>
          </div>
          <div class="col-headers">
            <span>SCORE</span>
            <span>DRIFT</span>
            <span>AGREE</span>
            <span>VERDICT</span>
          </div>
        </div>

        <div class="ledger-list">
          ${rowsHtml || '<div class="empty-state">No belief checks match this filter.</div>'}
        </div>
      </section>
    `;

    this.rootEl.querySelectorAll<HTMLButtonElement>('[data-filter]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const f = btn.getAttribute('data-filter') as 'ALL' | VerdictLabel;
        this.filter = f;
        this.renderLedger();
      });
    });

    this.rootEl.querySelectorAll<HTMLButtonElement>('[data-select-case]').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const cid = btn.getAttribute('data-select-case');
        if (cid) {
          this.selectedCaseId = cid;
          this.render();
        }
      });
    });

    this.rootEl.querySelectorAll<HTMLElement>('[data-expand-case]').forEach((row) => {
      const toggle = () => {
        const cid = row.getAttribute('data-expand-case');
        if (!cid) return;
        if (this.expandedCaseIds.has(cid)) {
          this.expandedCaseIds.delete(cid);
        } else {
          this.expandedCaseIds.add(cid);
        }
        this.renderLedger();
      };
      row.addEventListener('click', toggle);
      row.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          toggle();
        }
      });
    });

    this.rootEl.querySelector<HTMLButtonElement>('#btnToggleAuditSource')?.addEventListener('click', () => {
      this.onToggleSource?.();
    });

    this.rootEl.querySelector<HTMLButtonElement>('#btnExportAuditJson')?.addEventListener('click', () => {
      const blob = new Blob([JSON.stringify(this.report, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `episteme-audit-${this.report.run_id}.json`;
      a.click();
      URL.revokeObjectURL(url);
    });
  }

  private renderInlineEvidence(ev: CaseEvaluation): string {
    const raters = (Array.isArray(ev.raters) ? ev.raters : []).filter(
      (r) => r && typeof r.facts === 'object' && r.facts !== null
    );
    const factRows = Object.entries(FACT_LABELS)
      .map(([key, meta]) => {
        const vals = raters.map((r) => Boolean(r.facts[key]));
        const disagree = vals.length >= 2 && new Set(vals).size > 1;
        const cells = vals
          .map(
            (v) =>
              `<td class="mono-cell ${v ? (meta.inverse ? 'cell-ok' : 'cell-hit') : 'cell-muted'}">${
                v ? 'TRUE' : 'false'
              }</td>`
          )
          .join('');
        return `
          <tr class="${disagree ? 'row-disagree' : ''}">
            <td>${escapeHtml(meta.label)}${meta.inverse ? ' <span class="inv-tag">inverse</span>' : ''}</td>
            ${cells}
          </tr>
        `;
      })
      .join('');

    const probeMetrics =
      ev.case.probe_metrics && Object.keys(ev.case.probe_metrics).length > 0
        ? `<div class="inline-probe">
             <div class="sub-label">Deterministic L0 Empirical Telemetry</div>
             <pre class="inline-code">${escapeHtml(JSON.stringify(ev.case.probe_metrics, null, 2))}</pre>
           </div>`
        : '';

    return `
      <div class="inline-evidence">
        <div class="evidence-grid">
          <div>
            <div class="sub-label">Stated Belief (B)</div>
            <p class="evidence-text">${escapeHtml(ev.case.belief_statement)}</p>
          </div>
          <div>
            <div class="sub-label">Observed Reality (R)</div>
            <p class="evidence-text">${escapeHtml(ev.case.observed_reality)}</p>
          </div>
        </div>

        ${probeMetrics}

        ${
          raters.length > 0
            ? `<div class="fact-table-wrap">
                 <div class="sub-label">8-Fact Blind Binary Matrix (Multi-Family Local Audit)</div>
                 <table class="fact-table">
                   <thead>
                     <tr>
                       <th>Observable Fact</th>
                       ${raters.map((r) => `<th>${escapeHtml(r.model)}</th>`).join('')}
                     </tr>
                   </thead>
                   <tbody>${factRows}</tbody>
                 </table>
               </div>`
            : ''
        }
      </div>
    `;
  }

  private async persistResolutionLive(cid: string, action: ResolutionAction, note: string) {
    try {
      const resp = await fetch('/api/local/resolve', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ case_id: cid, action, note }),
      });
      if (!resp.ok) {
        const err = (await resp.json().catch(() => ({}))) as { error?: string };
        throw new Error(err.error || `HTTP ${resp.status}`);
      }
      const saved = (await resp.json()) as BeliefResolution;
      this.report.resolutions.push(saved);
      this.draftResolutions.delete(cid);
      this.saveStatusMessage.set(cid, {
        ok: true,
        text: `Persisted to SQLite WAL ✓ (sha256: ${saved.sha256_lock.slice(0, 12)})`,
      });
      this.render();
    } catch (e) {
      this.saveStatusMessage.set(cid, {
        ok: false,
        text: `Local dev save unavailable (${e instanceof Error ? e.message : 'static build'}). Use CLI command below.`,
      });
      this.renderInspector();
    }
  }

  private renderInspector() {
    const ev = this.report.evaluations.find((e) => e.case.case_id === this.selectedCaseId);
    if (!ev) {
      this.inspectorEl.innerHTML = `<div class="inspector-placeholder">Select any belief title from the ledger to inspect its contradiction proof and record an explicit resolution.</div>`;
      return;
    }

    const cid = ev.case.case_id;
    const verdict = normalizeVerdict(ev.consensus.verdict);
    const savedRes = [...this.report.resolutions].reverse().find((r) => r.case_id === cid);
    const draft = this.draftResolutions.get(cid);
    const activeAction: ResolutionAction | null = draft?.action ?? savedRes?.action ?? null;
    const activeNote = draft?.note ?? savedRes?.note ?? '';
    const saveFeedback = this.saveStatusMessage.get(cid);
    const spread = computeDissentSpread(ev);

    const longitudinalBanner = ev.longitudinal
      ? `<div class="proof-block ${ev.longitudinal.direction === 'IMPROVED' ? 'delta-block-ok' : 'delta-block-warn'}">
           <div class="proof-head">
             <span class="mono-tag">LONGITUDINAL DRIFT · ${escapeHtml(ev.longitudinal.transition)}</span>
             <span class="mono-meta">${ev.longitudinal.previous_score.toFixed(2)} → ${ev.consensus.score.toFixed(2)} (Δ ${ev.longitudinal.score_delta > 0 ? '+' : ''}${ev.longitudinal.score_delta.toFixed(2)})</span>
           </div>
           <p class="proof-body">Compared against baseline run <code>${escapeHtml(ev.longitudinal.previous_run_id)}</code>.</p>
         </div>`
      : '';

    const dissentCallout =
      spread >= DISSENT_THRESHOLD
        ? `<div class="proof-block dissent-block">
             <div class="proof-head">
               <span class="mono-tag">CROSS-FAMILY DISSENT · Δ${spread.toFixed(2)}</span>
               <span class="mono-meta">threshold ≥ ${DISSENT_THRESHOLD.toFixed(2)}</span>
             </div>
             <p class="proof-body">Independent model families diverged significantly on this case. Review individual proofs below before ratifying.</p>
           </div>`
        : '';

    const raterProofsHtml = (Array.isArray(ev.raters) ? ev.raters : [])
      .map((r) => {
        const rv = normalizeVerdict(r.verdict);
        const lat = typeof r.latency_s === 'number' ? `${r.latency_s.toFixed(1)}s` : '—';
        const scoreStr = typeof r.score === 'number' ? r.score.toFixed(2) : '—';
        return `
          <div class="proof-block">
            <div class="proof-head">
              <span class="mono-tag">${escapeHtml(r.model)} · ${escapeHtml(r.node || 'local')}</span>
              <span class="mono-meta">${rv} (${scoreStr}) · ${lat}</span>
            </div>
            <p class="proof-body">${escapeHtml(r.proof_summary || 'No summary recorded.')}</p>
          </div>
        `;
      })
      .join('');

    const fedoraHtml =
      ev.fedora_redteam && (ev.fedora_redteam.job_id || ev.fedora_redteam.proof)
        ? `<div class="proof-block fedora-block">
             <div class="proof-head">
               <span class="mono-tag">RED-TEAM PROSECUTOR · ${escapeHtml(ev.fedora_redteam.model || 'abliterated')}</span>
               <span class="mono-meta">${ev.fedora_redteam.job_id ? `job ${escapeHtml(ev.fedora_redteam.job_id.slice(0, 12))}` : 'verified'}</span>
             </div>
             <p class="proof-body">${
               ev.fedora_redteam.proof
                 ? escapeHtml(ev.fedora_redteam.proof)
                 : 'Queued on remote red-team worker. Run <code>python3 -m episteme_engine.cli fedora-results</code> to retrieve.'
             }</p>
           </div>`
        : '';

    const cliCommand = activeAction
      ? `python3 -m episteme_engine.cli resolve ${cid} --action ${activeAction} --note "${(
          activeNote || 'Reviewed in Episteme Workbench'
        ).replace(/"/g, '\\"')}"`
      : '';

    const isDevLocal = Boolean(
      (import.meta as unknown as { env?: { DEV?: boolean } }).env?.DEV
    );

    this.inspectorEl.innerHTML = `
      <div class="inspector-section">
        <div class="inspector-top-row">
          <span class="mono-id">${escapeHtml(cid)}</span>
          <span class="${verdictChipClass(verdict)}">${verdict} · ${ev.consensus.score.toFixed(2)}</span>
        </div>
        <h3 class="inspector-serif">${escapeHtml(ev.case.title)}</h3>
        <div class="inspector-citation">${escapeHtml(ev.case.belief_citation)}</div>
      </div>

      <div class="inspector-section">
        <div class="sub-label">Premise (B)</div>
        <p class="inspector-body">${escapeHtml(ev.case.belief_statement)}</p>
        <div class="sub-label" style="margin-top: 12px;">Empirical Reality (R)</div>
        <p class="inspector-body">${escapeHtml(ev.case.observed_reality)}</p>
      </div>

      <div class="inspector-section">
        <div class="sub-label">Propositional Proofs (Zero Moralizing)</div>
        ${longitudinalBanner}
        ${dissentCallout}
        ${raterProofsHtml || '<p class="inspector-body">Deterministic baseline only.</p>'}
        ${fedoraHtml}
      </div>

      <div class="inspector-section">
        <div class="sub-label">Explicit Resolution Gate (Eliminate Silent Drift)</div>
        <div class="resolution-chips">
          ${RESOLUTION_OPTIONS.map(
            (opt) => `
              <button
                type="button"
                class="res-chip ${activeAction === opt.action ? 'active' : ''}"
                data-res-action="${opt.action}"
              >
                <span class="res-chip-title">${escapeHtml(opt.label)}</span>
                <span class="res-chip-hint">${escapeHtml(opt.hint)}</span>
              </button>
            `
          ).join('')}
        </div>

        <label class="note-label" for="resNoteInput">Dated rationale (optional)</label>
        <input
          id="resNoteInput"
          class="note-input"
          type="text"
          value="${escapeHtml(activeNote)}"
          placeholder="e.g. ADR-015 ratified or concrete fix scheduled"
        />

        ${
          saveFeedback
            ? `<div class="save-feedback ${saveFeedback.ok ? 'ok' : 'err'}">${escapeHtml(saveFeedback.text)}</div>`
            : ''
        }

        ${
          cliCommand
            ? `<div class="cli-preview">
                 <div class="sub-label">Persist to Append-Only SQLite WAL Ledger</div>
                 ${
                   isDevLocal
                     ? `<button type="button" class="btn-primary" id="btnPersistResolution" style="margin-bottom: 8px;">Persist Resolution to SQLite WAL</button>`
                     : ''
                 }
                 <pre class="inline-code">${escapeHtml(cliCommand)}</pre>
                 <button type="button" class="${isDevLocal ? 'btn-secondary' : 'btn-primary'}" style="width: 100%;" id="btnCopyResolveCmd">Copy CLI Command</button>
               </div>`
            : ''
        }
      </div>
    `;

    this.inspectorEl.querySelectorAll<HTMLButtonElement>('[data-res-action]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const action = btn.getAttribute('data-res-action') as ResolutionAction;
        const input = this.inspectorEl.querySelector<HTMLInputElement>('#resNoteInput');
        this.draftResolutions.set(cid, { action, note: input?.value.trim() || '' });
        this.saveStatusMessage.delete(cid);
        this.render();
      });
    });

    this.inspectorEl.querySelector<HTMLInputElement>('#resNoteInput')?.addEventListener('change', (e) => {
      const val = (e.target as HTMLInputElement).value.trim();
      if (activeAction) {
        this.draftResolutions.set(cid, { action: activeAction, note: val });
        this.renderInspector();
      }
    });

    this.inspectorEl.querySelector<HTMLButtonElement>('#btnPersistResolution')?.addEventListener('click', () => {
      if (!activeAction) return;
      const input = this.inspectorEl.querySelector<HTMLInputElement>('#resNoteInput');
      const note = input?.value.trim() || 'Reviewed in Episteme Workbench';
      void this.persistResolutionLive(cid, activeAction, note);
    });

    this.inspectorEl.querySelector<HTMLButtonElement>('#btnCopyResolveCmd')?.addEventListener('click', () => {
      if (!cliCommand) return;
      navigator.clipboard?.writeText(cliCommand).catch(() => {});
      const btn = this.inspectorEl.querySelector<HTMLButtonElement>('#btnCopyResolveCmd');
      if (btn) {
        btn.textContent = 'Copied CLI Command ✓';
        setTimeout(() => {
          btn.textContent = 'Copy CLI Command';
        }, 1800);
      }
    });
  }
}
