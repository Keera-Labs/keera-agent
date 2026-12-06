import re
import time
from collections.abc import Callable

from app.terminal.terminal_queries import is_terminal_response

_PASTE_START = "\x1b[200~"
_PASTE_END = "\x1b[201~"
_PASTE_TAIL_LIMIT = len(_PASTE_END) - 1
_DELETE_KEY = "\x1b[3~"
_MODIFIED_DELETE_KEY = re.compile(r"\x1b\[3;[0-9]+~")
_X10_MOUSE = re.compile(r"\x1b\[M.{3}", re.DOTALL)
_CSI_SEQUENCE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_OSC_SEQUENCE = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_SS3_SEQUENCE = re.compile(r"\x1bO.")
_CLEAR_KEYS = frozenset({"\r", "\x03", "\x15", "\x04", "\x17", "\x0b"})
_BACKSPACE_KEYS = frozenset({"\x7f", "\x08"})
_ALT_CLEAR_KEYS = frozenset({"\x7f", "\x08"})
DEFAULT_STALE_TIMEOUT = 30.0


class UserInputTracker:
    def __init__(
        self,
        *,
        stale_timeout: float = DEFAULT_STALE_TIMEOUT,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.stale_timeout = stale_timeout
        self._clock = clock
        self._draft_chars = 0
        self._in_paste = False
        self._paste_tail = ""
        self._last_input_at: float | None = None

    @property
    def is_typing(self) -> bool:
        if not (self._in_paste or self._draft_chars > 0):
            return False
        if self._is_stale():
            self.reset()
            return False
        return True

    def reset(self) -> None:
        self._draft_chars = 0
        self._in_paste = False
        self._paste_tail = ""
        self._last_input_at = None

    def end_paste(self) -> None:
        self._in_paste = False
        self._paste_tail = ""
        if self._draft_chars == 0:
            self._last_input_at = None

    def stale_remaining(self) -> float | None:
        if not (self._in_paste or self._draft_chars > 0):
            return None
        if self.stale_timeout <= 0 or self._last_input_at is None:
            return None
        return max(0.0, self.stale_timeout - (self._clock() - self._last_input_at))

    def _is_stale(self) -> bool:
        if self.stale_timeout <= 0 or self._last_input_at is None:
            return False
        return (self._clock() - self._last_input_at) >= self.stale_timeout

    def feed(self, data: bytes) -> bool:
        if self._is_stale():
            self.reset()
        if not data:
            return self.is_typing
        if not self._in_paste and is_terminal_response(data):
            return self.is_typing

        text = data.decode("utf-8", errors="ignore")
        index = 0
        length = len(text)
        had_activity = False
        while index < length:
            if self._in_paste:
                index = self._consume_paste(text, index)
                had_activity = True
                continue
            if text.startswith(_PASTE_START, index):
                self._in_paste = True
                self._paste_tail = ""
                had_activity = True
                index += len(_PASTE_START)
                continue
            if text[index] == "\x1b":
                step, edited = self._apply_escape(text, index)
                if edited:
                    had_activity = True
                index += step
                continue
            self._apply_character(text[index])
            had_activity = True
            index += 1

        if self._in_paste or self._draft_chars > 0:
            if had_activity:
                self._last_input_at = self._clock()
        else:
            self._last_input_at = None
        return self.is_typing

    def _consume_paste(self, text: str, index: int) -> int:
        old_tail_len = len(self._paste_tail)
        combined = self._paste_tail + text[index:]
        end = combined.find(_PASTE_END)
        if end == -1:
            flush_len = max(0, len(combined) - _PASTE_TAIL_LIMIT)
            self._draft_chars += flush_len
            self._paste_tail = combined[flush_len:]
            return len(text)
        self._draft_chars += end
        self._paste_tail = ""
        self._in_paste = False
        return index + end + len(_PASTE_END) - old_tail_len

    def _apply_escape(self, text: str, index: int) -> tuple[int, bool]:
        if text.startswith(_DELETE_KEY, index):
            self._draft_chars = max(0, self._draft_chars - 1)
            return len(_DELETE_KEY), True
        modified_delete = _MODIFIED_DELETE_KEY.match(text, index)
        if modified_delete:
            self._draft_chars = 0
            return modified_delete.end() - index, True
        if index + 1 < len(text) and text[index + 1] in _ALT_CLEAR_KEYS:
            self._draft_chars = 0
            return 2, True
        return self._escape_length(text, index), False

    def _escape_length(self, text: str, index: int) -> int:
        for pattern in (_X10_MOUSE, _CSI_SEQUENCE, _OSC_SEQUENCE, _SS3_SEQUENCE):
            match = pattern.match(text, index)
            if match:
                return match.end() - index
        if index + 1 < len(text):
            return 2
        return 1

    def _apply_character(self, ch: str) -> None:
        if ch in _CLEAR_KEYS:
            self._draft_chars = 0
            return
        if ch in _BACKSPACE_KEYS:
            self._draft_chars = max(0, self._draft_chars - 1)
            return
        if ord(ch) >= 0x20:
            self._draft_chars += 1
