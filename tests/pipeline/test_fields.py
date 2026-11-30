from __future__ import annotations

from agentware.models import Field, FieldsSource
from agentware.pipeline.fields import assign, from_keywords, from_tags
from tests.pipeline.conftest import make_item


def test_arxiv_categories() -> None:
    fields, source = assign([make_item("hfp", "1", "A paper", source_tags=["cs.CV", "cs.LG"])])
    assert fields == [Field.CV, Field.ML] and source is FieldsSource.SOURCE_TAGS


def test_hf_pipeline_tag() -> None:
    assert from_tags(["text-to-image"]) == {Field.GENERATIVE}
    assert from_tags(["TEXT-GENERATION"]) == {Field.NLP}


def test_keyword_rule() -> None:
    fields, source = assign([make_item("hn", "1", "New segmentation model beats SAM")])
    assert fields == [Field.CV] and source is FieldsSource.RULES


def test_unrelated_word_triggers_nothing() -> None:
    assert from_keywords("Our data pipeline migration to Postgres") == set()
    assert assign([make_item("hn", "1", "Pipeline improvements for data engineering")]) == (
        [],
        None,
    )


def test_capped_at_three_most_specific_first() -> None:
    item = make_item(
        "hfp",
        "1",
        "x",
        source_tags=["cs.CV", "cs.CL", "cs.LG", "cs.RO", "reinforcement-learning"],
    )
    fields, _ = assign([item])
    assert fields == [Field.CV, Field.ROBOTICS, Field.RL]


def test_union_over_cluster_items() -> None:
    items = [
        make_item("gh", "1", "o/r", source_tags=["computer-vision"]),
        make_item("hfm", "2", "o/m", source_tags=["text-to-image"]),
    ]
    assert assign(items)[0] == [Field.CV, Field.GENERATIVE]


def test_llm_fields_beat_rules_but_not_source_tags() -> None:
    plain = [make_item("hn", "1", "New segmentation model")]
    kept = assign(plain, current_source=FieldsSource.LLM, current_fields=[Field.MULTIMODAL])
    assert kept == ([Field.MULTIMODAL], FieldsSource.LLM)
    tagged = [make_item("hfp", "1", "x", source_tags=["cs.CL"])]
    won = assign(tagged, current_source=FieldsSource.LLM, current_fields=[Field.MULTIMODAL])
    assert won == ([Field.NLP], FieldsSource.SOURCE_TAGS)
