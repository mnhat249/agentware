import type { StoryCard } from "../types";
import type { Idea, LearnApi, Profile, QueueItem, Reflection, ReviewCard, Takeaway, Vote } from "../types/learn";

let stories: StoryCard[] = [];
let active = 1;
let nextId = 2;
let reminder = false;
let profiles: Profile[] = [{ id: 1, name: "Default", description: "", seeds: [] }];
const votes = new Map<string, Vote>();
const positions = new Map<number, number>();
const queues = new Map<number, QueueItem>();
const reflections = new Map<string, string>();
const cards: ReviewCard[] = [];
const takeawayItems: Takeaway[] = [];
const ideaItems: Idea[] = [];
const today = new Date().toISOString().slice(0, 10);
const stamp = () => new Date().toISOString();
const ok = <T extends object>(value: T) => ({ ok: true as const, ...value });
const invalid = (error: string) => ({ ok: false as const, error });
const profileState = () => ok({ active, default: 1, profiles: [...profiles] });
const keyFor = (profile: number, story: number) => profile + ":" + story;
const listNotes = (story?: number | null) =>
  ok({ items: takeawayItems.filter((item) => story == null || item.story_id === story) });

export function bindReaderFake(items: StoryCard[]) {
  stories = items;
  for (const story of items) {
    if (story.saved) queues.set(story.id, {
      story_id: story.id, bucket: "week", why: "", added_at: stamp(), expires_at: null, expired: false, revision: 0,
    });
  }
}

export function fakePreferences(story: number, profile = active) {
  const vote = votes.get(keyFor(profile, story)) ?? null;
  return { profile_id: profile, vote, why: vote === "like" ? "You liked this in this profile" : null };
}

const getRating = (profile: number) => {
  const position = positions.get(profile) ?? 0;
  const limit = Math.min(stories.length, 10);
  const story = position < limit ? stories[position] : null;
  return ok({
    story: story ? { id: story.id, title: story.title, intro: story.intro } : null,
    position: Math.min(position + 1, limit), total: limit,
  });
};

const dayView = () => ok({
  day: today, done: Math.min(cards.length, 5) - cards.slice(0, 5).filter((c) => c.revision === 0).length,
  total: Math.min(5, cards.length), cards: cards.slice(0, 5).filter((c) => c.revision === 0),
});

function reflectionView(week: string | null, scope: string): Reflection {
  const last = new Date();
  last.setUTCDate(last.getUTCDate() - ((last.getUTCDay() + 6) % 7) - 7);
  const day = week ?? last.toISOString().slice(0, 10);
  return {
    week: day, scope,
    scopes: [{ id: "all", name: "All activity" }, ...profiles.map((p) => ({ id: "profile:" + p.id, name: p.name }))],
    groups: { read: [], save: [], like: [] },
    note: reflections.get(day + scope) ?? "",
  };
}

const sampleDeadline = {
  name: "Example AI Conference Submission Deadline", due_at: new Date(Date.now() + 86400_000).toISOString(),
  id: "example", all_day: 0, url: null, timezone: "UTC", kind: "submission" as const, category: "AI",
};

