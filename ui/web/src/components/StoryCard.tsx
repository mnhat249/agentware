// Briefing card (redesign): title, one-line summary when there is one, topic · sources · age,
// Save. No labels like "Hot", no "Summary pending" line, no source ids.
import { IconBookmark } from "icons";
import { IconButton, TextSmall, TextStrong } from "primitives";
import { useState } from "react";
import { QueueEditor } from "./QueueEditor";
import { StoryActions } from "./StoryActions";
import { WhyLine } from "./WhyLine";
import { age, sourcesLabel } from "../copy";
import type { ReaderCard } from "../types";

export function StoryCard({
  card,
  top = false,
  selected = false,
  onOpen,
  onToggleSaved,
  onFeedback,
}: {
  card: ReaderCard;
  top?: boolean;
  selected?: boolean;
  onOpen: (id: number) => void;
  onToggleSaved: (id: number) => void;
  onFeedback?: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const summary = card.summary_status === "done" && card.intro ? card.intro : null;
  const meta = [card.topic, sourcesLabel(card.n_sources), age(card.age_hours)].filter(Boolean).join(" · ");
  return (
    <article
      className={`story-card${top ? " is-top" : ""}${card.read ? " is-read" : ""}${selected ? " is-selected" : ""}`}
      aria-current={selected || undefined}
    >
      <div className="story-card-main">
        <button className="story-card-open" onClick={() => onOpen(card.id)}>
          <TextStrong className="story-card-title">{card.title}</TextStrong>
        </button>
        {summary && (
          <TextSmall className="story-card-summary" lineClamp={top ? 3 : 2}>
            {summary}
          </TextSmall>
        )}
        <TextSmall className="muted">
          {meta}
          {card.read ? " · read" : ""}
        </TextSmall>
        {card.important && <TextSmall><strong>Important</strong> · {card.important}</TextSmall>}
        {card.why && <WhyLine storyId={card.id} value={card.why} />}
        {card.profile_id !== undefined && <StoryActions key={card.profile_id} storyId={card.id}
          profile={card.profile_id} vote={card.feedback} onChange={onFeedback} />}
        {editing && <QueueEditor story={card.id} onDone={() => { setEditing(false); onToggleSaved(card.id); }}
          onCancel={() => setEditing(false)} />}
      </div>
      <IconButton
        variant="subtle"
        size="small"
        aria-label={card.saved ? "Edit saved story" : "Save this story"}
        aria-pressed={card.saved}
        className={card.saved ? "is-saved" : undefined}
        onPress={() => setEditing((open) => !open)}
      >
        <IconBookmark />
      </IconButton>
    </article>
  );
}
