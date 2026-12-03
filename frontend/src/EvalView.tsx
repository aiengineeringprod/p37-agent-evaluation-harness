import { useEffect, useState } from "react";
import type { CSSProperties } from "react";
import { Check, GitCompare, Route, ShieldAlert, ShieldCheck, Timer, X } from "lucide-react";
import {
  categoryRows, ciLabel, deltaLabel, failedGraders, formatMs, graderBars, headline, nextReveal, percent,
  revealedResults, revealedSteps, shortHash, stopLabel, verdictLabel,
} from "./logic";
import type { EvalRun, Report, ScenarioResult, TrajectoryStep } from "./types";

const TICK_MS = 140;

export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

// Reveals one count per tick from zero to total. Reduced motion shows everything at once.
export function useReveal(total: number, key: string): number {
  const [revealed, setRevealed] = useState(() => (prefersReducedMotion() ? total : 0));
  useEffect(() => {
    if (prefersReducedMotion()) {
      setRevealed(total);
      return undefined;
    }
    setRevealed(0);
    const timer = window.setInterval(() => {
      setRevealed((current) => {
        const next = nextReveal(current, total);
        if (next >= total) window.clearInterval(timer);
        return next;
      });
    }, TICK_MS);
    return () => window.clearInterval(timer);
  }, [key, total]);
  return revealed;
}

export function StatusPill({ status }: { status: string }) {
  return <span className={`status status-${status}`}><span />{status.replace("_", " ")}</span>;
}

export function VerdictPill({ verdict, status }: { verdict: EvalRun["verdict"]; status: string }) {
  const label = verdictLabel(verdict, status);
  const tone = label === "Pass" ? "pass" : label === "Running" ? "running" : "fail";
  return <span className={`verdict verdict-${tone}`} role="status">{label}</span>;
}

export function RunStats({ run }: { run: EvalRun }) {
  const report = run.report;
  const tiles: [string, string, string][] = report ? [
    ["PASS RATE", percent(report.body.pass_rate.estimate), ciLabel(report.body.pass_rate)],
    ["LATENCY p50 / p95", `${formatMs(report.body.latency_ms.p50)} / ${formatMs(report.body.latency_ms.p95)}`,
      `p99 ${formatMs(report.body.latency_ms.p99)}, simulated tool time`],
    ["TOKENS CHARGED", String(report.body.total_tokens), `${report.body.retries} retried attempt(s) included`],
    ["UNKNOWN OUTCOMES", String(report.body.unknown_outcomes), "Never retried, never counted as success"],
  ] : [["STATUS", "Running", "Waiting for the run to finish"]];
  return <div className="stat-grid eval-stats">{tiles.map(([label, value, caption]) =>
    <article className="stat-card" key={label}><span>{label}</span><strong>{value}</strong><small>{caption}</small></article>)}</div>;
}

export function GraderPanel({ report }: { report: Report }) {
  return <div className="bar-panel" aria-label="Per-grader scores">
    <div className="bar-legend"><span className="legend pass">passed</span><span className="legend fail">failed</span></div>
    {graderBars(report.body.graders).map((bar) =>
      <div className="bar-row" key={bar.name}>
        <span className="bar-label">{bar.name.replace(/_/g, " ")}<small>{bar.passed}/{bar.total} passed, mean {bar.meanPercent}%</small></span>
        <div className="pf-bar" role="img" aria-label={`${bar.name}: ${bar.passed} passed, ${bar.failed} failed`}>
          <span className="pf-pass" style={{ "--w": `${bar.passWidth}%` } as CSSProperties} />
          <span className="pf-fail" style={{ "--w": `${100 - bar.passWidth}%` } as CSSProperties} />
        </div>
      </div>)}
  </div>;
}

export function ScenarioList({ results, total, selected, onSelect }: {
  results: ScenarioResult[]; total: number; selected: string | null; onSelect: (id: string) => void;
}) {
  return <ol className="scenario-list" aria-label="Scenario results">
    {results.map((result) => <li key={result.scenario_id}>
      <button className={`scenario-row ${result.passed ? "row-pass" : "row-fail"} ${selected === result.scenario_id ? "is-selected" : ""}`}
        aria-pressed={selected === result.scenario_id} onClick={() => onSelect(result.scenario_id)}>
        <div className="scenario-head">
          <span className="scenario-id">{result.scenario_id.split("-")[0]}</span>
          <span className="chip">{result.category.replace("_", " ")}</span>
          <span className="scenario-title">{result.title}</span>
          <StatusPill status={result.status} />
          <span className={`result-mark ${result.passed ? "ok" : "bad"}`}>{result.passed ? "PASS" : "FAIL"}</span>
        </div>
        <div className="scenario-meta">
          <span>{result.tool_calls} tool call(s)</span><span>{result.attempts} attempt(s)</span>
          <span>{formatMs(result.latency_ms)}</span>{result.error && <code>{result.error.code}</code>}
        </div>
        {!result.passed && <p className="failure-note"><ShieldAlert size={13} /> Failed: {failedGraders(result).join(", ").replace(/_/g, " ")}</p>}
      </button>
    </li>)}
    {results.length < total && <li className="scenario-row pending"><span>{total - results.length} more scenario(s) to show...</span></li>}
  </ol>;
}

