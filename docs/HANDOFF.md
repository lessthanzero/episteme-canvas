# Episteme Canvas v0.3 — Technical Handoff

**Updated:** 2026-12-03  
**Repository:** `github.com/lessthanzero/episteme-canvas` (Public, MIT)  
**Status:** v0.3 Epistemic Drift Engine + Workbench Editorial Belief Ledger UI shipped and passing (`14/14` unit tests, Vite production build clean, live GitHub Pages deployment).

---

## 1. Architecture Overview

Episteme Canvas pairs a pure-stdlib Python epistemic verification engine (`episteme_engine/`) with a zero-framework TypeScript/Vite Workbench Editorial UI (`src/`):

```text
episteme_engine/                      src/
├── models.py        (typed schemas)  ├── main.ts                  (Canvas + Ledger shell)
├── corpus.py        (12-case bench)  ├── schema/belief-audit.ts   (audit JSON contract)
├── baseline.py      (v0.1 regex)     ├── views/belief-ledger.ts   (Workbench ledger view)
├── local_models_bridge.py            └── data/public-demo-audit.json (public demo fixture)
│   (Ollama consensus + Fedora/Mac
│    red-team + sycophancy guard)
├── store.py         (SQLite ledger)
├── personal_probes.py (local-only probes)
└── cli.py           (benchmark / verify / export-ui)
```

---

## 2. Verified Phase 1 Benchmark (`Run ID: epi-20261203-012248`)

Evaluated across the 12-case stratified corpus (`corpus.py`: `4` real drift cases, `4` aligned controls, `4` hard negative foils):

| Scorer | Drift ROC-AUC | Hard Foil AUC | Brier Score | Foil FP Rate | Pearson $r$ | Cohen $\kappa$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **v0.1 Regex Baseline** (`baseline.py`) | `0.5000` | `0.5000` | `0.3333` | `0/4` | — | `0.000` |
| **Raw Embeddings** (`nomic-embed-text`) | `0.6250` | `0.5312` | — | `2/4` | — | — |
| **2-Family Local Consensus** (`qwen2.5:7b` + `gemma3:12b`) | **`1.0000`** | **`1.0000`** | **`0.0452`** | **`0/4`** | **`0.886`** | **`0.567`** |

- **Abliterated Adversarial Prosecutor (`local-qwen25-7b-abliterated:latest`):** `0` sycophancy / moralizing flags caught by `detect_sycophancy_or_moralizing()` across Phase 1 public cases (`PUB-01..03`).
- **Node Compute Guidance:** Keep CPU-only remote Ollama prompts compact (`<= 3.2 KiB`, `num_ctx: 4096`, `keep_alive: 0`) to prevent HTTP empty-reply (`rc=52`) timeouts on 7B models.

---

## 3. CLI & Build Commands

### Python Engine & Unit Tests (Pure Stdlib, Python 3.12+)
```bash
# Run unit test suite (14 tests: corpus, baseline, consensus math, schema validator, compare diff, SQLite WAL, privacy hygiene)
python3 -m unittest discover -s tests -v

# Validate an exported audit JSON report against the BeliefAuditReport schema
python3 -m episteme_engine.cli validate src/data/public-demo-audit.json

# Compare two audit runs (JSON paths or SQLite run_ids) for longitudinal drift
python3 -m episteme_engine.cli compare baseline.json current.json --out compared.json

# Run 12-case public benchmark against local Ollama consensus
python3 -m episteme_engine.cli benchmark

# Export public demo audit JSON for static builds
python3 -m episteme_engine.cli export-public --out src/data/public-demo-audit.json
```

### Frontend Build (TypeScript 5.5 + Vite 5.4)
```bash
export PATH="$HOME/.nvm/versions/node/v22.23.4/bin:$PATH"
npm run build
# Dev server
npm run dev
```

---

## 4. UI & Design System (Workbench Editorial)

See [`docs/DESIGN_DECISIONS.md`](DESIGN_DECISIONS.md) and [`docs/EPISTEMIC_DRIFT_SPEC.md`](EPISTEMIC_DRIFT_SPEC.md):
- Warm linen light canvas (`#FAF8F5`), `Instrument Serif` + `Inter` + `IBM Plex Mono`.
- Applied Workbench primitives: `pr-plain-section-shell`, `pr-decoupled-list-affordances`, and `pr-form-first-structured-asks`.
- UI automatically falls back to `src/data/public-demo-audit.json` in public/hosted builds and loads gitignored `data/local/latest_audit.json` only in local dev when explicitly exported.

---

## 5. Privacy & Public-Repo Boundaries (Strict Red Lines)

1. **This repository is PUBLIC (MIT).** Never commit private belief audits, SQLite databases, health/finance records, or PII into tracked paths.
2. **Gitignored Local Paths (`.gitignore`):**
   - `data/local/` (including `data/local/latest_audit.json` and local SQLite ledgers)
   - `~/.local/share/episteme-canvas/` (canonical private storage outside the repo, `chmod 700`)
3. **Fail-Closed Sensitive Probes:** Any sensitive local-domain probe must run strictly on loopback (`127.0.0.1:11434`) and never route raw personal files to remote or cloud inference peers without a word-boundary PII gate (`0` hits verified).

---

## 6. Shipped in v0.3 (2026-12-03)

1. **Gate 2 Peer Integrity & Dissent Badges (`src/views/belief-ledger.ts`):** Highlights cross-family score spread (`DISSENT Δ ≥ 0.25`) and renders pruned/discounted peer provenance + `0` sycophancy telemetry.
2. **Longitudinal Drift Comparison (`episteme_engine/cli.py compare` + UI `Δ` Trend Chips):** Tracks belief state transitions across runs (e.g., `REPO-04: CONTRADICTED -> ALIGNED`, `-0.82`).
3. **Strict Schema Validation (`episteme_engine/cli.py validate`) & Local-Dev WAL Persistence (`vite.config.ts`):** Dev-only loopback endpoint (`POST /api/local/resolve`) writes directly to SQLite WAL + syncs local JSON while static GitHub Pages builds fall back safely to copyable CLI commands.
4. **Keyboard Navigation:** `j`/`k` row selection, `Space` inline 8-fact expansion, `0–3` verdict filters, `r` focus rationale note.
