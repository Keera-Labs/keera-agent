import unittest

from app.terminal.user_input_tracker import UserInputTracker


class TestUserInputTracker(unittest.TestCase):
    def test_starts_idle(self):
        tracker = UserInputTracker()
        self.assertFalse(tracker.is_typing)

    def test_printable_text_sets_typing_and_enter_clears_it(self):
        tracker = UserInputTracker()
        self.assertTrue(tracker.feed(b"h"))
        self.assertTrue(tracker.feed(b"ello world"))
        self.assertTrue(tracker.is_typing)
        self.assertFalse(tracker.feed(b"\r"))
        self.assertFalse(tracker.is_typing)

    def test_multiline_newlines_keep_typing_active(self):
        tracker = UserInputTracker()
        tracker.feed(b"line one")
        self.assertTrue(tracker.feed(b"\n"))
        self.assertTrue(tracker.feed(b"\x1b\r"))
        self.assertTrue(tracker.feed(b"\x1b[13;2u"))
        self.assertTrue(tracker.feed(b"line two"))
        self.assertFalse(tracker.feed(b"\r"))

    def test_backspace_clears_when_all_chars_deleted(self):
        tracker = UserInputTracker()
        tracker.feed("café".encode())
        self.assertTrue(tracker.is_typing)
        self.assertTrue(tracker.feed(b"\x7f\x7f\x7f"))
        self.assertFalse(tracker.feed(b"\x7f"))
        self.assertFalse(tracker.is_typing)

    def test_ctrl_c_ctrl_u_ctrl_d_clear_typing(self):
        for key in (b"\x03", b"\x15", b"\x04"):
            with self.subTest(key=key):
                tracker = UserInputTracker()
                tracker.feed(b"draft text")
                self.assertTrue(tracker.is_typing)
                self.assertFalse(tracker.feed(key))
                self.assertFalse(tracker.is_typing)

    def test_bracketed_paste_with_carriage_return_stays_typing_until_submit(self):
        tracker = UserInputTracker()
        self.assertTrue(tracker.feed(b"\x1b[200~first line\rsecond line\x1b[201~"))
        self.assertTrue(tracker.is_typing)
        self.assertFalse(tracker.feed(b"\r"))

    def test_bracketed_paste_split_across_chunks(self):
        tracker = UserInputTracker()
        self.assertTrue(tracker.feed(b"\x1b[200~part one\r"))
        self.assertTrue(tracker.is_typing)
        self.assertTrue(tracker.feed(b"part two\x1b[201~"))
        self.assertTrue(tracker.is_typing)
        self.assertFalse(tracker.feed(b"\r"))

    def test_empty_bracketed_paste_stays_idle(self):
        tracker = UserInputTracker()
        self.assertFalse(tracker.feed(b"\x1b[200~\x1b[201~"))
        self.assertFalse(tracker.is_typing)

    def test_non_typing_sequences_do_not_start_or_clear_typing(self):
        non_typing = [
            b"\x1b[I",
            b"\x1b[O",
            b"\x1b[?1;2c",
            b"\x1b[1;1R",
            b"\x1b[<64;10;20M",
            b"\x1b[<0;10;20m",
            b"\x1b[M !#",
            b"\x1b[A",
            b"\x1b[B",
            b"\x1b[C",
            b"\x1b[D",
            b"\x1bOA",
            b"\x1b",
        ]
        tracker = UserInputTracker()
        for seq in non_typing:
            with self.subTest(idle_seq=seq):
                self.assertFalse(tracker.feed(seq))

        tracker.feed(b"typing")
        for seq in non_typing:
            with self.subTest(typing_seq=seq):
                self.assertTrue(tracker.feed(seq))

    def test_type_and_submit_in_same_chunk_ends_idle(self):
        tracker = UserInputTracker()
        self.assertFalse(tracker.feed(b"hello\r"))
        self.assertFalse(tracker.is_typing)

    def test_paste_end_split_across_two_chunks(self):
        tracker = UserInputTracker()
        self.assertTrue(tracker.feed(b"\x1b[200~hello\x1b[20"))
        self.assertTrue(tracker.is_typing)
        self.assertTrue(tracker.feed(b"1~"))
        self.assertTrue(tracker.is_typing)
        self.assertFalse(tracker.feed(b"\r"))
        self.assertFalse(tracker.is_typing)

    def test_paste_end_split_across_three_chunks_with_trailing_submit(self):
        tracker = UserInputTracker()
        self.assertTrue(tracker.feed(b"\x1b[200~hi\x1b"))
        self.assertTrue(tracker.feed(b"[20"))
        self.assertFalse(tracker.feed(b"1~\r"))
        self.assertFalse(tracker.is_typing)

    def test_empty_paste_with_split_end_marker_ends_idle(self):
        tracker = UserInputTracker()
        self.assertTrue(tracker.feed(b"\x1b[200~\x1b[20"))
        self.assertFalse(tracker.feed(b"1~"))
        self.assertFalse(tracker.is_typing)

    def test_destructive_edit_keys_clear_or_decrement_typing(self):
        for seq in (b"\x17", b"\x0b", b"\x1b\x7f", b"\x1b\x08", b"\x1b[3;5~"):
            with self.subTest(seq=seq):
                tracker = UserInputTracker()
                tracker.feed(b"draft text")
                self.assertTrue(tracker.is_typing)
                self.assertFalse(tracker.feed(seq))
                self.assertFalse(tracker.is_typing)

        tracker = UserInputTracker()
        tracker.feed(b"ab")
        self.assertTrue(tracker.feed(b"\x1b[3~"))
        self.assertFalse(tracker.feed(b"\x1b[3~"))
        self.assertFalse(tracker.is_typing)

    def test_reset_and_end_paste_clear_stuck_state(self):
        tracker = UserInputTracker()
        tracker.feed(b"\x1b[200~unterminated")
        self.assertTrue(tracker.is_typing)
        tracker.reset()
        self.assertFalse(tracker.is_typing)

        tracker.feed(b"\x1b[200~")
        self.assertTrue(tracker.is_typing)
        tracker.end_paste()
        self.assertFalse(tracker.is_typing)

    def test_stale_timeout_auto_resets_and_ignores_focus_events(self):
        now = 100.0
        tracker = UserInputTracker(stale_timeout=30.0, clock=lambda: now)
        self.assertTrue(tracker.feed(b"1"))

        now = 115.0
        self.assertTrue(tracker.feed(b"\x1b[O"))
        self.assertTrue(tracker.is_typing)

        now = 130.0
        self.assertFalse(tracker.is_typing)

        self.assertTrue(tracker.feed(b"hello"))
        now = 150.0
        self.assertTrue(tracker.feed(b" world"))
        now = 165.0
        self.assertTrue(tracker.is_typing)
        now = 180.0
        self.assertFalse(tracker.is_typing)
