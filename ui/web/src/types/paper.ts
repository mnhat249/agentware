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

export interface ThreadSummary {
  id: number;
  name: string;
  keywords: string[];
  papers: number;
  new: number;
  total: number;
}

export interface ThreadPaper {
  arxiv_id: string;
  seed: boolean;
  title: string;
  story_id: number | null;
  year: number | null;
}

export interface ThreadView {
  id: number;
  name: string;
  keywords: string[];
  papers: ThreadPaper[];
  timeline: { id: number; title: string; first_seen_at: string; is_new: boolean }[];
  /** New papers that cite at least two of the thread's seed papers. */
  scoops: { arxiv_id: string; title: string; cites: number; story_id: number | null }[];
}

export interface Neighbor {
  arxiv_id: string;
  title: string;
  year: number | null;
  influential: boolean;
  story_id: number | null;
}

export interface PaperNeighbors {
  earlier: Neighbor[];
  later: Neighbor[];
  authors: { id: string; name: string; followed: boolean }[];
}

export interface FollowedView {
  authors: { id: string; name: string }[];
  papers: { arxiv_id: string; title: string; story_id: number | null; who: string[] }[];
}

type Done = { ok: boolean; error?: string };

export interface BoardPaper {
  arxiv_id: string;
  title: string;
  key: string | null;
}

export interface BoardView {
  claims: { id: number; text: string; papers: BoardPaper[] }[];
  unplaced: BoardPaper[];
}

export interface ExportResult {
  ok: boolean;
  error?: string;
  path?: string;
  bib_path?: string;
  count?: number;
  skipped?: number;
}

export interface CompareView {
  ok: boolean;
  error?: string;
  papers: {
    story_id: number;
    title: string;
    year: number | null;
    venue: string | null;
    tldr: string | null;
    citations: number | null;
    code_url: string | null;
    fields: Partial<Record<"problem" | "method" | "data" | "results" | "limitations", CardField | null>>;
  }[];
}

export interface PaperApi {
  export_bibtex(scope: "saved" | "thread" | "stories", ref?: number | number[]): Promise<ExportResult>;
  comparable_papers(): Promise<{ story_id: number; title: string; year: number | null }[]>;
  compare_papers(storyIds: number[]): Promise<CompareView>;
  board(threadId: number): Promise<BoardView>;
  add_claim(threadId: number, text: string): Promise<{ ok: boolean; error?: string }>;
  delete_claim(claimId: number): Promise<{ ok: boolean; error?: string }>;
  assign_claim_paper(claimId: number, arxivId: string, on: boolean): Promise<{ ok: boolean; error?: string }>;
  export_board(threadId: number): Promise<ExportResult>;
  threads(): Promise<ThreadSummary[]>;
  thread(id: number): Promise<ThreadView | null>;
  create_thread(name: string, keywords: string[], seeds: string[]): Promise<Done & { id?: number }>;
  add_thread_paper(id: number, ref: string): Promise<Done>;
  delete_thread(id: number): Promise<Done>;
  set_author_followed(id: string, name: string, follow: boolean): Promise<Done>;
  followed_authors(): Promise<FollowedView>;
  paper_neighbors(storyId: number): Promise<PaperNeighbors | null>;
  paper_card(storyId: number): Promise<PaperCardView | null>;
  open_paper_link(storyId: number, url: string): Promise<{ ok: boolean; error?: string }>;
  activity(): Promise<ActivityView>;
  scholar_status(): Promise<ScholarStatus>;
}
