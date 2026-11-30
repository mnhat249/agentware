import { Button, TextHeading, TextSmall } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { Takeaway } from "../types/learn";

export function Takeaways({ story, suggestion = null }: { story?: number; suggestion?: string | null }) {
  const [items, setItems] = useState<Takeaway[] | null>(null);
  const [paperSuggestion, setPaperSuggestion] = useState<string | null>(null);
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const [text, setText] = useState("");
  const [cue, setCue] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const refresh = async () => {
    const result = await (await api()).list_takeaways(story ?? null);
    if (result.ok) {
      setItems(result.items);
      setPaperSuggestion(result.suggestion ?? null);
    }
    else setError(result.error);
  };
  useEffect(() => { void refresh(); }, [story]);

  const edit = (item?: Takeaway) => {
    setEditing(item?.id ?? "new");
    setText(item?.text ?? "");
    setCue(item?.cue ?? "");
    setError("");
  };
  const save = async () => {
    if (editing === null) return;
    setBusy(true);
    setError("");
    try {
      const origin = story ?? items?.find((item) => item.id === editing)?.story_id ?? null;
      const result = await (await api()).save_takeaway(origin, editing === "new" ? null : editing, text, cue);
      if (result.ok) {
        setEditing(null);
        if (story !== undefined) setItems(result.items);
        else void refresh();
      } else setError(result.error);
    } catch {
      setError("Couldn't save the takeaway.");
    } finally {
      setBusy(false);
    }
  };
  const remove = async (id: number) => {
    if (!window.confirm("Delete this takeaway and its review card?")) return;
    const result = await (await api()).delete_takeaway(id);
    if (result.ok) {
      if (editing === id) setEditing(null);
      void refresh();
    } else setError(result.error);
  };

  return <section className="detail-section reader-editor" aria-label="Takeaways">
    <TextHeading elementType="h2">Takeaways</TextHeading>
    {items === null && !error && <TextSmall className="muted">Loading takeaways…</TextSmall>}
    {items?.length === 0 && <TextSmall className="muted">No takeaways yet.</TextSmall>}
    {items?.map((item) => <div className="reader-editor" key={item.id}>
      {story === undefined && item.story_title && <strong>{item.story_title}</strong>}
      <TextSmall className="reader-prewrap">{item.text}</TextSmall>
      <div className="detail-actions">
        <Button size="small" variant="subtle" onPress={() => edit(item)}>Edit takeaway</Button>
        <Button size="small" variant="subtle" onPress={() => void remove(item.id)}>Delete takeaway</Button>
      </div>
    </div>)}
    {story !== undefined && editing === null && (items?.length ?? 0) < 3
      && <Button size="small" variant="neutral" onPress={() => edit()}>Add takeaway</Button>}
    {editing !== null && <form className="reader-editor" onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <label>What did you take away?
        <textarea rows={3} maxLength={600} required value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      <label>Review question (optional)
        <input maxLength={160} value={cue} onChange={(e) => setCue(e.target.value)} />
      </label>
      <div className="detail-actions">
        {(paperSuggestion || suggestion) && editing === "new" && <Button size="small" type="button" variant="subtle"
          onPress={() => setText((paperSuggestion || suggestion || "").slice(0, 600))}>
          {paperSuggestion ? "Use a paper-card suggestion" : "Use a summary suggestion"}
        </Button>}
        <Button size="small" type="submit" isDisabled={busy || !text.trim()}>Save takeaway</Button>
        <Button size="small" type="button" variant="subtle" onPress={() => setEditing(null)}>Cancel</Button>
      </div>
    </form>}
    {error && <TextSmall role="alert" className="danger">{error}</TextSmall>}
  </section>;
}
