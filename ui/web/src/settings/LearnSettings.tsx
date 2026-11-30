import { Button, SwitchField, TextHeading, TextSmall } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import { ProfileEditor, RatingRound } from "../components/Profiles";
import type { Profiles } from "../types/learn";

export function LearnSettings() {
  const [data, setData] = useState<Profiles | null>(null);
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const [rating, setRating] = useState<number | null>(null);
  const [reminder, setReminder] = useState(false);
  const [reminderBusy, setReminderBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    void api().then(async (a) => {
      const results = await Promise.all([a.list_profiles(), a.review_reminder()]);
      if (results[0].ok) setData(results[0]);
      if (results[1].ok) setReminder(results[1].enabled);
    }).catch(() => setError("Couldn't load reader settings."));
  }, []);

  const remove = async (id: number) => {
    if (!window.confirm("Delete this profile, its seed papers, and its feedback?")) return;
    const r = await (await api()).delete_profile(id);
    if (r.ok) {
      setData(r);
      setEditing(null);
      setRating(null);
    } else setError(r.error);
  };
  const toggle = async (enabled: boolean) => {
    setReminderBusy(true);
    setError("");
    try {
      const r = await (await api()).review_reminder(enabled);
      if (r.ok) setReminder(r.enabled);
      else setError(r.error);
    } catch {
      setError("Couldn't update the review reminder.");
    } finally {
      setReminderBusy(false);
    }
  };
  return <section className="detail-section settings-list" id="reading-settings">
    <TextHeading elementType="h2">Reading and review</TextHeading>
    <SwitchField label="Review reminder" description="At most one per day, within your notification limits"
      isSelected={reminder} isDisabled={reminderBusy} onChange={(enabled) => void toggle(enabled)} />
    {error && <TextSmall role="alert" className="danger">{error}</TextSmall>}
    {data?.profiles.map((profile) => <div className="reader-editor" key={profile.id}>
      <strong>{profile.name}{data.active === profile.id ? " · Active" : ""}</strong>
      {profile.description && <TextSmall>{profile.description}</TextSmall>}
      {!!profile.seeds.length && <ul className="reader-list">
        {profile.seeds.map((seed) => <li key={seed.id}><TextSmall>{seed.id} · {seed.matched ? "Matched" : "Waiting for local match"}</TextSmall></li>)}
      </ul>}
      <div className="detail-actions">
        <Button size="small" variant="neutral" onPress={() => setEditing(profile.id)}>Edit profile</Button>
        <Button size="small" variant="neutral" onPress={() => setRating(profile.id)}>Rate stories</Button>
        {profile.id !== data.default && <Button size="small" variant="subtle" onPress={() => void remove(profile.id)}>Delete profile</Button>}
      </div>
    </div>)}
    {editing === null && <Button size="small" variant="neutral" onPress={() => setEditing("new")}>Add profile</Button>}
    {editing !== null && <ProfileEditor key={editing} profile={data?.profiles.find((profile) => profile.id === editing)}
      onSaved={(result) => { setData(result); setEditing(null); }}
      onCancel={() => setEditing(null)} />}
    {rating !== null && <RatingRound key={rating} profile={rating} onClose={() => setRating(null)} />}
  </section>;
}
