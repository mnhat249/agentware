// Live monitoring + kill switch, built only from SDS components (docs/ui/DECISION.md).
import { IconArrowLeft, IconPlay, IconStopCircle } from "icons";
import {
  Button,
  ButtonDanger,
  Notification,
  Table,
  TableBody,
  TableCell,
  TableColumn,
  TableHead,
  TableRow,
  Tag,
  Text,
  TextCode,
  TextHeading,
  TextSmall,
  TextSmallStrong,
} from "primitives";
import { useEffect, useRef, useState } from "react";
import { api, timeLabel } from "../api";
import { RunProgressBar } from "../components/RunProgressBar";
import type { RunProgress, RunStatus } from "../types";

const STATE_TAG: Record<string, { text: string; scheme: "brand" | "neutral" | "danger" | "warning" | "positive" }> = {
  running: { text: "Running", scheme: "brand" },
  idle: { text: "Idle", scheme: "neutral" },
  paused: { text: "Paused", scheme: "warning" },
  killed: { text: "Stopped", scheme: "danger" },
  stale: { text: "Not responding", scheme: "warning" },
  not_running: { text: "Agent not started", scheme: "neutral" },
};

const ROW_TAG: Record<string, { text: string; scheme: "brand" | "neutral" | "danger" | "positive" }> = {
  running: { text: "Running", scheme: "brand" },
  ok: { text: "OK", scheme: "positive" },
  error: { text: "Error", scheme: "danger" },
  skipped: { text: "Skipped", scheme: "neutral" },
};

const POLL_MS = 1000;

export function RunMonitor({ onBack }: { onBack: () => void }) {
  const [status, setStatus] = useState<RunStatus | null>(null);
  const [progress, setProgress] = useState<RunProgress | null>(null);
  const [busy, setBusy] = useState(false);
  const logBox = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let alive = true;
    const poll = async () => {
      const a = await api();
      const s = await a.run_status();
      if (!alive) return;
      setStatus(s);
      if (s.run_id) {
        const p = await a.run_progress(s.run_id);
        if (alive) setProgress(p);
      }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), POLL_MS);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    // Follow the newest line inside the log box only; the page itself must not jump.
    const box = logBox.current;
    if (box) box.scrollTop = box.scrollHeight;
  }, [progress?.log.length]);

  const killSwitch = async (on: boolean) => {
    setBusy(true);
    const a = await api();
    setStatus(await (on ? a.stop() : a.resume()));
    setBusy(false);
  };

  const state = status?.state ?? "not_running";
  const tag = STATE_TAG[state] ?? STATE_TAG.idle;
  const running = state === "running";
  const dropped = Object.values(progress?.dropped ?? {}).reduce((n, v) => n + v, 0);

  return (
    <div className="monitor">
      <div className="detail-nav">
        <Button variant="subtle" size="small" onPress={onBack}>
          <IconArrowLeft />
          Back
        </Button>
      </div>

      <div className="monitor-head">
        <div>
          <TextHeading>Run monitor</TextHeading>
          <TextSmall className="muted">
            {status?.run_id ? `Run ${status.run_id}` : "No run yet"}
            {status?.next_run_at ? ` · next run ${timeLabel(status.next_run_at)}` : ""}
          </TextSmall>
        </div>
        <Tag scheme={tag.scheme} variant="secondary">
          {tag.text}
        </Tag>
      </div>

      {progress?.finished && !running && (
        <Notification>
          <TextSmall elementType="p">
            Run finished{progress.status ? ` (${progress.status})` : ""}: {progress.new_stories} new
            {progress.new_stories === 1 ? " story" : " stories"}.
          </TextSmall>
          <Button size="small" variant="neutral" onPress={onBack}>
            Open feed
          </Button>
        </Notification>
      )}

      {status?.kill_switch ? (
        <Button variant="primary" isDisabled={busy} onPress={() => void killSwitch(false)}>
          <IconPlay />
          Resume runs
        </Button>
      ) : (
        <ButtonDanger isDisabled={busy} onPress={() => void killSwitch(true)}>
          <IconStopCircle />
          Stop run
        </ButtonDanger>
      )}

      {state === "killed" && (
        <Notification variant="alert">
          <TextSmallStrong elementType="p">Kill switch is on</TextSmallStrong>
          <TextSmall elementType="p">The current run stops within seconds and no new run starts until you resume.</TextSmall>
        </Notification>
      )}
      {state === "stale" && (
        <Notification variant="alert">
          <TextSmallStrong elementType="p">The agent stopped responding</TextSmallStrong>
          <TextSmall elementType="p">No update for 2 minutes. The last trace in traces/ shows where it stopped.</TextSmall>
        </Notification>
      )}
      {status?.last_error && (
        <Notification variant="alert">
          <TextSmallStrong elementType="p">Last error</TextSmallStrong>
          <TextSmall elementType="p">{status.last_error}</TextSmall>
        </Notification>
      )}

      <RunProgressBar step={status?.step ?? null} active={running} />

      <div className="monitor-counters">
        <Counter label="Items" value={status?.items ?? 0} />
        <Counter label="New stories" value={progress?.new_stories ?? 0} />
        <Counter label="Merged" value={progress?.merged ?? 0} />
        <Counter label="Dropped" value={dropped} />
        <Counter label="AI calls" value={progress?.llm_calls ?? status?.llm_calls ?? 0} />
      </div>

      <TextSmallStrong>Sources</TextSmallStrong>
      <Table aria-label="Sources in this run" dense striped>
        <TableHead>
          <TableColumn isRowHeader>Source</TableColumn>
          <TableColumn>State</TableColumn>
          <TableColumn align="right">Items</TableColumn>
        </TableHead>
        <TableBody renderEmptyState={() => <TextSmall className="muted">No sources yet.</TextSmall>}>
          {(progress?.sources ?? []).map((row) => {
            const t = ROW_TAG[row.state] ?? ROW_TAG.skipped;
            return (
              <TableRow key={row.source_id} id={row.source_id}>
                <TableCell>
                  <Text lineHeight="single">{row.name}</Text>
                  {row.message && <TextSmall className="muted">{row.message}</TextSmall>}
                </TableCell>
                <TableCell>
                  <Tag scheme={t.scheme} variant="secondary">
                    {t.text}
                  </Tag>
                </TableCell>
                <TableCell align="right">{row.items}</TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>

      <TextSmallStrong>Log</TextSmallStrong>
      <div className="monitor-log" role="log" aria-live="polite" ref={logBox}>
        {(progress?.log ?? []).map((line, i) => (
          <TextCode key={i}>{line}</TextCode>
        ))}
        {!progress?.log.length && <TextSmall className="muted">Nothing logged yet.</TextSmall>}
      </div>
    </div>
  );
}

function Counter({ label, value }: { label: string; value: number }) {
  return (
    <div className="counter">
      <TextHeading elementType="p">{value}</TextHeading>
      <TextSmall className="muted">{label}</TextSmall>
    </div>
  );
}
