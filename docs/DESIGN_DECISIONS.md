# Episteme Canvas — Project Design Decisions (Workbench Alignment)

*Scope: Project-level decisions (`episteme-canvas`). System-level promotion to `~/Developer/workbench` requires explicit user approval and privacy redaction.*

---

## DD-01: Warm Linen Editorial Modernism Over Dark SaaS Styling
- **Decision**: Replaced the v0.1 GitHub-dark palette (`#090b0e`, `#161b22`, `#30363d`) with Workbench warm linen tokens (`#FAF8F5` canvas, `#FEFDF8` paper surface, `#F2EFE8` sand subtle tint, `rgba(28, 25, 23, 0.11)` hairline rules) and paired `Instrument Serif` + `Inter` + `IBM Plex Mono` (`font-variant-numeric: tabular-nums`).
- **Rationale**: `episteme-canvas` is an epistemic audit and decision-falsification instrument, not a code terminal. High-legibility warm paper reduces visual fatigue during dense proof inspection and eliminates the literal `REPO-04` self-contradiction against `README.md`.

## DD-02: Plain Section Shell & Decoupled List Affordances
- **Decision**: Applied `pr-plain-section-shell` (hairline rules + vertical rhythm, no nested white card soup) and `pr-decoupled-list-affordances` in `src/views/belief-ledger.ts`: clicking the belief title selects its formal Contradiction Proof in the right inspector; clicking empty row space or the chevron (`aria-expanded`) expands the inline $L_0$ telemetry and 8-fact multi-family matrix.
- **Rationale**: Prevents click-thrash between reading inline binary facts and inspecting/resolving a belief's full proof.

## DD-03: Form-First Resolution Chips Over Chat Re-Asks
- **Decision**: Applied `pr-form-first-structured-asks`: replaced `window.prompt` / alert steering with deterministic resolution chips (`Keep Belief · Fix Behavior`, `Revise Belief Explicitly`, `Archive Belief`) plus an optional dated rationale field that emits a copyable `python3 -m episteme_engine.cli resolve ...` command targeting the append-only SQLite WAL ledger.
- **Rationale**: Eliminates silent epistemic drift via explicit auditable state transitions without turning the UI into a moralizing chatbot.

## DD-04: Public MIT Repo vs. Fail-Closed Local Private Store
- **Decision**: `episteme-canvas` remains a clean static-deployable Vite + TypeScript app loading `src/data/public-demo-audit.json` by default on GitHub Pages. When run locally (`npm run dev`), it opportunistically loads gitignored `/data/local/latest_audit.json` (`LOCAL PRIVATE LEDGER` badge). Personal probes (`--personal`) fail closed to Mac loopback (`127.0.0.1:11434`) and refuse Fedora/cloud submission.
- **Rationale**: Guarantees private workspace telemetry, notes, and SQLite ledgers can never leak into the public MIT repository or remote queues.
