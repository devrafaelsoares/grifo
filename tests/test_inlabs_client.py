from datetime import date

import httpx
import pytest

from grifo.adapters.inlabs.client import InlabsClient, InlabsError, InlabsLoginError
from grifo.domain.section import Section

ZIP = b"PK\x03\x04fake-zip"
DAY = date(2026, 12, 11)


def make_client(handler, **kwargs) -> InlabsClient:
    http = httpx.Client(base_url=InlabsClient.BASE_URL, transport=httpx.MockTransport(handler))
    return InlabsClient("me@example.com", "secret", http=http, sleep=lambda _: None, **kwargs)


def login_ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, headers={"set-cookie": "inlabs_session_cookie=abc; Path=/"})


def test_login_posts_credentials_as_form():
    seen = {}

    def handler(request):
        seen["path"] = request.url.path
        seen["body"] = request.content
        return login_ok(request)

    make_client(handler).login()

    assert seen["path"] == "/logar.php"
    assert seen["body"] == b"email=me%40example.com&password=secret"


def test_login_blocked_by_firewall_says_so():
    blocked = httpx.Response(403, text="Attack blocked by web application protection")
    client = make_client(lambda r: blocked)

    with pytest.raises(InlabsError, match="firewall"):
        client.login()


def test_login_without_session_cookie_raises():
    client = make_client(lambda r: httpx.Response(200, text="<html>login</html>"))

    with pytest.raises(InlabsLoginError):
        client.login()


def route(download):
    def handler(request):
        if request.url.path == "/logar.php":
            return login_ok(request)
        return download(request)

    return handler


def test_download_returns_zip_from_section_url():
    seen = {}

    def download(request):
        seen["params"] = dict(request.url.params)
        seen["origem"] = request.headers.get("origem")
        seen["cookie"] = request.headers.get("cookie")
        return httpx.Response(200, content=ZIP)

    client = make_client(route(download))
    client.login()

    assert client.download(DAY, Section.DO1) == ZIP
    assert seen["params"] == {"p": "2026-12-11", "dl": "2026-12-11-DO1.zip"}
    assert seen["origem"] == "736372697074"
    assert seen["cookie"] == "inlabs_session_cookie=abc"


NOT_PUBLISHED = httpx.Response(302, headers={"location": "https://inlabs.in.gov.br/index.php?p="})
SESSION_EXPIRED = httpx.Response(302, headers={"location": "acessar.php"})
REJECTED = httpx.Response(200, text="<html><head><title>Request Rejected</title></head></html>")


@pytest.mark.parametrize("response", [NOT_PUBLISHED, httpx.Response(404)])
def test_download_returns_none_when_section_not_published(response):
    client = make_client(route(lambda r: response))
    client.login()

    assert client.download(DAY, Section.DO1E) is None


def test_download_retries_network_errors():
    calls = []

    def download(request):
        calls.append(1)
        if len(calls) < 3:
            raise httpx.ConnectError("boom")
        return httpx.Response(200, content=ZIP)

    client = make_client(route(download))
    client.login()

    assert client.download(DAY, Section.DO1) == ZIP
    assert len(calls) == 3


def test_download_gives_up_after_repeated_server_errors():
    client = make_client(route(lambda r: httpx.Response(503)), attempts=3)
    client.login()

    with pytest.raises(InlabsError):
        client.download(DAY, Section.DO1)


def test_download_logs_in_again_when_session_expired():
    logins = []
    downloads = []

    def handler(request):
        if request.url.path == "/logar.php":
            logins.append(1)
            return login_ok(request)
        downloads.append(1)
        if len(downloads) == 1:
            return SESSION_EXPIRED
        return httpx.Response(200, content=ZIP)

    client = make_client(handler)
    client.login()

    assert client.download(DAY, Section.DO1) == ZIP
    assert len(logins) == 2


def test_download_raises_on_firewall_rejection_without_logging_in_again():
    logins = []

    def handler(request):
        if request.url.path == "/logar.php":
            logins.append(1)
            return login_ok(request)
        return REJECTED

    client = make_client(handler)
    client.login()

    with pytest.raises(InlabsError, match="Request Rejected"):
        client.download(DAY, Section.DO3E)
    assert len(logins) == 1


def test_download_raises_when_session_keeps_expiring():
    client = make_client(route(lambda r: SESSION_EXPIRED))
    client.login()

    with pytest.raises(InlabsError):
        client.download(DAY, Section.DO1)
