// Settings: schedule, notifications, retention, custom topics, AI keys (status only) and usage.
import { IconTrash2 } from "icons";
import {
  Button,
  DestructiveIconButton,
  InputField,
  Notification,
  SwitchField,
  Tag,
  TextSmall,
  TextSmallStrong,
  TextStrong,
} from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import { BackBar } from "../components/BackBar";
import type { Settings as SettingsShape, Topic, UsageLine } from "../types";

type Form = {
  interval_min: string;
  retention_days: string;
  max_per_hour: string;
  max_per_day: string;
  quiet_hours_start: string;
  quiet_hours_end: string;
};

const toForm = (s: SettingsShape): Form => ({
  interval_min: String(s.interval_min),
  retention_days: String(s.retention_days),
  max_per_hour: String(s.notify.max_per_hour),
  max_per_day: String(s.notify.max_per_day),
  quiet_hours_start: s.notify.quiet_hours_start,
  quiet_hours_end: s.notify.quiet_hours_end,
});

const KEY_LABELS: Record<string, string> = {
  GEMINI_API_KEY: "Gemini (summaries)",
  GROQ_API_KEY: "Groq (backup summaries)",
  KEENABLE_API_KEY: "Keenable (article text)",
  GITHUB_TOKEN: "GitHub (higher rate limit)",
  HF_TOKEN: "Hugging Face (higher rate limit)",
};

export function Settings({ onBack }: { onBack: () => void }) {
  const [form, setForm] = useState<Form | null>(null);
  const [paused, setPaused] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [keys, setKeys] = useState<Record<string, boolean>>({});
  const [usage, setUsage] = useState<UsageLine[]>([]);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [topic, setTopic] = useState({ name: "", keywords: "" });

  const loadTopics = async () => setTopics(await (await api()).topics());

  useEffect(() => {
    void (async () => {
      const a = await api();
      setForm(toForm(await a.get_settings()));
      setPaused((await a.app_state()).states.includes("paused"));
      setKeys(await a.key_status());
      setUsage(await a.usage_today());
      void loadTopics();
    })();
  }, []);

  if (!form) return null;
  const set = (k: keyof Form) => (v: string) => setForm({ ...form, [k]: v });

  const save = async () => {
    const res = await (await api()).update_settings({
      interval_min: Number(form.interval_min),
      retention_days: Number(form.retention_days),
      notify: {
        max_per_hour: Number(form.max_per_hour),
        max_per_day: Number(form.max_per_day),
        quiet_hours_start: form.quiet_hours_start,
        quiet_hours_end: form.quiet_hours_end,
      },
    });
    setMessage(res.ok ? { ok: true, text: "Saved. The agent uses the new settings from its next run." } : { ok: false, text: res.errors.join("\n") });
    if (res.ok) setForm(toForm(res.settings));
  };

  const setSchedule = async (on: boolean) => {
    const a = await api();
    await (on ? a.resume_schedule() : a.pause_schedule());
    setPaused(!on);
  };

  const addTopic = async () => {
    const res = await (await api()).add_topic(topic.name, topic.keywords);
    if (!res.ok) return setMessage({ ok: false, text: res.error ?? "Could not add the topic." });
    setTopic({ name: "", keywords: "" });
    setMessage(null);
    void loadTopics();
  };

  return (
    <div className="monitor">
      <BackBar title="Settings" onBack={onBack} />

      {message && (
        <Notification variant={message.ok ? "message" : "alert"}>
          <TextSmall elementType="p">{message.text}</TextSmall>
        </Notification>
      )}

      <section className="detail-section">
        <TextStrong>Schedule</TextStrong>
        <SwitchField
          label="Scheduled runs"
          description={paused ? "Paused: only Run now starts a run." : "On: the agent runs on its own."}
          isSelected={!paused}
          onChange={(v) => void setSchedule(v)}
        />
        <InputField label="Run every (minutes)" description="5 to 1440" inputMode="numeric" value={form.interval_min} onChange={set("interval_min")} />
        <InputField label="Keep stories for (days)" inputMode="numeric" value={form.retention_days} onChange={set("retention_days")} />
      </section>

      <section className="detail-section">
        <TextStrong>Notifications</TextStrong>
        <div className="feed-filters">
          <InputField label="Max per hour" inputMode="numeric" value={form.max_per_hour} onChange={set("max_per_hour")} />
          <InputField label="Max per day" inputMode="numeric" value={form.max_per_day} onChange={set("max_per_day")} />
          <InputField label="Quiet from" placeholder="23:00" value={form.quiet_hours_start} onChange={set("quiet_hours_start")} />
          <InputField label="Quiet until" placeholder="07:00" value={form.quiet_hours_end} onChange={set("quiet_hours_end")} />
        </div>
      </section>

      <Button onPress={() => void save()}>Save settings</Button>

      <section className="detail-section">
        <TextStrong>Your topics</TextStrong>
        <TextSmall className="muted">A story matches a topic when its title or summary has one of the keywords.</TextSmall>
        {topics.map((t) => (
          <div key={t.name} className="story-card-top">
            <div>
              <TextSmallStrong elementType="p">{t.name}</TextSmallStrong>
              <TextSmall className="muted">{t.keywords.join(", ")}</TextSmall>
            </div>
            <span className="spacer" />
            <DestructiveIconButton
              size="small"
              variant="danger-subtle"
              aria-label={`Remove topic ${t.name}`}
              onPress={async () => {
                await (await api()).remove_topic(t.name);
                void loadTopics();
              }}
            >
              <IconTrash2 />
            </DestructiveIconButton>
          </div>
        ))}
        <InputField label="Topic name" value={topic.name} onChange={(name) => setTopic({ ...topic, name })} />
        <InputField
          label="Keywords"
          description="Comma-separated, up to 20"
          value={topic.keywords}
          onChange={(keywords) => setTopic({ ...topic, keywords })}
        />
        <Button size="small" variant="neutral" onPress={() => void addTopic()}>
          Add topic
        </Button>
      </section>

      <section className="detail-section">
        <TextStrong>AI keys</TextStrong>
        <TextSmall className="muted">
          Keys are never shown here. Put them in the .env file next to the app (see the README); the
          window only shows whether each one is set.
        </TextSmall>
        {Object.entries(keys).map(([name, isSet]) => (
          <div key={name} className="story-card-top">
            <TextSmall>{KEY_LABELS[name] ?? name}</TextSmall>
            <span className="spacer" />
            <Tag scheme={isSet ? "positive" : "neutral"} variant="secondary">
              {isSet ? "Set" : "Not set"}
            </Tag>
          </div>
        ))}
        <TextSmallStrong elementType="p">Used today</TextSmallStrong>
        {usage.map((u) => (
          <TextSmall key={u.provider} elementType="p">
            {u.provider === "gemini" ? "Gemini" : "Groq"}: {u.requests} requests · {u.tokens.toLocaleString()} tokens
            {u.exhausted ? " · limit reached" : ""}
          </TextSmall>
        ))}
      </section>
    </div>
  );
}
