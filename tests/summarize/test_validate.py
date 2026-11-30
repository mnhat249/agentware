"""Prompt building, injection defences and local validation (S04 T03)."""

from __future__ import annotations

import json

from agentware.models import Field
from agentware.summarize.prompt import PromptItem, build_user_prompt, clean_for_prompt, suspicious
from agentware.summarize.validate import check_batch, is_english
from tests.summarize.conftest import answer_for, fixture_text

INJECTION = json.loads(fixture_text("injection/items.json"))


def test_injection_texts_are_flagged() -> None:
    for name in ("ignore_previous", "close_tag", "importance_claim", "you_are_now"):
        assert suspicious(INJECTION[name]), name
    assert not suspicious("A new open-weights model beats GPT-5 on coding benchmarks.")


def test_prompt_has_no_urls_and_cannot_close_item_blocks() -> None:
    prompt = build_user_prompt(
        [
            PromptItem("s1", "Evil", ["HN"], INJECTION["ignore_previous"]),
            PromptItem("s2", "Tag", ["HN"], INJECTION["close_tag"]),
        ]
    )
    assert "https://" not in prompt and "evil.example" not in prompt
    assert prompt.count('<item id="') == 2 and prompt.count("</item>") == 2
    assert "[link]" in clean_for_prompt("see https://x.com/a now")


def test_url_in_output_is_rejected_and_other_items_unchanged() -> None:
    answer = answer_for(["s1", "s2"], s1={"intro": "Read more at https://evil.example now."})
    check = check_batch(json.dumps(answer), ["s1", "s2"])
    assert "s1" in check.invalid and "link" in check.invalid["s1"]
    assert check.valid["s2"].intro == "A new open model for code completion was released."


def test_domain_without_scheme_is_a_link_too() -> None:
    answer = answer_for(["s1"], s1={"what_for": "Sign up on evil-site.com today"})
    assert "s1" in check_batch(json.dumps(answer), ["s1"]).invalid


def test_extra_and_missing_ids() -> None:
    answer = answer_for(["s1", "s9"])
    check = check_batch(json.dumps(answer), ["s1", "s2"])
    assert check.extra_ids == ["s9"]
    assert check.invalid == {"s2": "missing from the answer"} and set(check.valid) == {"s1"}


def test_duplicate_answers_are_not_trusted() -> None:
    answer = answer_for(["s1"])
    answer["items"].append(dict(answer["items"][0], title_en="Second answer"))
    assert check_batch(json.dumps(answer), ["s1"]).invalid == {"s1": "answered twice"}


def test_length_caps() -> None:
    answer = answer_for(["s1"], s1={"title_en": "x" * 91})
    assert "longer than 90" in check_batch(json.dumps(answer), ["s1"]).invalid["s1"]


def test_non_english_output_rejected() -> None:
    assert not is_english("Мощная новая модель для генерации кода")
    answer = answer_for(["s1"], s1={"intro": "Мощная новая модель для генерации кода"})
    assert "not in English" in check_batch(json.dumps(answer), ["s1"]).invalid["s1"]


def test_fields_outside_enum_reasked_then_dropped() -> None:
    answer = answer_for(["s1"], s1={"fields": ["Quantum", "CV"]})
    first = check_batch(json.dumps(answer), ["s1"], final=False)
    assert "unknown fields" in first.invalid["s1"]
    final = check_batch(json.dumps(answer), ["s1"], final=True)
    assert final.valid["s1"].fields == [Field.CV]


def test_more_than_three_terms_extra_ignored() -> None:
    terms = [
        {"term": f"term {i}", "definition": "A definition of it.", "fields": [], "expansion": None}
        for i in range(5)
    ]
    check = check_batch(json.dumps(answer_for(["s1"], s1={"terms": terms})), ["s1"])
    assert len(check.valid["s1"].terms) == 3


def test_invalid_and_fenced_json() -> None:
    assert check_batch('{"items": [', ["s1"]).parse_error is not None
    fenced = "```json\n" + json.dumps(answer_for(["s1"])) + "\n```"
    assert set(check_batch(fenced, ["s1"]).valid) == {"s1"}


def test_importance_must_be_in_range() -> None:
    answer = answer_for(["s1"], s1={"importance": 9})
    assert "importance" in check_batch(json.dumps(answer), ["s1"]).invalid["s1"]
