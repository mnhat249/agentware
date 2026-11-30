// Sample data for `npm run dev` in a browser and for screenshot tests. The titles are real
// stories from a run on 2026-11-30 (docs/ui/FIGMA_PLAN.md); counts are illustrative.
import { bindReaderFake, fakePreferences, learnFake } from "./fake/learn";
import { paperFake } from "./fake/paper";
import type {
  Api,
  AppState,
  RunProgress,
  RunStatus,
  RunSummary,
  StoryCard,
  StoryDetail,
  StoryFilter,
  ReaderStatus,
  SourceView,
  Settings,
  Term,
  Topic,
} from "./types";

const term = (id: number, t: string, explanation: string, status: string, fields: string[], expansion: string | null = null, mentions = 3): Term => ({
  id,
  term: t,
  expansion,
  explanation,
  aliases: [],
  fields,
  status,
  mention_count: mentions,
  created_at: "2026-11-29T08:00:00+00:00",
});

const terms: Term[] = [
  term(1, "MoE", "A model made of many expert sub-networks; each token uses only a few of them, so it runs cheaper than its size suggests.", "curated", ["DL", "NLP"], "Mixture of Experts", 12),
  term(2, "RAG", "The model looks up documents first and answers from them, which reduces made-up answers.", "curated", ["NLP"], "Retrieval-Augmented Generation", 9),
  term(3, "LoRA", "A cheap way to fine-tune a big model by training small extra matrices instead of all weights.", "curated", ["DL"], "Low-Rank Adaptation", 7),
  term(4, "GGUF", "A file format for running quantized models locally with llama.cpp.", "auto", ["NLP"], null, 4),
  term(5, "VLM", "A model that reads images and text together.", "auto", ["Multimodal", "CV"], "Vision-Language Model", 2),
];

let topics: Topic[] = [{ name: "Robots", keywords: ["humanoid", "robot arm"] }];

let sourceList: SourceView[] = [
  { source_id: "hackernews", name: "Hacker News", kind: "hackernews", enabled: true, state: "ok", message: null, last_ok_at: "2026-11-30T09:00:00+00:00", paused_until: null, last_item_count: 29, custom: false },
  { source_id: "huggingface", name: "Hugging Face", kind: "huggingface", enabled: true, state: "ok", message: null, last_ok_at: "2026-11-30T09:00:00+00:00", paused_until: null, last_item_count: 41, custom: false },
  { source_id: "rss:deepmind", name: "Google DeepMind", kind: "rss", enabled: true, state: "ok", message: null, last_ok_at: "2026-11-30T09:00:00+00:00", paused_until: null, last_item_count: 0, custom: false },
  { source_id: "bluesky:hf.co", name: "Bluesky: hf.co", kind: "bluesky", enabled: false, state: "ok", message: null, last_ok_at: null, paused_until: null, last_item_count: 0, custom: false },
  { source_id: "rss:custom:old", name: "My old feed", kind: "rss", enabled: true, state: "paused", message: "HTTP 404 - feed moved?", last_ok_at: "2026-11-28T09:00:00+00:00", paused_until: "2026-11-30T15:00:00+00:00", last_item_count: 0, custom: true },
];

