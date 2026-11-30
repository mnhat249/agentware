// Compare 2-4 papers side by side (depth plan F22). It only shows what is already stored: the
// checked card fields (with their quote one click away), the Semantic Scholar facts and links.
import { Button, CheckboxField, Notification, Text, TextHeading, TextSmall, TextSmallStrong } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { CompareView } from "../types";

const ROWS = [
  ["problem", "Problem"],
  ["method", "Method"],
  ["data", "Data and experiments"],
  ["results", "Results"],
  ["limitations", "Limitations"],
] as const;

export function Compare({ onBack }: { onBack: () => void }) {
  const [choices, setChoices] = useState<{ story_id: number; title: string; year: number | null }[] | null>(null);
  const [picked, setPicked] = useState<number[]>([]);
  const [view, setView] = useState<CompareView | null>(null);
  const [exportNote, setExportNote] = useState<string | null>(null);

  useEffect(() => {
    void (async () => setChoices(await (await api()).comparable_papers()))();
  }, []);

  const toggle = (id: number) =>
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < 4 ? [...p, id] : p));
  const run = async () => setView(await (await api()).compare_papers(picked));
  const exportBib = async (scope: "saved" | "stories") => {
    const res = await (await api()).export_bibtex(scope, scope === "stories" ? picked : undefined);
    setExportNote(res.ok ? `Saved ${res.count} entries to ${res.path}` : (res.error ?? "Could not export."));
  };

  if (!choices) return <TextSmall className="muted">Loading…</TextSmall>;

  if (view?.ok) {
    return (
      <div className="today">
        <div className="detail-nav">
          <Button variant="subtle" size="small" onPress={() => setView(null)}>
            Pick other papers
          </Button>
        </div>
        <TextHeading elementType="h1">Compare papers</TextHeading>
        <div className="compare-grid" style={{ gridTemplateColumns: `repeat(${view.papers.length}, minmax(150px, 1fr))` }}>
          {view.papers.map((p) => (
            <section key={p.story_id} className="detail-section" aria-label={p.title}>
              <TextSmallStrong elementType="h2">{p.title}</TextSmallStrong>
              <TextSmall className="muted">
                {[p.venue, p.year, p.citations != null ? `${p.citations} citations` : null].filter(Boolean).join(" · ")}
              </TextSmall>
              {ROWS.map(([key, label]) => {
                const f = p.fields[key];
                return (
                  <div key={key}>
                    <TextSmallStrong elementType="p">{label}</TextSmallStrong>
                    {f ? (
                      <>
                        <Text>{f.text}</Text>
                        <details className="paper-quote">
                          <summary>
                            <TextSmall className="muted">From the abstract</TextSmall>
                          </summary>
                          <blockquote>
                            <TextSmall>“{f.quote}”</TextSmall>
                          </blockquote>
                        </details>
                      </>
                    ) : (
                      <TextSmall className="muted">Not stated in the abstract.</TextSmall>
                    )}
                  </div>
                );
              })}
              <TextSmall className="muted">{p.code_url ? "Code available" : "No code link found"}</TextSmall>
            </section>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="today">
      <div className="detail-nav">
        <Button variant="subtle" size="small" onPress={onBack}>
          Threads
        </Button>
      </div>
      <TextHeading elementType="h1">Compare papers</TextHeading>
      <Text>Pick two to four papers.</Text>
      {view && !view.ok && (
        <Notification variant="alert">
          <TextSmall elementType="p">{view.error}</TextSmall>
        </Notification>
      )}
      {choices.length === 0 && <TextSmall className="muted">No papers with details yet. They appear after a check.</TextSmall>}
      <ul className="history">
        {choices.map((c) => (
          <li key={c.story_id}>
            <CheckboxField isSelected={picked.includes(c.story_id)} onChange={() => toggle(c.story_id)}>
              {`${c.title}${c.year ? ` (${c.year})` : ""}`}
            </CheckboxField>
          </li>
        ))}
      </ul>
      <div className="detail-actions">
        <Button isDisabled={picked.length < 2} onPress={() => void run()}>
          Compare {picked.length || ""}
        </Button>
        <Button variant="neutral" isDisabled={picked.length < 1} onPress={() => void exportBib("stories")}>
          Export BibTeX
        </Button>
        <Button variant="neutral" onPress={() => void exportBib("saved")}>
          Export saved papers (BibTeX)
        </Button>
      </div>
      {exportNote && <TextSmall className="muted export-note">{exportNote}</TextSmall>}
    </div>
  );
}
