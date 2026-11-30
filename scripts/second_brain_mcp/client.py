"""Authenticated, bounded requests to the existing Hindsight API."""

from __future__ import annotations

import asyncio
import json
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from email.utils import format_datetime, parsedate_to_datetime
from typing import cast
from urllib.parse import quote, urlsplit

import httpx

from .models import PERSONAL_BANK, VAULT_BANK, valid_bank_id

MAX_UPSTREAM_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True)
class Settings:
    api_url: str
    api_key: str = field(repr=False)
    timeout: int = 60

    def __post_init__(self) -> None:
        parsed = urlsplit(self.api_url)
        try:
            _ = parsed.port
        except ValueError:
            raise ValueError("HINDSIGHT_API_URL has an invalid port") from None
        if (
            self.api_url != self.api_url.strip()
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or (
                parsed.scheme != "https"
                and not (
                    parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1", "::1")
                )
            )
        ):
            raise ValueError("HINDSIGHT_API_URL must use HTTPS or loopback HTTP")
        if re.fullmatch(r"[A-Za-z0-9._~+/\-]+=*", self.api_key) is None:
            raise ValueError("HINDSIGHT_API_KEY must be a nonempty header credential")
        if not 5 <= self.timeout <= 180:
            raise ValueError("HINDSIGHT_TIMEOUT_SECONDS must be between 5 and 180")

    @classmethod
    def from_env(cls) -> Settings:
        try:
            timeout = int(os.environ.get("HINDSIGHT_TIMEOUT_SECONDS", "60"))
        except ValueError:
            raise ValueError("HINDSIGHT_TIMEOUT_SECONDS must be an integer") from None
        return cls(
            api_url=os.environ.get("HINDSIGHT_API_URL", "").rstrip("/"),
            api_key=os.environ.get("HINDSIGHT_API_KEY", ""),
            timeout=timeout,
        )


