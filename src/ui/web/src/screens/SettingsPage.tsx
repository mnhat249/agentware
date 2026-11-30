// Settings (UC-R8): presets instead of numbers, saved on change; privacy and Advanced tucked
// into SDS accordions. No key is entered or shown here (status only).
import { IconCheck, IconX } from "icons";
import {
  Accordion,
  AccordionItem,
  Button,
  ButtonDanger,
  Notification,
  SelectField,
  SelectItem,
  SwitchField,
  Text,
  TextHeading,
  TextList,
  TextListItem,
  TextSmall,
  TextSmallStrong,
} from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import { LearnSettings } from "../settings/LearnSettings";
import { ScholarSettings } from "../settings/ScholarSettings";
import type { Settings, Term } from "../types";

const FREQUENCY = [
  { id: "30", label: "Every 30 minutes" },
  { id: "60", label: "Every hour" },
  { id: "180", label: "Every 3 hours" },
  { id: "1440", label: "Once a day" },
];
const HOURS = Array.from({ length: 24 }, (_, h) => `${String(h).padStart(2, "0")}:00`);

export function SettingsPage({ onRunSetup, onActivity }: { onRunSetup: () => void; onActivity: () => void }) {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [paused, setPaused] = useState(false);
  const [summaries, setSummaries] = useState<"on" | "off">("off");
  const [review, setReview] = useState<Term[]>([]);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    void (async () => {
      const a = await api();
      setSettings(await a.get_settings());
      setPaused(Boolean((await a.status()).paused));
      setSummaries(await a.summaries());
      setReview(await a.review_queue());
    })();
  }, []);

  if (!settings) return <TextSmall className="muted">Loading…</TextSmall>;

  const save = async (changes: Record<string, unknown>) => {
    const res = await (await api()).update_settings(changes);
    if (res.ok) {
      setSettings(res.settings);
      setNote({ ok: true, text: "Saved. Applies from the next check." });
    } else {
      setNote({ ok: false, text: "Couldn't save that change. Try another value." });
    }
  };
  const setPause = async (pause: boolean) => {
    const a = await api();
    await (pause ? a.pause_schedule() : a.resume_schedule());
    setPaused(pause);
  };
  const decide = async (id: number, decision: "approve" | "reject") => {
    const a = await api();
    await a.review_term(id, decision);
    setReview(await a.review_queue());
  };

  const notifyOn = settings.notify.max_per_day > 0;

  return (
    <div className="today">
      <TextHeading elementType="h1">Settings</TextHeading>
      {note && (
        <Notification variant={note.ok ? "message" : "alert"}>
          <TextSmall elementType="p">{note.text}</TextSmall>
        </Notification>
      )}

      <section className="settings-list">
        <div className="row">
          <div>
            <TextSmallStrong elementType="p">Activity</TextSmallStrong>
            <TextSmall className="muted">What the agent is doing, its history, and the stop button.</TextSmall>
          </div>
          <Button size="small" variant="neutral" onPress={onActivity}>
            Open
          </Button>
        </div>
        <SelectField
          label="Check for news"
          selectedKey={String(settings.interval_min)}
          onSelectionChange={(k) => void save({ interval_min: Number(k) })}
        >
          {FREQUENCY.map((f) => (
            <SelectItem key={f.id} id={f.id}>
              {f.label}
            </SelectItem>
          ))}
        </SelectField>
        <SwitchField
          label="Pause automatic checks"
          description={paused ? "No new stories until you turn this off." : undefined}
          isSelected={paused}
          onChange={(v) => void setPause(v)}
        />
        <SelectField
          label="Notify me about"
          selectedKey={notifyOn ? "top" : "none"}
          onSelectionChange={(k) =>
            void save({ notify: k === "top" ? { max_per_day: 3, max_per_hour: 3 } : { max_per_day: 0, max_per_hour: 0 } })
          }
        >
          <SelectItem id="top">Top stories only (at most 3 a day)</SelectItem>
          <SelectItem id="none">Nothing</SelectItem>
        </SelectField>
        {notifyOn && (
          <div className="feed-filters">
            <SelectField
              label="Quiet from"
              selectedKey={settings.notify.quiet_hours_start}
              onSelectionChange={(k) => void save({ notify: { quiet_hours_start: String(k) } })}
            >
              {HOURS.map((h) => (
                <SelectItem key={h} id={h}>
                  {h}
                </SelectItem>
              ))}
            </SelectField>
            <SelectField
              label="Quiet until"
              selectedKey={settings.notify.quiet_hours_end}
              onSelectionChange={(k) => void save({ notify: { quiet_hours_end: String(k) } })}
            >
              {HOURS.map((h) => (
                <SelectItem key={h} id={h}>
                  {h}
                </SelectItem>
              ))}
            </SelectField>
          </div>
        )}
        <div className="row">
          <div>
            <TextSmallStrong elementType="p">Summaries</TextSmallStrong>
            <TextSmall className="muted">
              {summaries === "on"
                ? "On: each story gets a short plain-English summary."
                : "Off: titles and the source's own text. The README explains how to turn them on."}
            </TextSmall>
          </div>
          <TextSmallStrong>{summaries === "on" ? "✓ On" : "Off"}</TextSmallStrong>
        </div>
      </section>

      <ScholarSettings />
      <LearnSettings />

      <Accordion>
        <AccordionItem title="What leaves this computer">
          <TextList>
            <TextListItem>Requests to public news sources (RSS feeds, Hacker News, GitHub, arXiv, Hugging Face).</TextListItem>
            <TextListItem>Public news text to Google Gemini or Groq, only when summaries are on.</TextListItem>
            <TextListItem>Public arXiv paper ids to Semantic Scholar and Hugging Face, to look up code links and citations.</TextListItem>
            <TextListItem>Public article links to Keenable, only when its key is set.</TextListItem>
            <TextListItem>A public CCFDDL calendar download for conference deadlines.</TextListItem>
          </TextList>
          <Text>Your reading history, saved stories, settings and keys stay on this computer.</Text>
        </AccordionItem>
        <AccordionItem title={`Advanced${review.length ? ` · ${review.length} new AI terms to review` : ""}`}>
          <div className="stack">
            <TextSmallStrong elementType="p">New AI terms the agent picked up</TextSmallStrong>
            {review.length === 0 && <TextSmall className="muted">Nothing to review.</TextSmall>}
            {review.map((t) => (
              <div key={t.id} className="row">
                <div>
                  <TextSmallStrong elementType="p">
                    {t.term}
                    {t.expansion ? ` — ${t.expansion}` : ""}
                  </TextSmallStrong>
                  <TextSmall className="muted">{t.explanation}</TextSmall>
                </div>
                <div className="detail-actions">
                  <Button size="small" variant="neutral" aria-label={`Keep ${t.term}`} onPress={() => void decide(t.id, "approve")}>
                    <IconCheck />
                    Keep
                  </Button>
                  <ButtonDanger size="small" variant="danger-subtle" aria-label={`Remove ${t.term}`} onPress={() => void decide(t.id, "reject")}>
                    <IconX />
                    Remove
                  </ButtonDanger>
                </div>
              </div>
            ))}
            <div className="detail-actions">
              <Button size="small" variant="neutral" onPress={async () => void (await api()).open_data_folder()}>
                Open data folder
              </Button>
              <Button size="small" variant="subtle" onPress={onRunSetup}>
                Run setup again
              </Button>
            </div>
          </div>
        </AccordionItem>
      </Accordion>
    </div>
  );
}
