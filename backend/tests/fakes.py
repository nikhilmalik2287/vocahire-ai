"""Fake AI providers for unit tests (no network)."""

from __future__ import annotations

from collections.abc import Callable

from pydantic import BaseModel

from app.providers.base import ProviderError


class FakeLLM:
    """Returns canned objects per schema; can be told to fail."""

    is_mock = False
    name = "fake:llm"

    def __init__(self, responses: dict[str, Callable[[str, str], dict] | dict] | None = None, fail: bool = False):
        self.responses = responses or {}
        self.fail = fail
        self.calls: list[tuple[str, str]] = []

    async def complete_json(self, system: str, user: str, schema: type[BaseModel], *, fast: bool = False,
                            temperature: float = 0.3):
        self.calls.append((schema.__name__, user))
        if self.fail:
            raise ProviderError("simulated outage")
        r = self.responses[schema.__name__]
        data = r(system, user) if callable(r) else r
        return schema.model_validate(data)
