// Research threads (depth plan F12-F15): a thread is a few seed papers and keywords; the app
// lists the stories that match it, marks what is new since you last looked, and shows new
// papers that cite two or more of your seeds. Also: the people you follow.
import { IconGitBranch, IconPlus } from "icons";
import { Button, InputField, Notification, Text, TextHeading, TextSmall, TextSmallStrong } from "primitives";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { BoardView, FollowedView, ThreadSummary, ThreadView } from "../types";

export function Threads({ onOpen, onCompare }: { onOpen: (storyId: number) => void; onCompare: () => void }) {
  const [threads, setThreads] = useState<ThreadSummary[] | null>(null);
  const [open, setOpen] = useState<ThreadView | null>(null);
  const [followed, setFollowed] = useState<FollowedView | null>(null);
  const [form, setForm] = useState({ name: "", keywords: "", seeds: "" });
  const [adding, setAdding] = useState(false);
  const [paperRef, setPaperRef] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [board, setBoard] = useState<BoardView | null>(null);
  const [claim, setClaim] = useState("");
  const [note, setNote] = useState<string | null>(null);

  const load = async () => {
    const a = await api();
    setThreads(await a.threads());
    setFollowed(await a.followed_authors());
  };
  useEffect(() => {
    void load();
  }, []);

  const create = async () => {
    const lines = (s: string) => s.split(/[\n,]+/).map((x) => x.trim()).filter(Boolean);
    const res = await (await api()).create_thread(form.name, lines(form.keywords), lines(form.seeds));
    if (!res.ok) return setError(res.error ?? "Couldn't make the thread.");
    setError(null);
    setForm({ name: "", keywords: "", seeds: "" });
    setAdding(false);
    await load();
  };
  const show = async (id: number) => {
    const a = await api();
    setOpen(await a.thread(id));
    setBoard(await a.board(id));
    setNote(null);
    setError(null);
    setClaim("");
    void load();
  };
  const reloadBoard = async () => {
    if (open) setBoard(await (await api()).board(open.id));
  };
  const addClaim = async () => {
    if (!open) return;
    const res = await (await api()).add_claim(open.id, claim);
    setError(res.ok ? null : (res.error ?? "Could not add the claim."));
    if (res.ok) setClaim("");
    await reloadBoard();
  };
  const place = async (claimId: number, arxivId: string, on: boolean) => {
    const res = await (await api()).assign_claim_paper(claimId, arxivId, on);
    setError(res.ok ? null : (res.error ?? "Could not move the paper."));
    await reloadBoard();
  };
  const removeClaim = async (claimId: number) => {
    const res = await (await api()).delete_claim(claimId);
    setError(res.ok ? null : (res.error ?? "Could not delete the claim."));
    await reloadBoard();
  };
  const exportAll = async () => {
    if (!open) return;
    const a = await api();
    const md = await a.export_board(open.id);
    setNote(md.ok ? `Saved ${md.path} and ${md.bib_path}` : (md.error ?? "Could not export."));
  };
  const exportThreadBib = async () => {
    if (!open) return;
    const res = await (await api()).export_bibtex("thread", open.id);
    setNote(res.ok ? `Saved ${res.count} entries to ${res.path}` : (res.error ?? "Could not export."));
  };
  const addPaper = async () => {
    if (!open) return;
    const res = await (await api()).add_thread_paper(open.id, paperRef);
    setError(res.ok ? null : (res.error ?? "Couldn't add the paper."));
    if (res.ok) {
      setPaperRef("");
      setOpen(await (await api()).thread(open.id));
      await reloadBoard();
    }
  };
  const remove = async () => {
    if (!open) return;
    await (await api()).delete_thread(open.id);
    setOpen(null);
    await load();
  };

  if (!threads) return <TextSmall className="muted">Loading…</TextSmall>;

  if (open) {
    return (
      <div className="today">
        <div className="detail-nav">
          <Button variant="subtle" size="small" onPress={() => setOpen(null)}>
            All threads
          </Button>
        </div>
        <TextHeading elementType="h1">{open.name}</TextHeading>
        {open.keywords.length > 0 && <TextSmall className="muted">Keywords: {open.keywords.join(", ")}</TextSmall>}
        {error && <Notification variant="alert"><TextSmall elementType="p">{error}</TextSmall></Notification>}

        {open.scoops.length > 0 && (
          <section className="detail-section">
            <TextSmallStrong elementType="h2" className="section-label">
              Possible overlap with your seeds
            </TextSmallStrong>
            {open.scoops.map((s) => (
              <TextSmall key={s.arxiv_id} elementType="p">
                {s.story_id ? (
                  <button className="story-card-open" onClick={() => onOpen(s.story_id!)}>
                    {s.title}
                  </button>
                ) : (
                  s.title
                )}{" "}
                — cites {s.cites} of your seed papers
              </TextSmall>
            ))}
          </section>
        )}

        <section className="story-list">
          <TextSmallStrong elementType="h2" className="section-label">
            Stories in this thread
          </TextSmallStrong>
          {open.timeline.length === 0 && (
            <TextSmall className="muted">
              Nothing matches yet. Add keywords or more seed papers, and the next checks will fill this in.
            </TextSmall>
          )}
          <ul className="history">
            {open.timeline.map((t) => (
              <li key={t.id}>
                <button className="story-card-open" onClick={() => onOpen(t.id)}>
                  <TextSmall>
                    {t.is_new ? "New · " : ""}
                    {t.title}
                  </TextSmall>
                </button>
              </li>
            ))}
          </ul>
        </section>

        {board && (
          <section className="detail-section" aria-label="Related-work board">
            <TextSmallStrong elementType="h2" className="section-label">
              Related-work board
            </TextSmallStrong>
            <TextSmall className="muted">Write the claims and put papers under them. Nothing here is written by AI.</TextSmall>
            {board.claims.map((c) => (
              <div key={c.id}>
                <TextSmallStrong elementType="p">{c.text}</TextSmallStrong>
                <ul className="history">
                  {c.papers.map((p) => (
                    <li key={p.arxiv_id}>
                      <TextSmall>
                        {p.title}
                        {p.key ? ` [@${p.key}]` : ""}{" "}
                      </TextSmall>
                      <Button size="small" variant="subtle" onPress={() => void place(c.id, p.arxiv_id, false)}>
                        Remove from claim
                      </Button>
                    </li>
                  ))}
                </ul>
                {board.unplaced.map((p) => (
                  <Button key={p.arxiv_id} size="small" variant="neutral" onPress={() => void place(c.id, p.arxiv_id, true)}>
                    Add: {p.title}
                  </Button>
                ))}
                <div className="detail-actions">
                  <Button
                    size="small"
                    variant="subtle"
                    aria-label={`Delete claim: ${c.text}`}
                    onPress={() => void removeClaim(c.id)}
                  >
                    Delete claim
                  </Button>
                </div>
              </div>
            ))}
            <InputField label="New claim" placeholder="Methods that use…" value={claim} onChange={setClaim} />
            <div className="detail-actions">
              <Button size="small" isDisabled={!claim.trim()} onPress={() => void addClaim()}>
                Add claim
              </Button>
              <Button size="small" variant="neutral" onPress={() => void exportAll()}>
                Export Markdown and BibTeX
              </Button>
              <Button size="small" variant="neutral" onPress={() => void exportThreadBib()}>
                Export all thread papers (BibTeX)
              </Button>
            </div>
            {note && <TextSmall className="muted export-note">{note}</TextSmall>}
          </section>
        )}

        <section className="detail-section">
          <TextSmallStrong elementType="h2" className="section-label">
            Papers
          </TextSmallStrong>
          <ul className="history">
            {open.papers.map((p) => (
              <li key={p.arxiv_id}>
                <TextSmall>
                  {p.title || `arXiv:${p.arxiv_id} (looking it up…)`}
                  {p.seed ? " · seed" : ""}
                </TextSmall>
              </li>
            ))}
          </ul>
          <InputField label="Add a seed paper" placeholder="arXiv id or link" value={paperRef} onChange={setPaperRef} />
          <div className="detail-actions">
            <Button size="small" isDisabled={!paperRef.trim()} onPress={() => void addPaper()}>
              <IconPlus />
              Add paper
            </Button>
            <Button size="small" variant="neutral" onPress={() => void remove()}>
              Delete this thread
            </Button>
          </div>
        </section>
      </div>
    );
  }

  return (
    <div className="today">
      <TextHeading elementType="h1">Threads</TextHeading>
      <Text>Follow an idea over time: give a few papers you like and some keywords.</Text>
      {error && <Notification variant="alert"><TextSmall elementType="p">{error}</TextSmall></Notification>}

      <section className="story-list">
        {threads.length === 0 && <TextSmall className="muted">No threads yet.</TextSmall>}
        {threads.map((t) => (
          <div key={t.id} className="row">
            <div>
              <TextSmallStrong elementType="p">{t.name}</TextSmallStrong>
              <TextSmall className="muted">
                {t.papers} {t.papers === 1 ? "paper" : "papers"} · {t.total} {t.total === 1 ? "story" : "stories"}
                {t.new ? ` · ${t.new} new` : ""}
              </TextSmall>
            </div>
            <Button size="small" variant="neutral" onPress={() => void show(t.id)}>
              Open
            </Button>
          </div>
        ))}
      </section>

      {adding ? (
        <section className="detail-section">
          <InputField label="Thread name" placeholder="e.g. Efficient RL" value={form.name} onChange={(name) => setForm({ ...form, name })} />
          <InputField label="Keywords (comma separated)" placeholder="offline RL, value function" value={form.keywords} onChange={(keywords) => setForm({ ...form, keywords })} />
          <InputField label="Seed papers (arXiv ids or links, comma separated)" placeholder="2401.01234, https://arxiv.org/abs/2402.05678" value={form.seeds} onChange={(seeds) => setForm({ ...form, seeds })} />
          <div className="detail-actions">
            <Button size="small" isDisabled={!form.name.trim()} onPress={() => void create()}>
              Make thread
            </Button>
            <Button size="small" variant="neutral" onPress={() => setAdding(false)}>
              Cancel
            </Button>
          </div>
        </section>
      ) : (
        <div className="detail-actions">
          <Button variant="neutral" onPress={() => setAdding(true)}>
            <IconGitBranch />
            New thread
          </Button>
          <Button variant="neutral" onPress={onCompare}>
            Compare papers
          </Button>
        </div>
      )}

      {followed && (followed.authors.length > 0 || followed.papers.length > 0) && (
        <section className="story-list">
          <TextSmallStrong elementType="h2" className="section-label">
            From people you follow
          </TextSmallStrong>
          {followed.papers.length === 0 && (
            <TextSmall className="muted">Following {followed.authors.map((a) => a.name).join(", ")}. New papers by them show up here.</TextSmall>
          )}
          <ul className="history">
            {followed.papers.map((p) => (
              <li key={p.arxiv_id}>
                {p.story_id ? (
                  <button className="story-card-open" onClick={() => onOpen(p.story_id!)}>
                    <TextSmall>{p.title}</TextSmall>
                  </button>
                ) : (
                  <TextSmall>{p.title}</TextSmall>
                )}
                <TextSmall className="muted"> · {p.who.join(", ")}</TextSmall>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
