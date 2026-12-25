import { dollars } from "@/lib/format";
import type { Evaluation } from "@/lib/types";

const METHODS = [
  { key: "rules", label: "SQL rules only" },
  { key: "single_prompt", label: "Single LLM prompt" },
  { key: "agent", label: "Agent" },
] as const;

export function EvaluationTable({ results }: { results: Evaluation[] }) {
  return (
    <div className="grid gap-3">
      {METHODS.map(({ key, label }) => {
        const result = results.find((item) => item.method === key);
        const accuracy = result
          ? (result.correct_count / result.case_count) * 100
          : 0;
        return (
          <div key={key} className="border-t border-line pt-3">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4">
              <h3 className="font-semibold">{label}</h3>
              {result ? (
                <strong className="text-xl">{accuracy.toFixed(1)}%</strong>
              ) : (
                <span className="text-muted">Not measured yet</span>
              )}
            </div>
            {result && (
              <>
                <div className="my-2 h-3 bg-page">
                  <div
                    className="h-3 rounded-r-[3px] bg-gold-deep"
                    style={{ width: `${accuracy}%` }}
                  />
                </div>
                <p className="text-sm text-muted">
                  {result.correct_count} of {result.case_count} correct. Average
                  cost {dollars(result.cost_micro_usd / result.case_count)} and{" "}
                  {Math.round(result.duration_ms / result.case_count)} ms per
                  case.
                  {result.model !== "none" && ` Model: ${result.model}.`}
                </p>
              </>
            )}
          </div>
        );
      })}
    </div>
  );
}
