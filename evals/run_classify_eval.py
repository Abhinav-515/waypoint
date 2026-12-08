import json
import sys
import time
from pathlib import Path

from waypoint.graph import classify

CASES_FILE = Path(__file__).parent / "classify_cases.jsonl"
THRESHOLD = 0.85


def main():
    lines = CASES_FILE.read_text(encoding="utf-8").splitlines()
    cases = [json.loads(line) for line in lines if line.strip()]
    correct = 0
    for case in cases:
        got = classify({"request": case["request"]})["intent"]
        ok = got == case["expected"]
        correct += int(ok)
        print(
            "PASS" if ok else "FAIL", case["expected"], "->", got, "|", case["request"]
        )
        time.sleep(1)
    accuracy = correct / len(cases)
    print(
        f"\nAccuracy: {correct}/{len(cases)} = {accuracy:.0%} (threshold {THRESHOLD:.0%})"
    )
    sys.exit(0 if accuracy >= THRESHOLD else 1)


if __name__ == "__main__":
    main()
