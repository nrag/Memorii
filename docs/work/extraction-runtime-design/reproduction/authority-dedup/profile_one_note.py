"""Disposable timing wrapper for the frozen, controlled extraction runner."""
import functools
import json
import os
import runpy
import sys
import threading
import time

from memorii.core.semantic_ingestion import linguistic_adapters, nominal_role_profile, open_luna_stanza_profile
from memorii.core.semantic_ingestion import source_literal_v3_lanes
from memorii.core.semantic_ingestion.luna_project_assertion_transport import LunaOpenGraphTransport
from memorii.core.semantic_ingestion.luna_stanza_recovery import LunaStanzaProjectAssertionRecovery
from memorii.core.semantic_ingestion.source_normalization_execution import _ClaimLunaDispatchJournal
from memorii.integrations import hermes_factory, hermes_local_authority

log_path = "/out/timings.jsonl"


def wrap(owner, name, label):
    original = getattr(owner, name)

    @functools.wraps(original)
    def timed(*args, **kwargs):
        start = time.monotonic()
        base = {"label": label, "pid": os.getpid(), "thread": threading.get_ident(), "start": start}
        with open(log_path, "a", encoding="utf-8") as output:
            output.write(json.dumps({**base, "event": "start"}) + "\n")
        try:
            return original(*args, **kwargs)
        finally:
            with open(log_path, "a", encoding="utf-8") as output:
                output.write(json.dumps({**base, "event": "end", "seconds": time.monotonic() - start}) + "\n")

    setattr(owner, name, timed)


wrap(open_luna_stanza_profile.OpenGraphProfileSelectionV2, "verify_inputs", "open_profile_verify")
wrap(nominal_role_profile.NominalCapabilitySelectionV1, "verify_inputs", "nominal_assets_verify")
wrap(nominal_role_profile, "directory_fingerprint", "role_model_hash")
wrap(linguistic_adapters, "verify_local_assets", "analyzer_asset_verify")
wrap(open_luna_stanza_profile, "verify_local_assets", "open_analyzer_asset_verify")
wrap(source_literal_v3_lanes.SourceLiteralV3Lanes, "_real_analysis", "analyzer_inference")
wrap(LunaOpenGraphTransport, "dispatch_once", "luna_dispatch")
wrap(LunaStanzaProjectAssertionRecovery, "propose", "recovery_controller")
wrap(_ClaimLunaDispatchJournal, "read", "journal_read")
wrap(_ClaimLunaDispatchJournal, "advance", "journal_advance")
for name in ("load_local_open_graph_profile", "local_nominal_capability_is_current",
             "local_source_mention_capability_is_current", "local_source_clause_capability_is_current",
             "local_source_literal_date_capability_is_current"):
    if hasattr(hermes_factory, name):
        wrap(hermes_factory, name, "factory_" + name)
for name in ("load_local_open_graph_profile", "load_local_nominal_capability"):
    wrap(hermes_local_authority, name, "local_" + name)

sys.argv = ["/repo/evals/source_extraction/run_extraction_evals.py", "--mode", "fallback",
    "--assets", "/open-graph-assets", "--open-profile-config", "/open-graph-config.json",
    "--output", "/out/profile-result.json", "--limit", "1", "--case-timeout", "1800",
    "--dataset", "/custom-labels.jsonl", "--dataset-sha256",
    "e3cf32577734c5972b7c8e8a1d5835786ce3d6a5736f8fb8169d1c8feb11da88",
    "--sentence-assets", "/sentence-assets", "--sentence-policy", "/sentence-policy.json", "--partial-sources",
    "--nominal-config", "/nominal-config.json", "--source-mentions", "--source-clause-config",
    "/source-clause-config.json", "--source-literal-dates", "--source-literal-date-config", "/source-date-config.json"]
runpy.run_path(sys.argv[0], run_name="__main__")
