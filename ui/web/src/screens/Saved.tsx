// Saved (UC-R4): stories kept beyond the 7-day window.
import { Button, Notification, Text, TextHeading, TextSmall } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import { StoryCard } from "../components/StoryCard";
import type { ReaderCard } from "../types";

export function Saved({ onOpen, selectedId }: { onOpen: (id: number) => void; selectedId?: number }) {
  const [cards, setCards] = useState<ReaderCard[] | null>(null);
  const load = async () => setCards(await (await api()).saved());
  useEffect(() => {
    void load();
  }, []);
  const [removed, setRemoved] = useState<number | null>(null);
  const toggle = async (id: number) => {
    const saved = await (await api()).toggle_saved(id);
    setRemoved(saved ? null : id);
    void load();
  };

  return (
    <div className="today">
      <TextHeading elementType="h1">Saved</TextHeading>
      {removed !== null && (
        <Notification>
          <TextSmall elementType="p">Removed from Saved.</TextSmall>
          <Button size="small" variant="neutral" onPress={() => void toggle(removed)}>
            Undo
          </Button>
        </Notification>
      )}
      {cards === null && <TextSmall className="muted">Loading…</TextSmall>}
      {cards?.length === 0 && (
        <div className="empty">
          <Text>Stories you save appear here.</Text>
          <TextSmall className="muted" elementType="p">
            Use the bookmark on any story.
          </TextSmall>
        </div>
      )}
      <div className="story-list">
        {cards?.map((c) => (
          <StoryCard key={c.id} card={c} selected={c.id === selectedId} onOpen={onOpen} onToggleSaved={toggle} />
        ))}
      </div>
    </div>
  );
}
