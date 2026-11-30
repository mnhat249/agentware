// Shapes for the paper & ideas features (Track 1). Add new shapes here, not in ../types.ts.
import type { ReaderStatus } from "../types";

/** What one source brought in the current or last check. */
export interface ActivityUpdate {
  source_id: string;
  source: string;
  state: "running" | "ok" | "error" | "skipped" | string;
  fetched: number;
  new: { id: number; title: string }[];
  more: number;
}

export interface ActivityView {
  status: ReaderStatus;
  now: {
    items: number;
    sources_total?: number;
    sources_ok?: number;
    sources_failed?: string[];
    merged?: number;
    dropped?: number;
    new_stories?: number;
    finished?: boolean;
  };
  updates: ActivityUpdate[];
  history: { started_at: string; result: string; new_stories: number; problems: number }[];
}

export interface ScholarStatus {
  papers: number;
  key: boolean;
}

export interface PaperApi {
  activity(): Promise<ActivityView>;
  scholar_status(): Promise<ScholarStatus>;
}
