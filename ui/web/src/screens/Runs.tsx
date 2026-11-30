// Run history (audit trail): every run with its status and counts; traces are in traces/.
import {
  Table,
  TableBody,
  TableCell,
  TableColumn,
  TableHead,
  TableRow,
  Tag,
  TextSmall,
} from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import { BackBar } from "../components/BackBar";
import type { RunSummary } from "../types";

const STATUS: Record<string, { text: string; scheme: "positive" | "brand" | "danger" | "warning" | "neutral" }> = {
  ok: { text: "OK", scheme: "positive" },
  running: { text: "Running", scheme: "brand" },
  partial: { text: "Partial", scheme: "warning" },
  failed: { text: "Failed", scheme: "danger" },
  killed: { text: "Stopped", scheme: "danger" },
};

function when(iso: string): string {
  return new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

function duration(r: RunSummary): string {
  if (!r.finished_at) return "—";
  const s = Math.round((new Date(r.finished_at).getTime() - new Date(r.started_at).getTime()) / 1000);
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
}

export function Runs({ onBack, onMonitor }: { onBack: () => void; onMonitor: () => void }) {
  const [runs, setRuns] = useState<RunSummary[]>([]);
  useEffect(() => {
    void api().then((a) => a.list_runs(30).then(setRuns));
  }, []);

  return (
    <div className="monitor">
      <BackBar
        title="Runs"
        subtitle="Every run leaves a trace file in traces/ (audit trail)"
        onBack={onBack}
      />
      <Table aria-label="Recent runs" dense striped onRowAction={(key) => key === runs[0]?.id && onMonitor()}>
        <TableHead>
          <TableColumn isRowHeader>Started</TableColumn>
          <TableColumn>Status</TableColumn>
          <TableColumn align="right">Items</TableColumn>
          <TableColumn align="right">Took</TableColumn>
        </TableHead>
        <TableBody renderEmptyState={() => <TextSmall className="muted">No runs yet.</TextSmall>}>
          {runs.map((r) => {
            const st = STATUS[r.status] ?? { text: r.status, scheme: "neutral" as const };
            return (
              <TableRow key={r.id} id={r.id}>
                <TableCell>{when(r.started_at)}</TableCell>
                <TableCell>
                  <Tag scheme={st.scheme} variant="secondary">
                    {st.text}
                  </Tag>
                </TableCell>
                <TableCell align="right">{r.counts.items ?? 0}</TableCell>
                <TableCell align="right">{duration(r)}</TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      <TextSmall className="muted">Open the newest run to watch it live in the Run monitor.</TextSmall>
    </div>
  );
}
