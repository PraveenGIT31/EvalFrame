"""FastAPI dependency helpers backed by app.state."""

from __future__ import annotations

from fastapi import Request

from evalframe.config import Settings
from evalframe.engine.runner import EvalRunner, RunEventBus
from evalframe.storage.run_store import RunStore
from evalframe.storage.yaml_store import YamlStore


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_yaml_store(request: Request) -> YamlStore:
    return request.app.state.yaml_store


def get_run_store(request: Request) -> RunStore:
    return request.app.state.run_store


def get_event_bus(request: Request) -> RunEventBus:
    return request.app.state.event_bus


def get_runner(request: Request) -> EvalRunner:
    return request.app.state.runner
