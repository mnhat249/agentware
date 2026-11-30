// First open (UC-R1): Welcome → topics → summaries status → background → first briefing.
// Every step can be skipped; nothing here asks for a key or uses engineering words.
import { IconArrowLeft, IconCheck } from "icons";
import {
  Button,
  Notification,
  SwitchField,
  TagToggle,
  TagToggleGroup,
  TagToggleList,
  Text,
  TextHeading,
  TextList,
  TextListItem,
  TextSmall,
  TextStrong,
} from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import { ProfileEditor } from "../components/Profiles";
import type { SetupState } from "../types";

type Step = "welcome" | "topics" | "profile" | "summaries" | "background";

export function Setup({ onDone }: { onDone: (started: boolean) => void }) {
  const [step, setStep] = useState<Step>("welcome");
  const [state, setState] = useState<SetupState | null>(null);
  const [on, setOn] = useState<Set<string>>(new Set());
  const [hourly, setHourly] = useState(true);
  const [notify, setNotify] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void api().then((a) =>
      a.setup_state().then((s) => {
        setState(s);
        setOn(new Set(s.topics.filter((t) => t.on).map((t) => t.id)));
      }),
    );
  }, []);

  const finish = async (start: boolean, useDefaults = false) => {
    if (!state) return;
    setBusy(true);
    const off = useDefaults ? [] : state.topics.filter((t) => !on.has(t.id)).map((t) => t.id);
    const res = await (await api()).finish_setup(off, hourly || useDefaults ? 60 : 1440, useDefaults || notify, start);
    setBusy(false);
    if (!res.ok) return setError(res.error ?? "Couldn't save your choices. Try again.");
    onDone(start);
  };

  const back = (to: Step) => (
    <div className="detail-nav">
      <Button variant="subtle" size="small" onPress={() => setStep(to)}>
        <IconArrowLeft />
        Back
      </Button>
    </div>
  );

  if (step === "welcome") {
    return (
      <div className="setup">
        <TextHeading elementType="h1">Your daily AI briefing, in plain English</TextHeading>
        <Text>
          Agentware reads about 20 AI news sources for you, removes duplicates and junk, and keeps the
          stories that matter, with links to every source.
        </Text>
        <TextList className="promises">
          <TextListItem>
            <strong>Free</strong>: public sources and a free AI key
          </TextListItem>
          <TextListItem>
            <strong>Runs on this computer</strong>: your reading stays here
          </TextListItem>
          <TextListItem>
            <strong>You're in control</strong>: stop it any time
          </TextListItem>
        </TextList>
        <div className="setup-actions">
          <Button onPress={() => setStep("topics")}>Set up (1 minute)</Button>
          <Button variant="subtle" isDisabled={busy || !state} onPress={() => void finish(true, true)}>
            Skip setup
          </Button>
        </div>
      </div>
    );
  }

  if (step === "topics") {
    return (
      <div className="setup">
        {back("welcome")}
        <TextHeading elementType="h1">What do you want to follow?</TextHeading>
        <Text>All topics are on. Turn off the ones you don't care about. You can change this later.</Text>
        <TagToggleGroup
          aria-label="Topics"
          selectionMode="multiple"
          selectedKeys={on}
          onSelectionChange={(keys) => setOn(new Set([...keys].map(String)))}
        >
          <TagToggleList className="topic-chips">
            {(state?.topics ?? []).map((t) => (
              <TagToggle key={t.id} id={t.id}>
                {t.name}
              </TagToggle>
            ))}
          </TagToggleList>
        </TagToggleGroup>
        {on.size === 0 && (
          <TextSmall className="danger" elementType="p">
            Pick at least one topic, or your briefing will only show untagged stories.
          </TextSmall>
        )}
        <div className="setup-actions">
          <Button onPress={() => setStep("profile")}>Next</Button>
        </div>
      </div>
    );
  }

  if (step === "profile") {
    return <div className="setup">
      {back("topics")}
      <TextHeading elementType="h1">Personalize your briefing</TextHeading>
      <Text>Choose a name and describe the research you want to follow. You can rate stories after your first briefing.</Text>
      <ProfileEditor onSaved={() => setStep("summaries")} onCancel={() => setStep("topics")} />
      <Button variant="subtle" onPress={() => setStep("summaries")}>Skip personalization</Button>
    </div>;
  }

  if (step === "summaries") {
    const enabled = state?.summaries === "on";
    return (
      <div className="setup">
        {back("profile")}
        <TextHeading elementType="h1">Short summaries</TextHeading>
        <Notification variant="message" icon={enabled ? <IconCheck size="20" /> : undefined}>
          <TextStrong>{enabled ? "Summaries are on" : "Summaries are off"}</TextStrong>
          <TextSmall elementType="p">
            {enabled
              ? "Each story gets a few plain-English sentences: what's new and why it matters."
              : "You'll get titles and the source's own text. The README explains how to turn summaries on."}
          </TextSmall>
        </Notification>
        <div className="setup-actions">
          <Button onPress={() => setStep("background")}>Next</Button>
        </div>
      </div>
    );
  }

  return (
    <div className="setup">
      {back("summaries")}
      <TextHeading elementType="h1">Let it work in the background</TextHeading>
      <div className="settings-list">
        <SwitchField
          label="Check for news every hour"
          description={hourly ? undefined : "Once a day instead"}
          isSelected={hourly}
          onChange={setHourly}
        />
        <SwitchField
          label="Notify me about top stories"
          description="At most 3 a day"
          isSelected={notify}
          onChange={setNotify}
        />
      </div>
      <TextSmall className="muted" elementType="p">
        While the window is closed, Agentware keeps checking in the background.
      </TextSmall>
      {error && (
        <Notification variant="alert">
          <TextSmall elementType="p">{error}</TextSmall>
        </Notification>
      )}
      <div className="setup-actions">
        <Button isDisabled={busy} onPress={() => void finish(true)}>
          {busy ? "Starting…" : "Start my first briefing"}
        </Button>
      </div>
    </div>
  );
}
