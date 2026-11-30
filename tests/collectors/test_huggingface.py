from __future__ import annotations

import copy

import httpx
import pytest

from agentware.collectors.base import CollectorError
from agentware.collectors.huggingface import HFModelsCollector, HFPapersCollector
from agentware.tools.http import RateLimitedError
from tests.collectors.conftest import Harness, config, fixture_json, json_response

PAPERS = fixture_json("huggingface/daily_papers.json")
MODELS = fixture_json("huggingface/trending_models.json")


def test_papers_map_fields(harness: Harness) -> None:
    items = HFPapersCollector().fetch(
        harness.ctx(lambda r: json_response(PAPERS), config("hf_papers"))
    )
    paper = PAPERS[0]["paper"]
    assert len(items) == len(PAPERS)  # same list for today and yesterday → deduplicated
    item = items[0]
    assert item.external_id == paper["id"]
    assert item.url == f"https://huggingface.co/papers/{paper['id']}"
    assert item.entity_key == f"arxiv:{paper['id']}"
    assert item.metric_name == "upvotes" and item.metric_value == paper["upvotes"]
    assert item.text and item.author


def test_papers_ask_for_today_and_yesterday(harness: Harness) -> None:
    HFPapersCollector().fetch(harness.ctx(lambda r: json_response([]), config("hf_papers")))
    assert [r.url.params["date"] for r in harness.requests] == ["2026-11-30", "2026-11-29"]


def test_papers_empty_weekend(harness: Harness) -> None:
    assert (
        HFPapersCollector().fetch(harness.ctx(lambda r: json_response([]), config("hf_papers")))
        == []
    )


def test_papers_malformed_entry_skipped(harness: Harness) -> None:
    data = [{"paper": {"title": "no id"}}, *copy.deepcopy(PAPERS[:1])]
    items = HFPapersCollector().fetch(
        harness.ctx(lambda r: json_response(data), config("hf_papers"))
    )
    assert len(items) == 1 and harness.skips("malformed paper entry")


def test_papers_unexpected_shape_raises(harness: Harness) -> None:
    with pytest.raises(CollectorError):
        HFPapersCollector().fetch(
            harness.ctx(lambda r: json_response({"error": "x"}), config("hf_papers"))
        )


def test_models_map_fields_and_keep_tags(harness: Harness) -> None:
    items = HFModelsCollector().fetch(
        harness.ctx(lambda r: json_response(MODELS), config("hf_models", limit=30))
    )
    model = MODELS[0]
    assert len(items) == len(MODELS)
    item = items[0]
    assert item.title == model["id"] and item.url == f"https://huggingface.co/{model['id']}"
    assert item.entity_key == f"hf:model:{model['id'].lower()}"
    assert item.metric_name == "likes" and item.metric_value == model["likes"]
    assert item.source_tags[0] == model["pipeline_tag"]
    assert harness.requests[0].url.params["sort"] == "trendingScore"


def test_models_quantized_upload_keeps_base_model_tag(harness: Harness) -> None:
    data = [
        {
            "id": "someone/Base-7B-GGUF",
            "likes": 40,
            "tags": ["gguf", "base_model:quantized:org/Base-7B"],
            "createdAt": "2026-11-28T00:00:00.000Z",
        }
    ]
    [item] = HFModelsCollector().fetch(
        harness.ctx(lambda r: json_response(data), config("hf_models"))
    )
    assert "base_model:quantized:org/Base-7B" in item.source_tags


def test_models_private_skipped(harness: Harness) -> None:
    data = copy.deepcopy(MODELS[:2])
    data[0]["private"] = True
    items = HFModelsCollector().fetch(
        harness.ctx(lambda r: json_response(data), config("hf_models"))
    )
    assert len(items) == 1 and harness.skips("private model")


def test_models_rate_limited(harness: Harness) -> None:
    with pytest.raises(RateLimitedError):
        HFModelsCollector().fetch(harness.ctx(lambda r: httpx.Response(429), config("hf_models")))
