import { useCustomMediaQuery } from "hooks";
import {
  IconActivity,
  IconAlertTriangle,
  IconBookOpen,
  IconClock,
  IconInfo,
  IconList,
  IconMenu,
  IconRss,
  IconSettings,
} from "icons";
import {
  Button,
  IconButton,
  MenuButton,
  MenuItem,
  Navigation,
  NavigationButton,
  Notification,
  TextSmall,
  TextStrong,
} from "primitives";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { api, timeLabel } from "./api";
import { Feed } from "./screens/Feed";
import { Glossary } from "./screens/Glossary";
import { Onboarding } from "./screens/Onboarding";
import { RunMonitor } from "./screens/RunMonitor";
import { Runs } from "./screens/Runs";
import { Settings } from "./screens/Settings";
import { Sources } from "./screens/Sources";
import { StoryDetail } from "./screens/StoryDetail";
import type { AppState } from "./types";

type Page = "feed" | "monitor" | "glossary" | "sources" | "runs" | "settings";
type Screen =
  | { name: Page; termId?: number }
  | { name: "detail"; id: number; back: Page };

const ALERTS = new Set(["killed", "stale", "offline", "agent_off"]);
const RUN_NOW_NOTES: Record<string, string> = {
  requested: "Run requested: it starts within 30 seconds.",
  already_running: "A run is already in progress.",
  killed: "The kill switch is on. Resume runs in the Run monitor first.",
};
const ACTION_LABELS: Record<string, string> = {
  start_agent: "Start agent",
  resume: "Resume runs",
  run_now: "Run now",
  key_help: "How to add a key",
  resume_schedule: "Resume schedule",
  open_traces: "Open Run monitor",
};
const NAV: { id: Page; label: string; icon: ReactNode }[] = [
  { id: "feed", label: "Stories", icon: <IconList /> },
  { id: "monitor", label: "Run monitor", icon: <IconActivity /> },
  { id: "runs", label: "Runs", icon: <IconClock /> },
  { id: "glossary", label: "Glossary", icon: <IconBookOpen /> },
  { id: "sources", label: "Sources", icon: <IconRss /> },
  { id: "settings", label: "Settings", icon: <IconSettings /> },
];

