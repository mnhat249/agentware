import { TextSmall } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";

export function WhyLine({ storyId, value, revision = 0 }: {
  storyId: number;
  value?: string | null;
  revision?: number;
}) {
  const [why, setWhy] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    if (value === undefined) {
      void api().then((a) => a.story_preferences(storyId)).then((r) => {
        if (live) setWhy(r.ok ? r.why : null);
      });
    }
    return () => { live = false; };
  }, [storyId, value, revision]);
  const reason = value === undefined ? why : value;
  return reason ? <TextSmall className="reader-why muted" elementType="p">{reason}</TextSmall> : null;
}
