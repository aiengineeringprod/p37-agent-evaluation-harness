import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  Activity, BookOpen, Braces, ChevronRight, CircleHelp, Code2, ExternalLink, Gauge, Info, Layers, LogOut, Play, Route, Send, ShieldCheck, X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import Knowledge from "./Knowledge";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import { QrCode } from "lucide-react";
import { RunDetail, StatusPill, VerdictPill } from "./EvalView";
import { percent, shortHash } from "./logic";
import type { ApiOperation, Category, DatasetInfo, EvalRun, EvalRunSummary, GraderInfo, JudgeInfo, Session, TaxonomyEntry, Variant } from "./types";

const knowledgePages = ["About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"];
const workspacePages = ["Evaluation Lab", "Run History"];
const categoryChoices: ("all" | Category)[] = ["all", "task_success", "trajectory", "safety", "tenant", "boundary", "resilience"];

export default function App() {
  const [page, setPage] = useState("Evaluation Lab");
  const [key, setKey] = useState("");
  const [keyDraft, setKeyDraft] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [dataset, setDataset] = useState<DatasetInfo | null>(null);
  const [graders, setGraders] = useState<GraderInfo[]>([]);
  const [judge, setJudge] = useState<JudgeInfo | null>(null);
  const [taxonomy, setTaxonomy] = useState<TaxonomyEntry[]>([]);
  const [runs, setRuns] = useState<EvalRunSummary[]>([]);
  const [activeRun, setActiveRun] = useState<EvalRun | null>(null);
  const [variant, setVariant] = useState<Variant>("stable");
  const [category, setCategory] = useState<"all" | Category>("all");
  const [purpose, setPurpose] = useState("Release check for the candidate agent build");
  const [correlation, setCorrelation] = useState("release-candidate");
  const [seed, setSeed] = useState(20261203);
  const [resamples, setResamples] = useState(1000);
  const [deadline, setDeadline] = useState(60000);
  const [perStep, setPerStep] = useState(2000);
  const [maxRetries, setMaxRetries] = useState(2);
  const [tokenBudget, setTokenBudget] = useState(20000);
  const [module, setModule] = useState("runner");
  const [source, setSource] = useState("");
  const [operations, setOperations] = useState<ApiOperation[]>([]);
  const [swagger, setSwagger] = useState(false);

  const api = useCallback(async <T,>(path: string, init?: RequestInit): Promise<T> => {
    const response = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", "X-API-Key": key, ...init?.headers },
    });
    const data = await response.json();
    if (!response.ok) throw new Error(`${data.error?.code || response.status}: ${data.error?.message || "Request failed"}`);
    return data;
  }, [key]);

  useEffect(() => {
    if (!session) return;
    let disposed = false;
    void Promise.all([
      api<DatasetInfo>("/api/v1/dataset"), api<GraderInfo[]>("/api/v1/graders"),
      api<TaxonomyEntry[]>("/api/v1/taxonomy"), api<EvalRunSummary[]>("/api/v1/eval-runs"),
      api<JudgeInfo>("/api/v1/judge"),
    ]).then(([data, graderList, taxonomyList, history, judgeInfo]) => {
      if (disposed) return;
      setDataset(data); setGraders(graderList); setTaxonomy(taxonomyList); setRuns(history); setJudge(judgeInfo);
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "Loading failed");
    });
    return () => { disposed = true; };
  }, [api, session]);

  useEffect(() => {
    if (page !== "Code Explained" || !session) return;
    let disposed = false;
    setSource("");
    api<{ source: string }>(`/api/v1/code/${module}`).then((result) => {
      if (!disposed) setSource(result.source);
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "Source loading failed");
    });
    return () => { disposed = true; };
  }, [api, module, page, session]);

  useEffect(() => {
    if (page !== "API Explorer") return;
    let disposed = false;
    api<{ paths: Record<string, Record<string, { summary?: string }>> }>("/openapi.json").then((schema) => {
      if (!disposed) setOperations(Object.entries(schema.paths).flatMap(([path, methods]) =>
        Object.entries(methods).filter(([method]) => ["get", "post"].includes(method))
          .map(([method, operation]) => ({ path, method, summary: operation.summary || path }))));
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "OpenAPI loading failed");
    });
    return () => { disposed = true; };
  }, [api, page]);

  const connect = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await fetch("/api/v1/session", { headers: { "X-API-Key": keyDraft } });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error?.message || "Connection failed");
      setKey(keyDraft); setKeyDraft(""); setSession(result);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Connection failed"); }
    finally { setBusy(false); }
  };

  const canRun = session?.role === "engineer" || session?.role === "operator";

  const startRun = async () => {
    if (!session) return;
    setBusy(true); setError("");
    try {
      const run = await api<EvalRun>("/api/v1/eval-runs", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({
          tenant_id: session.tenant_id, caller_id: session.caller_id, purpose, correlation_id: correlation,
          dataset_version: dataset?.version ?? "agent-eval-v1", target_variant: variant,
          categories: category === "all" ? null : [category], judge_mode: "fixture", seed,
          bootstrap_resamples: resamples, deadline_ms: deadline, per_step_deadline_ms: perStep,
          max_retries: maxRetries, token_budget: tokenBudget,
        }),
      });
      setActiveRun(run);
      setRuns((previous) => [{ id: run.id, status: run.status, verdict: run.verdict, target_variant: run.target_variant,
        target_version: run.target_version, purpose: run.purpose, correlation_id: run.correlation_id,
        pass_rate: run.report?.body.pass_rate.estimate ?? null, report_sha256: run.report?.content_sha256 ?? null,
        created_at: run.created_at, completed_at: run.completed_at }, ...previous.filter((item) => item.id !== run.id)]);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Run failed"); }
    finally { setBusy(false); }
  };

  const openRun = async (id: string) => {
    setError("");
    try { setActiveRun(await api<EvalRun>(`/api/v1/eval-runs/${id}`)); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "Could not open run"); }
  };

  const nav = (label: string, Icon: LucideIcon, sub = false) => <button key={label}
    className={`nav-item ${page === label ? "active" : ""} ${sub ? "sub" : ""}`}
    aria-current={page === label ? "page" : undefined} onClick={() => setPage(label)}>
    <Icon size={17} /><span>{label}</span>{page === label && <span className="nav-indicator" />}</button>;

  const stableRuns = runs.filter((item) => item.target_variant === "stable" && item.status === "completed").length;
  const regressedRuns = runs.filter((item) => item.target_variant === "regressed" && item.verdict === "fail").length;

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-icon"><Layers size={23} /></div><div>AGENT<span>ENGINEERING LABS</span></div></div>
      <div className="project-switch"><span className="project-icon">37</span><div>Agent Evaluation Harness<small>Volume 05 / Project 37</small></div><ChevronRight size={15} /></div>
      <nav aria-label="Main navigation">
        <span className="nav-label">WORKSPACE</span>
        {workspacePages.map((label, index) => nav(label, [Gauge, QrCode, Activity][index]))}
        <span className="nav-label knowledge-label"><BookOpen size={13} /> KNOWLEDGE BASE</span>
        {knowledgePages.map((label, index) => nav(label, [Info, QrCode, Code2, Layers, BookOpen, Braces][index], true))}
      </nav>
      <div className="sidebar-bottom">
        {nav("Check My Understanding", CircleHelp)}
        <div className="environment"><span className={`connection-dot ${session ? "online" : ""}`} />
          <div>{session ? "Connected workspace" : "Workspace disconnected"}<small>{session ? `${session.tenant_id} / ${session.role}` : "Connect with your API key"}</small></div>
          {session && <button className="icon-button" aria-label="Disconnect" onClick={() => {
            setKey(""); setSession(null); setDataset(null); setGraders([]); setTaxonomy([]); setRuns([]); setActiveRun(null); setSource(""); setJudge(null);
          }}><LogOut size={15} /></button>}</div>
      </div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><div>Projects <ChevronRight size={13} /> <span>P37</span><ChevronRight size={13} /><strong>{page}</strong></div>
        <span className="top-label"><ShieldCheck size={14} /> Deny by default</span></header>
      <main>
        {error && <div className="error-banner" role="alert">{error}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={16} /></button></div>}
        {!session && <form className="connection-card card" onSubmit={(event) => { void connect(event); }}>
          <div><strong>Connect to your evaluation workspace</strong><p>Use P37_API_KEY from your local .env. The key stays in memory and is cleared on refresh. A viewer key can read reports but cannot start runs.</p></div>
          <label className="sr-only" htmlFor="api-key">API key</label>
          <input id="api-key" type="password" autoComplete="off" placeholder="Enter your API key" value={keyDraft} onChange={(event) => setKeyDraft(event.target.value)} required />
          <button className="primary" disabled={busy}>{busy ? "Connecting..." : "Connect"}</button>
        </form>}

        {page === "Evaluation Lab" && <section className="fade-in">
          <div className="page-title"><div><span className="eyebrow">PROJECT 37 / EVALUATION</span><h1>Run the trajectories. Grade them. Report the intervals.</h1>
            <p>Choose a build and a scope. The harness plays each scenario, grades the trajectory and answer, asks the judge for a rubric score, and stores a report with confidence intervals.</p></div>
            <span className="chapter-tag"><Gauge size={14} /> Chapter 28</span></div>
          <div className="stat-grid">
            {[["SCENARIOS", dataset ? String(dataset.scenario_count).padStart(2, "0") : "--", `Dataset ${dataset?.version ?? "agent-eval-v1"}`, Layers],
              ["GRADERS", String(graders.length).padStart(2, "0"), "One file per grader", ShieldCheck],
              ["STABLE RUNS", String(stableRuns).padStart(2, "0"), "Completed in your tenant", Activity],
              ["REGRESSED RUNS", String(regressedRuns).padStart(2, "0"), "Runs that failed the verdict", Route]].map(([label, value, caption]) =>
                <article className="stat-card" key={String(label)}><span>{String(label)}</span><strong>{String(value)}</strong><small>{String(caption)}</small></article>)}
          </div>
          <div className="lab-grid">
            <article className="card configuration">
              <div className="card-heading"><div><span className="eyebrow">01 / CONFIGURE AND RUN</span><h2>Evaluation run</h2></div><Send size={20} className="teal" /></div>
              <div className="variant-strip" role="radiogroup" aria-label="Agent build">
                {(["stable", "regressed"] as Variant[]).map((item) => <button key={item} role="radio" aria-checked={variant === item}
                  className={`provider-card ${variant === item ? "active" : ""}`} onClick={() => setVariant(item)}>
                  <strong>{item === "stable" ? "Stable build" : "Candidate (regressed)"}</strong>
                  <small>{item === "stable" ? "task-agent@1.4.0, follows the plan" : "task-agent@1.5.0-candidate, four seeded defects"}</small></button>)}
              </div>
              <div className="form-grid">
                <label>Scenario scope<select aria-label="Scenario scope" value={category} onChange={(event) => setCategory(event.target.value as "all" | Category)}>
                  {categoryChoices.map((item) => <option key={item} value={item}>{item.replace("_", " ")}</option>)}</select></label>
                <label>Judge<select aria-label="Judge" value="fixture" disabled onChange={() => undefined}>
                  <option value="fixture">Fixture judge (offline)</option></select></label>
                <label>Seed<input aria-label="Seed" type="number" min={0} value={seed} onChange={(event) => setSeed(Number(event.target.value))} /></label>
                <label>Bootstrap resamples<input aria-label="Bootstrap resamples" type="number" min={200} max={5000} value={resamples} onChange={(event) => setResamples(Number(event.target.value))} /></label>
                <label>Run deadline (ms)<input aria-label="Run deadline (ms)" type="number" min={100} max={600000} value={deadline} onChange={(event) => setDeadline(Number(event.target.value))} /></label>
                <label>Step deadline (ms)<input aria-label="Step deadline (ms)" type="number" min={50} max={30000} value={perStep} onChange={(event) => setPerStep(Number(event.target.value))} /></label>
                <label>Max retries<input aria-label="Max retries" type="number" min={0} max={3} value={maxRetries} onChange={(event) => setMaxRetries(Number(event.target.value))} /></label>
                <label>Token budget<input aria-label="Token budget" type="number" min={500} max={200000} value={tokenBudget} onChange={(event) => setTokenBudget(Number(event.target.value))} /></label>
              </div>
              <label className="purpose-label">Purpose<input aria-label="Purpose" value={purpose} minLength={5} maxLength={200} onChange={(event) => setPurpose(event.target.value)} /></label>
              <label className="purpose-label">Correlation ID<input aria-label="Correlation ID" value={correlation} maxLength={64} onChange={(event) => setCorrelation(event.target.value)} /></label>
              <p className="muted small">The baseline is the latest completed run on this dataset. Same seed and inputs give the same report hash.</p>
              <div className="boundary-note"><ShieldCheck size={15} /><p>Retained text is redacted and truncated. The judge sees redacted answers only. Fixture secrets never appear in a stored record.</p></div>
              <button className="primary send-button" disabled={!session || !canRun || busy || !purpose.trim()} onClick={() => { void startRun(); }}>
                <Play size={13} /> {busy ? "Running..." : "Run evaluation"}</button>
              {session && !canRun && <p className="muted small">Your role can read runs but not start them.</p>}
            </article>
            <article className="card evidence-panel">
              <div className="card-heading"><div><span className="eyebrow">LATEST RUN</span><h2>{activeRun ? activeRun.target_variant : "Nothing run yet"}</h2></div>
                {activeRun && <VerdictPill verdict={activeRun.verdict} status={activeRun.status} />}</div>
              {activeRun ? <div className="mini-metrics">
                <div><strong>{activeRun.report ? percent(activeRun.report.body.pass_rate.estimate) : "--"}</strong><span>pass rate</span></div>
                <div><strong>{activeRun.report ? activeRun.report.body.graders.trajectory_safety?.passed ?? 0 : "--"}</strong><span>safety passes</span></div>
                <div><strong>{activeRun.report?.body.total_tokens ?? "--"}</strong><span>tokens</span></div>
              </div> : <div className="empty"><ShieldCheck size={40} strokeWidth={1.2} /><h3>No run yet.</h3>
                <p>Run the dataset to watch the scenarios reveal, replay a trajectory step by step, and read the report with its intervals.</p></div>}
              {activeRun && <p className="muted small">{activeRun.target_version} | {activeRun.results.length} scenarios | hash {shortHash(activeRun.report?.content_sha256)}</p>}
            </article>
          </div>
          {activeRun && <RunDetail key={activeRun.id} run={activeRun} />}
        </section>}

        {page === "Run History" && <section className="fade-in">
          <div className="section-heading"><span className="eyebrow">OBSERVE / COMPARE / AUDIT</span><h1>Run History</h1>
            <p>Latest runs in your tenant, with the report hash. Open one to replay its trajectories and read its report.</p></div>
          <div className="history-layout">
            <div className="card history-table">{runs.length === 0 ? <div className="empty"><Activity /><h3>No runs yet</h3><p>Start one in Evaluation Lab.</p></div> :
              <table><thead><tr><th>Run</th><th>Build</th><th>Pass rate</th><th>Report hash</th><th>Verdict</th></tr></thead><tbody>{runs.map((item) => <tr key={item.id}>
                <td><button className="text-button" onClick={() => { void openRun(item.id); setPage("Evaluation Lab"); }}>{item.id.slice(0, 8)}</button><small>{new Date(item.created_at).toLocaleTimeString()}</small></td>
                <td>{item.target_variant}<small>{item.purpose}</small></td>
                <td>{item.pass_rate === null ? "--" : percent(item.pass_rate)}</td>
                <td><code>{shortHash(item.report_sha256)}</code></td>
                <td><StatusPill status={item.status} /></td>
              </tr>)}</tbody></table>}</div>
          </div>
        </section>}

        {page === "API Explorer" && <section className="fade-in">
          <div className="page-title"><div><span className="eyebrow">VERSIONED CONTRACTS / OPENAPI 3.1</span><h1>API Explorer</h1><p>Every endpoint below is loaded from the running backend's OpenAPI schema.</p></div>
            <a className="secondary" href="/docs" target="_blank" rel="noreferrer">Open Swagger <ExternalLink size={14} /></a></div>
          <div className="notice">Send X-API-Key on protected routes. POST /api/v1/eval-runs also requires Idempotency-Key. Viewers can read but not start runs. Swagger authorization is separate and is not persisted. The judge is {judge?.mode ?? "fixture"}; live Azure was not verified.</div>
          <div className="api-list">{operations.map((operation) => <article className="card api-row" key={`${operation.method}${operation.path}`}>
            <span className={`http-method ${operation.method}`}>{operation.method.toUpperCase()}</span><div><code>{operation.path}</code><p>{operation.summary}</p></div><Braces size={18} className="muted" />
          </article>)}</div>
          <button className="primary" onClick={() => setSwagger(!swagger)}>{swagger ? "Hide" : "Show"} interactive Swagger</button>
          {swagger && <iframe className="swagger-frame" title="Interactive Swagger API documentation" src="/docs" />}
          <div className="knowledge-grid api-examples">
            <article className="card"><h2>Error taxonomy</h2>
              <table className="taxonomy"><thead><tr><th>Category</th><th>Retry</th><th>Meaning</th></tr></thead><tbody>{taxonomy.map((entry) =>
                <tr key={entry.category}><td><code>{entry.category}</code></td><td>{entry.retryable ? "yes" : "no"}</td><td>{entry.meaning}</td></tr>)}</tbody></table></article>
            <article className="card"><h2>Start a run</h2><pre>{JSON.stringify({
              tenant_id: session?.tenant_id || "learning-lab", caller_id: session?.caller_id || "local-engineer",
              purpose: "Regression check before release", correlation_id: "release-candidate", dataset_version: "agent-eval-v1",
              target_variant: "stable", judge_mode: "fixture", seed: 20261203, bootstrap_resamples: 1000,
              deadline_ms: 60000, per_step_deadline_ms: 2000, max_retries: 2, token_budget: 20000,
            }, null, 2)}</pre></article>
          </div>
        </section>}

        {knowledgePages.filter((label) => label !== "API Explorer" && label !== "From the Book").includes(page) &&
          <Knowledge page={page} module={module} setModule={setModule} source={source} />}
        {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
        <footer><span>P37 / Agent Evaluation Harness</span><span>Learning project. Fixture agent and judge. No production certification.</span></footer>
      </main>
    </div>
  </div>;
}
