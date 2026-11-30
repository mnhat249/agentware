import { IconThumbsDown, IconThumbsUp } from "icons";
import { IconButton, TextSmall } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { Preferences, Vote } from "../types/learn";

export function StoryActions({ storyId, profile, vote, onChange }: {
  storyId: number;
  profile?: number;
  vote?: Vote;
  onChange?: () => void;
}) {
  const [state, setState] = useState<Preferences | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let current = true;
    if (profile !== undefined) {
      setState({ profile_id: profile, vote: vote ?? null, why: null });
    } else {
      void api().then((a) => a.story_preferences(storyId)).then((result) => {
        if (current && result.ok) setState(result);
      });
    }
    return () => { current = false; };
  }, [profile, storyId, vote]);

  const choose = async (value: Vote) => {
    if (!state || busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await (await api()).set_story_feedback(
        state.profile_id, storyId, state.vote === value ? null : value,
      );
      if (result.ok) {
        setState((current) => current?.profile_id === state.profile_id ? { ...current, vote: result.vote } : current);
        onChange?.();
      } else setError(result.error);
    } catch {
      setError("Couldn't save your feedback. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return <div className="reader-votes" role="group" aria-label="Story feedback">
    <IconButton size="small" variant="subtle" aria-label="Like this story"
      className={state?.vote === "like" ? "is-saved" : undefined}
      aria-pressed={state?.vote === "like"} isDisabled={!state || busy} onPress={() => void choose("like")}>
      <IconThumbsUp />
    </IconButton>
    <IconButton size="small" variant="subtle" aria-label="Dislike this story"
      className={state?.vote === "dislike" ? "is-saved" : undefined}
      aria-pressed={state?.vote === "dislike"} isDisabled={!state || busy} onPress={() => void choose("dislike")}>
      <IconThumbsDown />
    </IconButton>
    {error && <TextSmall className="danger" role="alert">{error}</TextSmall>}
  </div>;
}
