"""Telegram implementation of the Notifier port (aiogram Bot)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Sequence
from contextlib import contextmanager
from functools import partial
from itertools import islice
from typing import Any

from aiogram import Bot
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramEntityTooLarge,
    TelegramForbiddenError,
    TelegramNotFound,
    TelegramRetryAfter,
)
from aiogram.types import BufferedInputFile, InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions
from aiogram.types.input_file import InputFile

from acnet.application.ports import Button, NotifyRejected, RelayedFile, UploadedFile


# Telegram counts message length in UTF-16 code units.
MAX_MESSAGE_BYTES = 4096 * 2
MAX_PIECES = 4  # no text, whoever wrote it, may turn into a flood of messages
_NO_PREVIEW = LinkPreviewOptions(is_disabled=True)
MAX_ATTEMPTS = 3
MAX_RETRY_AFTER = 60  # a longer flood wait is left to the caller's own retry


def split_text(text: str) -> Iterator[str]:
    """Pieces that fit one Telegram message each, never cutting a surrogate pair."""
    raw = text.encode("utf-16-le", "replace")
    start = 0
    while len(raw) - start > MAX_MESSAGE_BYTES:
        end = start + MAX_MESSAGE_BYTES
        if 0xD8 <= raw[end - 1] <= 0xDB:  # high surrogate: its pair starts the next piece
            end -= 2
        yield raw[start:end].decode("utf-16-le")
        start = end
    yield raw[start:].decode("utf-16-le")


async def _retrying[T](request: Callable[[], Awaitable[T]]) -> T:
    """Waits out flood limits per request, so pieces already sent are not sent again."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return await request()
        except TelegramRetryAfter as exc:
            if attempt == MAX_ATTEMPTS or exc.retry_after > MAX_RETRY_AFTER:
                raise
            await asyncio.sleep(exc.retry_after)
    raise AssertionError("unreachable")


@contextmanager
def _permanent_errors() -> Iterator[None]:
    try:
        yield
    except (TelegramForbiddenError, TelegramBadRequest, TelegramNotFound, TelegramEntityTooLarge) as exc:
        raise NotifyRejected(type(exc).__name__) from exc


class _StreamingUpload(InputFile):
    """Feeds an UploadedFile's chunks straight into multipart sendDocument without buffering."""

    def __init__(self, file: UploadedFile) -> None:
        super().__init__(filename=file.name)
        self._file = file
        self.bytes_streamed = 0

    async def read(self, bot: Bot) -> AsyncIterator[bytes]:
        async for chunk in self._file.chunks:
            self.bytes_streamed += len(chunk)
            yield chunk


def _markup(buttons: Sequence[Sequence[Button]]) -> InlineKeyboardMarkup | None:
    if not buttons:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=b.text, callback_data=b.callback_data, url=b.url) for b in row]
            for row in buttons
        ]
    )


class TelegramNotifier:
    def __init__(self, bot: Bot) -> None:
        self._bot = bot

    async def send(self, chat_id: int, text: str, buttons: Sequence[Sequence[Button]] = ()) -> None:
        pieces = list(islice(split_text(text), MAX_PIECES + 1))
        if len(pieces) > MAX_PIECES:
            pieces = pieces[:MAX_PIECES]
            pieces[-1] = pieces[-1][: len(pieces[-1]) - 1] + "…"
        *head, last = pieces
        with _permanent_errors():
            for piece in head:
                await _retrying(partial(self._bot.send_message, chat_id, piece, link_preview_options=_NO_PREVIEW))
            await _retrying(
                partial(
                    self._bot.send_message,
                    chat_id,
                    last,
                    reply_markup=_markup(buttons),
                    link_preview_options=_NO_PREVIEW,
                )
            )

    async def relay_file(self, chat_id: int, file: UploadedFile, caption: str | None = None) -> RelayedFile:
        upload = _StreamingUpload(file)
        message = await self._bot.send_document(chat_id, upload, caption=caption)
        document: Any = message.document
        if document is None:
            raise RuntimeError("sendDocument returned no document")
        return RelayedFile(name=file.name, size=upload.bytes_streamed, file_id=document.file_id)

    async def send_document_bytes(
        self, chat_id: int, name: str, data: bytes, caption: str | None = None
    ) -> None:
        with _permanent_errors():
            upload = BufferedInputFile(data, filename=name)
            await _retrying(partial(self._bot.send_document, chat_id, upload, caption=caption))

    async def send_document_by_id(self, chat_id: int, file_id: str, caption: str | None = None) -> None:
        await _retrying(partial(self._bot.send_document, chat_id, file_id, caption=caption))

    async def file_url(self, file_id: str) -> str:
        telegram_file = await self._bot.get_file(file_id)
        if telegram_file.file_path is None:
            raise RuntimeError("getFile returned no file_path")
        return self._bot.session.api.file_url(self._bot.token, telegram_file.file_path)
