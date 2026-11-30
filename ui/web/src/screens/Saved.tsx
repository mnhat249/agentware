// Saved (UC-R4): stories kept beyond the 7-day window.
import { Button, Text, TextHeading, TextSmall } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import { BUCKETS, QueueEditor } from "../components/QueueEditor";
import type { QueueItem } from "../types/learn";

export function Saved({ onOpen, selectedId, refreshKey = 0 }: {
  onOpen: (id: number) => void;
  selectedId?: number;
  refreshKey?: number;
}) {
  const [cards, setCards] = useState<(QueueItem & { title: string })[] | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [removed, setRemoved] = useState<QueueItem | null>(null);
  const [error, setError] = useState("");
  const load = async () => {
    const result = await (await api()).get_queue();
    if (result.ok) setCards(result.items);
    else setError(result.error);
  };
  useEffect(() => {
    void load();
  }, [refreshKey]);
  const undo = async (item: QueueItem) => {
    const a = await api();
    const result = await a.undo_queue_remove(item.story_id, item.bucket, item.why, item.added_at);
    if (result.ok) {
      setRemoved(null);
      void load();
    } else setError(result.error);
  };

  return (
    <div className="today">
      <TextHeading elementType="h1">Saved</TextHeading>
      {error && <TextSmall role="alert" className="danger">{error}</TextSmall>}
      {removed && <div className="detail-actions" role="status">
        <TextSmall>Removed from Saved.</TextSmall>
        <Button size="small" variant="neutral" onPress={() => void undo(removed)}>Undo</Button>
      </div>}
      {cards === null && <TextSmall className="muted">Loading…</TextSmall>}
      {cards?.length === 0 && (
        <div className="empty">
          <Text>Stories you save appear here.</Text>
          <TextSmall className="muted" elementType="p">
            Use the bookmark on any story.
          </TextSmall>
        </div>
      )}
      {cards && [...Object.entries(BUCKETS), ["expired", "Recently expired"]].map(([bucket, title]) => {
        const group = cards.filter((card) => bucket === "expired" ? card.expired : !card.expired && card.bucket === bucket);
        if (!group.length && (bucket === "expired" || !cards.length)) return null;
        return <section key={bucket} className="story-list" aria-label={title}>
          <TextHeading elementType="h2">{title}</TextHeading>
          {!group.length && <TextSmall className="muted">No stories in this group.</TextSmall>}
          {group.map((card) => <article key={card.story_id}
            className={`reader-editor story-card${selectedId === card.story_id ? " is-selected" : ""}`}>
            <button className="story-card-open" onClick={() => onOpen(card.story_id)}>{card.title}</button>
            {card.why && <TextSmall className="muted">{card.why}</TextSmall>}
            {editing === card.story_id
              ? <QueueEditor story={card.story_id} item={card} onCancel={() => setEditing(null)}
                  onDone={(item) => { if (!item) setRemoved(card); setEditing(null); void load(); }} />
              : <Button size="small" variant="neutral" onPress={() => setEditing(card.story_id)}>
                {card.expired ? "Restore" : "Change priority"}
              </Button>}
          </article>)}
        </section>;
      })}
    </div>
  );
}
