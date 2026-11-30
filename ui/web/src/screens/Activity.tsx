// Activity (UC-R6, UC-R9): what the agent is doing in plain words, Stop (the kill switch),
// what it did, history, and the log folder (audit trail) for reviewers.
import { IconFolder, IconPlay, IconStopCircle } from "icons";
import { Button, ButtonDanger, Notification, Text, TextHeading, TextSmall, TextSmallStrong } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import { RunProgressBar } from "../components/RunProgressBar";
import { clock, statusLine } from "../copy";
import type { ActivityView } from "../types";

const RESULT: Record<string, string> = {
  ok: "finished",
  running: "running now",
  killed: "stopped by you",
  failed: "didn't finish",
};

function when(iso: string): string {
  return new Intl.DateTimeFormat(undefined, { weekday: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
}

export function Activity({ onOpen }: { onOpen: (id: number) => void }) {
  const [view, setView] = useState<ActivityView | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  const load = async () => setView(await (await api()).activity());
  useEffect(() => {
    void load();
    const t = window.setInterval(() => void load(), 1500);
    return () => window.clearInterval(t);
  }, []);

  const act = async (what: "stop" | "start" | "check") => {
    setBusy(true);
    const a = await api();
    if (what === "stop") await a.stop_agent();
    else if (what === "start") await a.start_agent_again();
    else await a.check_now();
    setBusy(false);
    void load();
  };
  const openLogs = async () => {
    const res = await (await api()).open_log_folder();
    setNote(res.ok ? null : (res.error ?? "Couldn't open the folder."));
  };

  if (!view) return <TextSmall className="muted">Loading…</TextSmall>;
  const s = view.status;
  const checking = s.state === "checking";
  const n = view.now;
  const fresh = view.updates.filter((u) => u.new.length + u.more > 0);
  const quiet = view.updates.filter((u) => u.new.length + u.more === 0 && u.state !== "error" && u.state !== "skipped");

  return (
    <div className="today">
      <TextHeading elementType="h1">Activity</TextHeading>

      <section className="detail-section" aria-live="polite">
        <TextSmallStrong elementType="p">{statusLine(s)}</TextSmallStrong>
        {checking && <RunProgressBar step={s.step} active />}
        {checking && n.sources_total ? (
          <TextSmall elementType="p">
            {n.sources_ok} of {n.sources_total} sources checked · {n.items} articles found
            {n.merged ? ` · ${n.merged} duplicates removed` : ""}
          </TextSmall>
        ) : null}
        {s.state === "stopped" ? (
          <>
            <TextSmall elementType="p">Stopped — nothing will run until you start it again.</TextSmall>
            <Button isDisabled={busy} onPress={() => void act("start")}>
              <IconPlay />
              Start the agent again
            </Button>
          </>
        ) : s.state === "not_responding" ? (
          <Notification variant="alert">
            <TextSmall elementType="p">The agent isn't responding.</TextSmall>
            <Button size="small" variant="neutral" onPress={() => void act("start")}>
              Restart it
            </Button>
          </Notification>
        ) : (
          <>
            <div className="detail-actions">
              <ButtonDanger isDisabled={busy} onPress={() => void act("stop")}>
                <IconStopCircle />
                Stop the agent
              </ButtonDanger>
              {!checking && (
                <Button variant="neutral" isDisabled={busy} onPress={() => void act("check")}>
                  Check now
                </Button>
              )}
            </div>
            <TextSmall className="muted" elementType="p">
              This is the kill switch: the current check stops within seconds and nothing runs until you
              start it again.
            </TextSmall>
          </>
        )}
      </section>

      {n.sources_failed && n.sources_failed.length > 0 && (
        <TextSmall elementType="p">
          Didn't answer this time: {n.sources_failed.join(", ")}. They're retried automatically.
        </TextSmall>
      )}

      <section className="story-list">
        <TextSmallStrong elementType="h2" className="section-label">
          What came in
        </TextSmallStrong>
        {fresh.length === 0 && (
          <TextSmall className="muted">{checking ? "Checking your sources…" : "Nothing new in this check."}</TextSmall>
        )}
        {fresh.map((u) => (
          <div key={u.source_id} className="detail-section">
            <TextSmall elementType="p">
              <strong>{u.source}</strong> · {u.new.length + u.more} new
            </TextSmall>
            <ul className="history">
              {u.new.map((a) => (
                <li key={a.id}>
                  <button className="story-card-open" onClick={() => onOpen(a.id)}>
                    <TextSmall>{a.title}</TextSmall>
                  </button>
                </li>
              ))}
              {u.more > 0 && <li className="muted">and {u.more} more</li>}
            </ul>
          </div>
        ))}
        {quiet.length > 0 && (
          <TextSmall className="muted" elementType="p">
            {checking ? "Still checking: " : "Also checked: "}
            {quiet.map((u) => (u.state === "running" ? `${u.source} (checking…)` : `${u.source} (${u.fetched} posts)`)).join(", ")}
            {checking ? "" : " — nothing new"}
          </TextSmall>
        )}
      </section>

      <section className="story-list">
        <TextSmallStrong elementType="h2" className="section-label">
          History
        </TextSmallStrong>
        {view.history.length === 0 && <TextSmall className="muted">No checks yet.</TextSmall>}
        <ul className="history">
          {view.history.map((h) => (
            <li key={h.started_at}>
              <TextSmall>
                {when(h.started_at)} · {RESULT[h.result] ?? h.result}
                {h.new_stories ? ` · ${h.new_stories} new ${h.new_stories === 1 ? "story" : "stories"}` : ""}
                {h.problems ? ` · ${h.problems} ${h.problems === 1 ? "source" : "sources"} didn't answer` : ""}
              </TextSmall>
            </li>
          ))}
        </ul>
      </section>

      <section className="detail-section">
        <Text>Every check leaves a log file (the audit trail), kept on this computer.</Text>
        <Button variant="neutral" size="small" onPress={() => void openLogs()}>
          <IconFolder />
          Open the log folder
        </Button>
        {note && <TextSmall className="danger">{note}</TextSmall>}
        {s.updated_at && <TextSmall className="muted">Last finished check: {clock(s.updated_at)}</TextSmall>}
      </section>
    </div>
  );
}
