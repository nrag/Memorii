# Fixed-evidence reader comparison

Run from the repository root with Python 3.12. DATA contains the pinned public
corpus, PAIRED contains the saved ranking directory and SCORES is the reviewed
historical scores file. Use fresh private directories for all outputs.

```sh
export PYTHONPATH=memorii:evals/source_extraction
python -m reader_comparison historical DATA PAIRED SCORES CONTROL
python -m reader_comparison regrade DATA CONTROL REPORT HISTORICAL_LABELS
python -m reader_comparison regrade DATA RUN PAIR_REPORT BASELINE_LABELS CANDIDATE_LABELS
```

The historical export preserves the multistage answers in historical.jsonl
and the original scores in strict.json. Regrading these answers measures
judge differences. To isolate a reader change, keep retrieval fixed and call
the Python API with two independent transports. This example exercises only
local empty responses. Replace both callbacks with separately authorized
implementations of Send to evaluate real models. The caller supplies accurate
model identities, prices and an appropriate per-model budget.

```python
from pathlib import Path
from evidence_reading.attempts import Budget, Receipt
from reader_comparison import Transport, pair

def empty(call, budget):
    body = {"timeline": b'{"events":[]}', "draft": b'{"claims":[]}'}[call.stage]
    return Receipt(body, 0, 0, 0.0)

budget = Budget(attempts=1200, per_request=1, total_usd=1, reserve_usd=0.01,
                input_bytes=240000, output_tokens=1024, timeout=30)
pair(Path("DATA"), Path("PAIRED"), Path("RUN"),
     Transport("local-a", empty), Transport("local-b", empty), budget)
```

Use baseline.jsonl and candidate.jsonl separately with the external
evaluate_qa.py. Supply one JSONL result per question, retaining question_id
and hypothesis exactly and adding autoeval_label with model
`gpt-4o-2024-08-06` and boolean label. Keep blank answers. No evaluator or
network call runs automatically. A stopped journal leaves missing rows in
its own arm. Check usage in summary.json and resolve unknown charges before
another run. The API refuses existing directories and does not resume.

The import checks the local file digests in seal.json. It trusts the local
seal and cannot authenticate external labels. results.json compares each ID
in the second column against the first in summary.json's comparison order,
using operational accuracy across all 500 questions. Missing and blank answers
count as misses even if supplied labels accept them. Fresh arms have no
strict scores. Local fixtures test mechanics only. Delete this opt-in package
to remove the evaluation.