export const learnFake: LearnApi = {
  async list_profiles() { return profileState(); },
  async save_profile(id, name, description, seeds) {
    if (!name.trim()) return invalid("Enter a profile name.");
    const stored = { id: id ?? nextId++, name, description, seeds: seeds.map((id) => ({ id, matched: false })) };
    profiles = [...profiles.filter((p) => p.id !== stored.id), stored].sort((a, b) => a.id - b.id);
    if (id === null) active = stored.id;
    return profileState();
  },
  async select_profile(id) { active = id; return profileState(); },
  async delete_profile(id) {
    profiles = profiles.filter((profile) => profile.id !== id);
    if (id === active) active = 1;
    return profileState();
  },
  async story_preferences(id) { return ok(fakePreferences(id)); },
  async set_story_feedback(profile, story, vote) { votes.set(keyFor(profile, story), vote); return ok({ vote }); },
  async rating_session(profile) { return getRating(profile); },
  async submit_rating(profile, story, choice) {
    if (choice !== "skip") votes.set(keyFor(profile, story), choice);
    positions.set(profile, (positions.get(profile) ?? 0) + 1);
    return getRating(profile);
  },
  async mark_caught_up() { return ok({}); },
  async get_queue() {
    return ok({ items: [...queues.values()].map((item) => ({ ...item, title: stories.find((s) => s.id === item.story_id)?.title ?? "Saved story" })) });
  },
  async queue_item(story) { return ok({ item: queues.get(story) ?? null }); },
  async set_queue_item(story, bucket, why) {
    const current = queues.get(story);
    const item: QueueItem = {
      story_id: story, bucket, why, added_at: current?.added_at ?? stamp(),
      expires_at: bucket === "someday" ? new Date(Date.now() + 30 * 86400_000).toISOString() : null,
      expired: false, revision: (current?.revision ?? 0) + 1,
    };
    queues.set(story, item);
    const card = stories.find((s) => s.id === story);
    if (card) card.saved = true;
    return ok({ item });
  },
  async remove_queue_item(story) {
    queues.delete(story);
    const card = stories.find((s) => s.id === story);
    if (card) card.saved = false;
    return ok({});
  },
  async undo_queue_remove(story, bucket, reason, addedAt) {
    if (queues.has(story)) return invalid("This story changed in Saved.");
    const result = await learnFake.set_queue_item(story, bucket, reason);
    if (!result.ok) return result;
    result.item.added_at = addedAt;
    return result;
  },
  async list_takeaways(story) { return listNotes(story); },
  async save_takeaway(story, id, text, cue) {
    const previous = takeawayItems.find((item) => item.id === id);
    if (previous) { previous.text = text; previous.cue = cue; }
    else {
      const item = {
        id: nextId++, story_id: story, story_title: stories.find((s) => s.id === story)?.title ?? "Story",
        story_url: null, text, cue,
      };
      takeawayItems.push(item);
      cards.push({ id: item.id, kind: "takeaway", revision: 0, question: cue || item.story_title, answer: text, story_id: story });
    }
    return listNotes(story);
  },
  async delete_takeaway(id) {
    const index = takeawayItems.findIndex((item) => item.id === id);
    if (index >= 0) takeawayItems.splice(index, 1);
    const card = cards.findIndex((item) => item.id === id);
    if (card >= 0) cards.splice(card, 1);
    return ok({});
  },
  async record_term_open(id) {
    if (!cards.some((c) => c.id === -id)) {
      cards.push({ id: -id, kind: "term", revision: 0, question: "AI term", answer: "Recall the definition you opened.", story_id: null });
    }
    return ok({});
  },
  async get_daily_review() { return dayView(); },
  async rate_review_card(id) {
    const card = cards.find((c) => c.id === id);
    if (card) card.revision = 1;
    return dayView();
  },
  async review_reminder(enabled) {
    if (enabled !== undefined) reminder = enabled;
    return ok({ enabled: reminder });
  },
  async get_reflection(week, scope) { return ok(reflectionView(week, scope)); },
  async save_reflection(week, scope, note) {
    reflections.set(week + scope, note);
    return ok(reflectionView(week, scope));
  },
  async list_ideas(query = "", offset = 0, story) {
    const filtered = ideaItems.filter((item) => (story === undefined || item.links.some((link) => link.story_key === story))
      && (item.title + item.text).toLowerCase().includes(query.toLowerCase()));
    return ok({ ideas: filtered.slice(offset, offset + 30), next: offset + 30 < filtered.length ? offset + 30 : null });
  },
  async save_idea(id, title, text, ids) {
    const idea: Idea = {
      id: id ?? nextId++, title, text, updated_at: stamp(), links: ids.map((sid) => ({
        story_key: sid, story_id: sid, title: stories.find((story) => story.id === sid)?.title ?? "Story", url: null,
      })),
    };
    const index = ideaItems.findIndex((item) => item.id === id);
    if (index >= 0) ideaItems.splice(index, 1);
    ideaItems.unshift(idea);
    return ok({ idea });
  },
  async delete_idea(id) {
    const index = ideaItems.findIndex((idea) => idea.id === id);
    if (index >= 0) ideaItems.splice(index, 1);
    return ok({});
  },
  async export_ideas(ids) { return ok({ files: ids.map((id) => "idea-" + id + ".md"), failures: [], cancelled: false }); },
  async list_deadlines(category, kind, window, query) {
    const show = (!category || category === "AI") && (!kind || kind === "submission")
      && window !== "past" && sampleDeadline.name.toLowerCase().includes(query.toLowerCase());
    return ok({ items: show ? [sampleDeadline] : [], last_updated: stamp(), last_checked: stamp(), stale: false });
  },
  async open_conference() { return ok({}); },
  async export_deadlines() { return ok({ cancelled: false, name: "agentware-deadlines.ics" }); },
};