let settings: Settings = {
  interval_min: 60,
  retention_days: 30,
  notify: { max_per_hour: 3, max_per_day: 15, quiet_hours_start: "23:00", quiet_hours_end: "07:00" },
};
let paused = false;
// `?fake&checking` starts with a check running (first briefing); otherwise it has finished.
let checkTicks = new URLSearchParams(globalThis.location?.search ?? "").has("checking") ? 0 : 99;
let topicsOff = new Set<string>(["RL"]);
const TOPIC_NAMES: Record<string, string> = {
  NLP: "Language models",
  CV: "Computer vision",
  "Speech/Audio": "Speech & audio",
  Generative: "Image & video generation",
  Multimodal: "Multimodal AI",
  Robotics: "Robotics",
  Agents: "AI agents",
  "AI Safety": "AI safety",
  ML: "Machine learning",
  DL: "Deep learning",
  RL: "Reinforcement learning",
  "MLOps/Infra": "Tools & infrastructure",
};
// `?fake&first` shows the first-run onboarding; plain `?fake` starts on the Feed.
let onboarded = !new URLSearchParams(globalThis.location?.search ?? "").has("first");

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
  card(1, "hot", "Claude and I found a dwarf planet candidate", ["Hacker News"], ["Agents"], 5, {
    summary_status: "done",
    pending_reason: null,
    intro: "An astronomer used an AI assistant to sift survey images and flagged a likely new dwarf planet.",
  }),
  card(2, "hot", "The End of Robot Learning and the Last Research Agenda", ["Hacker News"], ["Robotics"], 7, {
    summary_status: "done",
    pending_reason: null,
    intro: "A researcher argues robot learning has hit its limits and proposes what labs should study next.",
  }),
  card(3, "hot", "TrojanMaxxing: One-shotting VLM backdoors with weight-space programming", ["Hacker News"], ["Multimodal"], 9, { read: true }),
  card(4, "notable", "Supercharging transformer residual connections", ["Google Research", "Bluesky"], [], 30, { saved: true }),
  card(5, "notable", "Crowdsourcing AI Agents to Solve P Equals NP", ["Hacker News"], ["Agents"], 11),
  card(6, "none", "Inkling-2-Mini (6 quantized uploads merged)", ["Hugging Face"], ["NLP"], 20, {
    summary_status: "done",
    pending_reason: null,
    intro: "Six GGUF and LoRA uploads of one small language model, merged into a single story.",
  }),
  card(7, "none", "Gemma 3 QAT checkpoints", ["Hugging Face"], ["NLP"], 22),
];

let filter: StoryFilter = { read: "all", source: null, topic: null, field: null };
bindReaderFake(stories);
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
    "Started checking for news (you pressed Check now)",
    "Hacker News: 29 posts",
    "Hugging Face: 41 posts",
    "My old feed didn't answer — it's retried next time",
    "Skipped “Free course on LLMs” — a course or tutorial",
    "“Base-7B-GGUF” was the same story as another one — merged",
    "Wrote 5 summaries",
  ],
  next_after: 12,
});

const appState = (): AppState => ({
  states: [...(killed ? ["killed"] : []), "no_ai_key", ...(paused ? ["paused"] : [])],
  primary: killed ? "killed" : "no_ai_key",
  message: killed
    ? "Stopped. No runs will start until you resume."
    : "Summaries are off until you add a free Gemini key. Stories still arrive.",
  action: killed ? "resume" : "key_help",
  next_run_at: "2026-11-30T14:00:00+00:00",
  run_state: killed ? "killed" : "idle",
});

const findTerms = (text: string) =>
  terms.flatMap((t) => {
    const start = text.indexOf(t.term);
    return start < 0 ? [] : [{ start, end: start + t.term.length, term_id: t.id, text: t.term }];
  }).sort((a, b) => a.start - b.start);

const detail = (c: StoryCard): StoryDetail => ({
  card: { ...c, read: true },
  whats_new: c.summary_status === "done" ? "Quantized builds for laptops, from 2 to 8 bits." : null,
  what_for: c.summary_status === "done" ? "Running the model locally without a GPU." : null,
  model: c.summary_status === "done" ? "gemini-3.5-flash-lite" : null,
  links: c.sources.map((s, i) => ({
    source_id: s.toLowerCase().replace(/\W+/g, ""),
    name: s,
    url: `https://example.org/story/${c.id}/${i}`,
  })),
  feed_text:
    "Shown because no summary exists yet. This is the first lines of the item as the source published them.",
  intro_terms: findTerms(c.intro ?? ""),
});

