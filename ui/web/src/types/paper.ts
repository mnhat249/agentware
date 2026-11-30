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

export interface PaperLink {
  name: string;
  url: string;
}

/** An AI-written field of the paper card with the abstract passage that backs it. */
export interface CardField {
  text: string;
  quote: string;
}

export interface PaperCardView {
  arxiv_id: string;
  tldr: string | null;
  abstract: string | null;
  venue: string | null;
  year: number | null;
  citations: number | null;
  influential: number | null;
  authors: string[];
  code_url: string | null;
  models: PaperLink[];
  datasets: PaperLink[];
  pdf_url: string;
  /** null until the agent has written the card (needs an AI key). */
  card: {
    fields: Record<"problem" | "method" | "data" | "results" | "limitations", CardField | null>;
    questions: { question: string; answer: string; quote: string }[];
    model: string;
  } | null;
  prerequisites: { id: number; term: string; expansion: string | null; meaning: string }[];
}

export interface PaperApi {
  paper_card(storyId: number): Promise<PaperCardView | null>;
  open_paper_link(storyId: number, url: string): Promise<{ ok: boolean; error?: string }>;
  activity(): Promise<ActivityView>;
  scholar_status(): Promise<ScholarStatus>;
}
