"""Application configuration and workspace paths for EvalFrame."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_data_dir() -> Path:
    """Resolve the workspace root containing datasets/ and suites/."""
    cwd = Path.cwd()
    if (cwd / "datasets").exists() or (cwd / "suites").exists():
        return cwd
    # When invoked from backend/, step up to repo root if present.
    if cwd.name == "backend" and ((cwd.parent / "datasets").exists() or (cwd.parent / "suites").exists()):
        return cwd.parent
    return cwd


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    evalframe_data_dir: Path = Field(default_factory=_default_data_dir)
    evalframe_db_url: Optional[str] = Field(default=None)
    evalframe_host: str = Field(default="127.0.0.1")
    evalframe_port: int = Field(default=8000)

    # LangSmith tracing
    langsmith_tracing: bool = Field(default=True)
    langsmith_api_key: Optional[str] = Field(default=None)
    langchain_api_key: Optional[str] = Field(default=None)
    langsmith_project: str = Field(default="evalframe-evals")
    langsmith_endpoint: str = Field(default="https://api.smith.langchain.com")

    # LLM Judge / Synthesizer providers
    openai_api_key: Optional[str] = Field(default=None)
    anthropic_api_key: Optional[str] = Field(default=None)
    google_api_key: Optional[str] = Field(default=None)
    gemini_api_key: Optional[str] = Field(default=None)
    azure_openai_api_key: Optional[str] = Field(default=None)
    azure_openai_endpoint: Optional[str] = Field(default=None)
    openai_api_version: str = Field(default="2024-08-01-preview")
    ollama_base_url: str = Field(default="http://localhost:11434")

    @property
    def data_dir(self) -> Path:
        return self.evalframe_data_dir.resolve()

    @property
    def datasets_dir(self) -> Path:
        path = self.data_dir / "datasets"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def suites_dir(self) -> Path:
        path = self.data_dir / "suites"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def db_url(self) -> str:
        if self.evalframe_db_url:
            return self.evalframe_db_url
        db_path = self.data_dir / "evalframe.db"
        return f"sqlite:///{db_path.as_posix()}"

    @property
    def resolved_langsmith_key(self) -> Optional[str]:
        return self.langsmith_api_key or self.langchain_api_key

    @property
    def resolved_google_key(self) -> Optional[str]:
        return self.gemini_api_key or self.google_api_key

    def provider_status(self) -> dict[str, bool]:
        """Return non-secret boolean status of configured credentials."""
        return {
            "openai": bool(self.openai_api_key),
            "anthropic": bool(self.anthropic_api_key),
            "gemini": bool(self.resolved_google_key),
            "azure_openai": bool(self.azure_openai_api_key and self.azure_openai_endpoint),
            "ollama": bool(self.ollama_base_url),
            "langsmith": bool(self.langsmith_tracing and self.resolved_langsmith_key),
        }


def get_settings() -> Settings:
    """Create a Settings instance reading current environment and .env."""
    return Settings()
