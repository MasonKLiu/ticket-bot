from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from typing import Any

from .base import BrowserDriver


class MockHttpDriver(BrowserDriver):
    """Zero-dependency HTTP driver for testing against the local Mock Ticketing Server."""

    name = "mock_http"

    def __init__(self) -> None:
        self._current_url = ""
        self._html = ""
        self._form_values: dict[str, str] = {}

    @property
    def current_url(self) -> str:
        return self._current_url

    @property
    def form_values(self) -> dict[str, str]:
        return dict(self._form_values)

    def goto(self, url: str) -> None:
        self._current_url = url
        with urllib.request.urlopen(url, timeout=10) as resp:
            self._html = resp.read().decode("utf-8", errors="replace")

    def reload(self) -> None:
        if self._current_url:
            self.goto(self._current_url)

    def is_visible(self, selector: str) -> bool:
        if not selector.strip():
            return False
        for part in [s.strip() for s in selector.split(",") if s.strip()]:
            if part.startswith("#"):
                elem_id = re.escape(part[1:])
                if re.search(rf'id=["\']{elem_id}["\']', self._html):
                    return True
            elif part.startswith("."):
                cls_name = re.escape(part[1:])
                if re.search(rf'class=["\'][^"\']*\b{cls_name}\b[^"\']*["\']', self._html):
                    return True
            elif part in self._html:
                return True
        return False

    def get_text(self, selector: str) -> str:
        if selector.startswith("#"):
            elem_id = re.escape(selector[1:])
            m = re.search(rf'id=["\']{elem_id}["\'][^>]*>(.*?)</', self._html, re.S)
            if m:
                return re.sub(r"<[^>]+>", "", m.group(1)).strip()
        elif selector.startswith("."):
            cls_name = re.escape(selector[1:])
            m = re.search(rf'class=["\'][^"\']*\b{cls_name}\b[^"\']*["\'][^>]*>(.*?)</', self._html, re.S)
            if m:
                return re.sub(r"<[^>]+>", "", m.group(1)).strip()
        return ""

    def get_html(self) -> str:
        return self._html

    def fill(self, selector: str, value: str) -> None:
        key = selector.lstrip("#.")
        self._form_values[key] = value

    def select_option(self, selector: str, value: str) -> None:
        key = selector.lstrip("#.")
        self._form_values[key] = value

    def check(self, selector: str, checked: bool = True) -> None:
        key = selector.lstrip("#.")
        self._form_values[key] = "true" if checked else "false"

    def click(self, selector: str) -> None:
        self._form_values["last_clicked"] = selector

    def get_json(self, path_or_url: str) -> dict[str, Any]:
        url = urllib.parse.urljoin(self._current_url, path_or_url)
        with urllib.request.urlopen(url, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def post_form(self, action_url: str, data: dict[str, str]) -> str:
        url = urllib.parse.urljoin(self._current_url, action_url)
        encoded = urllib.parse.urlencode(data).encode("utf-8")
        req = urllib.request.Request(url, data=encoded, method="POST")
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
        with urllib.request.urlopen(req, timeout=10) as resp:
            self._current_url = resp.geturl()
            self._html = resp.read().decode("utf-8", errors="replace")
            return self._html

    def close(self) -> None:
        pass
