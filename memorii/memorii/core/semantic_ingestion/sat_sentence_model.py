"""Offline, explicitly enrolled SaT sentence-boundary model."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from threading import Lock

from memorii.core.semantic_ingestion.model_sentence_profile import ModelSentenceSelection


class LocalSaTSentenceModel:
    """Load only the verified local model and tokenizer named by a selection."""

    def __init__(self, *, selection: ModelSentenceSelection, base_selection_digest: str, asset_root: Path) -> None:
        selection.verify_inputs(base_selection_digest=base_selection_digest, asset_root=asset_root)
        self._selection = selection
        self._root = asset_root.resolve(strict=True)
        self._lock = Lock()
        from wtpsplit import SaT

        self._model = SaT(
            str(self._root / selection.model_directory),
            tokenizer_name_or_path=str(self._root / selection.tokenizer_directory),
            from_pretrained_kwargs={"local_files_only": True},
        )

    @property
    def model_digest(self) -> str:
        return self._selection.policy.model_digest

    @property
    def tokenizer_digest(self) -> str:
        return self._selection.policy.tokenizer_digest

    @property
    def runtime_digest(self) -> str:
        return self._selection.policy.runtime_digest

    @property
    def adapter_digest(self) -> str:
        return self._selection.policy.adapter_digest

    def predict_probabilities(self, text: str) -> Iterable[float]:
        """Return one model score per Unicode character, without text rewriting."""
        with self._lock:
            return self._model.predict_proba(text)
