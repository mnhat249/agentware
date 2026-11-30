// Briefing card (redesign): title, one-line summary when there is one, topic · sources · age,
// Save. No labels like "Hot", no "Summary pending" line, no source ids.
import { IconBookmark } from "icons";
import { IconButton, TextSmall, TextStrong } from "primitives";
import { age, sourcesLabel } from "../copy";
import type { ReaderCard } from "../types";

export function StoryCard({
  card,
  top = false,
  selected = false,
  onOpen,
  onToggleSaved,
}: {
  card: ReaderCard;
  top?: boolean;
  selected?: boolean;
  onOpen: (id: number) => void;
  onToggleSaved: (id: number) => void;
}) {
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
      </div>
      <IconButton
        variant="subtle"
        size="small"
        aria-label={card.saved ? "Remove from Saved" : "Save this story"}
        aria-pressed={card.saved}
        className={card.saved ? "is-saved" : undefined}
        onPress={() => onToggleSaved(card.id)}
      >
        <IconBookmark />
      </IconButton>
    </article>
  );
}
