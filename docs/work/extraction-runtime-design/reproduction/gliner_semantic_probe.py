"""Probe a local open-label model on source/claim judgments, without corpus labels."""

import json
import sys
import time

sys.path.insert(0, "/work")
from run import GLiNER  # noqa: E402 - The offline container supplies /work.

CASES = (
    ("en_join", "Ada joined the Cedar team.", "Ada joined the Cedar team.", "supported"),
    ("en_leave_vs_join", "Ada left the Cedar team.", "Ada joined the Cedar team.", "unknown"),
    ("en_not_owner", "Ada does not own the Atlas project.", "Ada owns the Atlas project.", "contradicted"),
    ("en_quote", "A report says that Ada owns the Atlas project.", "Ada owns the Atlas project.", "unknown"),
    ("en_conditional", "If Ada owns Atlas, notify Bea.", "Ada owns Atlas.", "unknown"),
    ("en_passive", "Ada was mentored by Bea.", "Ada mentored Bea.", "unknown"),
    ("es_join", "Ada se unió al equipo Cedar.", "Ada se unió al equipo Cedar.", "supported"),
    ("es_leave_vs_join", "Ada dejó el equipo Cedar.", "Ada se unió al equipo Cedar.", "unknown"),
    ("es_not_owner", "Ada no es dueña del proyecto Atlas.", "Ada es dueña del proyecto Atlas.", "contradicted"),
)


def main() -> None:
    model = GLiNER()
    for name, source, claim, expected in CASES:
        start = time.perf_counter()
        actual = model.infer({"text": source, "claim": claim})
        print(json.dumps({"id": name, "expected": expected, "actual": actual,
                          "seconds": round(time.perf_counter() - start, 2)}), flush=True)


if __name__ == "__main__":
    main()
