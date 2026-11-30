import { IconArrowLeft, IconBookmark, IconExternalLink } from "icons";
import { Button, Tag, Text, TextHeading, TextSmall, TextSmallStrong } from "primitives";
import { useEffect, useState } from "react";
import { ageLabel, api } from "../api";
import { summaryLine } from "../components/StoryCard";
import type { StoryDetail as Detail } from "../types";

export function StoryDetail({ id, onBack }: { id: number; onBack: () => void }) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void api().then((a) => a.open_story(id).then(setDetail));
  }, [id]);

  if (!detail) return null;
  const { card } = detail;

  const toggleSaved = async () => {
    const saved = await (await api()).toggle_saved(id);
    setDetail({ ...detail, card: { ...card, saved } });
  };
  const markUnread = async () => {
    await (await api()).mark_unread(id);
    onBack();
  };
  const open = async (url: string) => {
    const res = await (await api()).open_link(id, url);
    setError(res.ok ? null : (res.error ?? "Could not open the link."));
  };

  return (
    <div className="detail">
      <div className="detail-nav">
        <Button variant="subtle" size="small" onPress={onBack}>
          <IconArrowLeft />
          Back
        </Button>
      </div>
      <div className="detail-tags">
        {card.label === "hot" && <Tag scheme="danger" variant="secondary">Hot</Tag>}
        {card.label === "notable" && <Tag scheme="brand" variant="secondary">Notable</Tag>}
        {card.fields.map((f) => (
          <Tag key={f} scheme="neutral" variant="secondary">
            {f}
          </Tag>
        ))}
      </div>
      <TextHeading>{card.title}</TextHeading>
      {card.title !== card.original_title && (
        <TextSmall className="muted">Original: {card.original_title}</TextSmall>
      )}
      <TextSmall className="muted">
        Seen in {card.n_sources} {card.n_sources === 1 ? "source" : "sources"} · {ageLabel(card.age_hours)}
        {detail.model ? ` · summary by ${detail.model}` : ""}
      </TextSmall>

      <section className="detail-section">
        <Text>{summaryLine(card)}</Text>
        {detail.whats_new && (
          <>
            <TextSmallStrong>What's new</TextSmallStrong>
            <Text>{detail.whats_new}</Text>
          </>
        )}
        {detail.what_for && (
          <>
            <TextSmallStrong>What it's for</TextSmallStrong>
            <Text>{detail.what_for}</Text>
          </>
        )}
        {card.summary_status !== "done" && detail.feed_text && (
          <>
            <TextSmallStrong>From the source</TextSmallStrong>
            <Text>{detail.feed_text}</Text>
          </>
        )}
      </section>

      <section className="detail-section">
        <TextSmallStrong>Sources</TextSmallStrong>
        {detail.links.map((link) => (
          <Button
            key={link.url}
            variant="neutral"
            size="small"
            className="source-link"
            onPress={() => void open(link.url)}
          >
            {link.name}
            <IconExternalLink />
          </Button>
        ))}
        {error && <TextSmall className="danger">{error}</TextSmall>}
      </section>

      <div className="detail-actions">
        <Button variant={card.saved ? "primary" : "neutral"} size="small" onPress={() => void toggleSaved()}>
          <IconBookmark />
          {card.saved ? "Saved" : "Save"}
        </Button>
        <Button variant="subtle" size="small" onPress={() => void markUnread()}>
          Mark unread
        </Button>
      </div>
    </div>
  );
}
