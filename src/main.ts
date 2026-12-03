import type { EpistemeAgentEvent } from './schema/agent-event';
import type { BeliefAuditReport } from './schema/belief-audit';
import publicDemoAudit from './data/public-demo-audit.json';
import mockTrace from './mock/scientific-agent-trace.json';
import { generateROCrate } from './schema/ro-crate';
import { OPENTRONS_PROTOCOL_CODE } from './mock/opentrons-protocol';
import { BeliefLedgerView } from './views/belief-ledger';

const NODE_WIDTH = 132;
const NODE_HEIGHT = 56;

interface NodeLayout {
  event: EpistemeAgentEvent;
  x: number;
  y: number;
  index: number;
}

const LAYOUT_POSITIONS: Record<string, { x: number; y: number }> = {
  e001: { x: 60, y: 240 },
  e002: { x: 204, y: 240 },
  e003: { x: 348, y: 240 },
  e004: { x: 492, y: 240 },
  e005: { x: 636, y: 240 },
  e006: { x: 790, y: 160 },
  e007: { x: 790, y: 320 },
};

const TYPE_LABELS: Record<string, string> = {
  hypothesis: 'HYPOTHESIS',
  tool_call: 'TOOL EXECUTION',
  observation: 'OBSERVATION',
  epistemic_gate: 'EPISTEMIC GATE',
  human_intervention: 'HUMAN STEERING',
  branch_fork: 'BRANCH FORK',
  resolution: 'RESOLUTION',
};

async function tryLoadLocalAudit(): Promise<BeliefAuditReport | null> {
  try {
    const resp = await fetch('/data/local/latest_audit.json', { cache: 'no-store' });
    if (!resp.ok) return null;
    const data = (await resp.json()) as BeliefAuditReport;
    if (data && Array.isArray(data.evaluations) && data.evaluations.length > 0) {
      return data;
    }
  } catch {
    // Public static builds intentionally do not ship data/local/latest_audit.json
  }
  return null;
}

class LegacyDagApp {
  private events: EpistemeAgentEvent[];
  private currentStep: number;
  private selectedEventId: string | null = null;
  private isPlaying = false;
  private playTimer: number | null = null;

  private svg: SVGSVGElement;
  private inspector: HTMLElement;
  private scrubber: HTMLInputElement;
  private timelineStep: HTMLElement;
  private playBtn: HTMLButtonElement;

  constructor() {
    this.events = mockTrace as EpistemeAgentEvent[];
    this.currentStep = this.events.length - 1;
    this.selectedEventId = this.events[this.currentStep].event_id;

    this.svg = document.getElementById('dagSvg') as unknown as SVGSVGElement;
    this.inspector = document.getElementById('inspector') as HTMLElement;
    this.scrubber = document.getElementById('scrubber') as HTMLInputElement;
    this.timelineStep = document.getElementById('timelineStep') as HTMLElement;
    this.playBtn = document.getElementById('playBtn') as HTMLButtonElement;

    this.init();
  }

  private init() {
    this.scrubber.max = (this.events.length - 1).toString();
    this.scrubber.value = this.currentStep.toString();
    this.scrubber.addEventListener('input', (e) => {
      this.setStep(parseInt((e.target as HTMLInputElement).value, 10));
    });
    this.playBtn.addEventListener('click', () => this.togglePlay());
    this.setupSubTabs();
    this.render();
  }

  private setupSubTabs() {
    ['tabBtnInspector', 'tabBtnProtocol', 'tabBtnRocrate'].forEach((tabId) => {
      const btn = document.getElementById(tabId);
      btn?.addEventListener('click', () => {
        const target = btn.getAttribute('data-tab');
        document.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'));
        document.querySelectorAll('.panel').forEach((p) => p.classList.remove('active'));
        btn.classList.add('active');
        if (target) document.getElementById(target)?.classList.add('active');
      });
    });

    const codeElem = document.getElementById('protocolCodeView');
    if (codeElem) codeElem.textContent = OPENTRONS_PROTOCOL_CODE.trim();
    document.getElementById('btnCopyProtocol')?.addEventListener('click', () => {
      navigator.clipboard?.writeText(OPENTRONS_PROTOCOL_CODE.trim()).catch(() => {});
    });

    const rocrate = generateROCrate(this.events[0].trace_id, this.events.length);
    const rocrateJson = JSON.stringify(rocrate, null, 2);
    const rocrateElem = document.getElementById('rocrateView');
    if (rocrateElem) rocrateElem.textContent = rocrateJson;
    document.getElementById('btnDownloadCrate')?.addEventListener('click', () => {
      this.downloadFile('ro-crate-metadata.json', rocrateJson, 'application/ld+json');
    });
  }

