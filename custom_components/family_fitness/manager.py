"""Serialize mutations and publish state only after successful durable storage."""
from __future__ import annotations
import asyncio
import logging
from datetime import datetime, timezone
from .engine import Engine

LOGGER = logging.getLogger(__name__)


class GameManager:
    def __init__(self, store, state=None, zone="Europe/Kyiv", clock=None):
        self.store = store
        self.engine = Engine(state, zone)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.lock = asyncio.Lock()
        self.listeners = set()

    async def execute(self, actor, command, args, request_id):
        async with self.lock:
            draft = Engine(self.engine.state, str(self.engine.zone))
            result = draft.apply(actor, command, args, request_id, self.clock())
            if draft.state["revision"] != self.engine.state["revision"]:
                await self.store.async_save(draft.state)
                self.engine = draft
        self.notify()
        return result

    def snapshot(self, actor):
        return self.engine.snapshot(actor, self.clock())

    def notify(self):
        for listener in tuple(self.listeners):
            try:
                listener()
            except Exception:
                self.listeners.discard(listener)
                LOGGER.exception("Dropped a disconnected family game subscriber")

    def subscribe(self, listener):
        self.listeners.add(listener)
        return lambda: self.listeners.discard(listener)
