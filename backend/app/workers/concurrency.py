"""Semaphore-gated async task pool — replaces ThreadPoolExecutor."""

import asyncio
from typing import Callable, Awaitable, Any, TypeVar

T = TypeVar("T")


class TaskPool:
    """Limits concurrent async tasks using a semaphore.

    Replaces ThreadPoolExecutor(max_workers=N) with asyncio-native concurrency.
    """

    def __init__(self, max_workers: int = 80):
        self._sem = asyncio.Semaphore(max_workers)
        self.max_workers = max_workers

    async def run(self, coro_factory: Callable[[], Awaitable[T]]) -> T:
        """Run a coroutine factory, respecting the concurrency limit.

        Args:
            coro_factory: An async callable that returns the coroutine to await.

        Returns:
            The result of the coroutine.
        """
        async with self._sem:
            return await coro_factory()

    async def map(
        self, coro_factory: Callable[[Any], Awaitable[T]], items: list
    ) -> list[T | None]:
        """Run a coroutine factory against each item concurrently.

        Args:
            coro_factory: Async function taking one item and returning a result.
            items: List of items to process.

        Returns:
            List of results in the same order as items. None for failed items.
        """
        async def safe_run(item):
            try:
                return await self.run(lambda: coro_factory(item))
            except Exception:
                return None

        return await asyncio.gather(*[safe_run(item) for item in items])

    @property
    def available(self) -> int:
        """Estimated available slots."""
        return self._sem._value
