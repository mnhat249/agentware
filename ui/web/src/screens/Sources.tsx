// Sources (UC-010): on/off per source, health, add or remove your own RSS feeds.
import { IconPlus, IconTrash2 } from "icons";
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
import { api, timeLabel } from "../api";
import { BackBar } from "../components/BackBar";
import type { SourceView } from "../types";

const STATE: Record<string, { text: string; scheme: "positive" | "warning" | "danger" }> = {
  ok: { text: "OK", scheme: "positive" },
  paused: { text: "Paused", scheme: "warning" },
  error: { text: "Error", scheme: "danger" },
};

export function Sources({ onBack }: { onBack: () => void }) {
  const [list, setList] = useState<SourceView[]>([]);
  const [form, setForm] = useState({ id: "", name: "", url: "" });
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const load = async () => setList(await (await api()).sources());
  useEffect(() => {
    void load();
  }, []);

  const toggle = async (s: SourceView, enabled: boolean) => {
    const res = await (await api()).set_source_enabled(s.source_id, enabled);
    setError(res.ok ? null : (res.error ?? null));
    void load();
  };
  const add = async () => {
    const res = await (await api()).add_custom_feed(form.id, form.name, form.url);
    if (!res.ok) return setError(res.error ?? "Could not add the feed.");
    setError(null);
    setForm({ id: "", name: "", url: "" });
    setAdding(false);
    void load();
  };
  const remove = async (s: SourceView) => {
    const res = await (await api()).remove_custom_feed(s.source_id);
    setError(res.ok ? null : (res.error ?? null));
    void load();
  };

  const on = list.filter((s) => s.enabled).length;

  return (
    <div className="monitor">
      <BackBar
        title="Sources"
        subtitle={`${on} of ${list.length} on · changes apply from the next run`}
        onBack={onBack}
        aside={
          <Button size="small" variant="neutral" onPress={() => setAdding((v) => !v)}>
            <IconPlus />
            Add feed
          </Button>
        }
      />

      {error && (
        <Notification variant="alert">
          <TextSmall elementType="p">{error}</TextSmall>
        </Notification>
      )}

      {adding && (
        <section className="detail-section">
          <TextSmallStrong elementType="p">Add an RSS or Atom feed</TextSmallStrong>
          <InputField label="Name" value={form.name} onChange={(name) => setForm({ ...form, name })} />
          <InputField
            label="Feed URL"
            placeholder="https://example.org/feed.xml"
            value={form.url}
            onChange={(url) => setForm({ ...form, url })}
          />
          <InputField
            label="Short id"
            description="2–41 lowercase letters, digits or dashes"
            value={form.id}
            onChange={(id) => setForm({ ...form, id })}
          />
          <div className="detail-actions">
            <Button size="small" onPress={() => void add()}>
              Add feed
            </Button>
            <Button size="small" variant="subtle" onPress={() => setAdding(false)}>
              Cancel
            </Button>
          </div>
        </section>
      )}

      <div className="story-list">
        {list.map((s) => {
          const st = STATE[s.state] ?? STATE.ok;
          return (
            <article key={s.source_id} className={`story-card${s.enabled ? "" : " is-read"}`}>
              <div className="story-card-top">
                <TextStrong>{s.name}</TextStrong>
                <span className="spacer" />
                {s.custom && (
                  <DestructiveIconButton
                    size="small"
                    variant="danger-subtle"
                    aria-label={`Remove ${s.name}`}
                    onPress={() => void remove(s)}
                  >
                    <IconTrash2 />
                  </DestructiveIconButton>
                )}
                <SwitchField
                  aria-label={`${s.name} on`}
                  isSelected={s.enabled}
                  onChange={(v) => void toggle(s, v)}
                />
              </div>
              <div className="story-card-meta">
                <Tag scheme={st.scheme} variant="secondary">
                  {st.text}
                </Tag>
                {s.custom && (
                  <Tag scheme="neutral" variant="secondary">
                    Your feed
                  </Tag>
                )}
                <TextSmall className="muted">
                  {s.last_ok_at ? `${s.last_item_count} items · last OK ${timeLabel(s.last_ok_at)}` : "Not fetched yet"}
                </TextSmall>
              </div>
              {s.message && <TextSmall className="muted">{s.message}</TextSmall>}
              {s.paused_until && (
                <TextSmall className="muted">Retries after {timeLabel(s.paused_until)}</TextSmall>
              )}
            </article>
          );
        })}
      </div>
    </div>
  );
}
