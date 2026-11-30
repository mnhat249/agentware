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
  topics: string[];
}

export interface Result {
  ok: boolean;
  error?: string;
}

export interface Term {
  id: number;
  term: string;
  expansion: string | null;
  explanation: string;
  aliases: string[];
  fields: string[];
  status: "auto" | "curated" | "approved" | "rejected" | string;
  mention_count: number;
  created_at: string;
}

export interface TermDetail {
  term: Term;
  stories: { id: number; title: string }[];
}

export interface SourceView {
  source_id: string;
  name: string;
  kind: string;
  enabled: boolean;
  state: "ok" | "paused" | "error" | string;
  message: string | null;
  last_ok_at: string | null;
  paused_until: string | null;
  last_item_count: number;
  custom: boolean;
}

export interface RunSummary {
  id: string;
  started_at: string;
  finished_at: string | null;
  status: string;
  counts: Record<string, number>;
  has_trace: boolean;
}

export interface UsageLine {
  provider: string;
  requests: number;
  tokens: number;
  exhausted: boolean;
}

export interface Topic {
  name: string;
  keywords: string[];
}

export interface Settings {
  interval_min: number;
  retention_days: number;
  notify: {
    max_per_hour: number;
    max_per_day: number;
    quiet_hours_start: string;
    quiet_hours_end: string;
  };
  [key: string]: unknown;
}

export interface SettingsResult {
  ok: boolean;
  errors: string[];
  settings: Settings;
}

// --- redesigned reader flow (docs/ui/redesign) -------------------------------------

export type AgentState = "checking" | "waiting" | "paused" | "stopped" | "not_responding" | "starting";

export interface ReaderStatus {
  state: AgentState;
  paused?: boolean;
  step: string | null;
  next_check_at: string | null;
  updated_at: string | null;
  last_result: string | null;
  offline: boolean;
}

export interface ReaderCard extends StoryCard {
  topic: string | null;
}

export interface Briefing {
  status: ReaderStatus;
  summaries: "on" | "off";
  top: ReaderCard[];
  stories: ReaderCard[];
  topic_names: Record<string, string>;
}

export interface FollowTopic {
  id: string;
  name: string;
  on: boolean;
}

export interface SetupState {
  done: boolean;
  summaries: "on" | "off";
  topics: FollowTopic[];
  interval_min: number;
  notify: boolean;
}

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

export interface TermMeaning {
  id: number;
  term: string;
  expansion: string | null;
  meaning: string;
}

export interface ReaderApi {
  setup_state(): Promise<SetupState>;
  finish_setup(topicsOff: string[], intervalMin: number, notify: boolean, start: boolean): Promise<Result & { check?: string | null }>;
  ensure_agent(): Promise<Result>;
  status(): Promise<ReaderStatus>;
  check_now(): Promise<{ check: string; agent_started: boolean }>;
  stop_agent(): Promise<ReaderStatus>;
  start_agent_again(): Promise<ReaderStatus>;
  activity(): Promise<ActivityView>;
  briefing(topic: string | null): Promise<Briefing>;
  saved(): Promise<ReaderCard[]>;
  term(id: number): Promise<TermMeaning | null>;
  followed_topics(): Promise<{ topics: FollowTopic[]; own: Topic[] }>;
  set_topic_followed(id: string, on: boolean): Promise<Result>;
  add_feed(url: string): Promise<Result & { name?: string }>;
  open_log_folder(): Promise<Result>;
  open_data_folder(): Promise<Result>;
  summaries(): Promise<"on" | "off">;
}

export interface Api extends ReaderApi {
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
  list_runs(limit: number): Promise<RunSummary[]>;
  pause_schedule(): Promise<void>;
  resume_schedule(): Promise<void>;
  usage_today(): Promise<UsageLine[]>;
  key_status(): Promise<Record<string, boolean>>;
  get_settings(): Promise<Settings>;
  update_settings(changes: Record<string, unknown>): Promise<SettingsResult>;
  topics(): Promise<Topic[]>;
  add_topic(name: string, keywords: string): Promise<Result>;
  remove_topic(name: string): Promise<Result>;
  sources(): Promise<SourceView[]>;
  set_source_enabled(id: string, enabled: boolean): Promise<Result>;
  add_custom_feed(id: string, name: string, url: string): Promise<Result>;
  remove_custom_feed(sourceId: string): Promise<Result>;
  glossary_search(query: string, field: string | null): Promise<Term[]>;
  get_term(id: number): Promise<TermDetail | null>;
  review_queue(): Promise<Term[]>;
  review_term(id: number, decision: "approve" | "reject"): Promise<Result>;
  start_agent(): Promise<Result & { started?: boolean }>;
  onboarding(): Promise<{ done: boolean; keys: Record<string, boolean> }>;
  finish_onboarding(startRun: boolean): Promise<Result & { run: string | null; started?: boolean }>;
}