class ServiceError(Exception):
    """A safe error that never embeds upstream bodies or caller content."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status: int | None = None,
        retry_after: str | None = None,
        operation_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status = status
        self.retry_after = retry_after
        self.operation_id = operation_id

    def payload(self) -> dict[str, object]:
        data: dict[str, object] = {"code": self.code, "message": str(self)}
        if self.status is not None:
            data["status"] = self.status
        if self.retry_after is not None:
            data["retry_after"] = self.retry_after
        if self.operation_id is not None:
            data["operation_id"] = self.operation_id
        return {"error": data}


def invalid_upstream(status: int | None = None, retry_after: str | None = None) -> ServiceError:
    return ServiceError(
        "invalid_upstream",
        "Hindsight returned an invalid response",
        status=status,
        retry_after=retry_after,
    )


def unknown_write(
    operation_id: str, status: int | None = None, retry_after: str | None = None
) -> ServiceError:
    return ServiceError(
        "write_outcome_unknown",
        "Retain outcome unknown; check retain_status using this operation ID",
        status=status,
        retry_after=retry_after,
        operation_id=operation_id,
    )


def safe_retry_after(value: str | None) -> str | None:
    if value is None or not 0 < len(value) <= 64:
        return None
    if value.isascii() and value.isdecimal():
        return value
    try:
        date = parsedate_to_datetime(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return format_datetime(date)


def http_failure(status: int, retry_after: str | None, write_id: str | None) -> ServiceError:
    if write_id and (status == 408 or status >= 500 or status < 400):
        return unknown_write(write_id, status, retry_after)
    codes = {
        400: ("invalid_input", "Hindsight rejected the request"),
        401: ("auth", "Hindsight authentication failed"),
        402: ("quota", "Hindsight quota or billing restriction"),
        403: ("auth", "Hindsight authorization failed"),
        404: ("not_found", "Hindsight resource not found"),
        408: ("timeout", "Hindsight request timed out"),
        409: ("conflict", "Hindsight reported a conflict"),
        422: ("invalid_input", "Hindsight rejected the request"),
        429: ("quota", "Hindsight rate or quota limit"),
    }
    code, message = codes.get(status, ("unavailable", "Hindsight request failed"))
    return ServiceError(code, message, status=status, retry_after=retry_after)


def bank_path(bank: str, suffix: str) -> str:
    return f"/v1/default/banks/{quote(bank, safe='')}/{suffix}"


@dataclass(frozen=True)
class ApiResponse:
    data: dict[str, object]
    status: int
    retry_after: str | None

    @contextmanager
    def checked(self) -> Iterator[dict[str, object]]:
        try:
            yield self.data
        except ServiceError as error:
            if error.status is None:
                error.status = self.status
            if error.retry_after is None:
                error.retry_after = self.retry_after
            raise
        except (ValueError, UnicodeError):
            raise invalid_upstream(self.status, self.retry_after) from None


class HindsightClient:
    """One shared HTTP connection pool; no retained request or memory state."""

    def __init__(self, settings: Settings, http: httpx.AsyncClient) -> None:
        self.settings = settings
        self.http = http

    def deadline(self) -> float:
        return asyncio.get_running_loop().time() + self.settings.timeout

    async def request(
        self,
        method: str,
        path: str,
        deadline: float,
        *,
        body: dict[str, object] | None = None,
        write_id: str | None = None,
    ) -> ApiResponse:
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise ServiceError("timeout", "Hindsight request timed out")
        timeout = httpx.Timeout(remaining, connect=min(remaining, 10))
        headers = {
            "Authorization": f"Bearer {self.settings.api_key}",
            "Accept": "application/json",
            "User-Agent": "ai-agents-second-brain-mcp/0.1",
        }
        status: int | None = None
        retry_after: str | None = None
        try:
            async with asyncio.timeout(remaining):
                async with self.http.stream(
                    method,
                    self.settings.api_url.rstrip("/") + path,
                    headers=headers,
                    json=body,
                    timeout=timeout,
                    follow_redirects=False,
                ) as response:
                    status = response.status_code
                    retry_after = safe_retry_after(response.headers.get("Retry-After"))
                    if not response.is_success:
                        raise http_failure(status, retry_after, write_id)
                    data = bytearray()
                    async for chunk in response.aiter_bytes():
                        data.extend(chunk)
                        if len(data) > MAX_UPSTREAM_BYTES:
                            raise invalid_upstream()
            value = json.loads(data)
            if not isinstance(value, dict):
                raise invalid_upstream()
            return ApiResponse(cast("dict[str, object]", value), status, retry_after)
        except (TimeoutError, httpx.TimeoutException):
            if write_id:
                raise unknown_write(write_id, status, retry_after) from None
            raise ServiceError(
                "timeout", "Hindsight request timed out", status=status, retry_after=retry_after
            ) from None
        except httpx.RequestError:
            if write_id:
                raise unknown_write(write_id, status, retry_after) from None
            raise ServiceError(
                "unavailable", "Hindsight connection failed", status=status, retry_after=retry_after
            ) from None
        except (ValueError, UnicodeError):
            if write_id:
                raise unknown_write(write_id, status, retry_after) from None
            raise invalid_upstream(status, retry_after) from None
        except ServiceError as error:
            if write_id and error.code == "invalid_upstream":
                raise unknown_write(write_id, status, retry_after) from None
            error.status = error.status or status
            error.retry_after = error.retry_after or retry_after
            raise

    async def resolve_bank(self, requested: str, deadline: float) -> str:
        try:
            response = await self.request("GET", bank_path(requested, "aliases"), deadline)
        except ServiceError as error:
            if error.status == 404:
                raise ServiceError(
                    "bank_not_found", "Hindsight bank not found", status=404
                ) from None
            raise
        with response.checked() as data:
            canonical = data.get("bank_id")
            if not isinstance(canonical, str) or not valid_bank_id(canonical):
                raise invalid_upstream()
            if canonical == requested:
                return canonical
            if requested in (PERSONAL_BANK, VAULT_BANK):
                raise invalid_upstream()
            aliases = data.get("aliases")
            if not isinstance(aliases, list) or not any(
                isinstance(entry, dict) and entry.get("alias") == requested for entry in aliases
            ):
                raise invalid_upstream()
            return canonical
