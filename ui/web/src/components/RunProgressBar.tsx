// SDS has no progress component. This is react-aria-components' ProgressBar (the library
// SDS is built on) with SDS tokens: Background/Brand/Default on Background/Default/Secondary.
import { Label, ProgressBar } from "react-aria-components";

export const STEPS = ["collect", "pipeline", "summarize", "deliver"] as const;

export function RunProgressBar({ step, active }: { step: string | null; active: boolean }) {
  const index = Math.max(0, STEPS.indexOf((step ?? "collect") as (typeof STEPS)[number]));
  const value = active ? index + 1 : 0;
  const text = active ? `Step ${index + 1} of 4: ${step ?? "collect"}` : "Not running";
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
