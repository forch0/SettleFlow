"""Offset pagination for list endpoints.

Responses use ``Page[T]``: ``{items, total, page, page_size}``. Offset
pagination is sufficient at the target scale; the largest tables
(``transactions``, ``audit_logs``) can move to cursor pagination later
without changing the envelope.
"""

from typing import Annotated

from fastapi import Depends, Query
from pydantic import BaseModel


class PageParams(BaseModel):
    page: int = 1
    page_size: int = 50

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


def page_params(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> PageParams:
    return PageParams(page=page, page_size=page_size)


PageParamsDep = Annotated[PageParams, Depends(page_params)]
