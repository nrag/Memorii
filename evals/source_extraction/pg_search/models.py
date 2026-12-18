"""Real token projection for ColBERT and pointwise yes/no relevance for Qwen."""

import string
from pathlib import Path

import numpy as np
import torch
from safetensors.torch import load_file
from transformers import AutoModelForCausalLM, AutoTokenizer, BertConfig, BertModel

from .checkpoints import COLBERT, QWEN, ROOT

PREFIX = (
    "<|im_start|>system\nJudge whether the Document meets the requirements based on the Query "
    'and the Instruct provided. Note that the answer can only be "yes" or "no".'
    "<|im_end|>\n<|im_start|>user\n"
)
SUFFIX = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
TASK = (
    "Given a question about a conversation, retrieve messages that provide direct or supporting "
    "evidence for any part of the answer, including conditions, corrections and conflicting updates."
)


class Judge:
    def __init__(self, folder: Path = ROOT / QWEN):
        self.tokenizer = AutoTokenizer.from_pretrained(folder, padding_side="left")
        self.model = AutoModelForCausalLM.from_pretrained(folder, dtype=torch.bfloat16).eval()
        self.labels = self.tokenizer.convert_tokens_to_ids(["no", "yes"])
        self.prefix, self.suffix = [self.tokenizer.encode(t, add_special_tokens=False) for t in (PREFIX, SUFFIX)]

    @torch.inference_mode()
    def score(self, question: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        inputs = [f"<Instruct>: {TASK}\n<Query>: {question}\n<Document>: {t}" for t in texts]
        ids = self.tokenizer(inputs, add_special_tokens=False)["input_ids"]
        rows = [{"input_ids": self.prefix + row + self.suffix} for row in ids]
        batch = self.tokenizer.pad(rows, padding=True, return_tensors="pt")
        logits = self.model(**batch, use_cache=False, logits_to_keep=1).logits[:, -1, self.labels]
        scores = logits.float().softmax(-1)[:, 1]
        if not torch.isfinite(scores).all():
            raise ValueError("Invalid Qwen score")
        return scores.tolist()


class Encoder:
    def __init__(self):
        path = ROOT / COLBERT
        self.tok = AutoTokenizer.from_pretrained(path)
        weights = load_file(path / "model.safetensors")
        self.projection = weights.pop("linear.weight")
        self.bert = BertModel(BertConfig.from_pretrained(path)).eval()
        weights.pop("bert.embeddings.position_ids", None)
        self.bert.load_state_dict({k.removeprefix("bert."): v for k, v in weights.items()}, strict=True)
        self.punctuation = {self.tok.encode(c, add_special_tokens=False)[0] for c in string.punctuation}

    @torch.inference_mode()
    def encode(self, texts: list[str], query: bool) -> list[np.ndarray]:
        marker = self.tok.convert_tokens_to_ids("[unused0]" if query else "[unused1]")
        pieces = self.tok(texts, add_special_tokens=False)["input_ids"]
        rows = [[self.tok.cls_token_id, marker, *t, self.tok.sep_token_id] for t in pieces]
        if max(map(len, rows)) > self.bert.config.max_position_embeddings:
            raise ValueError("Text exceeds ColBERT context")
        size = max(32 if query else 0, max(map(len, rows)))
        ids = torch.tensor([r + [self.tok.pad_token_id] * (size - len(r)) for r in rows])
        attention = ids.ne(self.tok.pad_token_id)
        if query:
            ids[~attention] = self.tok.mask_token_id
        hidden = self.bert(input_ids=ids, attention_mask=attention.long()).last_hidden_state
        vectors = torch.nn.functional.normalize(hidden @ self.projection.T, dim=-1)
        # Keep query expansion mask vectors, excluding extra batch padding for longer queries.
        if query:
            return [v[: max(32, len(r))].numpy() for r, v in zip(rows, vectors, strict=True)]
        keep = attention & ~torch.isin(ids, torch.tensor(sorted(self.punctuation)))
        return [v[m].numpy() for m, v in zip(keep, vectors, strict=True)]
