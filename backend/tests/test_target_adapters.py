"""Tests for static, HTTP, and Python callable Target Adapters."""

from pathlib import Path

import httpx
import pytest

from evalframe.engine.target_adapters import invoke_target
from evalframe.models.schemas import GoldenItem, TargetConfig, TargetType


@pytest.mark.asyncio
async def test_static_target_adapter(tmp_path: Path):
    golden = GoldenItem(
        input="Hello",
        actual_output="World",
        retrieval_context=["ctx-1"],
    )
    res = await invoke_target(TargetConfig(type=TargetType.STATIC), golden, tmp_path)
    assert res.actual_output == "World"
    assert res.retrieval_context == ["ctx-1"]


@pytest.mark.asyncio
async def test_python_callable_file_adapter(tmp_path: Path):
    target_file = tmp_path / "my_bot.py"
    target_file.write_text(
        'def answer(prompt, context=None):\n'
        '    return {"actual_output": f"Echo: {prompt}", "retrieval_context": context or []}\n',
        encoding="utf-8",
    )
    golden = GoldenItem(input="Test prompt", context=["doc1"])
    cfg = TargetConfig(type=TargetType.PYTHON_CALLABLE, callable_ref="my_bot.py:answer")
    res = await invoke_target(cfg, golden, tmp_path)
    assert res.actual_output == "Echo: Test prompt"
    assert res.retrieval_context == ["doc1"]


@pytest.mark.asyncio
async def test_http_target_adapter(monkeypatch, tmp_path: Path):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"data": {"answer": "42", "docs": ["guide.md"]}}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None, headers=None):
            assert url == "http://localhost:9999/chat"
            assert json["query"] == "Meaning?"
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    cfg = TargetConfig(
        type=TargetType.HTTP,
        url="http://localhost:9999/chat",
        input_field="query",
        actual_output_path="data.answer",
        retrieval_context_path="data.docs",
    )
    res = await invoke_target(cfg, GoldenItem(input="Meaning?"), tmp_path)
    assert res.actual_output == "42"
    assert res.retrieval_context == ["guide.md"]
