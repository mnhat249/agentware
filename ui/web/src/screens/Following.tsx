// Following (UC-R5): topics (plain names + your own), sources (health in words, add by link),
// and AI terms (search). Choices apply from the next check.
import { IconPlus } from "icons";
import {
  Button,
  InputField,
  Notification,
  SwitchField,
  Tab,
  TabList,
  TabPanel,
  Tabs,
  Text,
  TextHeading,
  TextSmall,
  TextSmallStrong,
  TextStrong,
} from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import { ConfirmRemove } from "../components/ConfirmRemove";
import { clock } from "../copy";
import type { FollowTopic, SourceView, Term, TermMeaning, Topic } from "../types";

function health(s: SourceView): string {
  if (!s.enabled) return "Off";
  if (s.state === "ok") return s.last_ok_at ? "Working" : "Waiting for the next check";
  if (s.paused_until) return `Not responding — we'll retry after ${clock(s.paused_until)}`;
  return "Not responding — we'll keep trying";
}

export function Following({ termId }: { termId?: number }) {
  const [topics, setTopics] = useState<FollowTopic[]>([]);
  const [own, setOwn] = useState<Topic[]>([]);
  const [sources, setSources] = useState<SourceView[]>([]);
  const [newTopic, setNewTopic] = useState({ name: "", keywords: "" });
  const [feedUrl, setFeedUrl] = useState("");
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [query, setQuery] = useState("");
  const [terms, setTerms] = useState<Term[]>([]);
  const [focus, setFocus] = useState<TermMeaning | null>(null);

  const loadTopics = async () => {
    const f = await (await api()).followed_topics();
    setTopics(f.topics);
    setOwn(f.own);
  };
  const loadSources = async () => setSources(await (await api()).sources());

  useEffect(() => {
    void loadTopics();
    void loadSources();
    if (termId !== undefined) void api().then(async (a) => {
      setFocus(await a.term(termId));
      await a.record_term_open(termId);
    });
  }, [termId]);

  useEffect(() => {
    const t = window.setTimeout(async () => setTerms(await (await api()).glossary_search(query, null)), 200);
    return () => window.clearTimeout(t);
  }, [query]);

  const say = (ok: boolean, text: string) => setNote({ ok, text });

  const addTopic = async () => {
    const res = await (await api()).add_topic(newTopic.name, newTopic.keywords);
    if (!res.ok) return say(false, res.error ?? "Couldn't add the topic.");
    setNewTopic({ name: "", keywords: "" });
    say(true, "Topic added. It applies from the next check.");
    void loadTopics();
  };
  const addFeed = async () => {
    const res = await (await api()).add_feed(feedUrl);
    if (!res.ok) return say(false, res.error ?? "That page isn't a news feed. Try the site's RSS link.");
    setFeedUrl("");
    say(true, `Added ${res.name ?? "the feed"}. It's checked from the next check.`);
    void loadSources();
  };

  const allOff = sources.length > 0 && sources.every((s) => !s.enabled);

  return (
    <div className="today">
      <TextHeading elementType="h1">Following</TextHeading>
      {note && (
        <Notification variant={note.ok ? "message" : "alert"}>
          <TextSmall elementType="p">{note.text}</TextSmall>
        </Notification>
      )}
      <Tabs defaultSelectedKey={termId !== undefined ? "terms" : "topics"}>
        <TabList aria-label="What you follow">
          <Tab id="topics">Topics</Tab>
          <Tab id="sources">Sources</Tab>
          <Tab id="terms">AI terms</Tab>
        </TabList>

        <TabPanel id="topics" className="stack">
          <div className="settings-list">
            {topics.map((t) => (
              <SwitchField
                key={t.id}
                label={t.name}
                isSelected={t.on}
                onChange={async (on) => {
                  await (await api()).set_topic_followed(t.id, on);
                  void loadTopics();
                }}
              />
            ))}
          </div>
          <TextStrong>Your own topics</TextStrong>
          {own.map((t) => (
            <div key={t.name} className="row">
              <div>
                <TextSmallStrong elementType="p">{t.name}</TextSmallStrong>
                <TextSmall className="muted">{t.keywords.join(", ")}</TextSmall>
              </div>
              <ConfirmRemove
                label={`Remove the topic ${t.name}`}
                onConfirm={async () => {
                  await (await api()).remove_topic(t.name);
                  void loadTopics();
                }}
              />
            </div>
          ))}
          <InputField label="Topic name" placeholder="e.g. Apple AI…" autoComplete="off" value={newTopic.name} onChange={(name) => setNewTopic({ ...newTopic, name })} />
          <InputField
            label="Words to look for"
            description="Separate them with commas"
            placeholder="e.g. Apple, Siri, MLX…"
            value={newTopic.keywords}
            onChange={(keywords) => setNewTopic({ ...newTopic, keywords })}
          />
          <Button size="small" variant="neutral" onPress={() => void addTopic()}>
            <IconPlus />
            Add your own topic
          </Button>
        </TabPanel>

        <TabPanel id="sources" className="stack">
          {allOff && (
            <Notification variant="alert">
              <TextSmall elementType="p">Your briefing will stay empty while all sources are off.</TextSmall>
            </Notification>
          )}
          <div className="settings-list">
            {sources.map((s) => (
              <div key={s.source_id} className="row">
                <SwitchField
                  label={s.name}
                  description={health(s)}
                  isSelected={s.enabled}
                  onChange={async (on) => {
                    await (await api()).set_source_enabled(s.source_id, on);
                    void loadSources();
                  }}
                />
                {s.custom && (
                  <ConfirmRemove
                    label={`Remove ${s.name}`}
                    onConfirm={async () => {
                      await (await api()).remove_custom_feed(s.source_id);
                      void loadSources();
                    }}
                  />
                )}
              </div>
            ))}
          </div>
          <InputField
            label="Add a feed"
            description="Paste the feed's link (RSS or Atom)"
            placeholder="https://example.com/feed.xml…" autoComplete="off"
            type="url"
            value={feedUrl}
            onChange={setFeedUrl}
          />
          <Button size="small" variant="neutral" onPress={() => void addFeed()}>
            <IconPlus />
            Add feed
          </Button>
        </TabPanel>

        <TabPanel id="terms" className="stack">
          {focus && (
            <section className="detail-section">
              <TextStrong>
                {focus.term}
                {focus.expansion ? ` — ${focus.expansion}` : ""}
              </TextStrong>
              <Text>{focus.meaning}</Text>
            </section>
          )}
          <InputField aria-label="Search AI terms" placeholder="Search, e.g. “mixture of experts”…" value={query} onChange={setQuery} />
          {terms.length === 0 && <TextSmall className="muted">No terms match.</TextSmall>}
          <div className="story-list">
            {terms.slice(0, 60).map((t) => (
              <button key={t.id} className="term-row" onClick={async () => {
                const a = await api();
                setFocus(await a.term(t.id));
                await a.record_term_open(t.id);
              }}>
                <TextSmallStrong elementType="p">
                  {t.term}
                  {t.expansion ? ` — ${t.expansion}` : ""}
                </TextSmallStrong>
                <TextSmall className="muted" lineClamp={1}>
                  {t.explanation}
                </TextSmall>
              </button>
            ))}
          </div>
        </TabPanel>
      </Tabs>
    </div>
  );
}
