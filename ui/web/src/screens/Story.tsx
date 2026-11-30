// Story (UC-R3): what's new, why it matters, AI terms explained in place, every source.
import { IconArrowLeft, IconBookmark, IconExternalLink } from "icons";
import { Button, Text, TextHeading, TextSmall, TextSmallStrong } from "primitives";
import { Fragment, useEffect, useState, type ReactNode } from "react";
import { api } from "../api";
import { PaperCard } from "../components/PaperCard";
import { StoryActions } from "../components/StoryActions";
import { WhyLine } from "../components/WhyLine";
import { TermPopover } from "../components/TermPopover";
import { age, sourcesLabel, topicName } from "../copy";
import type { StoryDetail } from "../types";

function withTerms(text: string, d: StoryDetail, onMore: (id: number) => void): ReactNode {
  if (!d.intro_terms.length) return text;
  const parts: ReactNode[] = [];
  let at = 0;
  for (const span of d.intro_terms) {
    if (span.start < at) continue;
    parts.push(<Fragment key={`t${at}`}>{text.slice(at, span.start)}</Fragment>);
    parts.push(<TermPopover key={`s${span.start}`} termId={span.term_id} text={text.slice(span.start, span.end)} onMore={onMore} />);
    at = span.end;
  }
  parts.push(<Fragment key="end">{text.slice(at)}</Fragment>);
  return parts;
}

export function Story({
  id,
  backLabel,
  showBack = true,
  onBack,
  onMoreAboutTerm,
}: {
  id: number;
  backLabel: string;
  showBack?: boolean;
  onBack: () => void;
  onMoreAboutTerm: (termId: number) => void;
}) {
  const [d, setD] = useState<StoryDetail | null>(null);
  const [summaries, setSummaries] = useState<"on" | "off">("on");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setD(null);
    void api().then(async (a) => {
      setD(await a.open_story(id));
      setSummaries(await a.summaries());
    });
  }, [id]);

  if (!d) return <TextSmall className="muted">Loading the story…</TextSmall>;
  const { card } = d;
  const done = card.summary_status === "done";
  const topicNames = [...card.fields, ...card.topics];

  const open = async (url: string) => {
    const res = await (await api()).open_link(id, url);
    setError(res.ok ? null : "Couldn't open the link.");
  };
  const toggleSaved = async () => {
    const saved = await (await api()).toggle_saved(id);
    setD({ ...d, card: { ...card, saved } });
  };

  return (
    <article className="detail">
      {showBack && (
        <div className="detail-nav">
          <Button variant="subtle" size="small" onPress={onBack}>
            <IconArrowLeft />
            {backLabel}
          </Button>
        </div>
      )}
      <TextSmall className="muted">
        {[topicName(topicNames[0]), `Seen in ${sourcesLabel(card.n_sources)}`, age(card.age_hours)].filter(Boolean).join(" · ")}
      </TextSmall>
      <TextHeading elementType="h1">{card.title}</TextHeading>
      {card.title !== card.original_title && (
        <TextSmall className="muted">Original title: {card.original_title}</TextSmall>
      )}

      <section className="reading">
        {done ? (
          <>
            {card.intro && <Text>{withTerms(card.intro, d, onMoreAboutTerm)}</Text>}
            {d.whats_new && (
              <>
                <TextSmallStrong elementType="h2" className="section-label">
                  What's new
                </TextSmallStrong>
                <Text>{d.whats_new}</Text>
              </>
            )}
            {d.what_for && (
              <>
                <TextSmallStrong elementType="h2" className="section-label">
                  Why it matters
                </TextSmallStrong>
                <Text>{d.what_for}</Text>
              </>
            )}
          </>
        ) : (
          <>
            <TextSmallStrong elementType="h2" className="section-label">
              From the source
            </TextSmallStrong>
            <Text>{d.feed_text || "The source didn't include a description."}</Text>
            <TextSmall className="muted" elementType="p">
              {summaries === "on" ? "Summary coming with the next check." : "Summaries are off."}
            </TextSmall>
          </>
        )}
      </section>

      <PaperCard storyId={card.id} />
      <WhyLine storyId={card.id} />

      <div className="detail-actions">
        {d.links[0] && (
          <Button size="small" onPress={() => void open(d.links[0].url)}>
            Open original
            <IconExternalLink />
          </Button>
        )}
        <Button variant="neutral" size="small" aria-pressed={card.saved} onPress={() => void toggleSaved()}>
          <IconBookmark />
          {card.saved ? "Saved" : "Save"}
        </Button>
        <StoryActions storyId={card.id} />
      </div>

      <section className="story-list">
        <TextSmallStrong elementType="h2" className="section-label">
          Seen in
        </TextSmallStrong>
        {d.links.map((link) => (
          <Button key={link.url} variant="subtle" size="small" className="source-link" onPress={() => void open(link.url)}>
            {link.name}
            <IconExternalLink />
          </Button>
        ))}
        {error && <TextSmall className="danger">{error}</TextSmall>}
      </section>
    </article>
  );
}
