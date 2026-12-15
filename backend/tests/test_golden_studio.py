"""Tests for Golden Studio synthesis and JSON/CSV/DeepEval import parsing."""

from types import SimpleNamespace

import pytest

from evalframe.config import Settings
from evalframe.engine import golden_studio
from evalframe.models.schemas import JudgeConfig


def test_parse_csv_with_column_mapping():
    csv_data = (
        "question,ground_truth,chunks,notes\n"
        '"What is SLA?","99.9% uptime","SLA guarantees 99.9% uptime || Credit applies",critical\n'
    )
    goldens, cols = golden_studio.parse_imported_goldens(
        content=csv_data,
        fmt="csv",
        column_mapping={
            "input": "question",
            "expected_output": "ground_truth",
            "context": "chunks",
            "comments": "notes",
        },
    )
    assert cols == ["question", "ground_truth", "chunks", "notes"]
    assert len(goldens) == 1
    assert goldens[0].input == "What is SLA?"
    assert goldens[0].expected_output == "99.9% uptime"
    assert goldens[0].context == ["SLA guarantees 99.9% uptime", "Credit applies"]
    assert goldens[0].comments == "critical"


def test_parse_deepeval_json_format():
    payload = '{"goldens": [{"input": "Hi?", "expected_output": "Hello!", "context": ["Greeting"]}]}'
    goldens, _ = golden_studio.parse_imported_goldens(content=payload, fmt="deepeval")
    assert len(goldens) == 1
    assert goldens[0].input == "Hi?"
    assert goldens[0].expected_output == "Hello!"
    assert goldens[0].context == ["Greeting"]


@pytest.mark.asyncio
async def test_synthesize_from_contexts_mocked(monkeypatch, tmp_settings: Settings):
    class FakeSynthesizer:
        def generate_goldens_from_contexts(self, **kwargs):
            return [
                SimpleNamespace(
                    input="What freezes at 0C?",
                    expected_output="Water freezes at 0C.",
                    context=kwargs["contexts"][0],
                    actual_output=None,
                    retrieval_context=None,
                    tools_called=None,
                    expected_tools=None,
                    source_file=None,
                    comments="synthetic",
                    additional_metadata={},
                    custom_column_key_values={},
                )
            ]

    monkeypatch.setattr(golden_studio, "_create_synthesizer", lambda judge, settings: FakeSynthesizer())
    items = await golden_studio.synthesize_from_contexts(
        contexts=[["Water freezes at 0C."]],
        include_expected_output=True,
        max_goldens_per_context=1,
        source_files=None,
        judge=JudgeConfig(),
        settings=tmp_settings,
    )
    assert len(items) == 1
    assert items[0].input == "What freezes at 0C?"
    assert items[0].expected_output == "Water freezes at 0C."