  private downloadFile(filename: string, content: string, mimeType: string) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  private togglePlay() {
    this.isPlaying = !this.isPlaying;
    this.playBtn.textContent = this.isPlaying ? '⏸' : '▶';
    if (this.isPlaying) {
      if (this.currentStep >= this.events.length - 1) this.setStep(0);
      this.playTimer = window.setInterval(() => {
        if (this.currentStep < this.events.length - 1) {
          this.setStep(this.currentStep + 1);
        } else {
          this.togglePlay();
        }
      }, 1500);
    } else if (this.playTimer !== null) {
      clearInterval(this.playTimer);
      this.playTimer = null;
    }
  }

  private setStep(step: number) {
    this.currentStep = step;
    this.scrubber.value = step.toString();
    this.timelineStep.textContent = `Step ${step + 1} of ${this.events.length}`;
    this.selectedEventId = this.events[step].event_id;
    this.render();
  }

  private render() {
    this.renderDAG();
    this.renderInspector();
  }

  private renderDAG() {
    this.svg.innerHTML = '';
    const defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
    defs.innerHTML = `
      <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M 0 1 L 9 5 L 0 9 z" fill="#A8A29E" />
      </marker>
      <marker id="arrow-active" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
        <path d="M 0 1 L 9 5 L 0 9 z" fill="#1C1917" />
      </marker>
    `;
    this.svg.appendChild(defs);

    const nodes: NodeLayout[] = this.events.map((evt, idx) => ({
      event: evt,
      x: LAYOUT_POSITIONS[evt.event_id]?.x ?? 80 + idx * 124,
      y: LAYOUT_POSITIONS[evt.event_id]?.y ?? 240,
      index: idx,
    }));
    const nodeMap = new Map(nodes.map((n) => [n.event.event_id, n]));

    nodes.forEach((target) => {
      if (!target.event.parent_event_id) return;
      const source = nodeMap.get(target.event.parent_event_id);
      if (!source) return;
      const isVisible = target.index <= this.currentStep;
      const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      const x1 = source.x + NODE_WIDTH;
      const y1 = source.y + NODE_HEIGHT / 2;
      const x2 = target.x;
      const y2 = target.y + NODE_HEIGHT / 2;
      const dx = (x2 - x1) / 2;
      path.setAttribute('d', `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`);
      path.setAttribute('class', 'dag-link');
      path.setAttribute('marker-end', isVisible ? 'url(#arrow-active)' : 'url(#arrow)');
      path.setAttribute('style', `stroke: ${isVisible ? '#1C1917' : '#D6D3D1'}; opacity: ${isVisible ? 0.85 : 0.45};`);
      this.svg.appendChild(path);
    });

    nodes.forEach((n) => {
      const isVisible = n.index <= this.currentStep;
      const isSelected = n.event.event_id === this.selectedEventId;
      const group = document.createElementNS('http://www.w3.org/2000/svg', 'g');
      group.setAttribute(
        'class',
        `dag-node ${n.event.type === 'epistemic_gate' ? 'gate' : ''} ${
          n.event.type === 'human_intervention' ? 'human' : ''
        } ${isSelected ? 'active' : ''}`
      );
      group.setAttribute('transform', `translate(${n.x}, ${n.y})`);
      group.setAttribute('style', `opacity: ${isVisible ? 1 : 0.35};`);

      const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      rect.setAttribute('width', NODE_WIDTH.toString());
      rect.setAttribute('height', NODE_HEIGHT.toString());

      const typeText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      typeText.setAttribute('x', '10');
      typeText.setAttribute('y', '20');
      typeText.setAttribute('fill', '#78716C');
      typeText.setAttribute('font-size', '9.5');
      typeText.setAttribute('font-family', 'IBM Plex Mono, monospace');
      typeText.setAttribute('font-weight', '600');
      typeText.textContent = n.event.type.replace('_', ' ').toUpperCase();

      const titleText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      titleText.setAttribute('x', '10');
      titleText.setAttribute('y', '39');
      titleText.setAttribute('fill', '#1C1917');
      titleText.setAttribute('font-size', '11');
      titleText.setAttribute('font-weight', '500');
      titleText.setAttribute('font-family', 'Inter, sans-serif');
      titleText.textContent =
        n.event.payload.title.length > 18
          ? `${n.event.payload.title.substring(0, 16)}…`
          : n.event.payload.title;

      group.appendChild(rect);
      group.appendChild(typeText);
      group.appendChild(titleText);
      group.addEventListener('click', () => {
        this.selectedEventId = n.event.event_id;
        document.getElementById('tabBtnInspector')?.click();
        this.render();
      });
      this.svg.appendChild(group);
    });
  }

