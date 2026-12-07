import asyncio
import codecs
import contextlib
import fcntl
import logging
import os
import pty as _pty
import re
import signal
import struct
import subprocess
import termios
import threading
import time
from collections.abc import Awaitable, Callable

from app.actions.claude_hook_action import AGENT_ID_ENV
from app.terminal.terminal_queries import PARTIAL_SEQUENCE, strip_queries
from app.terminal.user_input_tracker import DEFAULT_STALE_TIMEOUT, UserInputTracker

logger = logging.getLogger(__name__)

OH_MY_ZSH_DISABLE_ENV = {
    "DISABLE_AUTO_UPDATE": "true",
    "DISABLE_UPDATE_PROMPT": "true",
}


def build_pty_env(env: dict[str, str] | None = None) -> dict[str, str]:
    resolved = dict(os.environ if env is None else env)
    resolved.setdefault("TERM", "xterm-256color")
    resolved.setdefault("COLORTERM", "truecolor")
    resolved.update(OH_MY_ZSH_DISABLE_ENV)
    return resolved


PASTE_START = b"\x1b[200~"
PASTE_END = b"\x1b[201~"
_PASTE_MARKER = re.compile(r"\x1b\[20[01]~")
_LINE_BREAK = re.compile(r"\r\n?")
_UNPASTEABLE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def _without_paste_markers(message: str) -> str:
    while True:
        stripped = _PASTE_MARKER.sub("", message)
        if stripped == message:
            return message
        message = stripped


def paste_safe(message: str) -> str:
    return _UNPASTEABLE.sub("", _LINE_BREAK.sub("\n", _without_paste_markers(message)))


# CLI startup dialogs that wait for a choice. Enter picks the highlighted
# option (codex's update prompt defaults to running a global npm install), so
# nothing is submitted while one is on screen. A dialog counts only when it is
# fully drawn — one of its options followed by its key-hint footer — so the
# same words quoted in replayed conversation history don't match.
DIALOG_OPTIONS = re.compile(
    r"Yes, I trust this folder|Yes, I accept|Trust and continue|Skip until next version"
    r"|Sign in with Google|Trust folder \([^)]*\)"
)
DIALOG_FOOTERS = re.compile(
    r"Enter to confirm · Esc to (?:cancel|exit)|enter continue · esc quit|Press enter to continue"
    r"|Use Enter to select|Don't trust|Navigate · enter Confirm"
)
_DIALOG_MARKERS = re.compile(f"{DIALOG_OPTIONS.pattern}|{DIALOG_FOOTERS.pattern}")
# How far before its footer a dialog's option may appear.
_DIALOG_SPAN = 400
# Visible characters drawn after the last dialog text before the dialog counts as
# replaced by other screen content (e.g. the CLI's main UI once it is answered).
_DIALOG_RELEASE_CHARS = 200
_ESCAPES = re.compile(rb"\x1b\[[0-9;?<>=]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b.")
_PARTIAL_ESCAPE = re.compile(rb"\x1b(?:\[[0-9;?<>=]*[ -/]*|\][^\x07\x1b]*)?\Z")
# Plain text kept from previous chunks so a dialog split across reads still matches.
_TAIL_CHARS = _DIALOG_SPAN + 100
# An unterminated sequence longer than this is not a query; stop holding it back.
_MAX_PENDING = 4096
_UTF8_CONTINUATION = re.compile(rb"[\x80-\xbf]*")


def _safe_start(data: bytes) -> int:
    """Where a trimmed output buffer can start without splitting an escape or UTF-8 char.

    Neither an escape sequence nor a multi-byte char contains a newline, so the
    byte after one is always clean; an ESC byte starts a fresh sequence. Output
    with neither just skips any orphaned UTF-8 continuation bytes.
    """
    newline = data.find(b"\n")
    if newline != -1:
        return newline + 1
    escape = data.find(b"\x1b")
    if escape != -1:
        return escape
    return _UTF8_CONTINUATION.match(data).end()


def _visible_len(text: str) -> int:
    return len(text) - text.count(" ")


