"""Background tasks for live mode: the wall-clock tick and one Alpaca stream per channel.

Without Alpaca keys only the clock runs. Streams connect only while some live session is running,
reconnect with capped backoff, and keep their subscription in step with the running sessions.
"""

import asyncio
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from app.arena.crypto import redact
from app.config import Settings, get_settings
from app.db import connect
from app.live.clock import tick_all, utcnow
from app.live.feed import (FeedError, Stream, auth_message, check_control, handle_messages, streams,
                           subscription_messages, wanted_symbols)
from app.ws.hub import hub

log = logging.getLogger(__name__)

CLOCK_SECONDS = 5.0
RESYNC_SECONDS = 15.0
MAX_BACKOFF = 60.0


def _ws_connect(url: str):
    from websockets.asyncio.client import connect as ws_connect

    return ws_connect(url, open_timeout=15, ping_interval=20)


def _wanted() -> list[str]:
    with connect() as conn:
        return wanted_symbols(conn)


def _handle(messages: list[dict]):
    with connect() as conn:
        return handle_messages(conn, messages)


@dataclass
class StreamState:
    connected: bool = False
    symbols: list[str] = field(default_factory=list)
    last_message_at: datetime | None = None
    error: str | None = None


class LiveService:
    def __init__(self, settings: Settings | None = None, connector: Callable = _ws_connect, tick=tick_all,
                 publish=hub.publish, wanted=_wanted, handle=_handle, sleep=asyncio.sleep,
                 clock_seconds: float = CLOCK_SECONDS, resync_seconds: float = RESYNC_SECONDS) -> None:
        self._settings = settings
        self._connect, self._tick, self._publish = connector, tick, publish
        self._wanted, self._handle, self._sleep = wanted, handle, sleep
        self._clock_seconds, self._resync_seconds = clock_seconds, resync_seconds
        self._tasks: list[asyncio.Task] = []
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake: dict[str, asyncio.Event] = {}
        self.state: dict[str, StreamState] = {}

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    def attach(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._tasks.append(loop.create_task(self._clock_loop()))
        if self.settings.alpaca_configured:
            for stream in streams(self.settings.alpaca_stream_url, self.settings.alpaca_feed):
                self.state[stream.name] = StreamState()
                self._wake[stream.name] = asyncio.Event()
                self._tasks.append(loop.create_task(self._stream_loop(stream)))

    def notify(self) -> None:
        """Running live sessions changed: resubscribe now instead of at the next resync. Thread-safe."""
        if self._loop is None:
            return
        for event in self._wake.values():
            self._loop.call_soon_threadsafe(event.set)

    def status(self) -> dict:
        return {"configured": self.settings.alpaca_configured, "feed": self.settings.alpaca_feed,
                "streams": {name: vars(s) for name, s in self.state.items()}}

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        self._loop = None

    async def _clock_loop(self) -> None:
        while True:
            try:
                for session_id, messages in (await asyncio.to_thread(self._tick)).items():
                    for msg in messages:
                        self._publish(session_id, msg)
            except Exception:
                log.exception("live clock tick failed")
            await self._sleep(self._clock_seconds)

    async def _wait_for_change(self, name: str) -> None:
        try:
            await asyncio.wait_for(self._wake[name].wait(), timeout=self._resync_seconds)
        except TimeoutError:
            pass
        self._wake[name].clear()

    async def _stream_loop(self, stream: Stream) -> None:
        state, attempt = self.state[stream.name], 0
        while True:
            if not await asyncio.to_thread(self._wanted):
                state.connected, state.symbols = False, []
                await self._wait_for_change(stream.name)
                continue
            try:
                await self._session(stream, state)
                attempt = 0
                continue  # nothing left to watch; closed on purpose
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                state.error = redact(f"{type(exc).__name__}: {exc}", self.settings.alpaca_api_secret_key)[:300]
                log.warning("live %s stream: %s", stream.name, state.error)
            state.connected, state.symbols = False, []
            await self._sleep(min(2 ** attempt, MAX_BACKOFF))
            attempt += 1

    async def _session(self, stream: Stream, state: StreamState) -> None:
        async with self._connect(stream.url) as ws:
            check_control(json.loads(await ws.recv()))
            await ws.send(auth_message(self.settings.alpaca_api_key_id, self.settings.alpaca_api_secret_key))
            if check_control(json.loads(await ws.recv())) != "authenticated":
                raise FeedError("not authenticated")
            state.connected, state.error = True, None
            subscribed: set[str] = set()
            synced = 0.0
            while True:
                if time.monotonic() - synced >= self._resync_seconds or self._wake[stream.name].is_set():
                    self._wake[stream.name].clear()
                    wanted = set(await asyncio.to_thread(self._wanted))
                    for msg in subscription_messages(stream.name, subscribed, wanted):
                        await ws.send(msg)
                    subscribed, synced = wanted, time.monotonic()
                    state.symbols = sorted(subscribed)
                    if not subscribed:
                        return
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=self._resync_seconds)
                except TimeoutError:
                    continue
                messages = json.loads(raw)
                state.last_message_at = utcnow()
                for session_id, msg in await asyncio.to_thread(self._handle, messages):
                    self._publish(session_id, msg)


live = LiveService()
