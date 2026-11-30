// Figma: component "Story Card" (node 2:668) — SDS Tags + SDS Icon Button + SDS tokens.
import { IconBookmark } from "icons";
import { IconButton, Tag, TextSmall, TextStrong } from "primitives";
import { ageLabel } from "../api";
import type { StoryCard as Card } from "../types";

const LABELS: Record<string, { text: string; scheme: "danger" | "brand" }> = {
  hot: { text: "Hot", scheme: "danger" },
  notable: { text: "Notable", scheme: "brand" },
};

export function summaryLine(card: Card): string {
  if (card.summary_status === "done" && card.intro) return card.intro;
  if (card.summary_status === "failed") return "Summary failed; the source text is shown instead.";
  return `Summary pending: ${card.pending_reason ?? "waiting for the next run"}`;
}

export function StoryCard({
  card,
  selected = false,
  onOpen,
  onToggleSaved,
}: {
  card: Card;
  selected?: boolean;
  onOpen: (id: number) => void;
  onToggleSaved: (id: number) => void;
}) {
  const label = LABELS[card.label];
  const meta = [
    `Seen in ${card.n_sources} ${card.n_sources === 1 ? "source" : "sources"}`,
    ageLabel(card.age_hours),
    card.sources.slice(0, 2).join(", "),
  ].filter(Boolean);
  return (
    <article
      className={`story-card${card.read ? " is-read" : ""}${selected ? " is-selected" : ""}`}
      aria-label={card.title}
      aria-current={selected || undefined}
    >
      <div className="story-card-top">
        {label && (
          <Tag scheme={label.scheme} variant="secondary">
            {label.text}
          </Tag>
        )}
        <span className="spacer" />
        <IconButton
          variant="subtle"
          size="small"
          aria-label={card.saved ? "Remove from saved" : "Save story"}
          aria-pressed={card.saved}
          className={card.saved ? "is-saved" : undefined}
          onPress={() => onToggleSaved(card.id)}
        >
          <IconBookmark />
        </IconButton>
      </div>
      <button className="story-card-open" onClick={() => onOpen(card.id)}>
        <TextStrong>{card.title}</TextStrong>
      </button>
      <TextSmall className="story-card-summary" lineClamp={3}>
        {summaryLine(card)}
      </TextSmall>
      <div className="story-card-meta">
        {card.fields.slice(0, 2).map((f) => (
          <Tag key={f} scheme="neutral" variant="secondary">
            {f}
          </Tag>
        ))}
        <TextSmall className="muted">{meta.join(" · ")}</TextSmall>
      </div>
    </article>
  );
}