def _drawn_dialog(text: str, fresh: int) -> str | None:
    """The option of a dialog whose footer was just drawn, if one is on screen."""
    for footer in reversed(list(DIALOG_FOOTERS.finditer(text))):
        if footer.end() <= fresh:
            break
        options = list(
            DIALOG_OPTIONS.finditer(text, max(0, footer.start() - _DIALOG_SPAN), footer.start())
        )
        if options:
            return options[-1].group(0)
    return None


class _PlainText:
    """Turns PTY output into plain text, carrying escapes and UTF-8 split across reads."""

    def __init__(self):
        self._pending = b""
        self._decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")

    def feed(self, data: bytes) -> str:
        data = self._pending + data
        partial = _PARTIAL_ESCAPE.search(data)
        cut = partial.start() if partial else len(data)
        data, self._pending = data[:cut], data[cut:]
        # Escapes become spaces: TUIs often move the cursor instead of printing blanks.
        text = self._decoder.decode(_ESCAPES.sub(b" ", data))
        return re.sub(r"\s+", " ", text)


def _descendant_process_groups(root_pid: int) -> set[int]:
    try:
        ps = subprocess.run(
            ["ps", "-A", "-o", "pid=,ppid=,pgid="],
            capture_output=True,
            text=True,
            check=True,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        return set()

    children: dict[int, list[tuple[int, int]]] = {}
    for line in ps.stdout.splitlines():
        fields = line.split()
        if len(fields) == 3 and all(f.isdigit() for f in fields):
            pid, ppid, pgid = map(int, fields)
            children.setdefault(ppid, []).append((pid, pgid))

    groups: set[int] = set()
    pending = [root_pid]
    while pending:
        for pid, pgid in children.get(pending.pop(), []):
            groups.add(pgid)
            pending.append(pid)
    return groups


def _signal_groups(groups: set[int], sig: signal.Signals) -> None:
    for pgid in groups:
        try:
            os.killpg(pgid, sig)
        except (ProcessLookupError, PermissionError):
            pass


def _wait_for_groups(groups: set[int], timeout: float) -> set[int]:
    """Wait up to `timeout` for the groups to empty; return the ones still alive."""
    deadline = time.monotonic() + timeout
    alive = set(groups)
    while True:
        for pgid in list(alive):
            try:
                os.killpg(pgid, 0)
            except (ProcessLookupError, PermissionError):
                alive.discard(pgid)
        if not alive or time.monotonic() >= deadline:
            return alive
        time.sleep(0.02)


def _lead_a_session_on_the_stdin_terminal() -> None:
    os.setsid()
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)


def _process_groups(shell_pid: int, master_fd: int | None) -> set[int]:
    """Every process group started from a terminal's shell.

    The shell runs in its own session (setsid), but with job control each
    command it launches (the claude/codex CLI, background jobs) gets its own
    process group, so killing only the shell's group would orphan them.
    """
    groups = {shell_pid} | _descendant_process_groups(shell_pid)
    if master_fd is not None:
        try:
            groups.add(os.tcgetpgrp(master_fd))
        except OSError:
            pass
    return groups - {0, 1, os.getpgrp()}


def _shutdown(proc: subprocess.Popen | None, master_fd: int | None, grace: float) -> None:
    """Kill everything a terminal started and release its PTY. Blocks for up to seconds."""
    groups = _process_groups(proc.pid, master_fd) if proc else set()
    _signal_groups(groups, signal.SIGTERM)
    # Close the master before reaping the shell: a session leader's exit waits for
    # unread tty output to drain, and nothing reads the master once we're stopping.
    if master_fd is not None:
        try:
            os.close(master_fd)
        except OSError:
            pass
    if proc:
        # Interactive shells ignore SIGTERM, and the shell holds no state worth a
        # graceful exit; reaping it also stops its zombie keeping its group "alive".
        try:
            proc.kill()
            proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass
        _signal_groups(_wait_for_groups(groups, grace), signal.SIGKILL)


