import re

from app.terminal.terminal_queries import is_terminal_response

_PASTE_START = "\x1b[200~"
_PASTE_END = "\x1b[201~"
_X10_MOUSE = re.compile(r"\x1b\[M.{3}", re.DOTALL)
_CSI_SEQUENCE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_OSC_SEQUENCE = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_SS3_SEQUENCE = re.compile(r"\x1bO.")
_CLEAR_KEYS = frozenset({"\r", "\x03", "\x15", "\x04"})
_BACKSPACE_KEYS = frozenset({"\x7f", "\x08"})


class UserInputTracker:
    def __init__(self) -> None:
        self._draft_chars = 0
        self._in_paste = False

    @property
    def is_typing(self) -> bool:
        return self._in_paste or self._draft_chars > 0

    def feed(self, data: bytes) -> bool:
        if not data:
            return self.is_typing
        if not self._in_paste and is_terminal_response(data):
            return self.is_typing

        text = data.decode("utf-8", errors="ignore")
        index = 0
        length = len(text)
        while index < length:
            if self._in_paste:
                index = self._consume_paste(text, index)
                continue
            if text.startswith(_PASTE_START, index):
                self._in_paste = True
                index += len(_PASTE_START)
                continue
            if text[index] == "\x1b":
                index += self._escape_length(text, index)
                continue
            self._apply_character(text[index])
            index += 1
        return self.is_typing

    def _consume_paste(self, text: str, index: int) -> int:
        end = text.find(_PASTE_END, index)
        if end == -1:
            self._draft_chars += len(text) - index
            return len(text)
        self._draft_chars += end - index
        self._in_paste = False
        return end + len(_PASTE_END)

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
