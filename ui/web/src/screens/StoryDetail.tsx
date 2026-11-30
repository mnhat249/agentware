// Story detail (UC-003): summary, glossary terms in the text, every source link, actions.
import { IconArrowLeft, IconBookmark, IconExternalLink } from "icons";
import { Button, Tag, Text, TextHeading, TextSmall, TextSmallStrong } from "primitives";
import { Fragment, useEffect, useState, type ReactNode } from "react";
import { ageLabel, api } from "../api";
import { summaryLine } from "../components/StoryCard";
import type { StoryDetail as Detail } from "../types";

/** The intro with each glossary term as an underlined button that opens the term. */
function withTerms(text: string, detail: Detail, onOpenTerm: (id: number) => void): ReactNode {
  if (detail.card.summary_status !== "done" || !detail.intro_terms.length) return text;
  const parts: ReactNode[] = [];
  let at = 0;
  for (const span of detail.intro_terms) {
    if (span.start < at) continue; // overlapping match: keep the first
    parts.push(<Fragment key={`t${at}`}>{text.slice(at, span.start)}</Fragment>);
    parts.push(
      <button
        key={`s${span.start}`}
        className="term-link"
        aria-label={`${span.text}: open in the glossary`}
        onClick={() => onOpenTerm(span.term_id)}
      >
        {text.slice(span.start, span.end)}
      </button>,
    );
    at = span.end;
  }
  parts.push(<Fragment key="end">{text.slice(at)}</Fragment>);
  return parts;
}

export function StoryDetail({
  id,
  onBack,
  onOpenTerm,
  showBack = true,
}: {
  id: number;
  onBack: () => void;
  onOpenTerm: (termId: number) => void;
  showBack?: boolean;
}) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setDetail(null);
    void api().then((a) => a.open_story(id).then(setDetail));
  }, [id]);

  if (!detail) return <TextSmall className="muted">Loading…</TextSmall>;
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
  const original = detail.links[0];

  return (
    <div className="detail">
      {showBack && (
        <div className="detail-nav">
          <Button variant="subtle" size="small" onPress={onBack}>
            <IconArrowLeft />
            Back
          </Button>
        </div>
      )}
      <div className="detail-tags">
        {card.label === "hot" && <Tag scheme="danger" variant="secondary">Hot</Tag>}
        {card.label === "notable" && <Tag scheme="brand" variant="secondary">Notable</Tag>}
        {card.fields.map((f) => (
          <Tag key={f} scheme="neutral" variant="secondary">
            {f}
          </Tag>
        ))}
        {card.topics.map((t) => (
          <Tag key={t} scheme="neutral" variant="secondary">
            {t}
          </Tag>
        ))}
      </div>
      <TextHeading>{card.title}</TextHeading>
      {card.title !== card.original_title && (
        <TextSmall className="muted">Original title: {card.original_title}</TextSmall>
      )}
      <TextSmall className="muted">
        Seen in {card.n_sources} {card.n_sources === 1 ? "source" : "sources"} · {ageLabel(card.age_hours)}
        {detail.model ? ` · summary by ${detail.model}` : ""}
      </TextSmall>

      <section className="detail-section reading">
        <Text>{withTerms(summaryLine(card), detail, onOpenTerm)}</Text>
        {detail.whats_new && (
          <>
            <TextSmallStrong elementType="p">What's new</TextSmallStrong>
            <Text>{detail.whats_new}</Text>
          </>
        )}
        {detail.what_for && (
          <>
            <TextSmallStrong elementType="p">What it's for</TextSmallStrong>
            <Text>{detail.what_for}</Text>
          </>
        )}
        {card.summary_status !== "done" && detail.feed_text && (
          <>
            <TextSmallStrong elementType="p">From the source</TextSmallStrong>
            <Text>{detail.feed_text}</Text>
          </>
        )}
      </section>

      <div className="detail-actions">
        {original && (
          <Button size="small" onPress={() => void open(original.url)}>
            Open original
            <IconExternalLink />
          </Button>
        )}
        <Button variant="neutral" size="small" aria-pressed={card.saved} onPress={() => void toggleSaved()}>
          <IconBookmark />
          {card.saved ? "Saved" : "Save"}
        </Button>
        <Button variant="subtle" size="small" onPress={() => void markUnread()}>
          Mark unread
        </Button>
      </div>

      <section className="detail-section">
        <TextSmallStrong elementType="p">Seen in</TextSmallStrong>
        {detail.links.map((link) => (
          <Button
            key={link.url}
            variant="subtle"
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
    </div>
  );
}
