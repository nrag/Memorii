"""Hash the frozen evaluator source tree for same-candidate run checks."""

import hashlib
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve(strict=True)
digest = hashlib.sha256(b"memorii.extraction-eval.source-snapshot.v1\0")
excluded = {"build", "__pycache__", ".pytest_cache"}
files = []
for name in ("memorii", "evals", "acceptance"):
    directory = root / name
    if not directory.is_dir():
        raise SystemExit(f"Snapshot is missing {name}")
    for path in directory.rglob("*"):
        if excluded.intersection(path.relative_to(root).parts) or path.suffix == ".pyc":
            continue
        if path.is_symlink():
            raise SystemExit(f"Snapshot contains a symlink: {path.relative_to(root)}")
        if path.is_file():
            files.append(path)
for path in sorted(files, key=lambda item: item.relative_to(root).as_posix()):
    name = path.relative_to(root).as_posix().encode("utf-8")
    data = path.read_bytes()
    digest.update(len(name).to_bytes(8, "big"))
    digest.update(name)
    digest.update(len(data).to_bytes(8, "big"))
    digest.update(data)
for raw in sys.argv[2:]:
    path = Path(raw).resolve(strict=True)
    data = path.read_bytes()
    name = str(path).encode("utf-8")
    digest.update(len(name).to_bytes(8, "big"))
    digest.update(name)
    digest.update(len(data).to_bytes(8, "big"))
    digest.update(data)
print(digest.hexdigest())
