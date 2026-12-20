"""Join immutable rankings or citations to the independent turn and session annotations."""

import argparse
from collections import Counter
from pathlib import Path

from evidence_holdout import history

from memorii.core.retrieval.message_records import digest

from .retrieve import capture, dataset, eligible, key, load, policy, sealed, stamp


def reference(row):
    original = row["haystack_session_ids"]
    wanted = set(row["answer_session_ids"])
    if not wanted or any(original.count(k) != 1 for k in wanted):
        raise ValueError("Ambiguous reference")
    sessions = {i for i, name in enumerate(original) if name in wanted}
    turns = {
        key(i, j) for i, session in enumerate(row["haystack_sessions"])
        for j, turn in enumerate(session) if turn.get("has_answer")
    }
    future = any(stamp(row["haystack_dates"][i]) > stamp(row["question_date"]) for i in sessions)
    if row["question_id"].endswith("_abs"):
        family = "abstention"
    elif sessions != session_ids(turns):
        family = "discordant"
    else:
        family = "aligned"
    return family, future, sessions, turns


def session_ids(ids):
    return {int(k.split("t")[0][1:]) for k in ids}


def compare(ids, reference_ids):
    if not reference_ids:
        raise ValueError("No positive retrieval target")
    return dict(hits=len(ids & reference_ids), required=len(reference_ids), returned=len(ids),
                complete=reference_ids <= ids, any=bool(reference_ids & ids))


def profile(row, ranking):
    family, future, sessions, turns = reference(row)
    result = dict(group=family, future=future, category=row["question_type"], size=len(ranking["selected"]),
                  excluded=sum(map(len, row["haystack_sessions"])) - ranking["eligible"])
    if family != "abstention":
        for stage in ("candidates", "selected"):
            ids = set(ranking[stage])
            result[stage] = dict(sessions=compare(session_ids(ids), sessions), turns=compare(ids, turns))
    return result


def quality(items):
    data = list(items)
    positive = [r for r in data if r["group"] != "abstention"]
    result = dict(count=len(data), answerable=len(positive), abstentions=len(data)-len(positive),
                  excluded=sum(r["excluded"] for r in data),
                  count_by_size=dict(sorted(Counter(str(r["size"]) for r in data).items())))
    for stage in ("candidates", "selected"):
        for unit in ("sessions", "turns"):
            stats = [r[stage][unit] for r in positive]
            result[f"{stage}_{unit}"] = {
                name: sum(r[name] for r in stats) for name in ("hits", "required", "returned", "any", "complete")
            }
    return result


def groups(metrics):
    clean = [r for r in metrics if not r["future"] and r["group"] == "aligned"]
    return dict(
        all=quality(metrics), primary=quality(clean),
        future=quality(r for r in metrics if r["future"]),
        by_label={k: quality(r for r in metrics if r["group"] == k) for k in ("aligned", "discordant", "abstention")},
        primary_by_category={k: quality(r for r in clean if r["category"] == k)
                             for k in sorted({r["category"] for r in metrics})},
    )


def verify(row, item):
    h = history(row)
    originals = eligible(h)
    by_id = {m.source_id: m for m in originals}
    packet, pool = item["selected"], item["candidates"]
    if (item["snapshot"] != capture(h, originals) or len(pool) != len(set(pool))
            or len(packet) != len(set(packet)) or not set(packet) <= set(pool) <= by_id.keys()
            or len(packet) > 12 or len(pool) > 24 or sum(len(by_id[k].text.encode()) for k in packet) > 24000):
        raise ValueError("Unbound or oversized retrieval packet")
    return tuple(by_id[k] for k in packet)


def rankings(folder: Path):
    if folder.is_file():
        raw = load(folder)
        if raw["mode"] != "lexical":
            raise ValueError("Wrong diagnostic")
        return raw["rankings"]
    register = load(folder / "ranking.json")
    from .device_search import provenance, settings
    policy_path, previous = provenance(folder)
    config = load(policy_path)
    # Only the exact previously sealed CPU and Metal control profiles may replay.
    historical_controls = {
        "55fc508989c6797537dfb870e471969233e2ce1a4bea630ae40a8ec3d09a57c3",
        "3918002d194f92e946b89f1097f51cdf16a5b335e8aa1c8864d46e288b827066",
    }
    if config not in (policy(), settings()) and digest(config) not in historical_controls:
        raise ValueError("Unregistered search profile")
    identity = digest(config)
    if (register["policy"] != identity or len(register["seals"]) != 500
            or register.get("inherited", 0) != len(previous) or register["seals"][:len(previous)] != previous):
        raise ValueError("Changed policy or partial cohort")
    previous_worker = register.get("previous_worker")
    if previous_worker is not None and (
        not previous or previous_worker != "d6902a9dd973ae6cf2c467076ff09ec8688957b48be2d3f9d6a574868e91e906"
        or digest(load(folder / "previous_worker.json")) != previous_worker
    ):
        raise ValueError("Unregistered worker revision")
    items = []
    for i, seal in enumerate(register["seals"]):
        item = load(folder / f"rank-{i:03d}.json")
        if digest(item) != seal or (i >= len(previous) and item["policy"] != identity
                                    and not (previous_worker and item["policy"] == previous_worker)):
            raise ValueError("Inconsistent ranking")
        items.append(item)
    return items


def measure(data, folder, out):
    rows = dataset(data)
    ranks = rankings(folder)
    for row, item in zip(rows, ranks, strict=True):
        verify(row, item)
    metrics = [profile(r, p) for r, p in zip(rows, ranks, strict=True)]
    summary = groups(metrics)
    sealed(out, dict(ranking=digest(ranks), metrics=metrics, summary=summary))
    print(summary["primary"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("data", type=Path)
    cli.add_argument("search", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    measure(args.data, args.search, args.out)
