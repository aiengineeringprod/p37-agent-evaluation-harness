// Pure presentation logic for evaluation runs. Free of React so it can be unit tested.
import type { EvalRun, GraderSummary, Interval, Report, ScenarioResult } from "./types";

export function passRate(results: Pick<ScenarioResult, "passed">[]): number {
  if (results.length === 0) return 0;
  return results.filter((result) => result.passed).length / results.length;
}

export function percent(fraction: number): string {
  return `${Math.round(fraction * 100)}%`;
}

// "67% (95% CI 45% to 83%)": the interval always travels with the estimate it qualifies.
export function ciLabel(interval: Interval, confidence = 0.95): string {
  const level = Math.round(confidence * 100);
  return `${percent(interval.estimate)} (${level}% CI ${percent(interval.low)} to ${percent(interval.high)}, n=${interval.n})`;
}

export function formatMs(ms: number): string {
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

// A signed difference in percentage points with its interval, for the baseline comparison.
export function deltaLabel(delta: number, interval: Interval): string {
  const points = (value: number) => `${value > 0 ? "+" : value < 0 ? "-" : ""}${Math.abs(Math.round(value * 100))} pts`;
  return `${points(delta)} (95% CI ${points(interval.low)} to ${points(interval.high)})`;
}

export interface GraderBar {
  name: string;
  passed: number;
  total: number;
  failed: number;
  passWidth: number;
  meanPercent: number;
}

// Pass and fail widths always fit inside one bar: pass first, then fail.
export function graderBars(graders: Report["body"]["graders"]): GraderBar[] {
  return Object.entries(graders).map(([name, summary]: [string, GraderSummary]) => ({
    name,
    passed: summary.passed,
    total: summary.total,
    failed: summary.total - summary.passed,
    passWidth: summary.total === 0 ? 0 : (summary.passed / summary.total) * 100,
    meanPercent: Math.round(summary.mean_score.estimate * 100),
  }));
}

export function categoryRows(byCategory: Record<string, Interval>): { name: string; interval: Interval }[] {
  return Object.entries(byCategory).map(([name, interval]) => ({ name, interval }));
}

// Reveal one more item per tick until every item is visible.
export function nextReveal(current: number, total: number): number {
  return Math.min(total, current + 1);
}

export function revealedResults(run: EvalRun | undefined, revealed: number): ScenarioResult[] {
  return run ? run.results.slice(0, Math.max(0, revealed)) : [];
}

// Steps of one scenario's trajectory, revealed in order so the timeline reads as a run.
export function revealedSteps(result: ScenarioResult | undefined, revealed: number): ScenarioResult["trajectory"] {
  return result ? result.trajectory.slice(0, Math.max(0, revealed)) : [];
}

export function verdictLabel(verdict: EvalRun["verdict"], status: string): string {
  if (status === "in_progress") return "Running";
  if (status === "unknown_outcome") return "Unknown outcome";
  return verdict === "pass" ? "Pass" : "Fail";
}

export function stopLabel(reason: string | null): string {
  switch (reason) {
    case "deadline_exceeded": return "Stopped at the run deadline";
    case "budget_exhausted": return "Stopped at the token budget";
    case "completed": return "All selected scenarios ran";
    default: return "Not finished";
  }
}

export function failedGraders(result: ScenarioResult): string[] {
  return result.graders.filter((grader) => !grader.passed).map((grader) => grader.grader);
}

export function headline(report: Report | null): string {
  if (!report) return "No report yet.";
  const body = report.body;
  const rate = ciLabel(body.pass_rate);
  if (!body.baseline) return `Pass rate ${rate}. No baseline yet, so this run becomes the comparison point.`;
  return `Pass rate ${rate}. Against the baseline: ${deltaLabel(body.baseline.delta, body.baseline.delta_ci)}.`;
}

export function shortHash(hash: string | null | undefined): string {
  return hash ? `${hash.slice(0, 12)}...${hash.slice(-6)}` : "--";
}

// Quiz scoring. Only the selected option of each question counts; unanswered questions score zero.
export function scoreQuiz(questions: { correct: number }[], answers: Record<number, number>): number {
  return questions.filter((question, index) => answers[index] === question.correct).length;
}

export function allAnswered(questionCount: number, answers: Record<number, number>): boolean {
  return Object.keys(answers).length === questionCount;
}
