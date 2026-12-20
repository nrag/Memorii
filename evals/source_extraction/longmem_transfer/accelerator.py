"""Isolated model subprocess. Mirror the Docker worker's version-keyed request interface."""

import hashlib
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

from pg_search import checkpoints


def respond(serve):
    print("ready", flush=True)
    for line in sys.stdin.buffer:
        with redirect_stdout(sys.stderr):
            output = serve(**json.loads(line))
        print(json.dumps([hashlib.sha256(line.rstrip(b"\n")).hexdigest(), output], allow_nan=False), flush=True)


def posts():
    from pg_search.pipeline import DEPTH, Index
    from worker import connect

    with connect() as db:
        def search(operation, query, rows):
            if operation == "build":
                db.rollback()
                Index(db).build([dict(id=i, text=t) for i, (_, t) in enumerate(rows, 1)],
                                {t: [] for _, t in rows}, [], {})
                return len(rows)
            if operation != "score":
                raise ValueError("Unexpected database operation")
            return [i for i, _ in db.execute("SELECT * FROM pg_temp.bm25(%s) LIMIT %s", (query, DEPTH))]
        respond(search)


def metal(folder):
    checkpoints.ROOT = folder
    with redirect_stdout(sys.stderr):
        checkpoints.verify()
        import torch
        from full_worker import HistoryScoring
        from pg_search.models import Encoder, Judge

        if not torch.backends.mps.is_available():
            raise ValueError("Metal is unavailable")

        class OnDevice:
            def __init__(self, model):
                self.model = model.to("mps")
                self.config = model.config

            def __call__(self, **kwargs):
                if "logits_to_keep" in kwargs and kwargs["input_ids"].shape[1] > 8192:
                    # The model's full unpadded causal pass fits the CPU SDPA kernel.
                    # A Metal kernel can allocate the entire square attention matrix.
                    length = kwargs["input_ids"].shape[1]
                    if length > self.config.max_position_embeddings:
                        raise ValueError("Rerank input exceeds the checkpoint context")
                    print("CPU full-context token count", length, file=sys.stderr, flush=True)
                    torch.set_num_threads(6)
                    with torch.nn.attention.sdpa_kernel(torch.nn.attention.SDPBackend.FLASH_ATTENTION):
                        return Judge().model.float()(**kwargs)
                outputs = self.model(**{k: v.to("mps") if isinstance(v, torch.Tensor) else v for k, v in kwargs.items()})
                if hasattr(outputs, "last_hidden_state"):
                    outputs.last_hidden_state = outputs.last_hidden_state.cpu()
                else:
                    outputs.logits = outputs.logits.cpu()
                return outputs

        class DeviceScoring(HistoryScoring):
            def __init__(self):
                self.encoder = Encoder()
                self.encoder.bert = OnDevice(self.encoder.bert)
                self.judge = Judge()
                self.judge.model = OnDevice(self.judge.model)

            def build(self, rows):
                self.documents = {v: (i, body) for i, (v, body) in enumerate(rows, 1)}
                self.starts, self.embeddings, self.chunks = self.project([text for _, text in rows])
                self.scores = {}

            def search(self, query):
                import numpy as np
                q = self.encoder.encode([query], True)[0]
                values = np.maximum.reduceat(self.embeddings @ q.T, self.starts, axis=0).sum(axis=1, dtype=np.float64)
                if not np.isfinite(values).all():
                    raise ValueError("Invalid MaxSim")
                return {int(k)+1: 1/r for r, k in enumerate(np.argsort(-values, kind="stable")[:12], 1)}

        service = DeviceScoring()
    respond(service.handle)


if __name__ == "__main__":
    if sys.argv[1:] == ["postgres"]:
        posts()
    else:
        metal(Path(sys.argv[1]))
