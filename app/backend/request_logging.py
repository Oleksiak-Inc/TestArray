from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
from starlette.routing import Match
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class LoggerDeliveryError(Exception):
    pass


class RequestLoggingMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        api_prefix: str,
        logger_url: str,
        logger_token: str,
        timeout_seconds: float,
        retries: int,
    ) -> None:
        self.app = app
        self.api_prefix = api_prefix.rstrip("/")
        self.logger_url = logger_url.rstrip("/")
        self.logger_token = logger_token
        self.timeout_seconds = timeout_seconds
        self.retries = retries

    @staticmethod
    def _route_template(scope: Scope) -> str:
        matched_route = scope.get("route")
        route_path = getattr(matched_route, "path", None)
        if route_path is not None:
            return route_path

        app = scope.get("app")
        for route in getattr(app, "routes", ()):
            match, _ = route.matches(scope)
            if match is Match.FULL:
                route_path = getattr(route, "path", None)
                if route_path is not None:
                    return route_path
        return "UNMATCHED"

    async def _deliver_event(
        self,
        client: httpx.AsyncClient,
        event: dict[str, Any],
    ) -> None:
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                response = await client.post(
                    f"{self.logger_url}/events",
                    json=event,
                    headers={"X-Logger-Token": self.logger_token},
                    timeout=self.timeout_seconds,
                )
                response.raise_for_status()
                return
            except httpx.HTTPStatusError as exc:
                last_error = exc
                if exc.response.status_code < 500:
                    break
            except (httpx.TransportError, TimeoutError) as exc:
                last_error = exc

            if attempt < self.retries:
                await asyncio.sleep(min(0.05 * (2**attempt), 0.5))

        raise LoggerDeliveryError("Request event delivery failed") from last_error

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        path = scope.get("path", "")
        if scope["type"] != "http" or scope["method"] == "OPTIONS" or not (
            path == self.api_prefix or path.startswith(f"{self.api_prefix}/")
        ):
            await self.app(scope, receive, send)
            return

        request_id = str(uuid.uuid4())
        started_at = datetime.now(timezone.utc)
        started_clock = time.perf_counter()
        state = scope.setdefault("state", {})
        event_sent = False
        response_rejected = False

        async def send_with_logging(message: Message) -> None:
            nonlocal event_sent, response_rejected
            if message["type"] == "http.response.start" and not event_sent:
                event_sent = True
                status_code = int(message["status"])
                duration_ms = (time.perf_counter() - started_clock) * 1000
                route_template = self._route_template(scope)

                event: dict[str, Any] = {
                    "request_id": request_id,
                    "occurred_at": started_at.isoformat(),
                    "method": scope["method"],
                    "route": route_template[:512],
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                    "session_id": state.get("session_id"),
                }

                try:
                    client: httpx.AsyncClient = scope["app"].state.request_logger_client
                    await self._deliver_event(client, event)
                except LoggerDeliveryError:
                    response_rejected = True
                    body = (
                        b'{"detail":"Request logging unavailable",'
                        b'"request_id":"' + request_id.encode("ascii") + b'"}'
                    )
                    await send(
                        {
                            "type": "http.response.start",
                            "status": 503,
                            "headers": [
                                (b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode("ascii")),
                                (b"x-request-id", request_id.encode("ascii")),
                            ],
                        }
                    )
                    await send({"type": "http.response.body", "body": body})
                    return

                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode("ascii")))
                await send({**message, "headers": headers})
                return

            if response_rejected:
                return
            await send(message)

        try:
            await self.app(scope, receive, send_with_logging)
        except Exception:
            if event_sent:
                raise

            event_sent = True
            duration_ms = (time.perf_counter() - started_clock) * 1000
            route_template = self._route_template(scope)
            event = {
                "request_id": request_id,
                "occurred_at": started_at.isoformat(),
                "method": scope["method"],
                "route": route_template[:512],
                "status_code": 500,
                "duration_ms": duration_ms,
                "session_id": state.get("session_id"),
            }
            try:
                client = scope["app"].state.request_logger_client
                await self._deliver_event(client, event)
            except LoggerDeliveryError:
                body = (
                    b'{"detail":"Request logging unavailable",'
                    b'"request_id":"' + request_id.encode("ascii") + b'"}'
                )
                await send(
                    {
                        "type": "http.response.start",
                        "status": 503,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode("ascii")),
                            (b"x-request-id", request_id.encode("ascii")),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return
            raise
