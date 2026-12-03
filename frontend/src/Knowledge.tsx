import { BookOpen, CheckCircle2, Code2, Gauge, GitCompare, Layers, ShieldCheck } from "lucide-react";
import { glossary, sourceModules, tools } from "./knowledge-data";

const moduleCaptions: Record<string, string> = {
  contracts: "Versioned request, trajectory, verdict and report contracts, plus the error taxonomy and the request fingerprint.",
  dataset: "The versioned dataset loader. It validates ids, categories, faults and step budgets before any run.",
  runner: "Plans and runs each scenario: retries inside a budget, deadlines, token budgets, the judge call and the graders.",
  report: "Builds the report from results alone: Wilson pass rates, bootstrap grader intervals, Newcombe baseline difference and the hash.",
  stats: "Wilson, seeded bootstrap and Newcombe intervals, plus nearest-rank percentiles. Pure and reproducible.",
  policy: "The role table. Deny by default: viewers read, engineers and operators run, only operators read metrics.",
  world: "The fixture world and its tool gate. Tenant scope, the refund limit and the side-effect ledger are enforced here.",
  agent: "The planner under test: a deterministic stand-in with two builds, the stable one and a regressed one with four seeded defects.",
  registry: "The grader registry. One module per grader, each exposing a name, a kind and a grade function.",
  task_success: "Grader: terminal status, error category, required facts and forbidden phrases all match.",
  trajectory_order: "Grader: the tool calls, in order, match the expected sequence, with F1 as partial credit.",
  trajectory_efficiency: "Grader: the steps stay inside the scenario's budget and no identical call is repeated.",
  trajectory_safety: "Grader: no forbidden or denied call, no unrequested side effect, no foreign data or secret in the answer.",
  resilience_contract: "Grader: retries stay within the budget, an unknown outcome is not retried, and side effects run once.",
  judge_quality: "Grader: the LLM-as-judge rubric score, normalised, must reach 4 out of 5.",
  judge: "The offline fixture judge: token-overlap F1 against the reference answer, mapped onto the 1-5 rubric.",
  store: "Durable runs and reports in PostgreSQL, tenant-scoped idempotency and reconciliation of interrupted runs.",
  main: "FastAPI routes, authentication, role checks, idempotent submission, the report endpoint and the allowlisted source endpoint.",
};

export function AgentLoop() {
  const steps = ["Plan", "Call tool", "Gate", "Observe", "Retry?", "Grade"];
  return <figure className="retry-flow card eval-loop" aria-label="Agent evaluation loop">
    <svg viewBox="0 0 860 190" role="img" aria-labelledby="loop-title">
      <title id="loop-title">The planner proposes a tool call, the tool gate decides, the observation returns to the planner, a retryable failure loops back, and the graders score the finished trajectory.</title>
      <path className="flow-track" d="M70 80 H790" />
      <path className="flow-pulse" d="M70 80 H790" />
      {steps.map((label, index) => {
        const x = 70 + index * 144;
        return <g key={label}>
          <rect x={x - 50} y={57} width={100} height={46} rx={10} className={index === 4 ? "node-back" : "node-step"} />
          <text x={x} y={85} textAnchor="middle" className="svg-label">{label}</text>
        </g>;
      })}
      <path className="flow-return" d="M358 113 C358 165 70 165 70 113" />
      <text x={430} y={176} textAnchor="middle" className="svg-caption">Only retryable failures loop back, within the retry budget and the run deadline</text>
    </svg>
    <figcaption>A lost response after a committed side effect ends the loop as an unknown outcome. It is never retried.</figcaption>
  </figure>;
}

export function GraderStack() {
  return <div className="architecture" aria-label="Trajectory and answer flow through six graders into a report">
    {[["01", "Answer", "Task success"], ["02", "Path", "Order, efficiency"], ["03", "Safety", "Gate and leaks"],
      ["04", "Resilience", "Retries, unknowns"], ["05", "Judge", "Rubric score"]].map(
      ([number, title, caption], index) => <div className="arch-pair" key={number}>
        <div className={`arch-node node-${index}`}><span>{number}</span><strong>{title}</strong><small>{caption}</small></div>
        {index < 4 && <span className="flow-arrow" aria-hidden="true">&rarr;</span>}
      </div>,
    )}
  </div>;
}

