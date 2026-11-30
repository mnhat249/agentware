import { Button, TextHeading, TextSmall } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import { Takeaways } from "../components/Takeaways";
import type { Grade, Reflection, ReviewDay } from "../types/learn";

const GRADES: Grade[] = ["again", "hard", "good", "easy"];
const GROUPS = { read: "Read", save: "Saved", like: "Liked" } as const;

function weekOffset(week: string, days: number) {
  const date = new Date(week + "T00:00:00Z");
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

function WeeklyReflection({ onOpen }: { onOpen: (id: number) => void }) {
  const [data, setData] = useState<Reflection | null>(null);
  const [latest, setLatest] = useState("");
  const [note, setNote] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const load = async (week: string | null, scope = "all") => {
    if (data && note !== data.note && !window.confirm("Discard the unsaved reflection?")) return;
    setStatus("");
    setError("");
    setLoading(true);
    try {
      const result = await (await api()).get_reflection(week, scope);
      if (result.ok) {
        if (!week) setLatest(result.week);
        setData(result);
        setNote(result.note);
      } else setError(result.error);
    } catch {
      setError("Couldn't load the reflection.");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { void load(null); }, []);
  const save = async () => {
    if (!data) return;
    setStatus("");
    setError("");
    const result = await (await api()).save_reflection(data.week, data.scope, note);
    if (result.ok) {
      setData(result);
      setStatus("Reflection saved.");
    } else setError(result.error);
  };

  return <section className="detail-section reader-editor">
    <TextHeading elementType="h2">Weekly reflection</TextHeading>
    {error && <TextSmall role="alert" className="danger">{error}</TextSmall>}
    {!data && !error && <TextSmall className="muted">Loading your week…</TextSmall>}
    {data && <>
      <div className="detail-actions">
        <Button size="small" variant="subtle" isDisabled={loading || data.week <= weekOffset(latest, -91)}
          onPress={() => void load(weekOffset(data.week, -7), data.scope)}>Previous week</Button>
        <Button size="small" variant="subtle" isDisabled={loading || data.week >= latest}
          onPress={() => void load(weekOffset(data.week, 7), data.scope)}>Next week</Button>
      </div>
      <TextSmall>Week of {data.week}</TextSmall>
      <label>Activity group<select value={data.scope} disabled={loading}
        onChange={(e) => void load(data.week, e.target.value)}>
        {data.scopes.map((scope) => <option key={scope.id} value={scope.id}>{scope.name}</option>)}
      </select></label>
      {Object.entries(GROUPS).map(([group, label]) => {
        const stories = data.groups[group as keyof typeof GROUPS];
        return <section key={group} className="reader-editor">
          <strong>{label} · {stories.length}</strong>
          {!!stories.length && <ul className="reader-list">
            {stories.map((story, index) => <li key={story.story_id ?? index}>
              {story.story_id === null ? <TextSmall>{story.title}</TextSmall>
                : <button className="story-card-open" onClick={() => onOpen(story.story_id!)}>{story.title}</button>}
            </li>)}
          </ul>}
        </section>;
      })}
      <label>What surprised you?
        <textarea rows={4} maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <Button size="small" isDisabled={loading || note === data.note} onPress={() => void save()}>Save reflection</Button>
      {status && <TextSmall role="status">{status}</TextSmall>}
    </>}
  </section>;
}

export function Review({ onOpen }: { onOpen: (id: number) => void }) {
  const [pane, setPane] = useState<"today" | "weekly" | "notes">("today");
  const [value, setValue] = useState<ReviewDay | null>(null);
  const [revealed, setRevealed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const refresh = async () => {
    setError("");
    const result = await (await api()).get_daily_review();
    if (result.ok) setValue(result);
    else setError(result.error);
  };
  useEffect(() => { if (pane === "today") void refresh(); }, [pane]);
  const card = value?.cards[0];

  const rate = async (grade: Grade) => {
    if (!card || !value || busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await (await api()).rate_review_card(card.id, card.revision, grade, value.day);
      if (result.ok) {
        setRevealed(false);
        setValue(result);
      } else setError(result.error);
    } catch {
      setError("Couldn't save this review. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return <div className="today">
    <TextHeading elementType="h1">Review</TextHeading>
    <div className="detail-actions" role="group" aria-label="Review sections">
      <Button size="small" variant={pane === "today" ? "primary" : "neutral"} aria-pressed={pane === "today"}
        onPress={() => setPane("today")}>Today’s review</Button>
      <Button size="small" variant={pane === "weekly" ? "primary" : "neutral"} aria-pressed={pane === "weekly"}
        onPress={() => setPane("weekly")}>Weekly reflection</Button>
      <Button size="small" variant={pane === "notes" ? "primary" : "neutral"} aria-pressed={pane === "notes"}
        onPress={() => setPane("notes")}>Takeaways</Button>
    </div>
    {pane === "weekly" && <WeeklyReflection onOpen={onOpen} />}
    {pane === "notes" && <Takeaways />}
    {pane === "today" && <section className="detail-section reader-editor" aria-label="Daily review">
      {error && <><TextSmall role="alert" className="danger">{error}</TextSmall>
        <Button size="small" variant="neutral" onPress={() => void refresh()}>Refresh review</Button></>}
      {!value && !error && <TextSmall className="muted">Loading review…</TextSmall>}
      {value && !card && <TextSmall>You’re caught up. Open an AI term or save a takeaway to review it later.</TextSmall>}
      {value && card && <>
        <TextSmall className="muted">{value.done + 1} of {value.total} · {card.kind === "term" ? "AI term" : "Takeaway"}</TextSmall>
        <strong>{card.question}</strong>
        {revealed ? <>
          <TextSmall className="reader-prewrap">{card.answer}</TextSmall>
          <div className="detail-actions">
            {GRADES.map((grade) => <Button key={grade} size="small" variant={grade === "good" ? "primary" : "neutral"}
              isDisabled={busy} onPress={() => void rate(grade)}>{grade[0].toUpperCase() + grade.slice(1)}</Button>)}
          </div>
        </> : <Button size="small" onPress={() => setRevealed(true)}>Show answer</Button>}
      </>}
    </section>}
  </div>;
}