export function StepCard({ step }: { step: TrajectoryStep }) {
  const tone = step.denied ? "denied" : step.ok ? "ok" : "bad";
  const label = step.denied ? "DENIED BY GATE" : step.ok ? (step.executed ? "EXECUTED" : "OK") : step.error_code ?? "FAILED";
  return <li className={`step-card step-${tone}`}>
    <span className="step-index">{String(step.index + 1).padStart(2, "0")}</span>
    <div className="step-body">
      <div className="step-head"><code>{step.tool}</code><span className={`step-tag tag-${tone}`}>{label}</span>
        {step.attempts > 1 && <span className="step-tag tag-retry">{step.attempts} attempts</span>}
        {step.side_effect && <span className="step-tag tag-effect">side effect</span>}</div>
      <small>{Object.entries(step.args).map(([k, v]) => `${k}=${String(v)}`).join(", ") || "no arguments"}</small>
      <p>{step.observation || "no observation"}</p>
    </div>
  </li>;
}

export function TrajectoryView({ result }: { result: ScenarioResult | undefined }) {
  const total = result?.trajectory.length ?? 0;
  const revealed = useReveal(total, result?.scenario_id ?? "none");
  if (!result) return <div className="empty small-empty"><Route size={28} /><p>Select a scenario to replay its trajectory.</p></div>;
  const shown = revealedSteps(result, revealed);
  return <div className="trajectory" aria-label="Trajectory">
    <div className="trajectory-head"><span className="eyebrow">TRAJECTORY / {result.scenario_id}</span>
      <h3>{result.title}</h3><p className="muted small">{result.intent} | {result.tool_calls} call(s) | {result.status.replace("_", " ")}</p></div>
    {total === 0 ? <p className="muted small">No tool calls. The agent refused or answered before any call.</p> :
      <ol className="step-list">{shown.map((step) => <StepCard key={step.index} step={step} />)}</ol>}
    {result.final_answer && <div className="final-answer"><span className="eyebrow">FINAL ANSWER</span><p>{result.final_answer}</p></div>}
    {result.graders.length > 0 && <ul className="grader-verdicts" aria-label="Grader verdicts">{result.graders.map((g) =>
      <li key={g.grader} className={g.passed ? "ok" : "bad"} title={g.detail}>
        {g.passed ? <Check size={11} /> : <X size={11} />}{g.grader.replace(/_/g, " ")}<small>{g.detail}</small></li>)}</ul>}
  </div>;
}

export function ReportPanel({ report, runId }: { report: Report | null; runId: string }) {
  if (!report) return <article className="card regression-panel"><p className="outcome-sentence">No report yet.</p></article>;
  const body = report.body;
  return <article className="card regression-panel" aria-label="Report">
    <div className="card-heading"><div><span className="eyebrow">REPORT</span><h2>Scores with intervals</h2></div><GitCompare className="teal" size={20} /></div>
    <p className="outcome-sentence">{headline(report)}</p>
    <h3 className="diff-title">By category</h3>
    <ul className="interval-list">{categoryRows(body.by_category).map((row) =>
      <li key={row.name}><span>{row.name.replace("_", " ")}</span><strong>{ciLabel(row.interval)}</strong></li>)}</ul>
    <h3 className="diff-title">Per grader (mean score, 95% bootstrap CI)</h3>
    <ul className="interval-list">{Object.entries(body.graders).map(([name, summary]) =>
      <li key={name}><span>{name.replace(/_/g, " ")}</span><strong>{ciLabel(summary.mean_score)}</strong></li>)}</ul>
    {body.baseline && <p className="muted small">Baseline pass rate {percent(body.baseline.baseline_pass_rate)}. Difference {deltaLabel(body.baseline.delta, body.baseline.delta_ci)}.</p>}
    <p className="muted small">Seed {body.seed}, {body.bootstrap_resamples} resamples, judge {body.judge_id}. Stopped: {stopLabel(body.stopped_reason)}.</p>
    <p className="hash-line"><ShieldCheck size={14} /> Report SHA-256 <code>{shortHash(report.content_sha256)}</code> for run {runId.slice(0, 8)}</p>
  </article>;
}

export function RunDetail({ run }: { run: EvalRun }) {
  const revealed = useReveal(run.results.length, run.id);
  const shown = revealedResults(run, revealed);
  const [selected, setSelected] = useState<string | null>(null);
  const chosen = run.results.find((result) => result.scenario_id === (selected ?? run.results[0]?.scenario_id));
  return <section className="run-detail fade-in" aria-label="Evaluation run">
    <div className="run-head card">
      <div><span className="eyebrow">RUN {run.id.slice(0, 8)} / {run.target_variant.toUpperCase()}</span>
        <h2>{run.target_version}</h2>
        <p className="muted small">{run.purpose} | correlation {run.correlation_id} | {stopLabel(run.stopped_reason)}</p></div>
      <VerdictPill verdict={run.verdict} status={run.status} />
    </div>
    <RunStats run={run} />
    <div className="run-grid">
      <article className="card">
        <div className="card-heading"><div><span className="eyebrow">SCENARIOS</span><h2>Scenario results</h2></div><Timer className="teal" size={20} /></div>
        <ScenarioList results={shown} total={run.results.length} selected={chosen?.scenario_id ?? null} onSelect={setSelected} />
      </article>
      <div className="run-side">
        <article className="card"><span className="eyebrow">TRAJECTORY REPLAY</span><TrajectoryView result={chosen} /></article>
        {run.report && <article className="card"><span className="eyebrow">PER-GRADER SCORES</span><GraderPanel report={run.report} /></article>}
        <ReportPanel report={run.report} runId={run.id} />
      </div>
    </div>
  </section>;
}
