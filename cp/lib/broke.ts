// what broke, in plain words; the exact message stays one click away
export function broke(r: { failure_class?: string | null; reason?: string | null; paused?: number }): string {
  const s = String(r.reason || ""), has = (x: RegExp) => x.test(s);
  if (r.paused) return "A planned pause. It saved its work and went on in the next run.";
  if (has(/STOP file present/)) return "The factory was stopped while it ran, so its result was not used.";
  if (has(/SCRIPT STOP/)) return "Its script stopped itself on purpose.";   // before the rest: the output of a script can hold any word below
  if (has(/script \S+ failed \(exit/)) return "Its script ended with an error.";
  if (has(/report draft fails its rules/)) return "The report draft did not meet the rules for reports.";
  if (has(/RemoteDisconnected|URLError/)) return "The connection failed.";
  if (has(/usage limit|rate limit|429/i)) return "The Claude usage limit was reached. The work itself was not at fault.";
  if (has(/reaped|lease expired|worker gone/i)) return "The program that ran it went away, for example at a restart.";
  if (has(/max_turns/i)) return "It used up its allowed number of steps.";
  if (has(/timeout|timed out/i)) return "It ran out of time.";
  if (has(/max_budget|budget/i) || r.failure_class === "budget") return "It used up its budget.";
  if (has(/structured output missing/i)) return "It ended without handing in its result.";
  if (has(/changed no file/i)) return "It ended without changing anything.";
  if (has(/outside write scope/i)) return "It changed files that it may not touch.";
  if (has(/claude ended with/i)) return "The agent program ended without a usable result.";
  if (has(/runner exception/i)) return "The factory’s own program hit an error.";
  if (r.failure_class === "policy") return "It broke a rule of the factory.";
  if (r.failure_class === "infra") return "A technical failure. The factory does not count it against the work itself.";
  if (r.failure_class === "check") return "Its result did not pass the automatic check.";
  return "It failed. The exact message is below.";
}