export const fakeApi: Api = {
  ...paperFake,
  ...learnFake,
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
      topics: topics.map((t) => t.name),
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
    if (c.saved) await learnFake.remove_queue_item(id);
    else await learnFake.set_queue_item(id, "week", "");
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
  async list_runs(): Promise<RunSummary[]> {
    return [
      { id: "r_20261130_0900", started_at: "2026-11-30T09:00:00+00:00", finished_at: null, status: "running", counts: { items: 391 }, has_trace: true },
      { id: "r_20261130_0800", started_at: "2026-11-30T08:00:00+00:00", finished_at: "2026-11-30T08:03:10+00:00", status: "ok", counts: { items: 388, new_stories: 12, sources_failed: 1 }, has_trace: true },
      { id: "r_20261130_0700", started_at: "2026-11-30T07:00:00+00:00", finished_at: "2026-11-30T07:00:40+00:00", status: "killed", counts: { items: 80 }, has_trace: true },
    ];
  },
  async pause_schedule() {
    paused = true;
  },
  async resume_schedule() {
    paused = false;
  },
  async usage_today() {
    return [
      { provider: "gemini", requests: 23, tokens: 41000, exhausted: false },
      { provider: "groq", requests: 0, tokens: 0, exhausted: false },
    ];
  },
  async key_status() {
    return { GEMINI_API_KEY: false, GROQ_API_KEY: false, KEENABLE_API_KEY: false };
  },
  async get_settings() {
    return settings;
  },
  async update_settings(changes) {
    const merged = { ...settings, ...changes, notify: { ...settings.notify, ...((changes.notify as object) ?? {}) } } as Settings;
    if (merged.interval_min < 5 || merged.interval_min > 1440)
      return { ok: false, errors: ["interval_min: Input should be between 5 and 1440"], settings };
    settings = merged;
    return { ok: true, errors: [], settings };
  },
  async topics() {
    return topics;
  },
  async add_topic(name, keywords) {
    const words = keywords.split(",").map((w) => w.trim()).filter(Boolean);
    if (!name.trim()) return { ok: false, error: "A topic needs a name." };
    if (!words.length) return { ok: false, error: "A topic needs at least one keyword." };
    topics = [...topics.filter((t) => t.name !== name), { name, keywords: words }];
    return { ok: true };
  },
  async remove_topic(name) {
    topics = topics.filter((t) => t.name !== name);
    return { ok: true };
  },
  async sources() {
    return sourceList;
  },
  async set_source_enabled(id, enabled) {
    sourceList = sourceList.map((s) => (s.source_id === id ? { ...s, enabled } : s));
    return { ok: true };
  },
  async add_custom_feed(id, name, url) {
    if (!/^https?:\/\//.test(url)) return { ok: false, error: "The feed URL must start with http:// or https://." };
    sourceList = [...sourceList, { source_id: `rss:custom:${id}`, name, kind: "rss", enabled: true, state: "ok", message: "added — checked on the next run", last_ok_at: null, paused_until: null, last_item_count: 0, custom: true }];
    return { ok: true };
  },
  async remove_custom_feed(sourceId) {
    sourceList = sourceList.filter((s) => s.source_id !== sourceId);
    return { ok: true };
  },
  async glossary_search(query, field) {
    const q = query.trim().toLowerCase();
    return terms.filter(
      (t) =>
        t.status !== "rejected" &&
        (!q || t.term.toLowerCase().includes(q) || (t.expansion ?? "").toLowerCase().includes(q)) &&
        (!field || t.fields.includes(field)),
    );
  },
  async get_term(id) {
    const t = terms.find((x) => x.id === id);
    return t ? { term: t, stories: [{ id: 6, title: stories[5].title }] } : null;
  },
  async review_queue() {
    return terms.filter((t) => t.status === "auto");
  },
  async review_term(id, decision) {
    const t = terms.find((x) => x.id === id);
    if (t) t.status = decision === "approve" ? "approved" : "rejected";
    return { ok: true };
  },
  async start_agent() {
    return { ok: true, started: false };
  },
  async onboarding() {
    return { done: onboarded, keys: await this.key_status() };
  },
  async finish_onboarding(startRun) {
    onboarded = true;
    return { ok: true, run: startRun ? "requested" : null, started: startRun };
  },

  // --- reader flow (redesign) ---------------------------------------------------
  async setup_state() {
    return {
      done: onboarded,
      summaries: "on",
      topics: Object.entries(TOPIC_NAMES).map(([id, name]) => ({ id, name, on: !topicsOff.has(id) })),
      interval_min: settings.interval_min,
      notify: settings.notify.max_per_day > 0,
    };
  },
  async finish_setup(off, intervalMin, notify, start) {
    topicsOff = new Set(off);
    settings = { ...settings, interval_min: intervalMin, notify: { ...settings.notify, max_per_day: notify ? 3 : 0 } };
    onboarded = true;
    if (start) checkTicks = 0;
    return { ok: true, check: start ? "requested" : null };
  },
  async ensure_agent() {
    return { ok: true };
  },
  async status() {
    return readerStatus();
  },
  async check_now() {
    checkTicks = 0;
    return { check: killed ? "killed" : "requested", agent_started: false };
  },
  async stop_agent() {
    killed = true;
    return readerStatus();
  },
  async start_agent_again() {
    killed = false;
    return readerStatus();
  },
  async activity() {
    const s = readerStatus();
    return {
      status: s,
      now: {
        items: Math.min(140, 40 + checkTicks * 25),
        sources_total: 20,
        sources_ok: Math.min(19, 5 + checkTicks * 3),
        sources_failed: ["My old feed"],
        merged: checkTicks > 2 ? 37 : 0,
        dropped: checkTicks > 2 ? 18 : 0,
        new_stories: checkTicks > 2 ? 12 : 0,
        finished: s.state !== "checking",
      },
      updates: [
        { source_id: "arxiv", source: "arXiv", state: "ok", fetched: 100, new: [{ id: stories[0].id, title: stories[0].title }, { id: stories[1].id, title: stories[1].title }, { id: stories[2].id, title: stories[2].title }], more: 0 },
        { source_id: "hackernews", source: "Hacker News", state: "ok", fetched: 30, new: [{ id: stories[3].id, title: stories[3].title }], more: 0 },
        { source_id: "rss:deepmind", source: "Google DeepMind", state: s.state === "checking" ? "running" : "ok", fetched: 12, new: [], more: 0 },
        { source_id: "rss:custom:old", source: "My old feed", state: "error", fetched: 0, new: [], more: 0 },
      ],
      history: [
        { started_at: "2026-11-30T08:00:00+00:00", result: "ok", new_stories: 12, problems: 1 },
        { started_at: "2026-11-30T07:00:00+00:00", result: "killed", new_stories: 0, problems: 0 },
      ],
    };
  },
  async briefing(topic, profile) {
    const pick = stories.filter((s) =>
      topic ? s.fields.includes(topic) : !s.fields.length || s.fields.some((f) => !topicsOff.has(f)),
    );
    const top = pick.filter((s) => s.age_hours < 24).slice(0, 3);
    const rest = pick.filter((s) => !top.includes(s));
    const card = (s: StoryCard) => {
      const pref = fakePreferences(s.id, profile);
      return { ...s, topic: s.fields[0] ? TOPIC_NAMES[s.fields[0]] ?? s.fields[0] : null,
        profile_id: pref.profile_id, feedback: pref.vote, why: pref.why };
    };
    return { status: readerStatus(), summaries: "on", top: top.map(card), stories: rest.map(card),
      topic_names: TOPIC_NAMES, profile_id: fakePreferences(0, profile).profile_id, important: [], catch_up: null };
  },
  async saved() {
    return stories.filter((s) => s.saved).map((s) => ({ ...s, topic: s.fields[0] ? TOPIC_NAMES[s.fields[0]] ?? null : null }));
  },
  async term(id) {
    const t = terms.find((x) => x.id === id);
    return t ? { id: t.id, term: t.term, expansion: t.expansion, meaning: t.explanation } : null;
  },
  async followed_topics() {
    return {
      topics: Object.entries(TOPIC_NAMES).map(([id, name]) => ({ id, name, on: !topicsOff.has(id) })),
      own: topics,
    };
  },
  async set_topic_followed(id, on) {
    if (on) topicsOff.delete(id);
    else topicsOff.add(id);
    return { ok: true };
  },
  async add_feed(url) {
    if (!/^https?:\/\//.test(url)) return { ok: false, error: "The feed URL must start with http:// or https://." };
    const name = new URL(url).hostname.replace(/^www\./, "");
    return this.add_custom_feed(name.replace(/\W+/g, "-"), name, url).then((r) => ({ ...r, name }));
  },
  async open_log_folder() {
    return { ok: true };
  },
  async open_data_folder() {
    return { ok: true };
  },
  async summaries() {
    return "on";
  },
};

function readerStatus(): ReaderStatus {
  checkTicks += 1;
  const checking = !killed && checkTicks < 10;
  return {
    state: killed ? "stopped" : checking ? "checking" : paused ? "paused" : "waiting",
    step: checking ? (checkTicks < 3 ? "collect" : checkTicks < 6 ? "pipeline" : "summarize") : null,
    next_check_at: "2026-11-30T14:00:00+00:00",
    updated_at: "2026-11-30T13:00:00+00:00",
    last_result: "ok",
    offline: false,
  };
}
