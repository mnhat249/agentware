// SDS has no progress component: react-aria-components' ProgressBar (the library SDS is
// built on) with SDS tokens. The label uses the reader's words, never step names.
import { Label, ProgressBar } from "react-aria-components";
import { statusLine } from "../copy";

const STEPS = ["collect", "pipeline", "summarize", "deliver"] as const;

export function RunProgressBar({ step, active }: { step: string | null; active: boolean }) {
  const shown = step === "scholar" ? "summarize" : (step ?? "collect"); // paper lookup is part of summaries
  const index = Math.max(0, STEPS.indexOf(shown as (typeof STEPS)[number]));
  const value = active ? index + 1 : 0;
  const text = active
    ? statusLine({ state: "checking", step, next_check_at: null, updated_at: null, last_result: null, offline: false })
    : "Not checking right now";
  return (
    <ProgressBar className="run-progress" value={value} minValue={0} maxValue={4} valueLabel={text}>
      {({ percentage }) => (
        <>
          <Label className="text-body-small">{text}</Label>
          <div className="run-progress-track">
            <div className="run-progress-fill" style={{ width: `${percentage}%` }} />
          </div>
        </>
      )}
    </ProgressBar>
  );
}
