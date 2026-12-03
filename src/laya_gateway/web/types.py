"""Shared web-access types."""
from __future__ import annotations

from dataclasses import dataclass


class WebError(RuntimeError):
    """A web step failed; the turn continues without web results and the message says why."""


@dataclass(frozen=True)
class Source:
    title: str
    url: str
    content: str
