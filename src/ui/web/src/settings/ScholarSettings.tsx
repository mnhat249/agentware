// Paper details (Track 1): what the app knows about papers and whether the optional
// Semantic Scholar key is set. The key itself is never shown.
import { Text, TextSmall, TextSmallStrong } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { ScholarStatus } from "../types";

export function ScholarSettings() {
  const [s, setS] = useState<ScholarStatus | null>(null);
  useEffect(() => {
    void (async () => setS(await (await api()).scholar_status()))();
  }, []);
  if (!s) return null;
  return (
    <section className="settings-list">
      <div className="row">
        <div>
          <TextSmallStrong elementType="p">Paper details</TextSmallStrong>
          <TextSmall className="muted">
            Code links, citation counts and BibTeX for arXiv papers, from Semantic Scholar and Hugging Face.{" "}
            {s.papers} {s.papers === 1 ? "paper" : "papers"} looked up so far.
          </TextSmall>
          {!s.key && (
            <Text className="muted">
              Optional: a free Semantic Scholar key (SEMANTIC_SCHOLAR_API_KEY in .env) makes lookups more reliable.
            </Text>
          )}
        </div>
        <TextSmallStrong>{s.key ? "✓ Key set" : "No key"}</TextSmallStrong>
      </div>
    </section>
  );
}
