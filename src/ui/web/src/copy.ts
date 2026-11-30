// Reader-facing words (docs/ui/redesign/UX-FLOWS.md "Copy deck"). Keep engineering words
// (run, serve, trace, pipeline, field, items…) out of everything in this file.
import type { ReaderStatus } from "./types";

export function clock(iso: string | null): string {
  if (!iso) return "";
  return new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(new Date(iso));
}

const STEP_TEXT: Record<string, string> = {
  collect: "Checking your sources…",
  pipeline: "Removing duplicates and off-topic posts…",
  summarize: "Writing summaries…",
  scholar: "Looking up paper details…",
  deliver: "Saving your briefing…",
};

/** The status line under the app name. */
export function statusLine(s: ReaderStatus | null): string {
  if (!s) return "";
  switch (s.state) {
    case "checking":
      return STEP_TEXT[s.step ?? ""] ?? "Checking for news…";
    case "stopped":
      return "Stopped — nothing new will arrive";
    case "paused":
      return "Paused — automatic checks are off";
    case "not_responding":
      return "Not responding";
    case "starting":
      return "Starting…";
    default: {
      const parts = [];
      if (s.updated_at) parts.push(`Updated ${clock(s.updated_at)}`);
      if (s.next_check_at) parts.push(`next ${clock(s.next_check_at)}`);
      return parts.join(" · ") || "Waiting for the first check";
    }
  }
}

/** Plain names for the agent's 12 fields (same as `ui/reader.py` TOPIC_NAMES). */
export const TOPIC_NAMES: Record<string, string> = {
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

export function topicName(id: string | undefined): string | undefined {
  return id === undefined ? undefined : (TOPIC_NAMES[id] ?? id);
}

export function sourcesLabel(n: number): string {
  return `${n} ${n === 1 ? "source" : "sources"}`;
}

export function age(hours: number): string {
  if (hours < 1) return "just now";
  if (hours < 24) return `${Math.round(hours)} h ago`;
  const days = Math.round(hours / 24);
  return days === 1 ? "yesterday" : `${days} days ago`;
}

/** Calendar days between today and a story first seen ``hours`` ago (0 = today). */
export function daysAgo(hours: number, now = new Date()): number {
  const seen = new Date(now.getTime() - hours * 3_600_000);
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const startOfSeen = new Date(seen.getFullYear(), seen.getMonth(), seen.getDate()).getTime();
  return Math.max(0, Math.round((startOfToday - startOfSeen) / 86_400_000));
}

/** Group label for that day, by the reader's local calendar. */
export function dayLabel(days: number, now = new Date()): string {
  if (days === 0) return "Earlier today";
  if (days === 1) return "Yesterday";
  const day = new Date(now.getFullYear(), now.getMonth(), now.getDate() - days);
  return new Intl.DateTimeFormat(undefined, { weekday: "long" }).format(day);
}
