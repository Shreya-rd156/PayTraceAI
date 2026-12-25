import { dollars } from "@/lib/format";
import type { Run, Step } from "@/lib/types";
import { EmptyState } from "./States";

/** Describe one step in a few plain words. */
function describe(step: Step): string {
  const { name, input, output } = step;
  if (typeof output.error === "string") return `Refused: ${output.error}`;
  if (name === "ask_model") {
    const tools = Array.isArray(output.chosen_tools) ? output.chosen_tools : [];
    return tools.length
      ? `The model chose: ${tools.join(", ")}`
      : "The model chose no tool";
  }
  if (name === "submit_finding") return "The model gave its answer";
  if (name === "check_answer") {
    return output.changed
      ? "The answer failed the database check, so it became Not sure"
      : "The answer passed the database check";
  }
  if (name === "stop") return String(output.reason);
  const count = Array.isArray(output.records) ? output.records.length : 0;
  return `Looked up ${input.id} and found ${count} record${count === 1 ? "" : "s"}`;
}

export function AgentTimeline({
  run,
  steps,
}: {
  run: Run | null;
  steps: Step[];
}) {
  if (!run) {
    return (
      <EmptyState
        title="No agent run"
        text="Either the SQL rules solved this case, or nobody has started an investigation yet."
      />
    );
  }
  return (
    <>
      <ol>
        {steps.map((step) => (
          <li
            key={step.step_number}
            className="relative grid grid-cols-[28px_1fr] gap-3 pb-4 before:absolute before:top-7 before:bottom-0 before:left-[13px] before:w-0.5 before:bg-tint last:before:hidden"
          >
            <span className="grid size-7 place-items-center rounded-full bg-tint text-[13px] font-bold text-link">
              {step.step_number}
            </span>
            <div className="min-w-0">
              <p className="font-mono text-sm font-semibold break-words">
                {step.name}
              </p>
              <p className="text-muted">{describe(step)}</p>
              <details className="text-sm">
                <summary className="cursor-pointer py-1 text-link">
                  Details, {step.duration_ms} ms
                </summary>
                <pre className="mt-1 max-h-64 overflow-auto rounded-md bg-page p-3 text-[13px]">
                  {JSON.stringify(
                    { input: step.input, output: step.output },
                    null,
                    2,
                  )}
                </pre>
              </details>
            </div>
          </li>
        ))}
      </ol>
      {run.status === "running" && (
        <p role="status" className="font-semibold text-link">
          The agent is working
        </p>
      )}
      {run.error && <p className="font-semibold text-problem">{run.error}</p>}
      <p className="mt-2 border-t border-line pt-3 text-sm text-muted">
        Model: {run.model}. Model calls: {run.llm_calls}. Tokens: {run.tokens}.
        Cost: {dollars(run.cost_micro_usd)}.
        {run.attempts > 1 &&
          ` Resumed after a crash (attempt ${run.attempts}).`}
      </p>
    </>
  );
}
