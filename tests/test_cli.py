"""End-to-end checks for output coverage and failures."""
import csv
import io
import json
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from pathlib import Path

from klparse.__main__ import run

ROOT = Path(__file__).resolve().parents[1]


class CommandTests(unittest.TestCase):
    def test_every_bag_accounted_for_once(self):
        folder = ROOT / "exports"
        source = {}
        for path in folder.glob("*.kl3"):
            for n, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
                if raw.strip().startswith("R|"):
                    source[path.name, n] = raw.strip()

        with tempfile.TemporaryDirectory() as temp, redirect_stdout(io.StringIO()):
            out = Path(temp)
            self.assertEqual(run(folder, ROOT / "growers.csv", out), 0)
            with (out / "collections.csv").open(newline="") as stream:
                good = list(csv.DictReader(stream))
            with (out / "rejects.csv").open(newline="") as stream:
                bad = list(csv.DictReader(stream))
            lines = (out / "collections.jsonl").read_text().splitlines()
            summary = json.loads((out / "summary.json").read_text())

        keys = [(r["source_file"], int(r["line_no"])) for r in good + bad]
        self.assertCountEqual(keys, list(source))
        for row in bad:
            self.assertEqual(row["raw_line"], source[row["source_file"], int(row["line_no"])])
        self.assertEqual(Counter(r["reason"] for r in bad), Counter(summary["rejected"]))
        self.assertEqual(sum(Decimal(row["kg"]) for row in good), Decimal(str(summary["kg_accepted"])))
        self.assertEqual(good, [{k: str(v) for k, v in json.loads(line).items()} for line in lines])

    def test_missing_paths_print_one_line(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for folder in (root / "missing", root):
                with redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(run(folder, root / "missing.csv", root / "out"), 1)
                self.assertEqual(len(err.getvalue().splitlines()), 1)
                self.assertIn("not found", err.getvalue())
                self.assertFalse((root / "out").exists())
