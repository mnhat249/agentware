// An underlined AI term that shows its plain-English meaning in place (UC-R3).
// react-aria-components DialogTrigger + Popover (non-modal; Escape and outside click close it),
// styled with SDS tokens — SDS has no generic popover.
import { Button as SdsButton, TextSmall, TextSmallStrong } from "primitives";
import { useState } from "react";
import { Button, Dialog, DialogTrigger, Popover } from "react-aria-components";
import { api } from "../api";
import type { TermMeaning } from "../types";

export function TermPopover({
  termId,
  text,
  onMore,
}: {
  termId: number;
  text: string;
  onMore: (termId: number) => void;
}) {
  const [term, setTerm] = useState<TermMeaning | null>(null);
  return (
    <DialogTrigger
      onOpenChange={(open) => {
        if (open) void api().then(async (a) => {
          if (!term) setTerm(await a.term(termId));
          await a.record_term_open(termId);
        });
      }}
    >
      <Button className="term-link" aria-label={`${text}: what this means`}>
        {text}
      </Button>
      <Popover className="term-popover" placement="bottom start" offset={6}>
        <Dialog className="term-popover-body" aria-label={`Meaning of ${text}`}>
          {term ? (
            <>
              <TextSmallStrong elementType="p">
                {term.term}
                {term.expansion ? ` — ${term.expansion}` : ""}
              </TextSmallStrong>
              <TextSmall elementType="p">{term.meaning}</TextSmall>
              <SdsButton size="small" variant="subtle" onPress={() => onMore(termId)}>
                More about this term
              </SdsButton>
            </>
          ) : (
            <TextSmall elementType="p">Loading…</TextSmall>
          )}
        </Dialog>
      </Popover>
    </DialogTrigger>
  );
}
