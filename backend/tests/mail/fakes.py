from __future__ import annotations

from types import SimpleNamespace

import dns.resolver


class FakeResolver:
    """Stands in for dns.asyncresolver.Resolver: answers keyed by (qname, rdtype)."""

    def __init__(self, answers: dict[tuple[str, str], object]) -> None:
        self._answers = answers
        self.queries: list[tuple[str, str]] = []

    async def resolve(self, qname: str, rdtype: str = "A", *args, **kwargs):
        key = (qname, rdtype)
        self.queries.append(key)
        answer = self._answers.get(key)
        if answer is None:
            raise dns.resolver.NoAnswer()
        if isinstance(answer, BaseException):
            raise answer
        return answer


def mx(exchange: str, preference: int) -> SimpleNamespace:
    return SimpleNamespace(exchange=exchange, preference=preference)


def ip(address: str) -> SimpleNamespace:
    return SimpleNamespace(address=address)
