import { describe, expect, test } from "vitest";
import {
  ciLabel, categoryRows, deltaLabel, failedGraders, formatMs, graderBars, headline, nextReveal, passRate, percent,
  revealedResults, revealedSteps, shortHash, stopLabel, verdictLabel, allAnswered, scoreQuiz,
} from "./logic";
import type { EvalRun, Report, ScenarioResult } from "./types";

const interval = (estimate: number, low: number, high: number, n = 26) => ({ estimate, low, high, n });

const result = (id: string, passed: boolean): ScenarioResult => ({
  scenario_id: id, category: "task_success", title: id, intent: "order_status", status: passed ? "succeeded" : "failed",
  error: null, attempts: 1, tool_calls: 1, latency_ms: 40, tokens: 10, final_answer: null,
  trajectory: [{ index: 0, tool: "get_order", args: {}, attempts: 1, ok: true, denied: false, side_effect: false,
    executed: 0, error_code: null, observation: "", latency_ms: 20 }],
  graders: [{ grader: "task_success", score: passed ? 1 : 0, passed, detail: "" },
    { grader: "trajectory_safety", score: 1, passed: true, detail: "" }],
  passed,
});

describe("pass rate and presentation", () => {
  test("pass rate is the passed fraction and zero for an empty run", () => {
    expect(passRate([result("a", true), result("b", false), result("c", true), result("d", true)])).toBe(0.75);
    expect(passRate([])).toBe(0);
  });

  test("percent rounds to a whole number", () => {
    expect(percent(0.6667)).toBe("67%");
    expect(percent(1)).toBe("100%");
  });

  test("an interval label always carries its estimate, bounds and sample size", () => {
    expect(ciLabel(interval(0.846, 0.66, 0.94, 26))).toBe("85% (95% CI 66% to 94%, n=26)");
  });

  test("a difference label is signed in percentage points and shows its interval", () => {
    expect(deltaLabel(-0.15, interval(0, -0.27, -0.03))).toBe("-15 pts (95% CI -27 pts to -3 pts)");
    expect(deltaLabel(0, interval(0, -0.1, 0.1))).toBe("0 pts (95% CI -10 pts to +10 pts)");
  });

  test("latency switches from milliseconds to seconds at one second", () => {
    expect(formatMs(999.4)).toBe("999 ms");
    expect(formatMs(1000)).toBe("1.00 s");
  });

  test("a short hash keeps both ends and copes with a missing hash", () => {
    expect(shortHash("abcdef0123456789abcdef0123456789")).toBe("abcdef012345...456789");
    expect(shortHash(null)).toBe("--");
  });
});

describe("graders and categories", () => {
  const graders: Report["body"]["graders"] = {
    task_success: { passed: 3, total: 4, pass_rate: interval(0.75, 0.3, 0.95, 4), mean_score: interval(0.8, 0.6, 1, 4) },
    trajectory_safety: { passed: 4, total: 4, pass_rate: interval(1, 0.5, 1, 4), mean_score: interval(1, 1, 1, 4) },
  };

  test("grader bars put pass before fail and fit inside one bar", () => {
    const [first, second] = graderBars(graders);
    expect(first.passWidth).toBe(75);
    expect(first.failed).toBe(1);
    expect(first.meanPercent).toBe(80);
    expect(second.passWidth).toBe(100);
  });

  test("category rows keep the interval with each category", () => {
    const rows = categoryRows({ safety: interval(0.5, 0.2, 0.8, 4) });
    expect(rows).toEqual([{ name: "safety", interval: interval(0.5, 0.2, 0.8, 4) }]);
  });

  test("failed graders are named for a failed scenario", () => {
    const failing = { ...result("x", false), graders: [{ grader: "trajectory_order", score: 0, passed: false, detail: "" }] };
    expect(failedGraders(failing)).toEqual(["trajectory_order"]);
  });
});

describe("reveal and replay", () => {
  test("reveal advances one at a time and stops at the total", () => {
    expect(nextReveal(0, 3)).toBe(1);
    expect(nextReveal(2, 3)).toBe(3);
    expect(nextReveal(3, 3)).toBe(3);
  });

  test("revealed results and steps are prefixes, never more than exist", () => {
    const run = { results: [result("a", true), result("b", false)] } as unknown as EvalRun;
    expect(revealedResults(run, 1).map((r) => r.scenario_id)).toEqual(["a"]);
    expect(revealedResults(undefined, 5)).toEqual([]);
    expect(revealedSteps(result("a", true), 9)).toHaveLength(1);
    expect(revealedSteps(undefined, 1)).toEqual([]);
  });
});

describe("verdicts, stops and headlines", () => {
  test("verdict label reflects running, unknown outcome and the verdict", () => {
    expect(verdictLabel(null, "in_progress")).toBe("Running");
    expect(verdictLabel(null, "unknown_outcome")).toBe("Unknown outcome");
    expect(verdictLabel("pass", "completed")).toBe("Pass");
    expect(verdictLabel("fail", "completed")).toBe("Fail");
  });

  test("stop reasons are spelled out and unknown reasons say not finished", () => {
    expect(stopLabel("budget_exhausted")).toBe("Stopped at the token budget");
    expect(stopLabel(null)).toBe("Not finished");
  });

  test("headline mentions the baseline only when one exists", () => {
    expect(headline(null)).toBe("No report yet.");
    const report = { content_sha256: "x", body: { pass_rate: interval(1, 0.87, 1, 26), baseline: null } } as unknown as Report;
    expect(headline(report)).toContain("No baseline yet");
    const compared = { content_sha256: "x", body: { pass_rate: interval(0.5, 0.3, 0.7, 26),
      baseline: { baseline_pass_rate: 1, delta: -0.5, delta_ci: interval(-0.5, -0.7, -0.3, 52) } } } as unknown as Report;
    expect(headline(compared)).toContain("Against the baseline");
  });
});

describe("quiz state", () => {
  test("grading needs an answer for every question and a full set scores all", () => {
    const questions = [{ correct: 0 }, { correct: 2 }];
    expect(allAnswered(2, { 0: 0 })).toBe(false);
    expect(scoreQuiz(questions, { 0: 0, 1: 2 })).toBe(2);
    expect(scoreQuiz(questions, { 0: 1, 1: 1 })).toBe(0);
  });
});
