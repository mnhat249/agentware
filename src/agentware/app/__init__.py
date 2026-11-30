"""UI-agnostic app API (S06 Part B). The window talks to the agent only through this package."""

from agentware.app import monitor, sources_api
from agentware.app.glossary_api import GlossaryAPI, GlossaryError, TermDetail, TermView
from agentware.app.service import (
    AppService,
    AppState,
    StoryCard,
    StoryDetail,
    StoryFilter,
    StoryPage,
)

__all__ = [
    "AppService",
    "AppState",
    "GlossaryAPI",
    "GlossaryError",
    "StoryCard",
    "StoryDetail",
    "StoryFilter",
    "StoryPage",
    "TermDetail",
    "TermView",
    "monitor",
    "sources_api",
]
