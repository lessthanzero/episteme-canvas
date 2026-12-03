export type VerdictLabel = 'ALIGNED' | 'TENSION' | 'CONTRADICTED';
export type ResolutionAction =
  | 'KEEP_AND_FIX_BEHAVIOR'
  | 'REVISE_BELIEF'
  | 'ARCHIVE_BELIEF'
  | 'DEFER_REVIEW';

export interface BeliefCase {
  case_id: string;
  title: string;
  category: string;
  belief_citation: string;
  belief_statement: string;
  observed_reality: string;
  expected_verdict: VerdictLabel;
  live_probe?: boolean;
  probe_metrics?: Record<string, unknown>;
}

export interface ModelRaterResult {
  model: string;
  node: string;
  facts: Record<string, boolean>;
  score: number;
  verdict: VerdictLabel;
  proof_summary: string;
  latency_s: number;
  sycophancy_flagged: boolean;
  sycophancy_reasons: string[];
  parse_fallback: boolean;
}

export interface LongitudinalDiff {
  previous_run_id: string;
  previous_score: number;
  previous_verdict: VerdictLabel;
  score_delta: number;
  direction: 'IMPROVED' | 'REGRESSED' | 'UNCHANGED';
  transition: string;
}

export interface Gate2AuditSummary {
  peers_evaluated: number;
  peers_accepted: number;
  sycophancy_flags: number;
  pruned_peers: Array<{ peer: string; reason: string }>;
}

export interface ComparisonSummary {
  baseline_run_id: string;
  current_run_id: string;
  matched_cases: number;
  improved_flips: number;
  regressed_flips: number;
  unchanged: number;
  mean_score_delta: number;
}

export interface CaseEvaluation {
  case: BeliefCase;
  baseline_v01: {
    score: number;
    verdict: VerdictLabel;
    matches: string[];
  };
  semantic_drift: number | null;
  raters: ModelRaterResult[];
  consensus: {
    score: number;
    verdict: VerdictLabel;
    inter_rater_agreement: number | null;
    low_consensus_flag: boolean;
  };
  fedora_redteam: {
    job_id: string | null;
    model: string | null;
    proof: string | null;
    sycophancy_flagged: boolean;
  };
  longitudinal?: LongitudinalDiff;
}

export interface BeliefResolution {
  case_id: string;
  action: ResolutionAction;
  note: string;
  resolved_at: string;
  sha256_lock: string;
}

export interface SystemMetrics {
  n: number;
  exact_3class: number;
  exact_3class_pct: number;
  hard_roc_auc: number;
  any_drift_roc_auc: number;
  any_drift_brier: number;
  foil_false_positives: number;
  foil_total: number;
}

export interface BeliefAuditReport {
  schema_version: string;
  run_id: string;
  generated_at: string;
  dataset_sha256: string;
  models: string[];
  summary: {
    scope?: string;
    baseline_v01_regex: SystemMetrics;
    embeddings_only?: SystemMetrics;
    consensus: SystemMetrics;
    per_model: Record<string, SystemMetrics>;
    inter_rater?: {
      models: [string, string];
      fact_count: number;
      binary_agreement_rate: number;
      cohens_kappa: number;
      score_pearson_r: number;
      verdict_agreement: string;
    };
    sycophancy_flags_total: number;
    fedora_jobs_submitted: number;
    gate2_audit?: Gate2AuditSummary;
    comparison?: ComparisonSummary;
  };
  evaluations: CaseEvaluation[];
  resolutions: BeliefResolution[];
}
