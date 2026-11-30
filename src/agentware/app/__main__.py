"""``python -m agentware.app demo`` — S06 demo checkpoint: page 1 of stories, one story
detail, the run status and a glossary lookup, printed as JSON (what a UI would receive)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from typing import Any

from agentware.app import monitor
from agentware.app.glossary_api import GlossaryAPI
from agentware.app.serialize import jsonable as _jsonable
from agentware.app.service import AppService


def demo(term: str) -> dict[str, Any]:
    service = AppService()
    page = service.list_stories(page=1)
    detail = service.get_story(page.items[0].id) if page.items else None
    glossary = GlossaryAPI()
    return {
        "app_state": _jsonable(service.app_state()),
        "run_status": _jsonable(monitor.run_status()),
        "stories_page_1": _jsonable(page),
        "story_detail": _jsonable(detail),
        "glossary_lookup": _jsonable(glossary.search(term, limit=3)),
        "usage_today": _jsonable(service.usage_today()),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agentware.app")
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("demo", help="print what the UI would receive, as JSON")
    d.add_argument("--term", default="mixture of experts")
    args = parser.parse_args(argv)
    print(json.dumps(demo(args.term), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