class Terminal:
    # send() waits at most echo_timeout for the CLI to echo a paste, and treats
    # echo_settle seconds of silence as the echo having finished rendering.
    echo_timeout = 3.0
    echo_settle = 0.3
    # How long stop() lets the CLI exit on SIGTERM before SIGKILLing it.
    stop_grace = 1.0
    # How long wait_for_cli_ready() holds for an unanswered startup dialog.
    dialog_timeout = 120.0
    # How long force_redraw() holds the nudged size, long enough for the CLI to
    # read it before the real size returns, so it sees two actual changes.
    redraw_nudge = 0.2
    # Raw output kept for replay into a client that attaches to a running PTY.
    history_limit = 256 * 1024
    user_input_settle = 0.3

    def __init__(
        self,
        shell: str | None = None,
        cwd: str | None = None,
        cols: int = 80,
        rows: int = 24,
        env: dict | None = None,
        args: list[str] | None = None,
    ):
        self._shell = shell or os.environ.get("SHELL", "/bin/bash")
        self._args = args or []
        self._cwd = cwd or os.path.expanduser("~")
        self._cols = cols
        self._rows = rows
        self._env = build_pty_env(env)
        self._proc: subprocess.Popen | None = None
        self.master_fd: int | None = None
        self._stop_lock = threading.Lock()
        self._write_lock = asyncio.Lock()
        self._send_lock = asyncio.Lock()
        self._output_seq = 0
        self._output_tail = ""
        # Dialogs are only looked for while the CLI boots, so a reply that
        # quotes one mid-session can't block delivery.
        self._booting = True
        # The option text of the startup dialog on screen, if any. Only output
        # clears it: resizes and terminal query replies also arrive as input.
        self.startup_prompt: str | None = None
        self._chars_since_dialog = 0
        self._plain = _PlainText()
        self._history = bytearray()
        self._history_pending = b""
        # asyncio keeps one reader callback per fd, so the terminal owns the only
        # reader and fans each chunk out; a bridge registering its own would take
        # the output from every other bridge, and unregistering it would starve them.
        self._subscribers: list[asyncio.Queue[bytes]] = []
        self._reader: tuple[asyncio.AbstractEventLoop, int] | None = None
        # (cols, rows) of each client currently showing this terminal on screen.
        self._client_sizes: dict[object, tuple[int, int]] = {}
        self._user_input = UserInputTracker(stale_timeout=DEFAULT_STALE_TIMEOUT)
        self._on_user_input_idle: Callable[[], Awaitable[None]] | None = None
        self._idle_flush_task: asyncio.Task | None = None
        self._stale_flush_task: asyncio.Task | None = None
        self._background_tasks: set[asyncio.Task] = set()

    @property
    def user_is_typing(self) -> bool:
        return self._user_input.is_typing

    @property
    def user_input_settling(self) -> bool:
        return self._idle_flush_task is not None and not self._idle_flush_task.done()

    @property
    def user_input_busy(self) -> bool:
        return self.user_is_typing or self.user_input_settling

    @property
    def user_input_stale_timeout(self) -> float:
        return self._user_input.stale_timeout

    @user_input_stale_timeout.setter
    def user_input_stale_timeout(self, value: float) -> None:
        self._user_input.stale_timeout = value

    def set_on_user_input_idle(self, callback: Callable[[], Awaitable[None]] | None) -> None:
        self._on_user_input_idle = callback

    def reset_user_input(self) -> None:
        self._user_input.reset()
        self._cancel_idle_flush()
        self._cancel_stale_flush()

    def clear_user_typing(self) -> None:
        if not self._user_input.is_typing:
            return
        self._user_input.reset()
        self._cancel_stale_flush()
        self._schedule_idle_flush()

    def end_user_paste(self) -> None:
        was_typing = self._user_input.is_typing
        self._user_input.end_paste()
        if was_typing and not self._user_input.is_typing:
            self._cancel_stale_flush()
            self._schedule_idle_flush()

    @property
    def agent_id(self) -> str | None:
        return self._env.get(AGENT_ID_ENV)

    @property
    def size(self) -> tuple[int, int]:
        return self._cols, self._rows

    def subscribe(self) -> "asyncio.Queue[bytes]":
        """A queue that receives every output chunk until it is unsubscribed."""
        queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._subscribers.append(queue)
        if self._reader is None and self.master_fd is not None:
            loop = asyncio.get_running_loop()
            loop.add_reader(self.master_fd, self._on_readable)
            self._reader = (loop, self.master_fd)
        return queue

    def unsubscribe(self, queue: "asyncio.Queue[bytes]") -> None:
        if queue in self._subscribers:
            self._subscribers.remove(queue)
        if not self._subscribers:
            self._stop_reading()

    def _on_readable(self) -> None:
        if self._reader is None:
            return
        try:
            data = os.read(self._reader[1], 4096)
        except OSError:
            return
        if not data:
            return
        self.mark_output(data)
        self.record_history(data)
        for queue in self._subscribers:
            queue.put_nowait(data)

    def _stop_reading(self) -> None:
        reader, self._reader = self._reader, None
        if reader is not None:
            loop, fd = reader
            with contextlib.suppress(Exception):
                loop.remove_reader(fd)

    def start(self) -> None:
        master_fd, slave_fd = _pty.openpty()
        self._set_size(master_fd, self._rows, self._cols)

        proc = subprocess.Popen(
            [self._shell, *self._args],
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            close_fds=True,
            preexec_fn=_lead_a_session_on_the_stdin_terminal,
            cwd=self._cwd,
            env=self._env,
        )
        os.close(slave_fd)

        self._proc = proc
        self.master_fd = master_fd

    def _detach(self) -> tuple[subprocess.Popen | None, int | None]:
        # Taking ownership under a lock makes stop()/aclose() idempotent and safe to
        # race: only the first caller gets the process and fd to tear down.
        with self._stop_lock:
            proc, self._proc = self._proc, None
            master_fd, self.master_fd = self.master_fd, None
        return proc, master_fd

    def stop(self) -> None:
        """Blocking teardown (can take seconds); on the event loop use aclose()."""
        self._cancel_idle_flush()
        self._cancel_stale_flush()
        self._stop_reading()
        _shutdown(*self._detach(), self.stop_grace)

    async def aclose(self) -> None:
        # Detach on the loop thread so writers and readers see a stopped terminal at
        # once, then do the slow signalling and reaping off the loop. The reader goes
        # first so the fd is never closed while still registered with the loop.
        self._cancel_idle_flush()
        self._cancel_stale_flush()
        self._stop_reading()
        proc, master_fd = self._detach()
        if proc is not None or master_fd is not None:
            await asyncio.to_thread(_shutdown, proc, master_fd, self.stop_grace)

    async def write_user_input(self, data: bytes) -> None:
        if self.master_fd is None or not data:
            return
        was_typing = self._user_input.is_typing
        is_typing = self._user_input.feed(data)
        if is_typing:
            self._cancel_idle_flush()
            self._ensure_stale_flush()
        elif was_typing:
            self._cancel_stale_flush()
            self._schedule_idle_flush()
        async with self._send_lock:
            await self.write(data)

    def _cancel_idle_flush(self) -> None:
        task, self._idle_flush_task = self._idle_flush_task, None
        if task is not None and not task.done():
            task.cancel()

    def _cancel_stale_flush(self) -> None:
        task, self._stale_flush_task = self._stale_flush_task, None
        if task is not None and not task.done():
            task.cancel()

    def _schedule_idle_flush(self) -> None:
        if self._on_user_input_idle is None:
            return
        self._cancel_idle_flush()
        task = asyncio.create_task(self._flush_after_settle())
        self._idle_flush_task = task
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

    def _ensure_stale_flush(self) -> None:
        if self._on_user_input_idle is None or self.user_input_stale_timeout <= 0:
            return
        if self._stale_flush_task is not None and not self._stale_flush_task.done():
            return
        task = asyncio.create_task(self._flush_after_stale())
        self._stale_flush_task = task
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

    async def _flush_after_settle(self) -> None:
        try:
            if self.user_input_settle > 0:
                await asyncio.sleep(self.user_input_settle)
        finally:
            if self._idle_flush_task is asyncio.current_task():
                self._idle_flush_task = None
        if self._user_input.is_typing or self._on_user_input_idle is None or self.master_fd is None:
            return
        try:
            await self._on_user_input_idle()
        except Exception:
            logger.exception("Idle user input flush failed")

    async def _flush_after_stale(self) -> None:
        try:
            while True:
                remaining = self._user_input.stale_remaining()
                if remaining is None or remaining <= 0:
                    break
                await asyncio.sleep(remaining)
        finally:
            if self._stale_flush_task is asyncio.current_task():
                self._stale_flush_task = None
        if self._user_input.is_typing or self._on_user_input_idle is None or self.master_fd is None:
            return
        try:
            await self._on_user_input_idle()
        except Exception:
            logger.exception("Stale user input flush failed")

    async def write(self, data: bytes) -> None:
        if self.master_fd is None or not data:
            return

        # The master fd is non-blocking (registered with loop.add_reader by
        # subscribe()), so a single os.write() can (a) write fewer bytes
        # than requested — silently dropping the tail — or (b) raise EAGAIN when
        # the PTY buffer is full. Drain the whole payload, waiting for the fd to
        # become writable between chunks. The lock serializes concurrent writers
        # so an interleaved caller (e.g. the trailing submit "\r") can't splice
        # bytes into the middle of another message.
        async with self._write_lock:
            await self._drain_write(data)

    async def _drain_write(self, data: bytes) -> None:
        fd = self.master_fd
        if fd is None:
            return
        loop = asyncio.get_running_loop()
        view = memoryview(data)
        offset = 0
        while offset < len(view):
            try:
                offset += os.write(fd, view[offset:])
            except BlockingIOError:
                await self._wait_writable(loop, fd)
            except InterruptedError:
                # Signal interrupted the syscall (EINTR) — retry the remainder.
                continue
            except OSError:
                # fd closed or child gone — nothing more we can deliver.
                return

    def history(self) -> bytes:
        """Recent output with its queries removed, for replay into a new client.

        A held-back partial sequence is included so the live chunk completing
        it still renders correctly after the replay.
        """
        return bytes(self._history) + self._history_pending

    def record_history(self, data: bytes) -> None:
        data = self._history_pending + data
        partial = PARTIAL_SEQUENCE.search(data)
        cut = (
            partial.start()
            if partial and len(data) - partial.start() <= _MAX_PENDING
            else len(data)
        )
        data, self._history_pending = data[:cut], data[cut:]
        self._history += strip_queries(data)
        excess = len(self._history) - self.history_limit
        if excess > 0:
            del self._history[:excess]
            del self._history[: _safe_start(self._history)]

    async def force_redraw(self) -> None:
        """Make the foreground program repaint by changing its size and restoring it.

        A bare SIGWINCH at an unchanged size does nothing for Node CLIs such as
        Claude Code: they only emit 'resize' when the size they read differs.
        """
        if self.master_fd is None:
            return
        cols, rows = self.size
        with contextlib.suppress(OSError):
            self._set_size(self.master_fd, rows - 1 if rows > 1 else rows + 1, cols)
        try:
            await asyncio.sleep(self.redraw_nudge)
        finally:
            # Reads the size again, so a client resize that landed meanwhile wins.
            if self.master_fd is not None:
                with contextlib.suppress(OSError):
                    self._set_size(self.master_fd, self._rows, self._cols)

    def mark_output(self, data: bytes) -> None:
        """Record PTY output; the terminal's reader calls this per chunk."""
        self._output_seq += 1
        if not self._booting:
            return
        plain = self._plain.feed(data)
        if self._output_tail.endswith(" "):
            plain = plain.lstrip(" ")
        text = self._output_tail + plain
        fresh = len(self._output_tail)
        markers = [m for m in _DIALOG_MARKERS.finditer(text) if m.end() > fresh]
        if markers:
            self._chars_since_dialog = _visible_len(text[markers[-1].end() :])
            dialog = _drawn_dialog(text, fresh)
            if dialog:
                self.startup_prompt = dialog
        else:
            self._chars_since_dialog += _visible_len(plain)
        if self._chars_since_dialog > _DIALOG_RELEASE_CHARS:
            self.startup_prompt = None
        self._output_tail = text[-_TAIL_CHARS:]

    async def send(self, message: str) -> None:
        """Type `message` into the CLI and submit it.

        The text goes in as a bracketed paste so embedded newlines stay part of
        the message instead of acting as keystrokes. Enter is only sent once the
        CLI has echoed the paste: a CLI that is still busy booting reads all
        pending stdin in one chunk, and when the text and the CR land in the
        same read the CR is swallowed as part of the paste — the message then
        sits unsubmitted in the input box until the next message's Enter.
        """
        async with self._send_lock:
            await self._send_locked(message)

    async def send_if_idle(self, message: str) -> bool:
        if self.user_input_busy:
            return False
        async with self._send_lock:
            if self.user_input_busy:
                return False
            await self._send_locked(message)
            return True

    async def _send_locked(self, message: str) -> None:
        body = paste_safe(message).rstrip("\n").encode()
        if body:
            seen = self._output_seq
            await self.write(PASTE_START + body + PASTE_END)
            await self._wait_for_echo(seen)
        await self.write(b"\r")

    async def _wait_for_echo(self, seen: int) -> None:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.echo_timeout
        while self._output_seq == seen and loop.time() < deadline:
            await asyncio.sleep(0.02)
        await self.wait_until_quiet(self.echo_settle, max(0.0, deadline - loop.time()))

    async def wait_for_cli_ready(
        self,
        min_wait: float = 2.0,
        quiet: float = 1.0,
        timeout: float = 15.0,
        until_answered: bool = False,
    ) -> bool:
        """Wait for a just-launched CLI to finish its startup render.

        Before the CLI puts the TTY in raw mode the kernel echoes input itself,
        which would fool send()'s echo check, so the first delivery waits until
        startup output has gone quiet. A startup dialog also goes quiet while it
        waits for a choice, so this keeps waiting until someone answers it: for
        at most dialog_timeout seconds, or with until_answered for as long as
        the CLI runs.

        Returns False if a startup dialog is still waiting for an answer.
        """
        loop = asyncio.get_running_loop()
        self._booting = True
        await asyncio.sleep(min_wait)
        deadline = None if until_answered else loop.time() + self.dialog_timeout
        while True:
            await self.wait_until_quiet(quiet, timeout)
            if not self.startup_prompt or not self.is_alive():
                break
            if deadline is not None and loop.time() >= deadline:
                return False
            await asyncio.sleep(quiet)
        self._booting = False
        self._output_tail = ""
        return True

    async def wait_until_quiet(self, quiet: float, timeout: float) -> None:
        """Return once no output has arrived for `quiet` seconds, or after `timeout`."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        last = self._output_seq
        while loop.time() < deadline:
            await asyncio.sleep(min(quiet, max(0.0, deadline - loop.time())))
            current = self._output_seq
            if current == last:
                return
            last = current

    @staticmethod
    async def _wait_writable(loop: asyncio.AbstractEventLoop, fd: int) -> None:
        future: asyncio.Future = loop.create_future()

        def on_writable():
            if not future.done():
                future.set_result(None)

        loop.add_writer(fd, on_writable)
        try:
            await future
        finally:
            loop.remove_writer(fd)

    def resize(self, cols: int, rows: int) -> None:
        self._cols = cols
        self._rows = rows
        if self.master_fd is not None:
            self._set_size(self.master_fd, rows, cols)

    def set_client_size(self, client: object, cols: int, rows: int, visible: bool = True) -> None:
        """Record what one attached client shows; hidden clients don't constrain the size."""
        if visible:
            self._client_sizes[client] = (cols, rows)
        else:
            self._client_sizes.pop(client, None)
        self._fit_clients()

    def remove_client(self, client: object) -> None:
        if self._client_sizes.pop(client, None) is not None:
            self._fit_clients()

    def _fit_clients(self) -> None:
        # Like tmux, size the PTY to the smallest visible client: a TUI drawn wider
        # or taller than a client's view wraps early there and its cursor-addressed
        # redraws land in the wrong cells, while a larger view just shows a margin.
        # With nobody looking, the last size is kept so nothing redraws needlessly.
        if not self._client_sizes:
            return
        cols = min(c for c, _ in self._client_sizes.values())
        rows = min(r for _, r in self._client_sizes.values())
        if (cols, rows) != self.size:
            self.resize(cols, rows)

    def wait(self) -> None:
        if self._proc is not None:
            self._proc.wait()

    @property
    def cwd(self) -> str:
        return self._cwd

    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    @property
    def returncode(self) -> int | None:
        return self._proc.poll() if self._proc is not None else None

    @property
    def pid(self) -> int:
        if self._proc is None:
            raise RuntimeError("PTY not started")
        return self._proc.pid

    @staticmethod
    def _set_size(fd: int, rows: int, cols: int) -> None:
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
