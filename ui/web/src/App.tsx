// Redesigned reader app (docs/ui/redesign): setup on first open, then Today · Saved ·
// Following · Settings, with Activity behind the status line. The app keeps the agent alive.
import { useCustomMediaQuery } from "hooks";
import { IconActivity, IconBookmark, IconGitBranch, IconList, IconRss, IconSettings } from "icons";
import { Button, Navigation, NavigationButton, Notification, TextSmall, TextStrong } from "primitives";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api } from "./api";
import { statusLine } from "./copy";
import { Activity } from "./screens/Activity";
import { Compare } from "./screens/Compare";
import { Review } from "./screens/Review";
import { Threads } from "./screens/Threads";
import { Following } from "./screens/Following";
import { Saved } from "./screens/Saved";
import { SettingsPage } from "./screens/SettingsPage";
import { Setup } from "./screens/Setup";
import { Story } from "./screens/Story";
import { Today } from "./screens/Today";
import type { ReaderStatus } from "./types";

type Page = "today" | "saved" | "following" | "activity" | "settings" | "threads" | "review" | "compare";
type Screen = { name: Page; termId?: number } | { name: "story"; id: number; back: Page };

const NAV: { id: Page; label: string; icon: ReactNode }[] = [
  { id: "today", label: "Today", icon: <IconList /> },
  { id: "saved", label: "Saved", icon: <IconBookmark /> },
  { id: "threads", label: "Threads", icon: <IconGitBranch /> },
  { id: "following", label: "Following", icon: <IconRss /> },
  { id: "settings", label: "Settings", icon: <IconSettings /> },
];
const BACK_LABEL: Record<Page, string> = {
  today: "Today",
  saved: "Saved",
  following: "Following",
  activity: "Activity",
  threads: "Threads",
  review: "Review",
  compare: "Compare",
  settings: "Settings",
};
const CHECK_NOTES: Record<string, string> = {
  requested: "Checking for news — new stories appear here as they're ready.",
  already_running: "Already checking for news.",
  killed: "The agent is stopped. Start it again from Activity to check for news.",
  paused: "Automatic checks are paused. Turn that off in Settings to check for news.",
};

export default function App() {
  const [setupDone, setSetupDone] = useState<boolean | null>(null);
  const [firstRun, setFirstRun] = useState(false);
  const [screen, setScreen] = useState<Screen>({ name: "today" });
  const [status, setStatus] = useState<ReaderStatus | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const large = useCustomMediaQuery("(min-width: 900px)");

  const refreshStatus = useCallback(async () => setStatus(await (await api()).status()), []);

  useEffect(() => {
    void api().then(async (a) => {
      const s = await a.setup_state();
      setSetupDone(s.done);
      if (s.done) await a.ensure_agent(); // the app keeps the background agent alive
      void refreshStatus();
    });
    const t = window.setInterval(() => void refreshStatus(), 5000);
    return () => window.clearInterval(t);
  }, [refreshStatus]);

  const go = (name: Page, termId?: number) => {
    setNote(null);
    setScreen({ name, termId });
    if (name === "today") setRefreshKey((k) => k + 1);
  };
  const checkNow = async () => {
    const res = await (await api()).check_now();
    setNote(CHECK_NOTES[res.check] ?? null);
    setRefreshKey((k) => k + 1);
    void refreshStatus();
  };
  const onFirstDone = useCallback(() => setFirstRun(false), []);

  if (setupDone === null) return null;
  if (!setupDone) {
    return (
      <div className="app">
        <main className="app-body">
          <Setup
            onDone={(started) => {
              setSetupDone(true);
              setFirstRun(started);
              go("today");
              void refreshStatus();
            }}
          />
        </main>
      </div>
    );
  }

  const current: Page = screen.name === "story" ? screen.back : screen.name;
  const openStory = (id: number) => setScreen({ name: "story", id, back: current });
  const moreAboutTerm = (termId: number) => go("following", termId);
  const selectedId = screen.name === "story" ? screen.id : undefined;
  const today = (
    <Today
      firstRun={firstRun}
      selectedId={selectedId}
      refreshKey={refreshKey}
      onOpen={openStory}
      onActivity={() => go("activity")}
      onFirstDone={onFirstDone}
    />
  );

  let body: ReactNode;
  if (screen.name === "story" && large && (screen.back === "today" || screen.back === "saved")) {
    body = (
      <div className="split">
        <div className="split-list">{screen.back === "today" ? today : <Saved onOpen={openStory} selectedId={selectedId} />}</div>
        <div className="split-detail">
          <Story id={screen.id} backLabel={BACK_LABEL[screen.back]} showBack={false} onBack={() => go(screen.back)} onMoreAboutTerm={moreAboutTerm} />
        </div>
      </div>
    );
  } else if (screen.name === "story") {
    body = <Story id={screen.id} backLabel={BACK_LABEL[screen.back]} onBack={() => go(screen.back)} onMoreAboutTerm={moreAboutTerm} />;
  } else if (screen.name === "today") {
    body = today;
  } else if (screen.name === "saved") {
    body = <Saved onOpen={openStory} />;
  } else if (screen.name === "following") {
    body = <Following key={screen.termId ?? "all"} termId={screen.termId} />;
  } else if (screen.name === "threads") {
    body = <Threads onOpen={openStory} onCompare={() => go("compare")} />;
  } else if (screen.name === "compare") {
    body = <Compare onBack={() => go("threads")} />;
  } else if (screen.name === "review") {
    body = <Review />;
  } else if (screen.name === "activity") {
    body = <Activity onOpen={openStory} />;
  } else {
    body = (
      <SettingsPage
        onActivity={() => go("activity")}
        onRunSetup={() => {
          setSetupDone(false);
        }}
      />
    );
  }

  const nav = (direction: "row" | "column") => (
    <Navigation direction={direction} className={direction === "row" ? "app-tabs" : "app-rail"} aria-label="Main">
      {[...NAV, ...(direction === "column" ? [{ id: "activity" as Page, label: "Activity", icon: <IconActivity /> }] : [])].map((m) => (
        <NavigationButton
          key={m.id}
          direction={direction === "row" ? "column" : "row"}
          size="small"
          icon={m.icon}
          isSelected={current === m.id}
          aria-current={current === m.id ? "page" : undefined}
          onPress={() => go(m.id)}
        >
          {m.label}
        </NavigationButton>
      ))}
    </Navigation>
  );

  return (
    <div className={`app${large ? " is-large" : ""}`}>
      <header className="app-header">
        <div className="app-title">
          <TextStrong>Agentware</TextStrong>
          <button
            className={`status-line${status?.state === "stopped" || status?.state === "not_responding" ? " danger" : ""}`}
            onClick={() => go("activity")}
            aria-label={`${statusLine(status)}. Open Activity`}
          >
            <TextSmall aria-live="polite">{statusLine(status)}</TextSmall>
          </button>
        </div>
        <Button size="small" variant="neutral" isDisabled={status?.state === "checking"} onPress={() => void checkNow()}>
          {status?.state === "checking" ? "Checking…" : "Check now"}
        </Button>
      </header>

      <div className="app-frame">
        {large && nav("column")}
        <main className="app-body">
          {note && (
            <Notification onClick={() => setNote(null)}>
              <TextSmall elementType="p">{note}</TextSmall>
            </Notification>
          )}
          {body}
        </main>
      </div>
      {!large && nav("row")}
    </div>
  );
}
