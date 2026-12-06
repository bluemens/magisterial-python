# Cursor pagination. Every /v1 list endpoint returns
# {"data": [...], "next_cursor": "...", "has_more": bool}; pages expose the
# raw fields plus iteration helpers that follow the cursor automatically:
# ``auto_paging_iter()`` yields every item, ``iter_pages()`` every page (for
# the page-level fields, such as a change feed's ``checkpoint``).

from __future__ import annotations

from typing import (
    TYPE_CHECKING,
    Any,
    AsyncIterator,
    Awaitable,
    Callable,
    Generic,
    Iterator,
    List,
    Optional,
    TypeVar,
)

if TYPE_CHECKING:
    from .types import SchoolDiscoveryResponse

T = TypeVar("T")
P = TypeVar("P", bound="SyncPage[Any]")
AP = TypeVar("AP", bound="AsyncPage[Any]")


class SyncPage(Generic[T]):
    """One page of results. Iterate the page itself for its items, or
    ``auto_paging_iter()`` to walk every page transparently."""

    def __init__(
        self,
        data: List[T],
        next_cursor: Optional[str],
        has_more: bool,
        fetch_next: Callable[[str], "SyncPage[T]"],
        *,
        season: Optional[str] = None,
        program_status: Optional[str] = None,
        school_resolutions: Optional[List[SchoolDiscoveryResponse]] = None,
    ) -> None:
        self.data = data
        self.next_cursor = next_cursor
        self.has_more = has_more
        self.season = season
        # Roster pages: 'active', or 'discontinued' when the program stopped
        # competing.
        self.program_status = program_status
        self.school_resolutions = school_resolutions or []
        self._fetch_next = fetch_next

    def __iter__(self) -> Iterator[T]:
        return iter(self.data)

    def __len__(self) -> int:
        return len(self.data)

    def __repr__(self) -> str:
        return (
            f"SyncPage(data={len(self.data)} items, has_more={self.has_more})"
        )

    def next_page(self) -> Optional["SyncPage[T]"]:
        if not self.has_more or not self.next_cursor:
            return None
        return self._fetch_next(self.next_cursor)

    def iter_pages(self: P) -> Iterator[P]:
        """This page, then each following page, fetched as you iterate."""
        page: Optional[P] = self
        while page is not None:
            yield page
            page = page.next_page()  # type: ignore[assignment]

    def auto_paging_iter(self) -> Iterator[T]:
        for page in self.iter_pages():
            yield from page.data


class AsyncPage(Generic[T]):
    """Async counterpart of :class:`SyncPage`."""

    def __init__(
        self,
        data: List[T],
        next_cursor: Optional[str],
        has_more: bool,
        fetch_next: Callable[[str], Awaitable["AsyncPage[T]"]],
        *,
        season: Optional[str] = None,
        program_status: Optional[str] = None,
        school_resolutions: Optional[List[SchoolDiscoveryResponse]] = None,
    ) -> None:
        self.data = data
        self.next_cursor = next_cursor
        self.has_more = has_more
        self.season = season
        # Roster pages: 'active', or 'discontinued' when the program stopped
        # competing.
        self.program_status = program_status
        self.school_resolutions = school_resolutions or []
        self._fetch_next = fetch_next

    def __iter__(self) -> Iterator[T]:
        return iter(self.data)

    def __len__(self) -> int:
        return len(self.data)

    def __repr__(self) -> str:
        return (
            f"AsyncPage(data={len(self.data)} items, has_more={self.has_more})"
        )

    async def next_page(self) -> Optional["AsyncPage[T]"]:
        if not self.has_more or not self.next_cursor:
            return None
        return await self._fetch_next(self.next_cursor)

    async def iter_pages(self: AP) -> AsyncIterator[AP]:
        """This page, then each following page, fetched as you iterate."""
        page: Optional[AP] = self
        while page is not None:
            yield page
            page = await page.next_page()  # type: ignore[assignment]

    async def auto_paging_iter(self) -> AsyncIterator[T]:
        async for page in self.iter_pages():
            for item in page.data:
                yield item
