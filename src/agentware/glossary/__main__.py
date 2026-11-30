"""``python -m agentware.glossary list [--status auto] | search <text> | seed``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from contextlib import closing

from agentware.glossary.search import search
from agentware.glossary.seed import seed
from agentware.models import GlossaryTerm, TermStatus
from agentware.store import connect, repo


def _print(term: GlossaryTerm, mentions: int) -> None:
    expansion = f" ({term.expansion})" if term.expansion else ""
    fields = f" [{', '.join(f.value for f in term.fields)}]" if term.fields else ""
    print(f"- {term.term}{expansion}{fields} · {term.status.value} · {mentions} stories")
    print(f"    {term.explanation}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agentware.glossary")
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("list", help="list terms")
    listing.add_argument("--status", choices=[s.value for s in TermStatus])
    finder = sub.add_parser("search", help="search terms (typos are fine)")
    finder.add_argument("text", nargs="+")
    sub.add_parser("seed", help="load the curated terms (safe to run again)")
    args = parser.parse_args(argv)
    with closing(connect()) as conn:
        if args.command == "seed":
            result = seed(conn)
            print(
                f"Curated glossary: {len(result.inserted)} added, {len(result.upgraded)} auto "
                f"terms upgraded, {len(result.refreshed)} refreshed, {len(result.kept)} kept "
                "(approved or rejected by you)."
            )
            return 0
        if args.command == "list":
            status = TermStatus(args.status) if args.status else None
            terms = repo.list_terms(conn, status=status)
        else:
            terms = search(conn, " ".join(args.text))
        if not terms:
            print("No terms.")
        for term in terms:
            _print(term, term.mention_count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
