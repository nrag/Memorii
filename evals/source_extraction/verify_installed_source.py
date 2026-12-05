"""Check that an extraction evaluation installed its copied source exactly."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def mismatched_python_sources(source: Path, installed: Path) -> list[str]:
    """Return missing or different installed modules relative to the package."""
    result = []
    for source_file in sorted(source.rglob("*.py")):
        relative = source_file.relative_to(source)
        target = installed / relative
        if not target.is_file() or target.read_bytes() != source_file.read_bytes():
            result.append(relative.as_posix())
    return result


def main() -> None:
    source = Path(sys.argv[1]).resolve(strict=True)
    spec = importlib.util.find_spec("memorii")
    if spec is None or spec.origin is None:
        raise SystemExit("The installed Memorii package could not be found")
    installed = Path(spec.origin).resolve().parent
    if installed == source:
        raise SystemExit("The evaluation is importing the copied source instead of the installed package")
    mismatches = mismatched_python_sources(source, installed)
    if mismatches:
        raise SystemExit("Installed Memorii differs from the evaluation source: " + ", ".join(mismatches[:10]))
    print(f"Verified installed Memorii Python modules against {source}", flush=True)


if __name__ == "__main__":
    main()
