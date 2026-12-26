"""python3 -m unittest discover -s pipeline"""

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import fast

MARKS = (b";", b"[", b"]")


def opener(data):
    return io.BytesIO(data)


def parse(block):
    return block.decode().split(";")


def die(block):
    os._exit(1)


class FastTest(unittest.TestCase):
    def test_parallel_keeps_every_record_in_order(self):
        want = [str(i) for i in range(50_000)]
        got = [x for part in fast.parallel(opener, (b"head[" + ";".join(want).encode() + b"]tail",), MARKS, parse) for x in part if x]
        self.assertEqual(got, want)

    def test_cut_off_file_is_an_error(self):
        with self.assertRaises(ValueError):
            list(fast.blocks(io.BytesIO(b"head[1;2;3"), *MARKS))

    def test_unknown_layout_stops_before_filling_memory(self):
        with mock.patch.object(fast, "LIMIT", 100_000), self.assertRaisesRegex(ValueError, "切點"):
            list(fast.blocks(io.BytesIO(b"[" + b"x" * 1_000_000 + b"]"), *MARKS))

    def test_dead_worker_is_an_error_not_missing_rows(self):
        with self.assertRaises(RuntimeError):
            list(fast.parallel(opener, (b"[1;2;3]",), MARKS, die))

    def test_failed_save_keeps_old_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.json"
            fast.save(p, "舊的")
            with mock.patch("os.replace", side_effect=OSError), self.assertRaises(OSError):
                fast.save(p, "新的")
            self.assertEqual(p.read_text("utf-8"), "舊的")


if __name__ == "__main__":
    unittest.main()
