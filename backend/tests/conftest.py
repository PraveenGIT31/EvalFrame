"""Shared pytest fixtures for EvalFrame backend tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from evalframe.api.app import create_app
from evalframe.config import Settings
from evalframe.models.schemas import (
    DatasetCreate,
    GoldenItem,
    JudgeConfig,
    JudgeProvider,
    MetricConfig,
    MetricType,
    SuiteCreate,
    TargetConfig,
    TargetType,
)
from evalframe.storage.run_store import RunStore, create_db_engine, init_db
from evalframe.storage.yaml_store import YamlStore


@pytest.fixture()
def tmp_settings(tmp_path: Path) -> Settings:
    db_path = tmp_path / "test_evalframe.db"
    return Settings(
        evalframe_data_dir=tmp_path,
        evalframe_db_url=f"sqlite:///{db_path.as_posix()}",
        langsmith_tracing=False,
    )


@pytest.fixture()
def yaml_store(tmp_settings: Settings) -> YamlStore:
    return YamlStore(tmp_settings.datasets_dir, tmp_settings.suites_dir)


@pytest.fixture()
def run_store(tmp_settings: Settings) -> RunStore:
    engine = create_db_engine(tmp_settings.db_url)
    init_db(engine)
    return RunStore(engine)


@pytest.fixture()
def sample_dataset(yaml_store: YamlStore):
    return yaml_store.save_dataset(
        DatasetCreate(
            id="demo_ds",
            name="Demo Support Dataset",
            description="Sample goldens for unit testing",
            goldens=[
                GoldenItem(
                    id="g1",
                    input="What is the refund window?",
                    expected_output="30 days from purchase.",
                    actual_output="Customers can request a refund within 30 days.",
                    retrieval_context=["Refund policy: 30 days from purchase date."],
                    context=["Refund policy: 30 days from purchase date."],
                ),
                GoldenItem(
                    id="g2",
                    input="Do you ship internationally?",
                    expected_output="Yes, to over 40 countries.",
                    actual_output="Yes, we ship to more than 40 countries worldwide.",
                    retrieval_context=["Shipping covers 40+ countries globally."],
                    context=["Shipping covers 40+ countries globally."],
                ),
            ],
        )
    )


@pytest.fixture()
def sample_suite(yaml_store: YamlStore, sample_dataset):
    return yaml_store.save_suite(
        SuiteCreate(
            id="demo_suite",
            name="Demo RAG Suite",
            dataset_id=sample_dataset.id,
            target=TargetConfig(type=TargetType.STATIC),
            judge=JudgeConfig(provider=JudgeProvider.OPENAI, model="gpt-4o-mini"),
            metrics=[
                MetricConfig(id="m1", type=MetricType.ANSWER_RELEVANCY, threshold=0.7),
                MetricConfig(
                    id="m2",
                    type=MetricType.G_EVAL,
                    name="Policy Accuracy",
                    criteria="Verify factual alignment with expected output.",
                    threshold=0.7,
                ),
            ],
            langsmith_enabled=False,
        )
    )


@pytest.fixture()
def api_client(tmp_settings: Settings) -> TestClient:
    app = create_app(tmp_settings)
    with TestClient(app) as client:
        yield client
