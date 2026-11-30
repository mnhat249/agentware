// Today (UC-R2) — and the first briefing (UC-R1 step 5): while a check runs, a progress panel
// sits on top and stories appear as soon as they are ranked; summaries fill in as they arrive.
import { IconStopCircle } from "icons";
import {
  Button,
  ButtonDanger,
  Notification,
  TagToggle,
  TagToggleGroup,
  TagToggleList,
  Text,
  TextHeading,
  TextSmall,
  TextSmallStrong,
} from "primitives";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { RunProgressBar } from "../components/RunProgressBar";
import { StoryCard } from "../components/StoryCard";
import { RatingRound } from "../components/Profiles";
import { dayLabel, daysAgo } from "../copy";
import type { ActivityView, Briefing, FollowTopic, ReaderCard } from "../types";
import type { Profiles } from "../types/learn";

const ALL = "__all__";
const PAGE = 20;

export function Today({
  firstRun,
  selectedId,
  refreshKey,
  onOpen,
  onActivity,
  onFirstDone,
  onProfiles,
  onProfileChanged,
}: {
  firstRun: boolean;
  selectedId?: number;
  refreshKey: number;
  onOpen: (id: number) => void;
  onActivity: () => void;
  onFirstDone: () => void;
  onProfiles: () => void;
  onProfileChanged: () => void;
}) {
  const [briefing, setBriefing] = useState<Briefing | null>(null);
  const [topics, setTopics] = useState<FollowTopic[]>([]);
  const [topic, setTopic] = useState<string | null>(null);
  const [shown, setShown] = useState(PAGE);
  const [activity, setActivity] = useState<ActivityView | null>(null);
  const [profiles, setProfiles] = useState<Profiles | null>(null);
  const [rating, setRating] = useState(false);
  const [selectingProfile, setSelectingProfile] = useState(false);
  const [catchingUp, setCatchingUp] = useState(false);
  const [readerError, setReaderError] = useState("");
  const request = useRef(0);
  // The agent may take up to half a minute to begin, so "not checking" alone does not
  // mean the first briefing is ready: wait until a check was seen, or one finished.
  const sawChecking = useRef(false);
  const since = useRef(Date.now());

  const load = useCallback(async () => {
    const key = ++request.current;
    const a = await api();
    const b = await a.briefing(topic).catch(() => null);
    if (key !== request.current) return;
    if (!b) {
      setReaderError("Couldn't refresh your briefing. Try again.");
      return;
    }
    setReaderError("");
    setBriefing(b);
    if (firstRun || b.status.state === "checking") setActivity(await a.activity());
    if (firstRun) {
      const s = b.status;
      if (s.state === "checking") sawChecking.current = true;
      const finishedSince = s.updated_at !== null && new Date(s.updated_at).getTime() >= since.current;
      const over =
        s.state === "stopped" ||
        s.state === "paused" ||
        s.state === "not_responding" ||
        (s.state === "waiting" && (sawChecking.current || finishedSince));
      if (over) onFirstDone();
    }
  }, [topic, firstRun, onFirstDone]);

  useEffect(() => {
    void api().then((a) => a.list_profiles()).then((p) => { if (p.ok) setProfiles(p); });
    void api().then((a) =>
      a.followed_topics().then((f) =>
        setTopics([...f.topics.filter((t) => t.on), ...f.own.map((t) => ({ id: t.name, name: t.name, on: true }))]),
      ),
    );
  }, [refreshKey]);

  useEffect(() => {
    void load();
    const checking = firstRun || briefing?.status.state === "checking";
    const timer = window.setInterval(() => void load(), checking ? 2000 : 30000);
    return () => { window.clearInterval(timer); request.current += 1; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, refreshKey, firstRun, briefing?.status.state === "checking"]);

  const selectProfile = async (id: number) => {
    if (selectingProfile) return;
    setSelectingProfile(true);
    request.current += 1;
    setRating(false);
    try {
      const result = await (await api()).select_profile(id);
      if (result.ok) {
        setProfiles(result);
        setShown(PAGE);
        onProfileChanged();
        void load();
      } else {
        setReaderError(result.error);
      }
    } catch {
      setReaderError("Couldn't switch profiles. Try again.");
    } finally {
      setSelectingProfile(false);
    }
  };
  const completeCatchUp = async (cursor: string) => {
    const result = await (await api()).mark_caught_up(cursor);
    if (result.ok) {
      setCatchingUp(false);
      void load();
    } else setReaderError(result.error);
  };
  const act = async (what: "start" | "check" | "stop") => {
    const a = await api();
    if (what === "start") await a.start_agent_again();
    else if (what === "check") await a.check_now();
    else await a.stop_agent();
    void load();
  };

  const groups = useMemo(() => {
    const out: { label: string; cards: ReaderCard[] }[] = [];
    // Stories arrive best first; group by day (newest day first) and keep rank within a day.
    const byDay = (briefing?.stories ?? [])
      .map((card) => ({ card, days: daysAgo(card.age_hours) }))
      .sort((a, b) => a.days - b.days);
    for (const { card, days } of byDay.slice(0, shown)) {
      const label = dayLabel(days);
      const last = out[out.length - 1];
      if (last && last.label === label) last.cards.push(card);
      else out.push({ label, cards: [card] });
    }
    return out;
  }, [briefing, shown]);

  if (!briefing) return readerError
    ? <div className="stack"><Text role="alert">{readerError}</Text><Button onPress={() => void load()}>Retry</Button></div>
    : <TextSmall className="muted">Loading your briefing…</TextSmall>;
  const { status } = briefing;
  const total = briefing.top.length + briefing.stories.length;
  const checking =
    status.state === "checking" || (firstRun && (status.state === "starting" || status.state === "waiting"));
  const allRead = total > 0 && [...briefing.top, ...briefing.stories].every((c) => c.read);
  const topicName = topic ? (briefing.topic_names[topic] ?? topic) : "";
  const card = (c: ReaderCard, top = false) => (
    <StoryCard key={c.id} card={c} top={top} selected={c.id === selectedId} onOpen={onOpen}
      onToggleSaved={() => void load()} onFeedback={() => void load()} />
  );

  return (
    <div className="today">
      <h1 className="sr-only">Today</h1>
      {readerError && <TextSmall role="alert" className="danger">{readerError}</TextSmall>}
      {checking && (firstRun || total === 0) && (
        <section className="detail-section first-briefing" aria-live="polite">
          <TextHeading elementType="h2">{firstRun ? "Preparing your first briefing…" : "Checking for news…"}</TextHeading>
          <RunProgressBar step={status.step} active />
          <ul className="progress-lines">
            {activity?.now.sources_ok ? (
              <li>
                <TextSmall>
                  Checked {activity.now.sources_ok} of {activity.now.sources_total} sources · found {activity.now.items} articles
                </TextSmall>
              </li>
            ) : null}
            {activity?.now.merged ? (
              <li>
                <TextSmall>
                  Removed {activity.now.merged} duplicates and {activity.now.dropped ?? 0} off-topic posts
                </TextSmall>
              </li>
            ) : null}
            {status.step === "summarize" && (
              <li>
                <TextSmall>Writing summaries… they appear on the stories below as they're ready.</TextSmall>
              </li>
            )}
          </ul>
          <div className="detail-actions">
            <ButtonDanger size="small" variant="danger-subtle" onPress={() => void act("stop")}>
              <IconStopCircle />
              Stop the agent
            </ButtonDanger>
            <Button size="small" variant="subtle" onPress={onActivity}>
              See details
            </Button>
          </div>
        </section>
      )}

      {status.state === "stopped" && (
        <Notification variant="alert">
          <TextSmall elementType="p">The agent is stopped. Nothing new will arrive.</TextSmall>
          <Button size="small" variant="neutral" onPress={() => void act("start")}>
            Start again
          </Button>
        </Notification>
      )}
      {status.state === "not_responding" && (
        <Notification variant="alert">
          <TextSmall elementType="p">Agentware isn't responding.</TextSmall>
          <Button size="small" variant="neutral" onPress={() => void act("start")}>
            Restart it
          </Button>
        </Notification>
      )}
      {status.offline && status.state !== "checking" && (
        <Notification variant="alert">
          <TextSmall elementType="p">No internet. Showing what you already have.</TextSmall>
          <Button size="small" variant="neutral" onPress={() => void act("check")}>
            Try again
          </Button>
        </Notification>
      )}
      {briefing.summaries === "off" && (
        <TextSmall className="muted inline-note" elementType="p">
          Summaries are off — titles and source text only.
        </TextSmall>
      )}

      {profiles && <section className="reader-editor" aria-label="Briefing profile">
        {profiles.profiles.length > 1 && <label>Interest profile
          <select value={profiles.active} disabled={selectingProfile} onChange={(e) => void selectProfile(Number(e.target.value))}>
            {profiles.profiles.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </label>}
        <div className="detail-actions">
          <Button variant="subtle" size="small" onPress={onProfiles}>Manage profiles</Button>
          {total > 0 && <Button variant="subtle" size="small" onPress={() => setRating((v) => !v)}>Rate stories</Button>}
        </div>
      </section>}
      {rating && profiles && <RatingRound key={profiles.active} profile={profiles.active}
        onClose={() => setRating(false)} onChange={() => void load()} />}

      {briefing.catch_up && <section className="detail-section reader-editor" aria-label="Catch up">
        <TextSmallStrong elementType="h2">Catch up</TextSmallStrong>
        <TextSmall>{briefing.catch_up.stories.length} unread stories from while you were away.</TextSmall>
        {catchingUp && <ul className="reader-list">
          {briefing.catch_up.stories.map((story) => <li key={story.id}>
            <button className="story-card-open" onClick={() => onOpen(story.id)}>{story.title}</button>
            {story.important && <TextSmall className="muted">Important</TextSmall>}
          </li>)}
        </ul>}
        <div className="detail-actions">
          {!catchingUp && <Button size="small" variant="neutral" onPress={() => setCatchingUp(true)}>See missed stories</Button>}
          <Button size="small" variant="subtle" onPress={() => void completeCatchUp(briefing.catch_up!.cursor)}>Mark caught up</Button>
        </div>
      </section>}

      {topics.length > 1 && (
        <TagToggleGroup
          aria-label="Topic"
          selectionMode="single"
          disallowEmptySelection
          selectedKeys={[topic ?? ALL]}
          onSelectionChange={(keys) => {
            const [k] = [...keys];
            setTopic(k === ALL || k === undefined ? null : String(k));
            setShown(PAGE);
          }}
        >
          <TagToggleList className="topic-chips scroll-x">
            <TagToggle id={ALL}>All topics</TagToggle>
            {topics.map((t) => (
              <TagToggle key={t.id} id={t.id}>
                {t.name}
              </TagToggle>
            ))}
          </TagToggleList>
        </TagToggleGroup>
      )}

      {total === 0 && !checking && (
        <div className="empty">
          {topic ? (
            <>
              <Text>No {topicName} stories in the last 7 days.</Text>
              <Button size="small" variant="neutral" onPress={() => setTopic(null)}>
                Show all topics
              </Button>
            </>
          ) : (
            <>
              <Text>No stories yet.</Text>
              <TextSmall className="muted" elementType="p">
                Your briefing fills up after the first check.
              </TextSmall>
              <Button size="small" onPress={() => void act("check")}>
                Check now
              </Button>
            </>
          )}
        </div>
      )}

      {allRead && !topic && (
        <TextSmall className="muted inline-note" elementType="p">
          You're up to date.
        </TextSmall>
      )}

      {briefing.top.length > 0 && (
        <section aria-labelledby="top-h" className="story-list">
          <TextSmallStrong id="top-h" elementType="h2" className="section-label">
            Top stories today
          </TextSmallStrong>
          {briefing.top.map((c) => card(c, true))}
        </section>
      )}

      {!!briefing.important.length && <section className="story-list" aria-label="Important stories">
        <TextSmallStrong elementType="h2" className="section-label">Important stories</TextSmallStrong>
        <ul className="reader-list">{briefing.important.map((story) => <li key={story.id}>
          <button className="story-card-open" onClick={() => onOpen(story.id)}>{story.title}</button>
        </li>)}</ul>
      </section>}

      {groups.map((g) => (
        <section key={g.label} aria-label={g.label} className="story-list">
          <TextSmallStrong elementType="h2" className="section-label">
            {g.label}
          </TextSmallStrong>
          {g.cards.map((c) => card(c))}
        </section>
      ))}

      {briefing.stories.length > shown && (
        <Button variant="neutral" onPress={() => setShown((n) => n + PAGE)}>
          Show more
        </Button>
      )}
    </div>
  );
}
