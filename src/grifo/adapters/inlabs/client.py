"""INLABS client, following the official script github.com/Imprensa-Nacional/inlabs."""

import time
from collections.abc import Callable
from datetime import date
from types import TracebackType
from typing import Self

import httpx

from grifo.domain.section import Section

SESSION_COOKIE = "inlabs_session_cookie"
# The official script sends this header; it is "script" in hex.
SCRIPT_ORIGIN = {"origem": "736372697074"}


class InlabsError(Exception):
    pass


class InlabsLoginError(InlabsError):
    pass


class InlabsClient:
    BASE_URL = "https://inlabs.in.gov.br"

    def __init__(
        self,
        email: str,
        password: str,
        *,
        http: httpx.Client | None = None,
        attempts: int = 4,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._email = email
        self._password = password
        self._http = http or httpx.Client(
            base_url=self.BASE_URL, timeout=60, headers={"User-Agent": "grifo"}
        )
        self._attempts = attempts
        self._sleep = sleep

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, exc: type[BaseException] | None, value: BaseException | None, tb: TracebackType | None
    ) -> None:
        self._http.close()

    def login(self) -> None:
        self._http.cookies.clear()
        response = self._request(
            "POST", "/logar.php", data={"email": self._email, "password": self._password}
        )
        # Observed on 2026-12-17: the WAF blocks this machine's IP with 403 "Attack blocked".
        if response.status_code == 403:
            raise InlabsError("INLABS firewall blocked this machine (HTTP 403), not credentials")
        if not self._http.cookies.get(SESSION_COOKIE):
            raise InlabsLoginError("INLABS did not return a session cookie: check the credentials")

    def download(self, day: date, section: Section) -> bytes | None:
        """The section's ZIP for the day, or None when that section was not published."""
        params = {"p": day.isoformat(), "dl": f"{day.isoformat()}-{section}.zip"}
        for relogged in (False, True):
            response = self._request("GET", "/index.php", params=params, headers=SCRIPT_ORIGIN)
            # Observed on 2026-12-13: no session redirects to acessar.php (the login page);
            # a file that does not exist redirects to index.php?p=.
            if response.status_code == 302 and "acessar.php" in response.headers["location"]:
                if not relogged:
                    self.login()
                continue
            if response.status_code in (302, 404):
                return None
            if response.content.startswith(b"PK"):
                return response.content
            # e.g. the firewall's "Request Rejected" page, seen for every DO3E
            raise InlabsError(f"{section} of {day}: expected a ZIP, got {response.text[:200]!r}")
        raise InlabsError(f"{section} of {day}: still logged out after logging in again")

    def _request(self, method: str, url: str, **kwargs: object) -> httpx.Response:
        for attempt in range(self._attempts):
            try:
                response = self._http.request(method, url, **kwargs)  # type: ignore[arg-type]
                if response.status_code < 500:
                    return response
                error = f"HTTP {response.status_code}"
            except httpx.TransportError as exc:
                error = repr(exc)
            if attempt < self._attempts - 1:
                self._sleep(2**attempt)
        raise InlabsError(f"{method} {url} failed after {self._attempts} attempts: {error}")
