// Sample data for the paper & ideas API (Track 1). Add methods here as the features land.
import type { PaperApi, ThreadView } from "../types/paper";

let followed = false;
const sampleThread: ThreadView = {
  id: 1,
  name: "Efficient RL",
  keywords: ["offline RL", "value function"],
  papers: [
    { arxiv_id: "2611.00001", seed: true, title: "Offline RL at scale", story_id: null, year: 2026 },
    { arxiv_id: "2611.00002", seed: true, title: "Conservative Q-learning revisited", story_id: null, year: 2025 },
  ],
  timeline: [
    { id: 4, title: "Supercharging transformer residual connections", first_seen_at: "2026-11-30T07:00:00+00:00", is_new: true },
    { id: 2, title: "The End of Robot Learning and the Last Research Agenda", first_seen_at: "2026-11-28T07:00:00+00:00", is_new: false },
  ],
  scoops: [{ arxiv_id: "2611.50000", title: "Pessimism helps offline agents", cites: 2, story_id: null }],
};

export const paperFake: Omit<PaperApi, "activity"> = {
  async export_bibtex() {
    return { ok: true, path: "C:/Users/you/AppData/Local/Agentware/exports/saved.bib", count: 3, skipped: 0 };
  },
  async comparable_papers() {
    return [
      { story_id: 4, title: "Supercharging transformer residual connections", year: 2026 },
      { story_id: 2, title: "The End of Robot Learning and the Last Research Agenda", year: 2026 },
      { story_id: 3, title: "TrojanMaxxing: One-shotting VLM backdoors", year: 2025 },
    ];
  },
  async compare_papers(ids) {
    if (ids.length < 2 || ids.length > 4) return { ok: false, error: "Pick two to four papers.", papers: [] };
    const q = (text: string) => ({ text, quote: "a passage copied from the abstract" });
    return {
      ok: true,
      papers: ids.map((id, i) => ({
        story_id: id,
        title: ["Supercharging transformer residual connections", "The End of Robot Learning", "TrojanMaxxing"][i] ?? `Paper ${id}`,
        year: 2026,
        venue: i === 0 ? "NeurIPS" : null,
        tldr: null,
        citations: i === 0 ? 12 : null,
        code_url: i === 0 ? "https://github.com/ada/gatedres" : null,
        fields: {
          problem: q("Very deep transformers are hard to train."),
          method: i === 0 ? q("Adds a learned gate to each residual path.") : null,
          results: null,
        },
      })),
    };
  },
  async board() {
    return {
      claims: [
        { id: 1, text: "Methods that penalise out-of-distribution actions", papers: [{ arxiv_id: "2611.00001", title: "Offline RL at scale", key: "lovelace2026offline" }] },
        { id: 2, text: "Methods that scale the data", papers: [] },
      ],
      unplaced: [{ arxiv_id: "2611.00002", title: "Conservative Q-learning revisited", key: "kim2025conservative" }],
    };
  },
  async add_claim() {
    return { ok: true };
  },
  async delete_claim() {
    return { ok: true };
  },
  async assign_claim_paper() {
    return { ok: true };
  },
  async export_board() {
    return { ok: true, path: "C:/exports/related-work-1.md", bib_path: "C:/exports/related-work-1.bib" };
  },
  async threads() {
    return [{ id: 1, name: sampleThread.name, keywords: sampleThread.keywords, papers: 2, new: 1, total: 2 }];
  },
  async thread(id) {
    return id === 1 ? sampleThread : null;
  },
  async create_thread() {
    return { ok: true, id: 1 };
  },
  async add_thread_paper() {
    return { ok: true };
  },
  async delete_thread() {
    return { ok: true };
  },
  async set_author_followed(_id, _name, follow) {
    followed = follow;
    return { ok: true };
  },
  async followed_authors() {
    return followed
      ? { authors: [{ id: "A1", name: "Ada L." }], papers: [{ arxiv_id: "2611.00009", title: "A new paper by Ada", story_id: 4, who: ["Ada L."] }] }
      : { authors: [], papers: [] };
  },
  async paper_neighbors(storyId) {
    if (storyId !== 4) return null;
    return {
      earlier: [{ arxiv_id: "2501.00001", title: "Attention is all you need, revisited", year: 2025, influential: true, story_id: null }],
      later: [{ arxiv_id: "2611.50000", title: "Gated shortcuts at scale", year: 2026, influential: false, story_id: 2 }],
      authors: [{ id: "A1", name: "Ada L.", followed }],
    };
  },
  async paper_card(storyId) {
    if (storyId !== 4) return null;
    return {
      arxiv_id: "2611.00001",
      tldr: "Adds learned gates to residual connections so deep transformers train more stably.",
      abstract: "We study how residual connections limit very deep transformers. Our method, GatedRes, adds a learned gate to each residual path and is tested on language modelling.",
      venue: "NeurIPS",
      year: 2026,
      citations: 12,
      influential: 3,
      authors: ["Ada L.", "Bo K."],
      code_url: "https://github.com/ada/offline-rl",
      models: [{ name: "ada/orl-7b", url: "https://huggingface.co/ada/orl-7b" }],
      datasets: [],
      pdf_url: "https://arxiv.org/pdf/2611.00001",
      card: {
        model: "gemini:test",
        fields: {
          problem: { text: "Very deep transformers are hard to train.", quote: "We study how residual connections limit very deep transformers" },
          method: { text: "GatedRes adds a learned gate to each residual path.", quote: "adds a learned gate to each residual path and is tested on language modelling" },
          data: null,
          results: null,
          limitations: null,
        },
        questions: [
          { question: "What does GatedRes add?", answer: "A learned gate on each residual path.", quote: "adds a learned gate to each residual path" },
        ],
      },
      prerequisites: [{ id: 1, term: "Residual connection", expansion: null, meaning: "A shortcut that adds a layer's input to its output." }],
    };
  },
  async open_paper_link() {
    return { ok: true };
  },
  async scholar_status() {
    return { papers: 84, key: false };
  },
};
