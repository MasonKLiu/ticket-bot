from __future__ import annotations

from ..models import TaskConfig
from .base import SiteAdapter
from .generic_css import GenericCssAdapter
from .mock_site import MockSiteAdapter

_REGISTRY: dict[str, type[SiteAdapter]] = {
    MockSiteAdapter.name: MockSiteAdapter,
    GenericCssAdapter.name: GenericCssAdapter,
}


def register_adapter(adapter_cls: type[SiteAdapter]) -> None:
    _REGISTRY[adapter_cls.name] = adapter_cls


def get_adapter(name: str, config: TaskConfig) -> SiteAdapter:
    if name not in _REGISTRY:
        available = ", ".join(sorted(_REGISTRY))
        raise KeyError(f"找不到 Adapter '{name}'，目前可用：{available}")
    return _REGISTRY[name](config)


def list_adapters() -> list[dict[str, str]]:
    return [
        {"name": cls.name, "description": cls.description}
        for _, cls in sorted(_REGISTRY.items())
    ]


__all__ = [
    "GenericCssAdapter",
    "MockSiteAdapter",
    "SiteAdapter",
    "get_adapter",
    "list_adapters",
    "register_adapter",
]
