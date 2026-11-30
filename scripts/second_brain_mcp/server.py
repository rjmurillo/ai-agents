"""Serve the second brain over stdio or authenticated Streamable HTTP MCP."""

from __future__ import annotations

import argparse
import asyncio
import hmac
import json
import logging
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from io import TextIOWrapper
from typing import cast
from urllib.parse import urlsplit

import anyio
import httpx
import uvicorn
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.types import CallToolResult, TextContent, Tool, ToolAnnotations
from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.responses import Response
from starlette.routing import Route
from starlette.types import Message, Receive, Scope, Send

from .client import HindsightClient, ServiceError, Settings, invalid_upstream
from .models import (
    RecallInput,
    ReflectInput,
    RetainInput,
    RetainStatusInput,
    ToolInput,
    VaultReadInput,
    VaultSearchInput,
)
from .policy import contains_credential, credential_matches
from .results import MAX_RESULT_BYTES, compact
from .service import SecondBrain

MAX_HTTP_BODY_BYTES = 64 * 1024
ListToolsHandler = Callable[[], Awaitable[list[Tool]]]
CallToolHandler = Callable[[str, dict[str, object]], Awaitable[CallToolResult]]

# Keep discovery small; the model-generated schemas hold the actual constraints.
TOOLS: dict[str, tuple[type[ToolInput], str]] = {
    "recall": (RecallInput, "Recall facts from an explicit Hindsight bank."),
    "reflect": (ReflectInput, "Synthesize an answer with source references from a bank."),
    "retain": (RetainInput, "Submit one verified, authorized fact with evidence and a UUID."),
    "retain_status": (RetainStatusInput, "Check a retain operation by bank and UUID."),
    "vault_search": (VaultSearchInput, "Find remote Obsidian documents by semantic recall."),
    "vault_read": (VaultReadInput, "Read a page of an exact remote Obsidian Markdown document."),
}


def result_block(
    payload: dict[str, object], *, error: bool = False, credential: str | None = None
) -> CallToolResult:
    text = compact(payload)
    if credential and contains_credential(payload, credential):
        text = compact(
            ServiceError("policy_rejected", "Result contains the configured credential").payload()
        )
        error = True
    if len(text.encode("utf-8")) > MAX_RESULT_BYTES:
        raise invalid_upstream()
    return CallToolResult(content=[TextContent(type="text", text=text)], isError=error)


async def execute(service: SecondBrain, args: ToolInput) -> dict[str, object]:
    if isinstance(args, RecallInput):
        return await service.recall(args)
    if isinstance(args, ReflectInput):
        return await service.reflect(args)
    if isinstance(args, RetainInput):
        return await service.retain(args)
    if isinstance(args, RetainStatusInput):
        return await service.retain_status(args)
    if isinstance(args, VaultSearchInput):
        return await service.vault_search(args)
    if isinstance(args, VaultReadInput):
        return await service.vault_read(args)
    raise ServiceError("invalid_input", "Unknown tool")


def build_server(service: SecondBrain) -> Server[object, object]:
    server: Server[object, object] = Server("second-brain", version="0.1.0")

    async def list_tools() -> list[Tool]:
        return [
            Tool(
                name=name,
                description=description,
                inputSchema=model.model_json_schema(),
                annotations=ToolAnnotations(
                    readOnlyHint=name != "retain",
                    destructiveHint=False,
                    idempotentHint=name not in ("retain", "reflect"),
                    openWorldHint=True,
                ),
            )
            for name, (model, description) in TOOLS.items()
        ]

    async def call_tool(name: str, arguments: dict[str, object]) -> CallToolResult:
        # SDK schema errors can echo input values. Validate here and emit only a
        # generic error so rejected retain input never appears in the result.
        try:
            spec = TOOLS.get(name)
            if spec is None:
                raise ServiceError("invalid_input", "Invalid tool arguments")
            if contains_credential(arguments, service.client.settings.api_key):
                raise ServiceError(
                    "policy_rejected", "Tool input contains the configured credential"
                )
            args = spec[0].model_validate(arguments)
            payload = await execute(service, args)
            return result_block(payload, credential=service.client.settings.api_key)
        except ValidationError:
            return result_block(
                ServiceError("invalid_input", "Invalid tool arguments").payload(),
                error=True,
                credential=service.client.settings.api_key,
            )
        except ServiceError as error:
            return result_block(
                error.payload(), error=True, credential=service.client.settings.api_key
            )
        except (ValueError, UnicodeError):
            return result_block(invalid_upstream().payload(), error=True)

    # The MCP SDK's decorator return types are untyped. Declare the handler
    # signatures at the registration boundary rather than suppressing checks.
    list_registration = cast(
        "Callable[[], Callable[[ListToolsHandler], object]]",
        server.list_tools,
    )
    call_registration = cast(
        "Callable[..., Callable[[CallToolHandler], object]]",
        server.call_tool,
    )
    list_registration()(list_tools)
    call_registration(validate_input=False)(call_tool)
    return server


