import { Button, TextHeading, TextSmall } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { Deadline, DeadlineView } from "../types/learn";

const CATEGORIES = { AI: "Artificial intelligence", CG: "Graphics and vision", HI: "Human–computer interaction",
  DB: "Data mining", MX: "Interdisciplinary" };

function dateLabel(item: Deadline) {
  if (!item.due_at) return "Date to be announced";
  if (item.all_day) return item.due_at;
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium", timeStyle: "short",
  }).format(new Date(item.due_at));
}

export function Deadlines() {
  const [category, setCategory] = useState("");
  const [kind, setKind] = useState("");
  const [window, setWindow] = useState("upcoming");
  const [query, setQuery] = useState("");
  const [data, setData] = useState<DeadlineView | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let live = true;
    setError("");
    void api().then((a) => a.list_deadlines(category, kind, window, query)).then((result) => {
      if (!live) return;
      if (result.ok) setData(result);
      else setError(result.error);
    }).catch(() => { if (live) setError("Couldn't load deadlines."); });
    return () => { live = false; };
  }, [category, kind, window, query]);

  const write = async () => {
    setBusy(true);
    setError("");
    setStatus("");
    try {
      const result = await (await api()).export_deadlines([...selected]);
      if (!result.ok) setError(result.error);
      else if (!result.cancelled) setStatus(`Saved ${result.name ?? "your calendar"}.`);
    } catch {
      setError("Couldn't export the selected deadlines.");
    } finally {
      setBusy(false);
    }
  };

  return <div className="today">
    <TextHeading elementType="h1">Deadlines</TextHeading>
    <div className="detail-section reader-editor">
      <label>Conference search<input type="search" value={query} onChange={(e) => setQuery(e.target.value)} /></label>
      <label>Field<select value={category} onChange={(e) => setCategory(e.target.value)}>
        <option value="">All fields</option>
        {Object.entries(CATEGORIES).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
      </select></label>
      <label>Deadline type<select value={kind} onChange={(e) => setKind(e.target.value)}>
        <option value="">All deadlines</option><option value="abstract">Abstract</option><option value="submission">Submission</option>
      </select></label>
      <label>Date range<select value={window} onChange={(e) => setWindow(e.target.value)}>
        <option value="upcoming">Upcoming</option><option value="past">Past</option>
      </select></label>
      {!!selected.size && <Button size="small" isDisabled={busy} onPress={() => void write()}>
        Export calendar ({selected.size})
      </Button>}
    </div>
    {data?.last_updated && <TextSmall className="muted">Last updated {new Date(data.last_updated).toLocaleDateString()}</TextSmall>}
    {data?.stale && <TextSmall role="status">{data.last_updated ? "Using cached deadlines." : "The calendar feed is temporarily unavailable."}</TextSmall>}
    {error && <TextSmall role="alert" className="danger">{error}</TextSmall>}
    {status && <TextSmall role="status">{status}</TextSmall>}
    {data?.items.length === 0 && <TextSmall className="muted">
      {data.last_updated ? "No deadlines match these filters." : "Deadlines appear after the agent’s next calendar check."}
    </TextSmall>}
    {data?.items.map((item) => <article key={item.id} className="detail-section reader-editor">
      <label className="reader-check">
        <input type="checkbox" disabled={!item.due_at} checked={selected.has(item.id)} aria-label={`Select ${item.name}`}
          onChange={(e) => setSelected((previous) => {
            const next = new Set(previous);
            if (e.target.checked) next.add(item.id);
            else next.delete(item.id);
            return next;
          })} />
        <strong>{item.name}</strong>
      </label>
      <TextSmall>{dateLabel(item)}{item.timezone && !item.all_day ? ` · Source time zone: ${item.timezone}` : ""}</TextSmall>
      {item.url && <Button size="small" variant="subtle" onPress={async () => {
        const result = await (await api()).open_conference(item.id);
        if (!result.ok) setError(result.error);
      }}>Conference website</Button>}
    </article>)}
  </div>;
}
