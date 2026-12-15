"""FastAPI application factory with lifespan initialization and optional SPA serving."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from evalframe import __version__
from evalframe.api.routes import datasets, goldens, runs, settings as settings_routes, suites
from evalframe.config import Settings, get_settings
from evalframe.engine.runner import EvalRunner, RunEventBus
from evalframe.storage.run_store import RunStore, create_db_engine, init_db
from evalframe.storage.yaml_store import YamlStore


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    resolved_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = create_db_engine(resolved_settings.db_url)
        init_db(engine)
        yaml_store = YamlStore(resolved_settings.datasets_dir, resolved_settings.suites_dir)
        run_store = RunStore(engine)
        event_bus = RunEventBus()
        runner = EvalRunner(
            settings=resolved_settings,
            yaml_store=yaml_store,
            run_store=run_store,
            event_bus=event_bus,
        )
        app.state.settings = resolved_settings
        app.state.engine = engine
        app.state.yaml_store = yaml_store
        app.state.run_store = run_store
        app.state.event_bus = event_bus
        app.state.runner = runner
        app.state.background_tasks = set()

        yield

        # Cancel any in-flight tasks on shutdown
        for task in list(app.state.background_tasks):
            if not task.done():
                task.cancel()
        if app.state.background_tasks:
            await asyncio.gather(*app.state.background_tasks, return_exceptions=True)

    app = FastAPI(
        title="EvalFrame API",
        version=__version__,
        description="DeepEval-first evaluation framework with Golden Studio & LangSmith tracing.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(settings_routes.router, prefix="/api")
    app.include_router(datasets.router, prefix="/api")
    app.include_router(goldens.router, prefix="/api")
    app.include_router(suites.router, prefix="/api")
    app.include_router(runs.router, prefix="/api")

    # Serve compiled frontend bundle when present
    dist_dir = Path(__file__).resolve().parents[3] / "frontend" / "dist"
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            candidate = dist_dir / full_path
            if full_path and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(dist_dir / "index.html"))

    return app


app = create_app()
