// First run (UC-001): what the agent does, what leaves the machine, key status, first run.
// Built from SDS Text, Tag, Button, Notification; no modal, no illustration.
import { IconPlay } from "icons";
import {
  Button,
  Notification,
  Tag,
  Text,
  TextHeading,
  TextList,
  TextListItem,
  TextSmall,
  TextStrong,
} from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";

const PROVIDERS: { key: string; name: string; use: string }[] = [
  { key: "GEMINI_API_KEY", name: "Gemini", use: "English summaries (free key)" },
  { key: "GROQ_API_KEY", name: "Groq", use: "backup summaries (optional)" },
  { key: "KEENABLE_API_KEY", name: "Keenable", use: "article text (optional)" },
];

export function Onboarding({ onDone }: { onDone: (startedRun: boolean) => void }) {
  const [keys, setKeys] = useState<Record<string, boolean> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void api().then((a) => a.onboarding().then((o) => setKeys(o.keys)));
  }, []);

  const finish = async (startRun: boolean) => {
    setBusy(true);
    const res = await (await api()).finish_onboarding(startRun);
    setBusy(false);
    if (!res.ok) return setError(res.error ?? "Could not start the agent.");
    onDone(startRun);
  };

  const anyAi = keys ? Boolean(keys.GEMINI_API_KEY || keys.GROQ_API_KEY) : false;

  return (
    <div className="monitor onboarding">
      <div>
        <TextHeading elementType="h1">Welcome to Agentware</TextHeading>
        <Text>
          Every hour it collects AI news from public sources, merges duplicates, drops junk and
          writes short English summaries with links to every source.
        </Text>
      </div>

      <section className="detail-section">
        <TextStrong>What leaves this computer</TextStrong>
        <TextList>
          <TextListItem>Requests to public news sources (RSS, Hacker News, GitHub, arXiv, Hugging Face).</TextListItem>
          <TextListItem>Public article URLs to Keenable, only if you add its key.</TextListItem>
          <TextListItem>Public news text to Gemini or Groq for summaries, only if you add a key.</TextListItem>
        </TextList>
        <TextStrong>What never leaves</TextStrong>
        <TextSmall elementType="p">
          Your keys, your reading history, saved stories and settings. Everything is stored on this
          computer.
        </TextSmall>
      </section>

      <section className="detail-section">
        <TextStrong>AI keys</TextStrong>
        {PROVIDERS.map((p) => (
          <div key={p.key} className="story-card-top">
            <div>
              <TextSmall elementType="p">
                <strong>{p.name}</strong> · {p.use}
              </TextSmall>
            </div>
            <span className="spacer" />
            <Tag scheme={keys?.[p.key] ? "positive" : "neutral"} variant="secondary">
              {keys === null ? "Checking…" : keys[p.key] ? "Set" : "Not set"}
            </Tag>
          </div>
        ))}
        <TextSmall className="muted" elementType="p">
          {anyAi
            ? "Summaries are on."
            : "No AI key yet: stories still arrive with their original text. To add one, put GEMINI_API_KEY=… in the .env file next to the app (see the README) and restart."}
        </TextSmall>
      </section>

      {error && (
        <Notification variant="alert">
          <TextSmall elementType="p">{error}</TextSmall>
        </Notification>
      )}

      <div className="detail-actions">
        <Button isDisabled={busy} onPress={() => void finish(true)}>
          <IconPlay />
          {busy ? "Starting…" : "Start first run"}
        </Button>
        <Button variant="subtle" isDisabled={busy} onPress={() => void finish(false)}>
          Skip for now
        </Button>
      </div>
      <TextSmall className="muted" elementType="p">
        The first run takes about a minute. You can stop it at any time from the Run monitor.
      </TextSmall>
    </div>
  );
}
