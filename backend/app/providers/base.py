"""Pluggable metadata / instruction providers.

A provider looks up sets and their instruction booklets from an external source.
Only providers registered in ``registry`` are used; currently only the official LEGO
website provider is enabled. Additional providers (e.g. Rebrickable) can be added by
implementing ``Provider`` and registering them.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Protocol


@dataclass
class BookletInfo:
    url: str
    name: str = ""
    booklet_number: int = 1
    language: str = ""
    description: str = ""
    cover_url: str | None = None
    size_bytes: int | None = None
    additional: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SetInfo:
    set_number: str
    name: str = ""
    theme: str = ""
    subtheme: str = ""
    year: int | None = None
    pieces: int | None = None
    age_label: str = ""
    age_min: float | None = None
    description: str = ""
    image_url: str | None = None
    instructions_url: str | None = None
    provider: str = ""
    booklets: list[BookletInfo] = field(default_factory=list)
    categories: list[dict] = field(default_factory=list)  # [{"name": "Autos", "slug": "categories/cars/car-toys"}]
    product_url: str | None = None
    details_loaded: bool = False

    def to_dict(self) -> dict:
        d = asdict(self)
        d["booklets"] = [b.to_dict() for b in self.booklets]
        return d

    @classmethod
    def from_dict(cls, d: dict) -> SetInfo:
        d = dict(d)
        booklets = [BookletInfo(**b) for b in d.pop("booklets", [])]
        known = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**known, booklets=booklets)


class ProviderError(Exception):
    """A provider failed in a way the user should see (network error, blocked, changed site...)."""


class Provider(Protocol):
    name: str
    label: str

    def search(self, query: str, locale: str) -> list[SetInfo]: ...

    def get_set(self, set_number: str, locale: str) -> SetInfo | None: ...

    def is_allowed_download(self, url: str) -> bool: ...


_registry: dict[str, Provider] = {}


def register(provider: Provider) -> None:
    _registry[provider.name] = provider


def get_provider(name: str) -> Provider:
    if name not in _registry:
        raise KeyError(name)
    return _registry[name]


def providers() -> list[Provider]:
    return list(_registry.values())
