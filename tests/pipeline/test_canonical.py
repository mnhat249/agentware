from __future__ import annotations

import pytest

from agentware.pipeline.canonical import canonical_url, entity_key, entity_key_for_url
from tests.pipeline.conftest import make_item


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://www.Example.com/a/?utm_source=x&b=2&a=1#frag", "https://example.com/a?a=1&b=2"),
        ("http://example.com:80/path/", "https://example.com/path"),
        ("https://m.example.com/x?fbclid=1&gclid=2&si=3", "https://example.com/x"),
        # Generic share params are kept off share hosts, stripped on them.
        ("https://github.com/o/r?ref=dev-branch", "https://github.com/o/r?ref=dev-branch"),
        ("https://example.com/x?source=sidebar&s=2", "https://example.com/x?s=2&source=sidebar"),
        ("https://github.com/o/r?ref=main", "https://github.com/o/r?ref=main"),
        # Feed/share token values are tracking on any host.
        ("https://example.com/x?source=rss", "https://example.com/x"),
        ("https://example.com/x?ref=hn&id=3", "https://example.com/x?id=3"),
        ("https://example.com/x?source=RSS_feed", "https://example.com/x"),
        ("https://example.com/x?ref=newsletter", "https://example.com/x"),
        ("https://example.com/x?source=email", "https://example.com/x"),
        ("https://x.com/u/status/1?s=20&t=abc", "https://x.com/u/status/1?t=abc"),
        (
            "https://www.reddit.com/r/ml/comments/1?share=1&ref=share",
            "https://reddit.com/r/ml/comments/1",
        ),
        ("https://blog.substack.com/p/post?source=email", "https://blog.substack.com/p/post"),
        ("https://youtube.com/watch?v=abc&si=xyz&ref=1", "https://youtube.com/watch?v=abc"),
        ("https://example.com/?utm_medium=social", "https://example.com"),
        ("https://example.com:8443/x", "https://example.com:8443/x"),
        ("example.com/page", "https://example.com/page"),
        ("https://bücher.example/Ä", "https://xn--bcher-kva.example/Ä"),
    ],
)
def test_canonical_url(raw: str, expected: str) -> None:
    assert canonical_url(raw) == expected


@pytest.mark.parametrize(
    ("url", "key"),
    [
        ("https://arxiv.org/abs/2501.01234v3", "arxiv:2501.01234"),
        ("https://arxiv.org/pdf/2501.01234", "arxiv:2501.01234"),
        ("https://arxiv.org/pdf/2501.01234v2.pdf", "arxiv:2501.01234"),
        ("https://huggingface.co/papers/2501.01234", "arxiv:2501.01234"),
        ("https://github.com/Owner/Repo/tree/main", "gh:owner/repo"),
        ("https://github.com/owner/repo.git", "gh:owner/repo"),
        ("https://github.com/owner/repo/releases/tag/v1.2", "gh:owner/repo@v1.2"),
        ("https://github.com/owner/repo/issues/42", "gh:owner/repo#42"),
        ("https://github.com/topics/llm", None),
        ("https://huggingface.co/Org/Model-7B", "hf:model:org/model-7b"),
        ("https://huggingface.co/blog/some-post", None),
        ("https://news.ycombinator.com/item?id=123", "hn:123"),
        ("https://example.com/post", None),
    ],
)
def test_entity_key_for_url(url: str, key: str | None) -> None:
    assert entity_key_for_url(url) == key


def test_quantized_upload_maps_to_base_model() -> None:
    item = make_item(
        "hfm",
        "someone/Base-7B-GGUF",
        "someone/Base-7B-GGUF",
        "https://huggingface.co/someone/Base-7B-GGUF",
        source_tags=["gguf", "base_model:quantized:Org/Base-7B"],
    )
    assert entity_key(item) == "hf:model:org/base-7b"


def test_finetune_keeps_its_own_key() -> None:
    item = make_item(
        "hfm",
        "someone/Base-7B-Chat",
        "someone/Base-7B-Chat",
        "https://huggingface.co/someone/Base-7B-Chat",
        source_tags=["base_model:finetune:org/Base-7B"],
    )
    assert entity_key(item) == "hf:model:someone/base-7b-chat"


def test_url_with_only_tracking_params_keeps_collector_key() -> None:
    item = make_item("x", "1", "t", "https://example.com/?utm_source=a", entity_key="custom:1")
    assert canonical_url(item.url) == "https://example.com"
    assert entity_key(item) == "custom:1"
