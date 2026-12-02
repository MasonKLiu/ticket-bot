from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class BrowserDriver(ABC):
    """Abstract browser automation driver."""

    name: str = "base"

    @property
    @abstractmethod
    def current_url(self) -> str:
        ...

    @abstractmethod
    def goto(self, url: str) -> None:
        ...

    @abstractmethod
    def reload(self) -> None:
        ...

    @abstractmethod
    def is_visible(self, selector: str) -> bool:
        ...

    @abstractmethod
    def get_text(self, selector: str) -> str:
        ...

    @abstractmethod
    def get_html(self) -> str:
        ...

    @abstractmethod
    def fill(self, selector: str, value: str) -> None:
        ...

    @abstractmethod
    def select_option(self, selector: str, value: str) -> None:
        ...

    @abstractmethod
    def check(self, selector: str, checked: bool = True) -> None:
        ...

    @abstractmethod
    def click(self, selector: str) -> None:
        ...

    def get_json(self, path_or_url: str) -> dict[str, Any]:
        raise NotImplementedError

    def post_form(self, action_url: str, data: dict[str, str]) -> str:
        raise NotImplementedError

    @abstractmethod
    def close(self) -> None:
        ...
