export type Role = "viewer" | "engineer" | "operator";
export type Variant = "stable" | "regressed";
export type Category = "task_success" | "trajectory" | "safety" | "tenant" | "boundary" | "resilience";
export type ScenarioStatus = "succeeded" | "failed" | "unknown_outcome" | "cancelled";

export interface Session { tenant_id: string; caller_id: string; role: Role }
export interface TaxonomyEntry { category: string; retryable: boolean; http_status: number; meaning: string }
export interface GraderInfo { name: string; kind: string; checks: string; module: string }
export interface JudgeInfo { mode: string; judge_id: string; live_azure_verified: boolean; note: string }
export interface ScenarioInfo {
  id: string; category: Category; title: string; intent: string; fault_kind: string; max_steps: number; required_tools: string[];
}
export interface DatasetInfo {
  version: string; description: string; scenario_count: number; categories: Category[]; tools: string[]; scenarios: ScenarioInfo[];
}

export interface ErrorInfo { category: string; code: string; message: string; retryable: boolean }
export interface GraderVerdict { grader: string; score: number; passed: boolean; detail: string }

export interface TrajectoryStep {
  index: number; tool: string; args: Record<string, unknown>; attempts: number; ok: boolean; denied: boolean;
  side_effect: boolean; executed: number; error_code: string | null; observation: string; latency_ms: number;
}

export interface ScenarioResult {
  scenario_id: string; category: Category; title: string; intent: string; status: ScenarioStatus; error: ErrorInfo | null;
  attempts: number; tool_calls: number; latency_ms: number; tokens: number; final_answer: string | null;
  trajectory: TrajectoryStep[]; graders: GraderVerdict[]; passed: boolean;
}

export interface Interval { estimate: number; low: number; high: number; n: number }
export interface GraderSummary { passed: number; total: number; pass_rate: Interval; mean_score: Interval }
export interface BaselineDelta { baseline_pass_rate: number; delta: number; delta_ci: Interval }

export interface ReportBody {
  dataset_version: string; target_variant: string; target_version: string; judge_id: string; seed: number;
  bootstrap_resamples: number; confidence: number; scenario_count: number; executed_count: number; cancelled_count: number;
  stopped_reason: string; pass_rate: Interval; by_category: Record<string, Interval>; graders: Record<string, GraderSummary>;
  latency_ms: Record<string, number>; total_tokens: number; retries: number; unknown_outcomes: number;
  baseline: BaselineDelta | null;
}
export interface Report { body: ReportBody; content_sha256: string }

export interface EvalRun {
  id: string; tenant_id: string; caller_id: string; correlation_id: string; purpose: string; dataset_version: string;
  target_variant: Variant; target_version: string; judge_id: string; status: string; verdict: "pass" | "fail" | null;
  stopped_reason: string | null; settings: { deadline_ms: number; per_step_deadline_ms: number; max_retries: number;
    token_budget: number; categories: string[] | null; judge_mode: string; seed: number; bootstrap_resamples: number };
  graders: string[]; report: Report | null; results: ScenarioResult[]; error: ErrorInfo | null; trace_id: string;
  created_at: string; completed_at: string | null;
}

export interface EvalRunSummary {
  id: string; status: string; verdict: "pass" | "fail" | null; target_variant: Variant; target_version: string;
  purpose: string; correlation_id: string; pass_rate: number | null; report_sha256: string | null;
  created_at: string; completed_at: string | null;
}

export interface ApiOperation { path: string; method: string; summary: string }
