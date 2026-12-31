import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ui"))

import locate  # noqa: E402


def words(text, top=0.1):
    return [(w, i / 10, top, i / 10 + 0.08, top + 0.02) for i, w in enumerate(text.split())]


class LocateTests(unittest.TestCase):
    def test_finds_the_quoted_words(self):
        run = locate.match("Amount Due: $3,607.50.", words("Detention Invoice Amount Due: $3,607.50. Thank you"))
        self.assertEqual([w[0] for w in run], ["Amount", "Due:", "$3,607.50."])

    def test_never_marks_a_different_figure(self):
        self.assertEqual(locate.match("Amount Due: $8,607.50.", words("Amount Due: $3,607.50.")), [])

    def test_one_box_per_line(self):
        boxes = locate.line_boxes(words("Total claimed", 0.1) + words("$142,500.00", 0.2))
        self.assertEqual(len(boxes), 2)


if __name__ == "__main__":
    unittest.main()
