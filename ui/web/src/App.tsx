import { IconActivity, IconAlertTriangle, IconInfo, IconMenu } from "icons";
import { Button, IconButton, MenuButton, MenuItem, Notification, TextSmall, TextStrong } from "primitives";
import { useCallback, useEffect, useState } from "react";
import { api, timeLabel } from "./api";
import { Feed } from "./screens/Feed";
import { Glossary } from "./screens/Glossary";
import { RunMonitor } from "./screens/RunMonitor";
import { Runs } from "./screens/Runs";
import { Settings } from "./screens/Settings";
import { Sources } from "./screens/Sources";
import { StoryDetail } from "./screens/StoryDetail";
import type { AppState } from "./types";

type Page = "feed" | "monitor" | "glossary" | "sources" | "runs" | "settings";
type Screen = { name: Page } | { name: "detail"; id: number; back: Page };

const ALERTS = new Set(["killed", "stale", "offline"]);
const RUN_NOW_NOTES: Record<string, string> = {
  requested: "Run requested: it starts within 30 seconds.",
  already_running: "A run is already in progress.",
  killed: "The kill switch is on. Resume runs in the Run monitor first.",
};
const MENU: { id: Page; label: string }[] = [
  { id: "feed", label: "Stories" },
  { id: "monitor", label: "Run monitor" },
  { id: "runs", label: "Runs" },
  { id: "glossary", label: "Glossary" },
  { id: "sources", label: "Sources" },
  { id: "settings", label: "Settings" },
];

export default function App() {
  const [screen, setScreen] = useState<Screen>({ name: "feed" });
  const [state, setState] = useState<AppState | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const refreshState = useCallback(async () => {
    setState(await (await api()).app_state());
  }, []);

  useEffect(() => {
    void refreshState();
    const timer = window.setInterval(() => void refreshState(), 5000);
    return () => window.clearInterval(timer);
  }, [refreshState]);

  const go = (name: Page) => {
    setNote(null);
    setScreen({ name });
    if (name === "feed") setRefreshKey((k) => k + 1);
    void refreshState();
  };
  const home = () => go("feed");

  const runNow = async () => {
    const result = await (await api()).run_now();
    setNote(RUN_NOW_NOTES[result] ?? result);
    void refreshState();
  };

  const runLine = state
    ? state.run_state === "running"
      ? "Running now"
      : state.states.includes("paused")
        ? "Scheduled runs paused"
        : state.next_run_at
          ? `Next run ${timeLabel(state.next_run_at)}`
          : "Agent not started"
    : "";

  const showBanner = state && state.primary !== "ok" && screen.name === "feed";

  return (
    <div className="app">
      <header className="app-header">
        <div className="app-title">
          <TextStrong>Agentware</TextStrong>
          <TextSmall className="muted">{runLine}</TextSmall>
        </div>
        <Button size="small" onPress={() => void runNow()}>
          Run now
        </Button>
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
          {MENU.map((m) => (
            <MenuItem key={m.id} id={m.id}>
              {m.label}
            </MenuItem>
          ))}
        </MenuButton>
      </header>

      <main className="app-body">
        {note && (
          <Notification onClick={() => setNote(null)}>
            <TextSmall elementType="p">{note}</TextSmall>
          </Notification>
        )}
        {showBanner && (
          <Notification
            variant={ALERTS.has(state.primary) ? "alert" : "message"}
            icon={ALERTS.has(state.primary) ? <IconAlertTriangle size="20" /> : <IconInfo size="20" />}
          >
            <TextSmall elementType="p">{state.message}</TextSmall>
          </Notification>
        )}

        {screen.name === "feed" && (
          <Feed refreshKey={refreshKey} onOpen={(id) => setScreen({ name: "detail", id, back: "feed" })} />
        )}
        {screen.name === "detail" && <StoryDetail id={screen.id} onBack={() => go(screen.back)} />}
        {screen.name === "monitor" && <RunMonitor onBack={home} />}
        {screen.name === "runs" && <Runs onBack={home} onMonitor={() => go("monitor")} />}
        {screen.name === "glossary" && (
          <Glossary onBack={home} onOpenStory={(id) => setScreen({ name: "detail", id, back: "glossary" })} />
        )}
        {screen.name === "sources" && <Sources onBack={home} />}
        {screen.name === "settings" && <Settings onBack={home} />}
      </main>
    </div>
  );
}
