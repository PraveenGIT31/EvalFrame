"""Tests for LangSmithTracer RunTree, feedback posting, and trace URL resolution."""

import sys
from types import ModuleType, SimpleNamespace

from evalframe.config import Settings
from evalframe.engine.langsmith_tracer import LangSmithTracer
from evalframe.models.schemas import MetricScoreDTO


def test_langsmith_tracer_posts_run_and_feedback(monkeypatch, tmp_path):
    events = []
    feedbacks = []

    class FakeRunTree:
        def __init__(self, **kwargs):
            self.id = "run-uuid-123"
            self.name = kwargs["name"]
            self.children = []
            events.append(("init", kwargs))

        def post(self):
            events.append(("post", self.name))

        def create_child(self, **kwargs):
            child = FakeRunTree(**kwargs)
            self.children.append(child)
            return child

        def end(self, **kwargs):
            events.append(("end", self.name, kwargs))

        def patch(self):
            events.append(("patch", self.name))
            return SimpleNamespace(result=lambda: None)

    class FakeClient:
        def __init__(self, **kwargs):
            self.runs = SimpleNamespace(
                get_url=lambda run_id: f"https://smith.langchain.com/r/{run_id}"
            )

        def create_feedback(self, **kwargs):
            feedbacks.append(kwargs)

    fake_ls = ModuleType("langsmith")
    fake_ls.Client = FakeClient
    fake_ls_rt = ModuleType("langsmith.run_trees")
    fake_ls_rt.RunTree = FakeRunTree
    fake_ls_rh = ModuleType("langsmith.run_helpers")

    class _DummyCtx:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return None

        def __exit__(self, *args):
            return False

    fake_ls_rh.tracing_context = _DummyCtx

    monkeypatch.setitem(sys.modules, "langsmith", fake_ls)
    monkeypatch.setitem(sys.modules, "langsmith.run_trees", fake_ls_rt)
    monkeypatch.setitem(sys.modules, "langsmith.run_helpers", fake_ls_rh)

    settings = Settings(
        evalframe_data_dir=tmp_path,
        langsmith_tracing=True,
        langsmith_api_key="ls-test-key",
        langsmith_project="evalframe-test",
    )
    tracer = LangSmithTracer(settings)
    assert tracer.enabled is True

    handle = tracer.start_case_trace(
        run_id="r1",
        suite_id="s1",
        suite_name="Suite 1",
        dataset_id="d1",
        golden_id="g1",
        case_index=0,
        input_text="What is EvalFrame?",
    )
    with tracer.target_span(handle, "python_callable", "What is EvalFrame?"):
        pass

    scores = [
        MetricScoreDTO(
            metric_id="m1",
            metric_name="Answer Relevancy",
            metric_type="answer_relevancy",
            score=0.95,
            threshold=0.7,
            passed=True,
            reason="Directly answered.",
        )
    ]
    tracer.log_judge_span(handle, judge_model="gpt-4o-mini", metric_scores=scores)
    url = tracer.finish_case_trace(
        handle,
        actual_output="An eval framework.",
        retrieval_context=["EvalFrame docs"],
        metric_scores=scores,
    )

    assert url == "https://smith.langchain.com/r/run-uuid-123"
    assert len(feedbacks) == 1
    assert feedbacks[0]["key"] == "answer_relevancy"
    assert feedbacks[0]["score"] == 0.95
    assert feedbacks[0]["value"] == "PASS"
