"""Small dependency-free HTTP client with bounded responses and safe retries."""

import gzip
import json
import time
from typing import Any, Dict, Mapping, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class FetchError(RuntimeError):
    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


class HttpClient:
    def __init__(
        self,
        timeout_seconds: float = 10.0,
        max_response_bytes: int = 4 * 1024 * 1024,
        retries: int = 2,
        sleeper=time.sleep,
    ):
        self.timeout_seconds = timeout_seconds
        self.max_response_bytes = max_response_bytes
        self.retries = retries
        self._sleep = sleeper

    def fetch_text(
        self, url: str, headers: Optional[Mapping[str, str]] = None
    ) -> str:
        request_headers: Dict[str, str] = {
            "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
            "Accept-Encoding": "identity",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "User-Agent": (
                "Mozilla/5.0 (compatible; ADP-HotBoard/1.0; internal-monitoring)"
            ),
        }
        if headers:
            request_headers.update(dict(headers))

        last_error: Optional[BaseException] = None
        for attempt in range(self.retries + 1):
            try:
                request = Request(url=url, headers=request_headers, method="GET")
                with urlopen(request, timeout=self.timeout_seconds) as response:
                    body = response.read(self.max_response_bytes + 1)
                    if len(body) > self.max_response_bytes:
                        raise FetchError("response exceeded configured size limit")
                    if response.headers.get("Content-Encoding", "").lower() == "gzip":
                        body = gzip.decompress(body)
                    charset = response.headers.get_content_charset() or "utf-8"
                    return body.decode(charset, errors="replace")
            except HTTPError as exc:
                last_error = exc
                if exc.code in (403, 429) or exc.code < 500:
                    raise FetchError(
                        "upstream returned HTTP {}".format(exc.code), exc.code
                    ) from exc
            except (URLError, TimeoutError, OSError, FetchError) as exc:
                last_error = exc
                if isinstance(exc, FetchError):
                    raise

            if attempt < self.retries:
                self._sleep(0.5 * (2**attempt))

        raise FetchError("upstream request failed after retries: {}".format(last_error))

    def fetch_json(
        self, url: str, headers: Optional[Mapping[str, str]] = None
    ) -> Any:
        text = self.fetch_text(url, headers=headers)
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            prefix = text.lstrip()[:40].lower()
            if "<html" in prefix or "<!doctype" in prefix:
                raise FetchError("upstream returned HTML instead of JSON") from exc
            raise FetchError("upstream returned invalid JSON") from exc
