// Paper card (depth plan F6-F10) for a story that is an arXiv paper.
// Every AI-written line shows the passage of the abstract that backs it (checked in code, not by
// the model); a field the abstract does not support is shown as "not stated". Links come from the
// paper APIs, never from the AI. The abstract is one click away.
import { IconExternalLink } from "icons";
import { Button, Text, TextSmall, TextSmallStrong } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { Neighbor, PaperCardView, PaperNeighbors } from "../types";

const LABELS: [keyof NonNullable<PaperCardView["card"]>["fields"], string][] = [
  ["problem", "Problem"],
  ["method", "Method"],
  ["data", "Data and experiments"],
  ["results", "Results"],
  ["limitations", "Limitations"],
];

function Quote({ children }: { children: string }) {
  return (
    <details className="paper-quote">
      <summary>
        <TextSmall className="muted">From the abstract</TextSmall>
      </summary>
      <blockquote>
        <TextSmall>“{children}”</TextSmall>
      </blockquote>
    </details>
  );
}

function Related({ title, items }: { title: string; items: Neighbor[] }) {
  if (items.length === 0) return null;
  return (
    <details>
      <summary>
        <TextSmallStrong>
          {title} ({items.length})
        </TextSmallStrong>
      </summary>
      <ul>
        {items.slice(0, 8).map((n) => (
          <li key={n.arxiv_id}>
            <TextSmall>
              {n.title}
              {n.year ? ` (${n.year})` : ""}
              {n.influential ? " · influential" : ""}
            </TextSmall>
          </li>
        ))}
      </ul>
    </details>
  );
}

export function PaperCard({ storyId }: { storyId: number }) {
  const [p, setP] = useState<PaperCardView | null>(null);
  const [answer, setAnswer] = useState<number | null>(null);
  const [nb, setNb] = useState<PaperNeighbors | null>(null);

  useEffect(() => {
    let alive = true;
    void (async () => {
      const view = await (await api()).paper_card(storyId);
      if (alive) setP(view);
      const n = view ? await (await api()).paper_neighbors(storyId) : null;
      if (alive) setNb(n);
    })();
    return () => {
      alive = false;
    };
  }, [storyId]);

  if (!p) return null;
  const open = (url: string) => void api().then((a) => a.open_paper_link(storyId, url));
  const links = [
    p.code_url && { name: "Code", url: p.code_url },
    ...p.models.slice(0, 3).map((m) => ({ name: `Model: ${m.name}`, url: m.url })),
    ...p.datasets.slice(0, 2).map((d) => ({ name: `Data: ${d.name}`, url: d.url })),
    { name: "PDF", url: p.pdf_url },
  ].filter((l): l is { name: string; url: string } => Boolean(l));
  const facts = [
    p.authors.slice(0, 3).join(", ") + (p.authors.length > 3 ? " et al." : ""),
    [p.venue, p.year].filter(Boolean).join(" "),
    p.citations != null ? `${p.citations} citations${p.influential ? ` (${p.influential} influential)` : ""}` : "",
  ].filter(Boolean);

  return (
    <section className="paper-card" aria-label="Paper details">
      <TextSmallStrong elementType="h2" className="section-label">
        About this paper
      </TextSmallStrong>
      {facts.length > 0 && <TextSmall className="muted">{facts.join(" · ")}</TextSmall>}
      {p.tldr && (
        <Text>
          {p.tldr} <TextSmall className="muted">(TLDR by Semantic Scholar)</TextSmall>
        </Text>
      )}

      {p.prerequisites.length > 0 && (
        <div className="paper-prereq">
          <TextSmallStrong elementType="p">Know these first</TextSmallStrong>
          <ul>
            {p.prerequisites.map((t) => (
              <li key={t.id}>
                <TextSmall>
                  <strong>{t.term}</strong>
                  {t.expansion ? ` (${t.expansion})` : ""} — {t.meaning}
                </TextSmall>
              </li>
            ))}
          </ul>
        </div>
      )}

      {p.card ? (
        <>
          <TextSmall className="muted">
            Written by AI from the abstract. Each line shows the passage that backs it.
          </TextSmall>
          <dl className="paper-fields">
            {LABELS.map(([key, label]) => {
              const f = p.card!.fields[key];
              return (
                <div key={key}>
                  <dt>
                    <TextSmallStrong>{label}</TextSmallStrong>
                  </dt>
                  <dd>
                    {f ? (
                      <>
                        <Text>{f.text}</Text>
                        <Quote>{f.quote}</Quote>
                      </>
                    ) : (
                      <TextSmall className="muted">Not stated in the abstract.</TextSmall>
                    )}
                  </dd>
                </div>
              );
            })}
          </dl>
          {p.card.questions.length > 0 && (
            <div className="paper-questions">
              <TextSmallStrong elementType="p">Check yourself</TextSmallStrong>
              {p.card.questions.map((q, i) => (
                <div key={q.question}>
                  <Text>{q.question}</Text>
                  {answer === i ? (
                    <>
                      <TextSmall>{q.answer}</TextSmall>
                      <Quote>{q.quote}</Quote>
                    </>
                  ) : (
                    <Button size="small" variant="neutral" onPress={() => setAnswer(i)}>
                      Show the answer
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}
        </>
      ) : (
        <TextSmall className="muted">The structured summary appears after the next check (it needs an AI key).</TextSmall>
      )}

      {p.abstract && (
        <details className="paper-abstract">
          <summary>
            <TextSmallStrong>Show the abstract</TextSmallStrong>
          </summary>
          <Text>{p.abstract}</Text>
        </details>
      )}

      {nb && nb.authors.length > 0 && (
        <div className="detail-actions">
          {nb.authors.slice(0, 4).map((a) => (
            <Button
              key={a.id}
              size="small"
              variant="neutral"
              aria-pressed={a.followed}
              onPress={() =>
                void (async () => {
                  const next = !a.followed;
                  await (await api()).set_author_followed(a.id, a.name, next);
                  setNb({ ...nb, authors: nb.authors.map((x) => (x.id === a.id ? { ...x, followed: next } : x)) });
                })()
              }
            >
              {a.followed ? `Following ${a.name}` : `Follow ${a.name}`}
            </Button>
          ))}
        </div>
      )}

      {nb && (nb.earlier.length > 0 || nb.later.length > 0) && (
        <div className="paper-neighbors">
          <Related title="Earlier work" items={nb.earlier} />
          <Related title="Later work" items={nb.later} />
        </div>
      )}

      <div className="detail-actions">
        {links.map((l) => (
          <Button key={l.url} size="small" variant="neutral" onPress={() => open(l.url)}>
            {l.name}
            <IconExternalLink />
          </Button>
        ))}
      </div>
    </section>
  );
}
