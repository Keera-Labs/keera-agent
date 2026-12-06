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