  private renderInspector() {
    const selected = this.events.find((e) => e.event_id === this.selectedEventId);
    if (!selected) return;
    const bounds = selected.payload.epistemic_bounds;
    const boundsHtml = bounds
      ? `<div class="proof-block">
           <div class="sub-label">Epistemic Verification Bounds</div>
           <div class="mono-meta">p=${bounds.p_value} · FWER α=${bounds.fwer_adjusted_alpha} · Foils=${bounds.blinded_foil_passed ? 'PASS' : 'FAIL'}</div>
           ${bounds.notes ? `<p class="proof-body" style="margin-top:6px;">${bounds.notes}</p>` : ''}
         </div>`
      : '';

    this.inspector.innerHTML = `
      <div class="inspector-section">
        <div class="provenance-pill" style="display:inline-block;margin-bottom:8px;">${TYPE_LABELS[selected.type] || selected.type}</div>
        <h3 class="inspector-serif">${selected.payload.title}</h3>
        <div class="inspector-citation">${selected.agent_id} · ${selected.event_id}</div>
      </div>
      <div class="inspector-section">
        <p class="inspector-body">${selected.payload.content || ''}</p>
        ${boundsHtml}
        <button type="button" class="btn-secondary" id="btnExportDagJson" style="margin-top:12px;">Export Trace JSON</button>
      </div>
    `;
    document.getElementById('btnExportDagJson')?.addEventListener('click', () => {
      this.downloadFile(`episteme-trace-${selected.trace_id}.json`, JSON.stringify(this.events, null, 2), 'application/json');
    });
  }
}

async function bootstrap() {
  // Top view switcher
  document.querySelectorAll<HTMLButtonElement>('.view-tab').forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = btn.getAttribute('data-view');
      document.querySelectorAll('.view-tab').forEach((b) => b.classList.remove('active'));
      document.querySelectorAll('.workspace-view').forEach((v) => v.classList.remove('active'));
      btn.classList.add('active');
      if (target) document.getElementById(target)?.classList.add('active');
    });
  });

  const publicReport = publicDemoAudit as unknown as BeliefAuditReport;
  const localReport = await tryLoadLocalAudit();
  let showingLocal = localReport !== null;

  const rootEl = document.getElementById('beliefLedgerRoot') as HTMLElement;
  const inspectorEl = document.getElementById('beliefInspectorRoot') as HTMLElement;

  const ledgerView = new BeliefLedgerView({
    rootEl,
    inspectorEl,
    report: showingLocal && localReport ? localReport : publicReport,
    sourceLabel: showingLocal ? 'LOCAL PRIVATE LEDGER' : 'PUBLIC CALIBRATION BENCHMARK',
    canToggleSource: localReport !== null,
    onToggleSource: () => {
      if (!localReport) return;
      showingLocal = !showingLocal;
      ledgerView.setReport(
        showingLocal ? localReport : publicReport,
        showingLocal ? 'LOCAL PRIVATE LEDGER' : 'PUBLIC CALIBRATION BENCHMARK'
      );
    },
  });

  new LegacyDagApp();
}

window.addEventListener('DOMContentLoaded', () => {
  void bootstrap();
});
