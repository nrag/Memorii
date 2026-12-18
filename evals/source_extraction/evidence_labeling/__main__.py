"""Build a portable labeling desk, or check an exported workbook."""

import argparse
import hashlib
import json
from pathlib import Path

from .reviews import _read, validate, workspace

_ASSETS = Path(__file__).parent


def render() -> str:
    source = workspace()
    histories = [
        {
            "messages": [message.model_dump(mode="json") for message in timeline.messages],
            "cuts": [cut.model_dump(mode="json") for cut in timeline.cuts],
        }
        for timeline in source.timelines.values()
    ]
    starter = source.starter.model_dump(mode="json")
    key = hashlib.sha256(source.starter.model_dump_json().encode()).hexdigest()
    payload = json.dumps({"histories": histories, "starter": starter, "key": key})
    html = (_ASSETS / "desk.html").read_text(encoding="utf-8")
    for name in ("desk.css", "validation.js", "desk.js"):
        html = html.replace(f"<!--{name}-->", (_ASSETS / name).read_text(encoding="utf-8"))
    return html.replace("<!--data-->", payload.replace("<", r"\u003c"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(required=True, dest="action")
    actions.add_parser("build", help="Write one offline HTML file").add_argument("output", type=Path)
    actions.add_parser("check", help="Validate all drafts and reviewed labels").add_argument("export", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "build":
            html = render()
            args.output.parent.mkdir(exist_ok=True, parents=True)
            args.output.write_text(html, encoding="utf-8")
            print(args.output.resolve())
        else:
            book = _read(args.export)
            reviews = validate(book, workspace())
            paired = len({review.case.pair_id for review in reviews})
            print(
                f"{len(reviews)} reviewed, {len(book.labels) - len(reviews)} drafts, "
                f"{len(reviews) - paired} complete bilingual pairs."
            )
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