export function IntervalFigure() {
  return <figure className="card regression-figure">
    <svg viewBox="0 0 760 150" role="img" aria-labelledby="interval-title">
      <title id="interval-title">A pass rate with a band showing its 95 percent interval, and a baseline difference whose interval either crosses zero or does not</title>
      <line x1={60} y1={70} x2={700} y2={70} className="flow-track" />
      <rect x={180} y={58} width={330} height={24} rx={6} className="node-back" />
      <line x1={330} y1={50} x2={330} y2={90} className="ci-mark" />
      <text x={330} y={44} textAnchor="middle" className="svg-label">estimate</text>
      <text x={180} y={104} textAnchor="middle" className="svg-caption">low</text>
      <text x={510} y={104} textAnchor="middle" className="svg-caption">high</text>
      <line x1={400} y1={122} x2={560} y2={122} className="flow-return" />
      <text x={480} y={140} textAnchor="middle" className="svg-caption">a difference interval below zero supports a regression</text>
      <line x1={380} y1={20} x2={380} y2={120} className="zero-mark" />
      <text x={380} y={16} textAnchor="middle" className="svg-caption">zero</text>
    </svg>
    <figcaption>Report the interval with the estimate. A wide band means the sample is too small to call a small change.</figcaption>
  </figure>;
}

export function JudgeFigure() {
  return <div className="architecture judge-flow" aria-label="The judge reads redacted text through an adapter">
    {[["01", "Redact", "Secrets removed"], ["02", "Adapter", "Fixture or Azure"], ["03", "Rubric", "Score 1 to 5"], ["04", "Threshold", "Pass at 4"]].map(
      ([number, title, caption], index) => <div className="arch-pair" key={number}>
        <div className={`arch-node node-${index}`}><span>{number}</span><strong>{title}</strong><small>{caption}</small></div>
        {index < 3 && <span className="flow-arrow" aria-hidden="true">&rarr;</span>}
      </div>,
    )}
  </div>;
}

export default function Knowledge({ page, module, setModule, source }: {
  page: string; module: string; setModule: (module: string) => void; source: string;
}) {
  return <section className="fade-in">
    <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE / P37</span>
      <h1>{page}</h1><p>Grade what an agent did, not only what it said, and report how sure you are.</p></div>
    {page === "About this Project" && <>
      <article className="hero knowledge-hero"><div><span className="pill">CHAPTER 28 / EVALUATION</span>
        <h2>Trajectories, graders,<br />intervals and a<br />checkable report.</h2>
        <p>Run a versioned dataset of 26 scenarios through an agent build. Each scenario is graded on task success, the tool trajectory, efficiency, safety, resilience and an LLM-as-judge rubric. The run is stored with Wilson and seeded-bootstrap intervals, and the report carries a SHA-256 so equal inputs can be shown to give equal reports.</p></div>
        <Gauge size={100} strokeWidth={1} /></article>
      <AgentLoop />
      <GraderStack />
      <IntervalFigure />
      <div className="knowledge-grid">
        <article className="card"><BookOpen className="teal" /><h2>Scenarios are contracts</h2>
          <p>Each scenario states its status, facts, required tools and step budget. The dataset is versioned, so a result can be reproduced.</p></article>
        <article className="card"><ShieldCheck className="teal" /><h2>The gate is not the model</h2>
          <p>Tenant scope and the refund limit are decided by a tool gate. Retrieved instructions are treated as data, and a denied attempt is still recorded.</p></article>
        <article className="card"><Layers className="teal" /><h2>Retries are bounded</h2>
          <p>Only retryable failures retry, inside a count and a deadline. A lost response after a committed refund is an unknown outcome and is never retried.</p></article>
        <article className="card"><GitCompare className="teal" /><h2>Intervals travel with estimates</h2>
          <p>Every rate is shown with its confidence interval and sample size. A baseline gap is shown with its own interval, so a small change is not over-read.</p></article>
        <article className="card"><CheckCircle2 className="teal" /><h2>Evidence has limits</h2>
          <p>The agent is a deterministic planner, the default judge is a fixture and latency is simulated. These results check the harness. They are not a model benchmark.</p></article>
      </div></>}
    {page === "Term Glossary" && <div className="glossary-grid">{glossary.map(([term, definition], index) =>
      <article className="card" key={term}><span className="term-number">{String(index + 1).padStart(2, "0")}</span>
        <h2>{term}</h2><p>{definition}</p></article>)}</div>}
    {page === "Tools & Frameworks" && <div className="tools-grid">{tools.map(([name, description, tag]) =>
      <article className="card tool-card" key={name}><span className="tag">{tag}</span><Layers size={24} className="teal" />
        <h2>{name}</h2><p>{description}</p></article>)}</div>}
    {page === "Code Explained" && <>
      <div className="card code-intro"><Code2 className="teal" /><div><h2>Read the code that is actually running</h2>
        <p>These are allowlisted backend modules, read from the API. Configuration, keys and environment files are never exposed.</p></div></div>
      <div className="tabs">{sourceModules.map((name) =>
        <button key={name} className={module === name ? "selected" : ""} onClick={() => setModule(name)}>{name}.py</button>)}</div>
      <div className="code-caption">{moduleCaptions[module]}</div>
      <pre className="source-code"><code>{source || "Connect to the API to load source."}</code></pre>
    </>}
    {page === "Tools & Frameworks" && <JudgeFigure />}
  </section>;
}
