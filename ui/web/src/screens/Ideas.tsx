import { Button, TextHeading, TextSmall } from "primitives";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { Idea } from "../types/learn";

type Link = Idea["links"][number];

function IdeaEditor({ idea, story, onDone, onCancel, onOpen }: {
  idea?: Idea;
  story?: number;
  onDone: () => void;
  onCancel: () => void;
  onOpen: (id: number) => void;
}) {
  const [title, setTitle] = useState(idea?.title ?? "");
  const [body, setBody] = useState(idea?.text ?? "");
  const [links, setLinks] = useState<Link[]>(() => {
    const current = idea?.links ?? [];
    if (story === undefined || current.some((link) => link.story_key === story)) return current;
    return [...current, { story_key: story, story_id: story, title: "Current story", url: null }];
  });
  const [options, setOptions] = useState<Link[]>([]);
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    void api().then(async (a) => {
      const filter = { read: "all" as const, source: null, topic: null, field: null };
      const first = await a.list_stories(filter, 1);
      const rest = await Promise.all(
        Array.from({ length: Math.min(first.pages, 8) - 1 }, (_, i) => a.list_stories(filter, i + 2)),
      );
      const cards = [...first.items, ...rest.flatMap((page) => page.items)];
      if (!live) return;
      const data = cards.map((card) => ({ story_key: card.id, story_id: card.id, title: card.title, url: null }));
      setOptions(data);
      if (story !== undefined) {
        const linked = data.find((card) => card.story_key === story);
        if (linked) setLinks((current) => current.map((link) => link.story_key === story ? linked : link));
      }
    }).catch(() => { if (live) setError("Couldn't load stories to link."); });
    return () => { live = false; };
  }, [idea, story]);

  const save = async () => {
    setBusy(true);
    setError("");
    try {
      const result = await (await api()).save_idea(idea?.id ?? null, title, body, links.map((l) => l.story_key));
      if (result.ok) onDone();
      else setError(result.error);
    } catch {
      setError("Couldn't save the idea. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return <form className="detail-section reader-editor" onSubmit={(e) => { e.preventDefault(); void save(); }}>
    <TextHeading elementType="h2">{idea ? "Edit idea" : "New idea"}</TextHeading>
    <label>Idea title<input value={title} maxLength={120} required onChange={(e) => setTitle(e.target.value)} /></label>
    <label>Idea notes<textarea value={body} rows={5} maxLength={20000} onChange={(e) => setBody(e.target.value)} /></label>
    <strong>Linked stories</strong>
    {!links.length && <TextSmall className="muted">You can save an idea without links.</TextSmall>}
    {links.map((link) => <div key={link.story_key} className="detail-actions">
      {link.story_id === null ? <TextSmall>{link.title}</TextSmall>
        : <button type="button" className="story-card-open" onClick={() => onOpen(link.story_id!)}>{link.title}</button>}
      <Button size="small" type="button" variant="subtle" aria-label={`Unlink ${link.title}`}
        onPress={() => setLinks((current) => current.filter((l) => l.story_key !== link.story_key))}>Unlink</Button>
    </div>)}
    <label>Find a story to link<input value={query} onChange={(e) => setQuery(e.target.value)} /></label>
    {query.trim() && <ul className="reader-list">
      {options.filter((option) => option.title.toLocaleLowerCase().includes(query.toLocaleLowerCase())
          && !links.some((l) => l.story_key === option.story_key)).slice(0, 10).map((option) => <li key={option.story_key}>
        <Button type="button" size="small" variant="subtle" onPress={() => {
          setLinks((current) => [...current, option]);
          setQuery("");
        }}>{option.title}</Button>
      </li>)}
    </ul>}
    {error && <TextSmall role="alert" className="danger">{error}</TextSmall>}
    <div className="detail-actions">
      <Button size="small" type="submit" isDisabled={!title.trim() || busy}>Save idea</Button>
      <Button size="small" type="button" variant="subtle" onPress={onCancel}>Cancel</Button>
    </div>
  </form>;
}

export function Ideas({ story, onOpen }: { story?: number; onOpen: (id: number) => void }) {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<Idea[] | null>(null);
  const [next, setNext] = useState<number | null>(null);
  const [editing, setEditing] = useState<Idea | "new" | null>(story === undefined ? null : "new");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [revision, setRevision] = useState(0);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [exporting, setExporting] = useState(false);
  const currentQuery = useRef(query);
  currentQuery.current = query;

  useEffect(() => {
    let live = true;
    void api().then((a) => a.list_ideas(query)).then((result) => {
      if (!live) return;
      if (result.ok) { setItems(result.ideas); setNext(result.next); }
      else setError(result.error);
    }).catch(() => { if (live) setError("Couldn't load ideas."); });
    return () => { live = false; };
  }, [query, revision]);

  const more = async () => {
    if (next === null) return;
    const current = query;
    const result = await (await api()).list_ideas(query, next);
    if (result.ok && current === currentQuery.current) {
      setItems((list) => [...(list ?? []), ...result.ideas]);
      setNext(result.next);
    }
  };
  const remove = async (id: number) => {
    if (!window.confirm("Delete this idea from Agentware?")) return;
    const result = await (await api()).delete_idea(id);
    if (result.ok) {
      setSelected((previous) => new Set([...previous].filter((item) => item !== id)));
      setRevision((value) => value + 1);
    } else setError(result.error);
  };
  const exportIdeas = async () => {
    setExporting(true);
    setError("");
    setStatus("");
    try {
      const result = await (await api()).export_ideas([...selected]);
      if (!result.ok) setError(result.error);
      else if (!result.cancelled) {
        setStatus(`Exported ${result.files.length} ${result.files.length === 1 ? "idea" : "ideas"}.`);
        if (result.failures.length) setError(result.failures.map((f) => f.error).join(" "));
      }
    } catch {
      setError("Couldn't export the selected ideas.");
    } finally {
      setExporting(false);
    }
  };

  return <div className="today">
    <TextHeading elementType="h1">Ideas</TextHeading>
    {editing && <IdeaEditor key={editing === "new" ? "new" : editing.id} story={story}
      idea={editing === "new" ? undefined : editing} onOpen={onOpen}
      onCancel={() => setEditing(null)} onDone={() => { setEditing(null); setRevision((value) => value + 1); }} />}
    <div className="detail-actions">
      {!editing && <Button size="small" onPress={() => setEditing("new")}>New idea</Button>}
      {!!selected.size && <Button size="small" variant="neutral" isDisabled={exporting}
        onPress={() => void exportIdeas()}>Export to Obsidian ({selected.size})</Button>}
    </div>
    <div className="reader-editor"><label>Search ideas
      <input type="search" value={query} maxLength={200} onChange={(e) => setQuery(e.target.value)} />
    </label></div>
    {error && <TextSmall role="alert" className="danger">{error}</TextSmall>}
    {status && <TextSmall role="status">{status}</TextSmall>}
    {items?.length === 0 && <TextSmall className="muted">{query ? "No matching ideas." : "No ideas yet."}</TextSmall>}
    {items?.map((idea) => <article key={idea.id} className="detail-section reader-editor">
      <label className="reader-check">
        <input type="checkbox" aria-label={`Select ${idea.title} for export`} checked={selected.has(idea.id)}
          onChange={(e) => setSelected((previous) => {
            const next = new Set(previous);
            if (e.target.checked) next.add(idea.id);
            else next.delete(idea.id);
            return next;
          })} />
        <strong>{idea.title}</strong>
      </label>
      {idea.text && <TextSmall className="reader-prewrap">{idea.text}</TextSmall>}
      {idea.links.map((link) => link.story_id === null ? <TextSmall key={link.story_key}>{link.title}</TextSmall>
        : <button type="button" key={link.story_key} className="story-card-open"
            onClick={() => onOpen(link.story_id!)}>{link.title}</button>)}
      <div className="detail-actions">
        <Button size="small" variant="neutral" onPress={() => setEditing(idea)}>Edit idea</Button>
        <Button size="small" variant="subtle" onPress={() => void remove(idea.id)}>Delete idea</Button>
      </div>
    </article>)}
    {next !== null && <Button size="small" variant="neutral" onPress={() => void more()}>Show more</Button>}
  </div>;
}