class HttpGate:
    """Authenticate every MCP HTTP request before reading or parsing its body."""

    def __init__(
        self, manager: StreamableHTTPSessionManager, key: str, origins: tuple[str, ...]
    ) -> None:
        self.manager = manager
        self.key = key.encode("ascii")
        self.origins = tuple(origin.encode("ascii") for origin in origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        headers = scope.get("headers", [])
        auth = [value for name, value in headers if name.lower() == b"authorization"]
        if not self.authenticated(auth):
            response = Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})
            await response(scope, receive, send)
            return
        origin = [value for name, value in headers if name.lower() == b"origin"]
        if origin and (len(origin) != 1 or origin[0] not in self.origins):
            await Response(status_code=403)(scope, receive, send)
            return

        start_message: Message | None = None

        async def sanitized_send(message: Message) -> None:
            nonlocal start_message
            if message["type"] == "http.response.start":
                start_message = message
                return
            if message["type"] == "http.response.body" and start_message is not None:
                body = message.get("body", b"")
                key = self.key.decode("ascii")
                safe = sanitize_protocol_frame(body.decode("utf-8", errors="replace"), key)
                safe_body = safe.encode("utf-8")
                if safe_body != body:
                    headers = [
                        (name, value)
                        for name, value in start_message["headers"]
                        if name.lower() != b"content-length"
                    ]
                    if not message.get("more_body", False):
                        headers.append((b"content-length", str(len(safe_body)).encode("ascii")))
                    start_message = {**start_message, "headers": headers}
                    message = {**message, "body": safe_body}
                await send(start_message)
                start_message = None
            await send(message)

        await self.manager.handle_request(scope, receive, sanitized_send)

    def authenticated(self, auth: list[bytes]) -> bool:
        if len(auth) != 1:
            return False
        scheme, separator, supplied = auth[0].partition(b" ")
        if scheme.lower() != b"bearer" or not separator or not supplied:
            return False
        return hmac.compare_digest(self.key, supplied)


def http_app(server: Server[object, object], key: str, origins: tuple[str, ...] = ()) -> Starlette:
    manager = StreamableHTTPSessionManager(
        app=server, stateless=True, json_response=True, max_request_body_size=MAX_HTTP_BODY_BYTES
    )

    @asynccontextmanager
    async def lifespan(_app: Starlette) -> AsyncIterator[None]:
        async with manager.run():
            yield

    app = Starlette(routes=[Route("/mcp", HttpGate(manager, key, origins))], lifespan=lifespan)
    app.router.redirect_slashes = False
    return app


def validate_origin(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.path
        or parsed.query
        or parsed.fragment
        or parsed.username is not None
        or parsed.password is not None
        or not value.isascii()
    ):
        raise argparse.ArgumentTypeError("allowed Origin must be an HTTP(S) origin")
    return value


def sanitize_protocol_frame(frame: str, key: str) -> str:
    """Redact protocol error details without altering required MCP fields."""
    try:
        message = json.loads(frame)
    except ValueError:
        return frame
    if not isinstance(message, dict):
        return frame
    changed = False
    error = message.get("error")
    if isinstance(error, dict):
        detail = error.get("message")
        if isinstance(detail, str) and key in detail:
            error["message"] = detail.replace(key, "*" * len(key))
            changed = True
        if "data" in error and contains_credential(error["data"], key):
            error["data"] = "[redacted]"
            changed = True
    identifier = message.get("id")
    if isinstance(identifier, str) and credential_matches(identifier, key):
        message["id"] = identifier.replace(key, "*" * len(key))
        changed = True
    if changed:
        return compact(message) + ("\n" if frame.endswith("\n") else "")
    return frame


class CredentialLogFilter(logging.Filter):
    """The SDK may log malformed protocol input; keep the credential out."""

    def __init__(self, key: str) -> None:
        super().__init__()
        self.key = key

    def redact(self, value: str) -> str:
        return value.replace(self.key, "*" * len(self.key))

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = self.redact(record.getMessage())
        record.args = ()
        if record.exc_info is not None:
            record.exc_text = self.redact(logging.Formatter().formatException(record.exc_info))
            record.exc_info = None
        if record.exc_text:
            record.exc_text = self.redact(record.exc_text)
        if record.stack_info:
            record.stack_info = self.redact(record.stack_info)
        return True


class CredentialSafeStdout(TextIOWrapper):
    """Keep protocol-level output safe even outside the tool handler."""

    def __init__(self, key: str) -> None:
        super().__init__(sys.stdout.buffer, encoding="utf-8")
        self.key = key

    def write(self, value: str) -> int:
        return super().write(sanitize_protocol_frame(value, self.key))


async def run(settings: Settings, args: argparse.Namespace) -> None:
    async with httpx.AsyncClient(follow_redirects=False, trust_env=False) as http:
        service = SecondBrain(HindsightClient(settings, http))
        server = build_server(service)
        if args.transport == "stdio":
            stdout = anyio.wrap_file(CredentialSafeStdout(settings.api_key))
            async with stdio_server(stdout=stdout) as (reader, writer):
                await server.run(reader, writer, server.create_initialization_options())
        else:
            app = http_app(server, settings.api_key, tuple(args.allowed_origin))
            config = uvicorn.Config(
                app,
                host=args.host,
                port=args.port,
                access_log=False,
                log_level="warning",
                log_config=None,
            )
            await uvicorn.Server(config).serve()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport", choices=("stdio", "http"), default="stdio")
    parser.add_argument("--host", choices=("127.0.0.1", "::1"), default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--allowed-origin", type=validate_origin, action="append", default=[])
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    try:
        settings = Settings.from_env()
    except ValueError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        raise SystemExit(2) from None
    logging.basicConfig(level=logging.WARNING, force=True)
    for handler in logging.getLogger().handlers:
        handler.addFilter(CredentialLogFilter(settings.api_key))
    logging.getLogger("httpx").setLevel(logging.WARNING)
    asyncio.run(run(settings, args))


if __name__ == "__main__":
    main()
