"""Self-growing glossary of specialized AI terms (S04), curated seed and review in S06."""

from agentware.glossary.search import find_terms_in_text, search
from agentware.glossary.store import Candidate, GlossaryGrower, GrowthResult, find_existing

__all__ = [
    "Candidate",
    "GlossaryGrower",
    "GrowthResult",
    "find_existing",
    "find_terms_in_text",
    "search",
]
