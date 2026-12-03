# Epistemic Drift Engine: Strategic Decision Falsification
*Specification & Architecture Blueprint (Horizon 3 FutureCentric VC Vector)*

## 1. Executive Summary & Why Now (2026–2030)

Generative AI has flooded corporate executive suites and venture boards with plausible, highly persuasive reports and pitch decks. However, strategic due diligence has never been harder: teams suffer from **epistemic drift** and **confirmation bias**, quietly abandoning foundational hypotheses while continuing to execute high-cost plans built upon those invalidated assumptions.

Inspired by Stanisław Lem's *Golem XIV* and Philip K. Dick's *A Scanner Darkly*, the **Epistemic Drift Engine** is not a text generation tool. It is a **formal propositional verifier** for corporate strategy, board memos, and venture allocations.

---

## 2. Technical Architecture

```mermaid
graph TD
    subgraph "Corporate Document Ingest (Zero-Cloud / Air-Gapped)"
        Docs["Board Memos, Strategy Plans, Financial Models, Git Commits, Meeting Minutes"]
    end

    subgraph "Propositional Extraction & Graph Engine"
        Parser["Deterministic Claim & Constraint Extractor (AST + Embeddings)"]
        Graph["Append-Only Propositional Knowledge Graph (SQLite / Directed Acyclic Graph)"]
    end

    subgraph "Formal Audit & Falsification Core"
        Contradiction["Propositional Contradiction Solver (Checking A and ¬A)"]
        Drift["Temporal Assumption Drift Scorer (Semantic distance over time)"]
        Adversarial["Adversarial Council (Consilium Bull/Bear Negation Engine)"]
    end

    Docs --> Parser
    Parser --> Graph
    Graph --> Contradiction & Drift & Adversarial
    Contradiction & Drift & Adversarial --> Audit["Strategic Falsification Audit & Hidden Assumption Report"]
```

---

## 3. Drift Scoring & Propositional Audit

For every strategic thesis $\theta$ tracked in the append-only ledger:

$$\text{Drift}(\theta, t_1, t_2) = 1 - \cos\left(\vec{E}(\theta_{t_1}), \vec{E}(\theta_{t_2})\right) + \sum_{c \in \mathcal{C}} \mathbb{I}\left(c_{t_2} \models \neg \text{Premise}(\theta_{t_1})\right)$$

Where:
- $\vec{E}(\theta)$: Embedding of the propositional commitment.
- $\mathcal{C}$: Set of active project commitments, resource allocations, and roadmap milestones at time $t_2$.
- $\mathbb{I}$: Indicator function identifying actions that logically entail the negation of earlier stated premises.

If an action at $t_2$ directly violates a core premise of $t_1$, the system emits an **Epistemic Inconsistency Proof** citing the exact author note, date, and commit hash.

---

## 4. Relationship to Existing Repositories

- **Anchor Repository**: `episteme-canvas` provides the visual canvas, note linking, and conviction graph.
- **Autonomous Evaluation**: Integrates with local quantitative hypothesis ledgers (adversarial Bull/Bear SQLite state machines).
- **Taste Standard**: Grounded directly in Workbench editorial modernism and explicit operating axioms.

---

## 5. v0.2 Architecture: Empirical Belief vs. Reality Verification ($B \times R$)

### Why v0.1 Prose-vs-Prose Regex Failed
Scanning strategy markdown for red-flag keywords (`"24/7"`, `"on-call"`, `"cloud-only"`) misses euphemistic reversals and real-world behavioral drift. Meanwhile, asking a single LLM *"am I contradicting myself?"* collapses into sycophantic excuses or preachy moralizing.

### Four-Layer Verification Pipeline (`episteme_engine/`)
1. **$L_0$ Immutable Reality Probes**: Deterministic, read-only empirical inspections (e.g., `probe_episteme_repo()` inspecting actual CSS tokens and mock imports on disk) that LLMs can never mutate.
2. **$L_1$ Deterministic Thresholds & Semantic Drift**: Loopback `nomic-embed-text:latest` embeddings measuring $\text{Drift}_{\text{sem}} = 1 - \cos(\vec{E}(B), \vec{E}(R))$ alongside Baseline 0 (`v0.1` regex) comparator metrics.
3. **$L_2$ Multi-Family Blind Binary Fact Extraction (`sac_lab v0.4` Transfer)**: Extracts **8 observable binary facts** (5 positive contradiction/drift indicators + 3 inverse disconfirming checks — including `explicitly_revised_before_action` so dated belief updates never false-positive as silent drift) across two independent local model families (`qwen2.5:7b` + `gemma3:12b` on Mac M1 Pro loopback, `keep_alive=0`), measuring exact inter-rater agreement and Cohen's $\kappa$.
4. **$L_2$-RedTeam & $L_3$ Ledger**: Dispatches strictly sanitized, secret-scanned summaries to an optional remote red-team worker via `local-harness submit --allow-node fedora --model local-qwen25-7b-abliterated:latest` for blunt, anti-sycophancy Contradiction Proofs, guarded by a deterministic moralizing/sycophancy detector and persisted to an append-only SQLite WAL ledger (`~/.local/share/episteme-canvas/episteme.db`) with explicit human resolution transitions (`KEEP_AND_FIX_BEHAVIOR`, `REVISE_BELIEF`, `ARCHIVE_BELIEF`).

### Staging Discipline
- **Phase 1 (CLI-Only)**: Prove accuracy, ROC-AUC, Brier score, zero foil false positives, and cross-family agreement on a 12-case public & repo-verifiable calibration corpus (zero private data).
- **Phase 2A (Workbench Editorial UI)**: Upgrade Vite/TS frontend to Workbench warm linen (`#FAF8F5`) consuming Phase 1's versioned JSON output.
- **Phase 2B (Opt-In Personal Probes)**: Read-only personal workspace telemetry stored strictly outside Git.
