"""Inspect multilingual Stanza language selection and French source syntax."""

import json

import stanza
import torch


def main() -> None:
    torch.set_num_threads(4)
    language_id = stanza.Pipeline(
        "multilingual", dir="/work", processors="langid", download_method=None, verbose=False,
    )
    samples = (
        "Lina owns the Seabrook project.",
        "Lina es la responsable del proyecto Seabrook.",
        "Lina dirige le projet Seabrook.",
        "Lina dirige le projet Seabrook. Amir owns the call.",
    )
    print(json.dumps([{"text": text, "language": language_id(text).lang} for text in samples],
                     ensure_ascii=False), flush=True)
    french = stanza.Pipeline(
        "fr", dir="/work", package="default_fast", processors="tokenize,mwt,pos,lemma,depparse,ner",
        download_method=None, verbose=False,
    )
    doc = french(samples[2])
    print(json.dumps({
        "french_entities": [{"text": entity.text, "type": entity.type} for entity in doc.ents],
        "tokens": [
            {"text": word.text, "lemma": word.lemma, "upos": word.upos,
             "deprel": word.deprel, "head": word.head}
            for sentence in doc.sentences for word in sentence.words
        ],
    }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
