import { Button, TextSmall } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { Bucket, QueueItem } from "../types/learn";

export const BUCKETS: Record<Bucket, string> = { now: "Now", week: "This week", someday: "Someday" };

export function QueueEditor({ story, item, onDone, onCancel }: {
  story: number;
  item?: QueueItem;
  onDone: (item: QueueItem | null) => void;
  onCancel: () => void;
}) {
  const [bucket, setBucket] = useState<Bucket>(item?.expired ? "week" : item?.bucket ?? "week");
  const [reason, setReason] = useState(item?.why ?? "");
  const [existing, setExisting] = useState(item);
  const [busy, setBusy] = useState(!item);
  const [error, setError] = useState("");

  useEffect(() => {
    if (item) return;
    let live = true;
    void api().then((a) => a.queue_item(story)).then((result) => {
      if (!live) return;
      if (result.ok && result.item) {
        setExisting(result.item);
        setBucket(result.item.expired ? "week" : result.item.bucket);
        setReason(result.item.why);
      }
      if (!result.ok) setError(result.error);
      setBusy(false);
    }).catch(() => { if (live) { setBusy(false); setError("Couldn't load the saved story."); } });
    return () => { live = false; };
  }, [story, item]);

  const write = async (remove = false) => {
    setBusy(true);
    setError("");
    try {
      const a = await api();
      if (remove) {
        const r = await a.remove_queue_item(story);
        if (r.ok) onDone(null);
        else setError(r.error);
      } else {
        const r = await a.set_queue_item(story, bucket, reason, existing?.expired ?? false);
        if (r.ok) onDone(r.item);
        else setError(r.error);
      }
    } catch {
      setError("Couldn't update Saved. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return <div className="reader-editor" aria-label="Reading queue">
    <label>Reading priority
      <select value={bucket} disabled={busy} onChange={(e) => setBucket(e.target.value as Bucket)}>
        {Object.entries(BUCKETS).map(([key, title]) => <option key={key} value={key}>{title}</option>)}
      </select>
    </label>
    <label>Why I'm saving this
      <input value={reason} maxLength={160} disabled={busy} onChange={(e) => setReason(e.target.value)} />
    </label>
    {bucket === "someday" && <TextSmall className="muted">Someday stories expire after 30 days.</TextSmall>}
    {error && <TextSmall role="alert" className="danger">{error}</TextSmall>}
    <div className="detail-actions">
      <Button size="small" isDisabled={busy} onPress={() => void write()}>{existing?.expired ? "Restore story" : "Save to queue"}</Button>
      {existing && <Button size="small" variant="subtle" isDisabled={busy} onPress={() => void write(true)}>Remove from Saved</Button>}
      <Button size="small" variant="subtle" onPress={onCancel}>Cancel</Button>
    </div>
  </div>;
}