export default function App() {
  const [screen, setScreen] = useState<Screen>({ name: "feed" });
  const [state, setState] = useState<AppState | null>(null);
  const [onboarded, setOnboarded] = useState<boolean | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  // Large window (≈1200 × 800): left rail + Feed and detail side by side.
  const large = useCustomMediaQuery("(min-width: 900px)");

  const refreshState = useCallback(async () => {
    setState(await (await api()).app_state());
  }, []);

  useEffect(() => {
    void api().then((a) => a.onboarding().then((o) => setOnboarded(o.done)));
    void refreshState();
    const timer = window.setInterval(() => void refreshState(), 5000);
    return () => window.clearInterval(timer);
  }, [refreshState]);

  const go = (name: Page, termId?: number) => {
    setNote(null);
    setScreen({ name, termId });
    if (name === "feed") setRefreshKey((k) => k + 1);
    void refreshState();
  };
  const home = () => go("feed");

  const runNow = async () => {
    const result = await (await api()).run_now();
    setNote(RUN_NOW_NOTES[result] ?? result);
    void refreshState();
  };

  const doAction = async (action: string) => {
    const a = await api();
    if (action === "start_agent") {
      const res = await a.start_agent();
      setNote(res.ok ? "Agent starting: the status updates within a few seconds." : (res.error ?? null));
    } else if (action === "resume") {
      await a.resume();
    } else if (action === "resume_schedule") {
      await a.resume_schedule();
    } else if (action === "run_now") {
      return runNow();
    } else if (action === "key_help") {
      return go("settings");
    } else if (action === "open_traces") {
      return go("monitor");
    }
    void refreshState();
  };

  const runLine = !state
    ? ""
    : state.states.includes("killed")
      ? "Stopped · kill switch on"
      : state.run_state === "running"
        ? "Running now"
        : state.states.includes("agent_off")
          ? "Agent not running"
          : state.states.includes("paused")
            ? "Scheduled runs paused"
            : state.next_run_at
              ? `Next run ${timeLabel(state.next_run_at)}`
              : "";

  if (onboarded === false) {
    return (
      <div className="app">
        <main className="app-body">
          <Onboarding
            onDone={(started) => {
              setOnboarded(true);
              go(started ? "monitor" : "feed");
            }}
          />
        </main>
      </div>
    );
  }

  const current: Page = screen.name === "detail" ? screen.back : screen.name;
  const showBanner = state && state.primary !== "ok" && current === "feed";
  const banner = showBanner && (
    <Notification
      variant={ALERTS.has(state.primary) ? "alert" : "message"}
      icon={ALERTS.has(state.primary) ? <IconAlertTriangle size="20" /> : <IconInfo size="20" />}
    >
      <TextSmall elementType="p">{state.message}</TextSmall>
      {state.action && ACTION_LABELS[state.action] && (
        <Button size="small" variant="neutral" onPress={() => void doAction(state.action!)}>
          {ACTION_LABELS[state.action]}
        </Button>
      )}
    </Notification>
  );

  const openStory = (id: number, back: Page = "feed") => setScreen({ name: "detail", id, back });
  const openTerm = (termId: number) => go("glossary", termId);
  const feed = (
    <Feed
      refreshKey={refreshKey}
      nextRun={runLine}
      onRunNow={() => void runNow()}
      selectedId={screen.name === "detail" ? screen.id : undefined}
      onOpen={(id) => openStory(id)}
    />
  );

  let body: ReactNode;
  if (screen.name === "detail" && large && screen.back === "feed") {
    // Large window: the list stays on the left, the story opens on the right.
    body = (
      <div className="split">
        <div className="split-list">
          {banner}
          {feed}
        </div>
        <div className="split-detail">
          <StoryDetail id={screen.id} showBack={false} onBack={home} onOpenTerm={openTerm} />
        </div>
      </div>
    );
  } else if (screen.name === "detail") {
    body = <StoryDetail id={screen.id} onBack={() => go(screen.back)} onOpenTerm={openTerm} />;
  } else if (screen.name === "feed") {
    body = (
      <>
        {banner}
        {feed}
      </>
    );
  } else if (screen.name === "monitor") {
    body = <RunMonitor onBack={home} />;
  } else if (screen.name === "runs") {
    body = <Runs onBack={home} onMonitor={() => go("monitor")} />;
  } else if (screen.name === "glossary") {
    body = (
      <Glossary
        key={screen.termId ?? "all"}
        termId={screen.termId}
        onBack={home}
        onOpenStory={(id) => openStory(id, "glossary")}
      />
    );
  } else if (screen.name === "sources") {
    body = <Sources onBack={home} />;
  } else {
    body = <Settings onBack={home} />;
  }

  return (
    <div className={`app${large ? " is-large" : ""}`}>
      <header className="app-header">
        <div className="app-title">
          <TextStrong>Agentware</TextStrong>
          <TextSmall className={state?.states.includes("killed") ? "danger" : "muted"} aria-live="polite">
            {runLine}
          </TextSmall>
        </div>
        <Button size="small" onPress={() => void runNow()}>
          Run now
        </Button>
        {!large && (
          <>
            <IconButton variant="subtle" size="small" aria-label="Open the run monitor" onPress={() => go("monitor")}>
              <IconActivity />
            </IconButton>
            <MenuButton
              label="Menu"
              icon={<IconMenu />}
              variant="subtle"
              placement="bottom end"
              onAction={(key) => go(key as Page)}
            >
              {NAV.map((m) => (
                <MenuItem key={m.id} id={m.id}>
                  {m.label}
                </MenuItem>
              ))}
            </MenuButton>
          </>
        )}
      </header>

      <div className="app-frame">
        {large && (
          <Navigation direction="column" className="app-rail" aria-label="Main">
            {NAV.map((m) => (
              <NavigationButton
                key={m.id}
                direction="row"
                size="small"
                icon={m.icon}
                isSelected={current === m.id}
                onPress={() => go(m.id)}
              >
                {m.label}
              </NavigationButton>
            ))}
          </Navigation>
        )}
        <main className="app-body">
          {note && (
            <Notification onClick={() => setNote(null)}>
              <TextSmall elementType="p">{note}</TextSmall>
            </Notification>
          )}
          {body}
        </main>
      </div>
    </div>
  );
}
