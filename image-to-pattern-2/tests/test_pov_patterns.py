import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import re


CASE_RE = re.compile(r"#case\s*\((\d+)\)")
ARRAY_RE = re.compile(r"#declare\s+color_pattern\s*=\s*array\[(\d+)\]\s*{")
SWITCH_RE = re.compile(r"#switch\s*\(\s*bead_pattern\s*\)")
FLOAT_RE = re.compile(r"-?\d+(?:\.\d+)?")


def _parse_last_int(line: str) -> int:
    matches = FLOAT_RE.findall(line)
    if not matches:
        return 0
    return int(float(matches[-1]))


def load_patterns(pov_path: Path):
    text = pov_path.read_text()
    lines = text.splitlines()

    cases = {}
    current = None
    in_switch = False
    for line in lines:
        if SWITCH_RE.match(line.strip()):
            if not in_switch:
                in_switch = True
                continue
            break
        if not in_switch:
            continue
        m = CASE_RE.match(line.strip())
        if m:
            current = int(m.group(1))
            cases[current] = []
            continue
        if current is not None:
            cases[current].append(line)
            if line.strip() == "#break":
                current = None

    def parse_case(block, case_id):
        if case_id == 3:
            n1 = 50
            n2 = 12
            ngroups = 0
            for line in block:
                if line.strip().startswith("#declare n1"):
                    n1 = _parse_last_int(line)
                if line.strip().startswith("#declare n2"):
                    n2 = _parse_last_int(line)
                if "ngroups" in line:
                    ngroups = _parse_last_int(line)
            length = (n1 + n2) * 6
            return length, ngroups
        collecting = False
        buf = []
        ngroups = 0
        for line in block:
            if "ngroups" in line:
                ngroups = _parse_last_int(line)
            if ARRAY_RE.search(line):
                collecting = True
            if collecting:
                buf.append(line)
                if "};" in line:
                    collecting = False
        numbers = [int(x) for x in FLOAT_RE.findall(" ".join(buf))]
        length = numbers[0] if numbers else 0
        return length, ngroups

    parsed = {}
    for case_id, block in cases.items():
        if case_id > 8:
            continue
        parsed[case_id] = parse_case(block, case_id)
    return parsed


class PovPatternTests(unittest.TestCase):
    def test_parse_case1(self):
        patterns = load_patterns(ROOT.parent / "beads.pov")
        length, ngroups = patterns[1]
        self.assertEqual(length, 24)
        self.assertEqual(ngroups, 28)

    def test_parse_case3(self):
        patterns = load_patterns(ROOT.parent / "beads.pov")
        length, ngroups = patterns[3]
        self.assertEqual(length, 372)
        self.assertEqual(ngroups, 2)


if __name__ == "__main__":
    unittest.main()
