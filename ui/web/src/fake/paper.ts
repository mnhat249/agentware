// Sample data for the paper & ideas API (Track 1). Add methods here as the features land.
import type { PaperApi } from "../types/paper";

export const paperFake: Omit<PaperApi, "activity"> = {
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
