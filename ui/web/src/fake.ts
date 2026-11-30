// Sample data for `npm run dev` in a browser and for screenshot tests. The titles are real
// stories from a run on 2026-11-30 (docs/ui/FIGMA_PLAN.md); counts are illustrative.
import type {
  Api,
  AppState,
  RunProgress,
  RunStatus,
  StoryCard,
  StoryDetail,
  StoryFilter,
} from "./types";

const card = (
  id: number,
  label: string,
  title: string,
  sources: string[],
  fields: string[],
  age: number,
  extra: Partial<StoryCard> = {},
): StoryCard => ({
  id,
  label,
  title,
  original_title: title,
  intro: null,
  summary_status: "pending",
  pending_reason: "no API key set",
  fields,
  topics: [],
  sources,
  n_sources: sources.length,
  age_hours: age,
  read: false,
  saved: false,
  score: 100 - id,
  ...extra,
});

const stories: StoryCard[] = [
  card(1, "hot", "Claude and I found a dwarf planet candidate", ["Hacker News"], [], 5),
  card(2, "hot", "The End of Robot Learning and the Last Research Agenda", ["Hacker News"], ["Robotics"], 7),
  card(3, "hot", "TrojanMaxxing: One-shotting VLM backdoors with weight-space programming", ["Hacker News"], ["Multimodal"], 9, { read: true }),
  card(4, "notable", "Supercharging transformer residual connections", ["Google Research", "Bluesky"], [], 30, { saved: true }),
  card(5, "notable", "Crowdsourcing AI Agents to Solve P Equals NP", ["Hacker News"], ["Agents"], 11),
  card(6, "none", "Inkling-2-Mini (6 quantized uploads merged)", ["Hugging Face"], ["NLP"], 20),
  card(7, "none", "Gemma 3 QAT checkpoints", ["Hugging Face"], ["NLP"], 22),
];

let filter: StoryFilter = { read: "all", source: null, topic: null, field: null };
let killed = false;
let tick = 0;

const status = (): RunStatus => ({
  state: killed ? "killed" : "running",
  run_id: "r_20261130_0900",
  step: ["collect", "pipeline", "summarize", "deliver"][Math.min(3, Math.floor(tick / 6))],
  source: "Hacker News",
  items: 120 + tick * 9,
  llm_calls: Math.max(0, tick - 10),
  usage: { gemini: 23 },
  last_error: null,
  next_run_at: "2026-11-30T14:00:00+00:00",
  updated_at: new Date().toISOString(),
  kill_switch: killed,
});

const progress = (): RunProgress => ({
  run_id: "r_20261130_0900",
  finished: false,
  status: null,
  sources: [
    { source_id: "hackernews", name: "Hacker News", state: "ok", items: 29, message: null, ms: 3500 },
    { source_id: "huggingface", name: "Hugging Face", state: "ok", items: 41, message: null, ms: 2100 },
    { source_id: "rss:deepmind", name: "Google DeepMind", state: "ok", items: 0, message: "not modified", ms: 400 },
    { source_id: "arxiv:cs.CL", name: "arXiv cs.CL", state: "running", items: 0, message: null, ms: null },
    { source_id: "rss:custom:broken", name: "My old feed", state: "error", items: 0, message: "HTTP 404 - feed moved?", ms: 900 },
    { source_id: "bluesky:hf.co", name: "Bluesky: hf.co", state: "skipped", items: 0, message: "disabled", ms: null },
  ],
  dropped: { course: 4, off_topic: 11, duplicate: 23 },
  merged: 17,
  new_stories: 9,
  probation: 2,
  llm_calls: 3,
  log: [
    "Run started (run now)",
    "Hacker News: 29 items in 3.5 s",
    "Hugging Face: 41 items in 2.1 s",
    "Google DeepMind: not modified",
    "My old feed: HTTP 404 - feed moved?",
    "Dropped \"Free course on LLMs\" (course)",
    "Merged \"Base-7B-GGUF\" into an existing story (entity key)",
    "Summarized 5 stories with gemini (1,200 tokens)",
  ],
  next_after: 12,
});

const appState = (): AppState => ({
  states: killed ? ["killed", "no_ai_key"] : ["no_ai_key"],
  primary: killed ? "killed" : "no_ai_key",
  message: killed
    ? "Stopped. No runs will start until you resume."
    : "Summaries are off until you add a free Gemini key. Stories still arrive.",
  action: killed ? "resume" : "key_help",
  next_run_at: "2026-11-30T14:00:00+00:00",
  run_state: killed ? "killed" : "idle",
});

const detail = (c: StoryCard): StoryDetail => ({
  card: { ...c, read: true },
  whats_new: null,
  what_for: null,
  model: null,
  links: c.sources.map((s, i) => ({
    source_id: s.toLowerCase().replace(/\W+/g, ""),
    name: s,
    url: `https://example.org/story/${c.id}/${i}`,
  })),
  feed_text:
    "Shown because no summary exists yet. This is the first lines of the item as the source published them.",
  intro_terms: [],
});

export const fakeApi: Api = {
  async app_state() {
    return appState();
  },
  async filter_options() {
    return {
      sources: [
        { id: "hackernews", name: "Hacker News" },
        { id: "huggingface", name: "Hugging Face" },
        { id: "rss:googleresearch", name: "Google Research" },
      ],
      fields: ["ML", "DL", "CV", "NLP", "RL", "Robotics", "Multimodal", "Agents"],
    };
  },
  async list_stories(f, page) {
    if (f) filter = f;
    const items = stories.filter(
      (s) =>
        (filter.read === "all" ||
          (filter.read === "unread" && !s.read) ||
          (filter.read === "saved" && s.saved)) &&
        (!filter.field || s.fields.includes(filter.field)),
    );
    const pages = Math.max(1, Math.ceil(items.length / 6));
    const p = Math.min(Math.max(1, page), pages);
    return { items: items.slice((p - 1) * 6, p * 6), page: p, pages, total: items.length, filter };
  },
  async open_story(id) {
    const c = stories.find((s) => s.id === id);
    if (!c) return null;
    c.read = true;
    return detail(c);
  },
  async mark_unread(id) {
    const c = stories.find((s) => s.id === id);
    if (c) c.read = false;
  },
  async toggle_saved(id) {
    const c = stories.find((s) => s.id === id);
    if (!c) return false;
    c.saved = !c.saved;
    return c.saved;
  },
  async open_link() {
    return { ok: true };
  },
  async run_now() {
    return killed ? "killed" : "requested";
  },
  async stop() {
    killed = true;
    return status();
  },
  async resume() {
    killed = false;
    return status();
  },
  async run_status() {
    tick += 1;
    return status();
  },
  async run_progress() {
    return progress();
  },
};
