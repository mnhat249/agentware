import { IconActivity, IconAlertTriangle, IconInfo } from "icons";
import { Button, IconButton, Notification, TextSmall, TextStrong } from "primitives";
import { useCallback, useEffect, useState } from "react";
import { api, timeLabel } from "./api";
import { Feed } from "./screens/Feed";
import { RunMonitor } from "./screens/RunMonitor";
import { StoryDetail } from "./screens/StoryDetail";
import type { AppState } from "./types";

type Screen = { name: "feed" } | { name: "detail"; id: number } | { name: "monitor" };

const ALERTS = new Set(["killed", "stale", "offline"]);
const RUN_NOW_NOTES: Record<string, string> = {
  requested: "Run requested: it starts within 30 seconds.",
  already_running: "A run is already in progress.",
  killed: "The kill switch is on. Resume runs in the Run monitor first.",
};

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

  const runNow = async () => {
    const result = await (await api()).run_now();
    setNote(RUN_NOW_NOTES[result] ?? result);
    void refreshState();
  };

  const runLine = state
    ? state.run_state === "running"
      ? "Running now"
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
        <IconButton
          variant="subtle"
          size="small"
          aria-label="Open the run monitor"
          onPress={() => setScreen({ name: "monitor" })}
        >
          <IconActivity />
        </IconButton>
      </header>

      <main className="app-body">
        {note && (
          <Notification isDismissible={false} onClick={() => setNote(null)}>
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
          <Feed refreshKey={refreshKey} onOpen={(id) => setScreen({ name: "detail", id })} />
        )}
        {screen.name === "detail" && (
          <StoryDetail
            id={screen.id}
            onBack={() => {
              setScreen({ name: "feed" });
              setRefreshKey((k) => k + 1);
            }}
          />
        )}
        {screen.name === "monitor" && (
          <RunMonitor
            onBack={() => {
              setScreen({ name: "feed" });
              void refreshState();
            }}
          />
        )}
      </main>
    </div>
  );
}
