// Figma: frame "Screen/Feed/compact/light" (node 2:690).
import { IconArrowLeft, IconArrowRight } from "icons";
import {
  Button,
  SelectField,
  SelectItem,
  TagToggle,
  TagToggleGroup,
  TagToggleList,
  Text,
  TextSmall,
} from "primitives";
import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { StoryCard } from "../components/StoryCard";
import type { FilterOptions, ReadFilter, StoryFilter, StoryPage } from "../types";

const ANY = "__any__";

function EmptyState({
  filter,
  nextRun,
  onClear,
  onRunNow,
}: {
  filter: StoryFilter;
  nextRun: string;
  onClear: () => void;
  onRunNow: () => void;
}) {
  const narrowed = filter.source || filter.topic || filter.field;
  if (narrowed || filter.read === "saved") {
    return (
      <div className="empty">
        <Text>{filter.read === "saved" && !narrowed ? "No saved stories." : "No stories match these filters."}</Text>
        <Button variant="neutral" size="small" onPress={onClear}>
          Clear filters
        </Button>
      </div>
    );
  }
  if (filter.read === "unread") {
    return (
      <div className="empty">
        <Text>You're up to date.</Text>
        <TextSmall className="muted">{nextRun || "New stories arrive with the next run."}</TextSmall>
      </div>
    );
  }
  return (
    <div className="empty">
      <Text>No stories yet. The first run takes about a minute.</Text>
      <Button size="small" onPress={onRunNow}>
        Run now
      </Button>
    </div>
  );
}

export function Feed({
  onOpen,
  refreshKey,
  nextRun,
  onRunNow,
  selectedId,
}: {
  onOpen: (id: number) => void;
  refreshKey: number;
  nextRun: string;
  onRunNow: () => void;
  selectedId?: number;
}) {
  const [page, setPage] = useState<StoryPage | null>(null);
  const [options, setOptions] = useState<FilterOptions>({ sources: [], fields: [], topics: [] });

  const load = useCallback(async (filt: StoryFilter | null, n: number) => {
    const a = await api();
    setPage(await a.list_stories(filt, n));
  }, []);

  useEffect(() => {
    void load(null, page?.page ?? 1);
    void api().then((a) => a.filter_options().then(setOptions));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, refreshKey]);

  const filter = page?.filter ?? { read: "all", source: null, topic: null, field: null };
  const change = (patch: Partial<StoryFilter>) => void load({ ...filter, ...patch }, 1);

  const toggleSaved = async (id: number) => {
    await (await api()).toggle_saved(id);
    void load(filter, page?.page ?? 1);
  };

  return (
    <div className="feed">
      <TagToggleGroup
        aria-label="Show"
        selectionMode="single"
        disallowEmptySelection
        selectedKeys={[filter.read]}
        onSelectionChange={(keys) => {
          const [key] = [...keys];
          if (key) change({ read: key as ReadFilter });
        }}
      >
        <TagToggleList>
          <TagToggle id="all">All</TagToggle>
          <TagToggle id="unread">Unread</TagToggle>
          <TagToggle id="saved">Saved</TagToggle>
        </TagToggleList>
      </TagToggleGroup>

      <div className="feed-filters">
        <SelectField
          aria-label="Source"
          placeholder="Source"
          selectedKey={filter.source ?? ANY}
          onSelectionChange={(k) => change({ source: k === ANY ? null : String(k) })}
        >
          <SelectItem id={ANY}>Any source</SelectItem>
          {options.sources.map((s) => (
            <SelectItem key={s.id} id={s.id}>
              {s.name}
            </SelectItem>
          ))}
        </SelectField>
        <SelectField
          aria-label="Field"
          placeholder="Field"
          selectedKey={filter.field ?? ANY}
          onSelectionChange={(k) => change({ field: k === ANY ? null : String(k) })}
        >
          <SelectItem id={ANY}>Any field</SelectItem>
          {options.fields.map((f) => (
            <SelectItem key={f} id={f}>
              {f}
            </SelectItem>
          ))}
        </SelectField>
        {(options.topics.length > 0 || filter.topic) && (
          <SelectField
            aria-label="Your topic"
            placeholder="Topic"
            selectedKey={filter.topic ?? ANY}
            onSelectionChange={(k) => change({ topic: k === ANY ? null : String(k) })}
          >
            <SelectItem id={ANY}>Any topic</SelectItem>
            {options.topics.map((t) => (
              <SelectItem key={t} id={t}>
                {t}
              </SelectItem>
            ))}
          </SelectField>
        )}
      </div>

      {page && page.items.length === 0 && (
        <EmptyState
          filter={filter}
          nextRun={nextRun}
          onClear={() => change({ read: "all", source: null, topic: null, field: null })}
          onRunNow={onRunNow}
        />
      )}

      <div className="story-list">
        {page?.items.map((card) => (
          <StoryCard
            key={card.id}
            card={card}
            selected={card.id === selectedId}
            onOpen={onOpen}
            onToggleSaved={toggleSaved}
          />
        ))}
      </div>

      {page && page.pages > 1 && (
        <nav className="pager" aria-label="Page navigation">
          <Button
            variant="subtle"
            isDisabled={page.page <= 1}
            onPress={() => void load(filter, page.page - 1)}
          >
            <IconArrowLeft />
            Previous
          </Button>
          <TextSmall className="muted">
            Page {page.page} of {page.pages}
          </TextSmall>
          <Button
            variant="subtle"
            isDisabled={page.page >= page.pages}
            onPress={() => void load(filter, page.page + 1)}
          >
            Next
            <IconArrowRight />
          </Button>
        </nav>
      )}
    </div>
  );
}
