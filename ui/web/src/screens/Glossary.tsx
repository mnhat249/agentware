// Glossary (UC-008) + review of auto-collected terms (UC-009), from SDS components.
import { IconCheck, IconX } from "icons";
import {
  Button,
  ButtonDanger,
  InputField,
  SelectField,
  SelectItem,
  Tab,
  TabList,
  TabPanel,
  Tabs,
  Tag,
  Text,
  TextSmall,
  TextStrong,
} from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import { BackBar } from "../components/BackBar";
import type { Term, TermDetail } from "../types";

const ANY = "__any__";

export function Glossary({
  onBack,
  onOpenStory,
  termId,
}: {
  onBack: () => void;
  onOpenStory: (id: number) => void;
  termId?: number;
}) {
  const [query, setQuery] = useState("");
  const [field, setField] = useState<string | null>(null);
  const [terms, setTerms] = useState<Term[]>([]);
  const [queue, setQueue] = useState<Term[]>([]);
  const [open, setOpen] = useState<TermDetail | null>(null);
  const [fields, setFields] = useState<string[]>([]);

  useEffect(() => {
    void api().then((a) => a.filter_options().then((o) => setFields(o.fields)));
  }, []);

  useEffect(() => {
    if (termId !== undefined) void api().then((a) => a.get_term(termId).then(setOpen));
  }, [termId]);

  useEffect(() => {
    const t = window.setTimeout(async () => {
      setTerms(await (await api()).glossary_search(query, field));
    }, 200);
    return () => window.clearTimeout(t);
  }, [query, field]);

  const loadQueue = async () => setQueue(await (await api()).review_queue());
  useEffect(() => {
    void loadQueue();
  }, []);

  const review = async (id: number, decision: "approve" | "reject") => {
    await (await api()).review_term(id, decision);
    void loadQueue();
  };

  if (open) {
    const t = open.term;
    return (
      <div className="monitor">
        <BackBar
          title={t.term}
          subtitle={t.expansion ?? undefined}
          onBack={() => (termId !== undefined ? onBack() : setOpen(null))}
        />
        <section className="detail-section">
          <Text>{t.explanation}</Text>
          <div className="detail-tags">
            {t.fields.map((f) => (
              <Tag key={f} scheme="neutral" variant="secondary">
                {f}
              </Tag>
            ))}
            <TermStatus status={t.status} />
          </div>
          {t.aliases.length > 0 && <TextSmall className="muted">Also: {t.aliases.join(", ")}</TextSmall>}
        </section>
        <section className="detail-section">
          <TextStrong>Seen in {open.stories.length} {open.stories.length === 1 ? "story" : "stories"}</TextStrong>
          {open.stories.map((s) => (
            <Button key={s.id} variant="subtle" size="small" className="source-link" onPress={() => onOpenStory(s.id)}>
              {s.title}
            </Button>
          ))}
        </section>
      </div>
    );
  }

  return (
    <div className="monitor">
      <BackBar title="Glossary" subtitle="Plain-English explanations of AI terms" onBack={onBack} />
      <Tabs defaultSelectedKey="terms">
        <TabList aria-label="Glossary views">
          <Tab id="terms">Terms</Tab>
          <Tab id="review">Review {queue.length > 0 ? `(${queue.length})` : ""}</Tab>
        </TabList>
        <TabPanel id="terms" className="stack">
          <div className="feed-filters">
            <InputField aria-label="Search terms" placeholder="Search, e.g. MoE" value={query} onChange={setQuery} />
            <SelectField
              aria-label="Field"
              placeholder="Field"
              selectedKey={field ?? ANY}
              onSelectionChange={(k) => setField(k === ANY ? null : String(k))}
            >
              <SelectItem id={ANY}>Any field</SelectItem>
              {fields.map((f) => (
                <SelectItem key={f} id={f}>
                  {f}
                </SelectItem>
              ))}
            </SelectField>
          </div>
          {terms.length === 0 && <TextSmall className="muted">No terms match.</TextSmall>}
          <div className="story-list">
            {terms.map((t) => (
              <article key={t.id} className="story-card">
                <button
                  className="story-card-open"
                  onClick={async () => setOpen(await (await api()).get_term(t.id))}
                >
                  <TextStrong>
                    {t.term}
                    {t.expansion ? ` — ${t.expansion}` : ""}
                  </TextStrong>
                </button>
                <TextSmall className="story-card-summary" lineClamp={2}>
                  {t.explanation}
                </TextSmall>
                <div className="story-card-meta">
                  <TermStatus status={t.status} />
                  <TextSmall className="muted">
                    {t.mention_count} {t.mention_count === 1 ? "mention" : "mentions"}
                  </TextSmall>
                </div>
              </article>
            ))}
          </div>
        </TabPanel>
        <TabPanel id="review" className="stack">
          <TextSmall className="muted">
            Terms the agent picked up from stories. Approve to keep them, reject so they are never added again.
          </TextSmall>
          {queue.length === 0 && <TextSmall className="muted">Nothing to review.</TextSmall>}
          {queue.map((t) => (
            <article key={t.id} className="story-card">
              <TextStrong>
                {t.term}
                {t.expansion ? ` — ${t.expansion}` : ""}
              </TextStrong>
              <TextSmall className="story-card-summary">{t.explanation}</TextSmall>
              <div className="detail-actions">
                <Button size="small" onPress={() => void review(t.id, "approve")}>
                  <IconCheck />
                  Approve
                </Button>
                <ButtonDanger size="small" variant="danger-subtle" onPress={() => void review(t.id, "reject")}>
                  <IconX />
                  Reject
                </ButtonDanger>
              </div>
            </article>
          ))}
        </TabPanel>
      </Tabs>
    </div>
  );
}

function TermStatus({ status }: { status: string }) {
  if (status === "auto") return <Tag scheme="warning" variant="secondary">Needs review</Tag>;
  if (status === "approved") return <Tag scheme="positive" variant="secondary">Approved</Tag>;
  return null;
}
