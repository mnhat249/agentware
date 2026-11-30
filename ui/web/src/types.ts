// Shapes returned by the Python bridge (src/agentware/ui/bridge.py → agentware.app).

export type ReadFilter = "all" | "unread" | "saved";

export interface StoryFilter {
  read: ReadFilter;
  source: string | null;
  topic: string | null;
  field: string | null;
}

export interface StoryCard {
  id: number;
  label: "hot" | "notable" | "none" | string;
  title: string;
  original_title: string;
  intro: string | null;
  summary_status: "done" | "pending" | "failed" | "none" | string;
  pending_reason: string | null;
  fields: string[];
  topics: string[];
  sources: string[];
  n_sources: number;
  age_hours: number;
  read: boolean;
  saved: boolean;
  score: number;
}

export interface StoryPage {
  items: StoryCard[];
  page: number;
  pages: number;
  total: number;
  filter: StoryFilter;
}

export interface SourceLink {
  source_id: string;
  name: string;
  url: string;
}

export interface StoryDetail {
  card: StoryCard;
  whats_new: string | null;
  what_for: string | null;
  model: string | null;
  links: SourceLink[];
  feed_text: string;
  intro_terms: { start: number; end: number; term_id: number; text: string }[];
}

export interface AppState {
  states: string[];
  primary: string;
  message: string;
  action: string | null;
  next_run_at: string | null;
  run_state: string;
}

export interface RunStatus {
  state: "idle" | "running" | "paused" | "killed" | "stale" | "not_running" | string;
  run_id: string | null;
  step: string | null;
  source: string | null;
  items: number;
  llm_calls: number;
  usage: Record<string, number>;
  last_error: string | null;
  next_run_at: string | null;
  updated_at: string | null;
  kill_switch: boolean;
}

export interface SourceRow {
  source_id: string;
  name: string;
  state: "running" | "ok" | "error" | "skipped" | string;
  items: number;
  message: string | null;
  ms: number | null;
}

export interface RunProgress {
  run_id: string;
  finished: boolean;
  status: string | null;
  sources: SourceRow[];
  dropped: Record<string, number>;
  merged: number;
  new_stories: number;
  probation: number;
  llm_calls: number;
  log: string[];
  next_after: number;
}

export interface FilterOptions {
  sources: { id: string; name: string }[];
  fields: string[];
}

export interface Result {
  ok: boolean;
  error?: string;
}

export interface Api {
  app_state(): Promise<AppState>;
  filter_options(): Promise<FilterOptions>;
  list_stories(filt: StoryFilter | null, page: number): Promise<StoryPage>;
  open_story(id: number): Promise<StoryDetail | null>;
  mark_unread(id: number): Promise<void>;
  toggle_saved(id: number): Promise<boolean>;
  open_link(id: number, url: string): Promise<Result>;
  run_now(): Promise<"requested" | "already_running" | "killed" | string>;
  stop(): Promise<RunStatus>;
  resume(): Promise<RunStatus>;
  run_status(): Promise<RunStatus>;
  run_progress(runId: string): Promise<RunProgress>;
}
