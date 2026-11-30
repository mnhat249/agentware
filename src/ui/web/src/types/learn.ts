// Shapes for the reader & memory features (Track 2). Add new shapes here, not in ../types.ts.

export type Vote = "like" | "dislike" | null;
export type Bucket = "now" | "week" | "someday";
export type Grade = "again" | "hard" | "good" | "easy";
export type Reply<T extends object = object> = ({ ok: true } & T) | {
  ok: false;
  error: string;
  code?: string;
};

export interface Profiles {
  active: number;
  default: number;
  profiles: Profile[];
}

export interface Profile {
  id: number;
  name: string;
  description: string;
  seeds: { id: string; matched: boolean }[];
}

export interface Preferences {
  profile_id: number;
  vote: Vote;
  why: string | null;
}

export interface Rating {
  story: { id: number; title: string; intro: string | null } | null;
  total: number;
  position: number;
}

export interface QueueItem {
  story_id: number;
  bucket: Bucket;
  why: string;
  added_at: string;
  expires_at: string | null;
  expired: boolean;
  revision: number;
}

export interface Takeaway {
  id: number;
  story_id: number | null;
  story_title: string;
  story_url: string | null;
  text: string;
  cue: string;
}

export interface ReviewCard {
  id: number;
  kind: "takeaway" | "term";
  revision: number;
  question: string;
  answer: string;
  story_id: number | null;
}

export interface ReviewDay {
  day: string;
  done: number;
  total: number;
  cards: ReviewCard[];
}

export interface Reflection {
  week: string;
  scope: string;
  scopes: { id: string; name: string }[];
  groups: Record<"read" | "save" | "like", { story_id: number | null; title: string }[]>;
  note: string;
}

export interface Idea {
  id: number;
  title: string;
  text: string;
  updated_at: string;
  links: { story_key: number; story_id: number | null; title: string; url: string | null }[];
}

export interface Deadline {
  id: string;
  name: string;
  due_at: string;
  url: string | null;
  timezone: string;
  category: string;
  kind: "submission" | "abstract";
  all_day: number;
}

export interface DeadlineView {
  items: Deadline[];
  last_updated: string | null;
  last_checked: string | null;
  stale: boolean;
}

export interface LearnApi {
  list_profiles(): Promise<Reply<Profiles>>;
  save_profile(id: number | null, name: string, description: string, seeds: string[]): Promise<Reply<Profiles>>;
  select_profile(id: number): Promise<Reply<Profiles>>;
  delete_profile(id: number): Promise<Reply<Profiles>>;
  story_preferences(id: number): Promise<Reply<Preferences>>;
  set_story_feedback(profile: number, story: number, vote: Vote): Promise<Reply<{ vote: Vote }>>;
  rating_session(profile: number): Promise<Reply<Rating>>;
  submit_rating(profile: number, story: number, choice: Exclude<Vote, null> | "skip"): Promise<Reply<Rating>>;
  mark_caught_up(cursor: string): Promise<Reply>;
  get_queue(): Promise<Reply<{ items: (QueueItem & { title: string })[] }>>;
  queue_item(story: number): Promise<Reply<{ item: QueueItem | null }>>;
  set_queue_item(story: number, bucket: Bucket, reason: string, restore?: boolean): Promise<Reply<{ item: QueueItem }>>;
  remove_queue_item(story: number): Promise<Reply>;
  undo_queue_remove(story: number, bucket: Bucket, reason: string, addedAt: string): Promise<Reply<{ item: QueueItem }>>;
  list_takeaways(story?: number | null): Promise<Reply<{ items: Takeaway[]; suggestion?: string | null }>>;
  save_takeaway(story: number | null, id: number | null, text: string, cue: string): Promise<Reply<{ items: Takeaway[] }>>;
  delete_takeaway(id: number): Promise<Reply>;
  record_term_open(id: number): Promise<Reply>;
  get_daily_review(): Promise<Reply<ReviewDay>>;
  rate_review_card(id: number, revision: number, grade: Grade, day: string): Promise<Reply<ReviewDay>>;
  review_reminder(enabled?: boolean): Promise<Reply<{ enabled: boolean }>>;
  get_reflection(week: string | null, scope: string): Promise<Reply<Reflection>>;
  save_reflection(week: string, scope: string, note: string): Promise<Reply<Reflection>>;
  list_ideas(query?: string, offset?: number, story?: number): Promise<Reply<{ ideas: Idea[]; next: number | null }>>;
  save_idea(id: number | null, title: string, text: string, stories: number[]): Promise<Reply<{ idea: Idea }>>;
  delete_idea(id: number): Promise<Reply>;
  export_ideas(ids: number[]): Promise<Reply<{ files: string[]; failures: { id: number; error: string }[]; cancelled: boolean }>>;
  list_deadlines(category: string, kind: string, window: string, query: string): Promise<Reply<DeadlineView>>;
  open_conference(id: string): Promise<Reply>;
  export_deadlines(ids: string[]): Promise<Reply<{ cancelled: boolean; name?: string }>>;
}
