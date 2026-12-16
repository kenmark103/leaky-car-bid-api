import asyncio
import contextlib
import json
import logging
from typing import Any

import asyncpg

from app.core.db import asyncpg_dsn

logger = logging.getLogger("leakeybid.realtime")

CHANNEL = "lb_events"


class Hub:
    """In-memory fan-out: topic -> set of asyncio queues.

    A Redis implementation can replace this later without changing routers.
    Queues are bounded; a slow subscriber loses only the oldest event and the
    next event (or reconnect resync) brings it back to current state.
    """

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}
        self._seq = 0

    def subscribe(self, topic: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        self._subscribers.setdefault(topic, set()).add(queue)
        return queue

    def subscribe_many(self, topics: tuple[str, ...]) -> asyncio.Queue[dict[str, Any]]:
        """One queue fed by several topics, so a stream can wait with a single get()."""
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        for topic in topics:
            self._subscribers.setdefault(topic, set()).add(queue)
        return queue

    def unsubscribe(self, topic: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        queues = self._subscribers.get(topic)
        if queues is None:
            return
        queues.discard(queue)
        if not queues:
            self._subscribers.pop(topic, None)

    def unsubscribe_many(self, topics: tuple[str, ...], queue: asyncio.Queue[dict[str, Any]]) -> None:
        for topic in topics:
            self.unsubscribe(topic, queue)

    @property
    def sequence(self) -> int:
        return self._seq

    async def publish(self, topic: str, event: dict[str, Any]) -> None:
        event_id = int(event.get("event_id") or event.get("seq") or 0)
        if event_id <= 0:
            self._seq += 1
            event_id = self._seq
        else:
            self._seq = max(self._seq, event_id)
        payload = {**event, "seq": event_id, "event_id": event_id}
        for queue in list(self._subscribers.get(topic, ())):
            while True:
                try:
                    queue.put_nowait(payload)
                    break
                except asyncio.QueueFull:
                    with contextlib.suppress(asyncio.QueueEmpty):
                        queue.get_nowait()


_hub = Hub()
_listener_task: asyncio.Task | None = None
_listener_conn: asyncpg.Connection | None = None
_dispatch_tasks: set[asyncio.Task] = set()


def get_hub() -> Hub:
    return _hub


def _topics_for(event: dict[str, Any]) -> list[str]:
    table = event.get("table")
    if table == "bids":
        topics = ["bids"]
        if event.get("lot_id"):
            topics.append(f"lot:{event['lot_id']}")
        if event.get("auction_id"):
            topics.append(f"auction:{event['auction_id']}")
        return topics
    if table == "lots":
        topics = ["lots"]
        if event.get("id"):
            topics.append(f"lot:{event['id']}")
        if event.get("auction_id"):
            topics.append(f"auction:{event['auction_id']}")
        return topics
    if table == "incidents":
        topics = ["incidents"]
        if event.get("auction_id"):
            topics.append(f"auction:{event['auction_id']}")
        return topics
    return []


async def _dispatch(event: dict[str, Any]) -> None:
    payload = event.get("payload") if isinstance(event.get("payload"), dict) else event
    if event.get("event_id") is not None and isinstance(payload, dict):
        payload = {**payload, "event_id": event["event_id"]}
    for topic in _topics_for(payload):
        await _hub.publish(topic, payload)


def _on_notify(_conn: asyncpg.Connection, _pid: int, _channel: str, payload: str) -> None:
    try:
        event = json.loads(payload)
    except ValueError:
        logger.warning("ignoring malformed realtime payload")
        return
    if not isinstance(event, dict):
        return
    task = asyncio.create_task(_dispatch(event))
    _dispatch_tasks.add(task)
    task.add_done_callback(_dispatch_tasks.discard)


async def _listen_forever() -> None:
    global _listener_conn
    backoff = 1
    while True:
        conn = None
        try:
            conn = await asyncpg.connect(asyncpg_dsn("app"))
            _listener_conn = conn
            await conn.add_listener(CHANNEL, _on_notify)
            backoff = 1
            logger.info("realtime listener connected")
            # A reconnect may have missed events: ask every stream for a fresh snapshot.
            await _hub.publish("system", {"table": "system", "action": "resync"})
            while not conn.is_closed():
                await asyncio.sleep(5)
                await conn.fetchval("SELECT 1")
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("realtime listener failed; reconnecting")
        finally:
            if conn is not None and not conn.is_closed():
                with contextlib.suppress(Exception):
                    await conn.close()
            _listener_conn = None
        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, 30)


def start_realtime() -> asyncio.Task:
    global _listener_task
    if _listener_task is None or _listener_task.done():
        _listener_task = asyncio.create_task(_listen_forever(), name="leakeybid-realtime")
    return _listener_task


async def stop_realtime() -> None:
    global _listener_task
    task = _listener_task
    _listener_task = None
    if task is not None:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task
    conn = _listener_conn
    if conn is not None and not conn.is_closed():
        with contextlib.suppress(Exception):
            await conn.close()
    for pending in list(_dispatch_tasks):
        pending.cancel()
    _dispatch_tasks.clear()
