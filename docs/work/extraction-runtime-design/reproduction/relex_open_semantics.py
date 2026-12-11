"""Probe whether an offline relation model distinguishes membership changes."""

import json
import sys

import torch
from gliner import GLiNER

sys.path.insert(0, "/eval-input")
from run_relex import normalize, predict  # noqa: E402 - The offline container supplies /eval-input.


def main() -> None:
    torch.set_num_threads(4)
    model = GLiNER.from_pretrained("/tmp/memorii-assets/relex", local_files_only=True, map_location="cpu")
    model.eval()
    texts = (
        "Ada joined the Cedar team.",
        "Ada left the Cedar team.",
        "Ada owns the Atlas project.",
        "Ada does not own the Atlas project.",
        "Ada se unió al equipo Cedar.",
        "Ada dejó el equipo Cedar.",
    )
    with torch.inference_mode():
        for text in texts:
            graph, invalid, rejected = normalize(text, *predict(model, text))
            print(json.dumps({"text": text, "graph": graph, "invalid": invalid, "rejected": rejected},
                             ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
