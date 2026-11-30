import { Button, TextHeading, TextSmall } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { Profile, Profiles, Rating } from "../types/learn";

export function ProfileEditor({ profile, onSaved, onCancel }: {
  profile?: Profile;
  onSaved: (value: Profiles) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(profile?.name ?? "");
  const [description, setDescription] = useState(profile?.description ?? "");
  const [seeds, setSeeds] = useState(profile?.seeds.map((seed) => seed.id).join("\n") ?? "");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const result = await (await api()).save_profile(
        profile?.id ?? null, name, description, seeds.split(/[\s,]+/).filter(Boolean),
      );
      if (result.ok) onSaved(result);
      else setError(result.error);
    } catch {
      setError("Couldn't save your profile. Try again.");
    } finally {
      setSaving(false);
    }
  };

  return <form className="reader-editor" onSubmit={(e) => { e.preventDefault(); void save(); }}>
    <label>Profile name<input maxLength={60} required value={name} onChange={(e) => setName(e.target.value)} /></label>
    <label>Research interests
      <textarea rows={2} maxLength={400} value={description} onChange={(e) => setDescription(e.target.value)} />
    </label>
    <label>arXiv seed papers
      <textarea rows={3} maxLength={2400} value={seeds} onChange={(e) => setSeeds(e.target.value)} aria-describedby="seed-help" />
    </label>
    <TextSmall id="seed-help" className="muted">Optional. Enter 3–10 arXiv IDs or links, one per line.</TextSmall>
    {error && <TextSmall role="alert" className="danger">{error}</TextSmall>}
    <div className="detail-actions">
      <Button type="submit" size="small" isDisabled={!name.trim() || saving}>Save profile</Button>
      <Button type="button" size="small" variant="subtle" onPress={onCancel}>Cancel</Button>
    </div>
  </form>;
}

export function RatingRound({ profile, onClose, onChange }: {
  profile: number;
  onClose: () => void;
  onChange?: () => void;
}) {
  const [value, setValue] = useState<Rating | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let live = true;
    void api().then((a) => a.rating_session(profile)).then((result) => {
      if (!live) return;
      if (result.ok) setValue(result);
      else setError(result.error);
    }).catch(() => { if (live) setError("Couldn't load stories to rate."); });
    return () => { live = false; };
  }, [profile]);

  const rate = async (vote: "like" | "dislike" | "skip") => {
    if (!value?.story || busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await (await api()).submit_rating(profile, value.story.id, vote);
      if (result.ok) {
        setValue(result);
        onChange?.();
      } else setError(result.error);
    } catch {
      setError("Couldn't record your response. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return <section className="detail-section reader-editor" aria-label="Rate stories">
    <TextHeading elementType="h2">Rate stories</TextHeading>
    {error && <TextSmall role="alert" className="danger">{error}</TextSmall>}
    {value?.story ? <>
      <TextSmall className="muted">{value.position} of {value.total}</TextSmall>
      <strong>{value.story.title}</strong>
      {value.story.intro && <TextSmall>{value.story.intro}</TextSmall>}
      <div className="detail-actions">
        <Button size="small" isDisabled={busy} onPress={() => void rate("like")}>Like</Button>
        <Button size="small" variant="neutral" isDisabled={busy} onPress={() => void rate("dislike")}>Dislike</Button>
        <Button size="small" variant="subtle" isDisabled={busy} onPress={() => void rate("skip")}>Skip</Button>
      </div>
    </> : value ? <TextSmall>{value.total ? "You've finished this round." : "Try again after your next briefing."}</TextSmall>
      : !error && <TextSmall className="muted">Loading stories…</TextSmall>}
    <Button size="small" variant="subtle" onPress={onClose}>{value?.story ? "Finish later" : "Close"}</Button>
  </section>;
}
