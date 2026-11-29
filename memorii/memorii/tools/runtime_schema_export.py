"""Generate the closed HTTP/OpenAPI schema for the runtime v1 surface.

The generator derives the OpenAPI document from the same typed models
the embedded path and the sidecar use — SidecarRequest, the envelope,
and the closed error envelope — so no hand-written schema can drift.
Output is deterministic (sorted keys, fixed order) and byte-stable for
a given model set; the release gate pins its digest.
"""

from __future__ import annotations

import argparse
import json
import sys


def build_openapi_document() -> dict[str, object]:
    from memorii.core.harness_state.consolidation_read import ConsolidationReadPage, ConsolidationReadRequest
    from memorii.core.harness_state.consumer import SpoolRecord
    from memorii.core.harness_state.envelope import HarnessStateEnvelope
    from memorii.core.harness_state.native_memory_preferences import NativePreferenceReadRequest
    from memorii.core.harness_state.native_memory_recall import NativeMemoryRecall, NativeMemoryRecallRequest
    from memorii.core.harness_state.native_sources import (
        NativeSourceCaptureRequest,
        NativeSourceRecall,
        NativeSourceRecallRequest,
    )
    from memorii.core.harness_state.sidecar import (
        NativePreferenceRecall,
        SidecarError,
        SidecarIntakeRequest,
        SidecarRequest,
    )
    from memorii.core.persistence.runtime_contracts import OperationOrigin, RuntimeCommandReceipt, RuntimeCommandRequest
    from memorii.core.persistence.writeback_decisions import WritebackDecisionReceipt, WritebackDecisionRequest

    def schema(model: type) -> dict[str, object]:
        return json.loads(
            json.dumps(model.model_json_schema(), sort_keys=True)
        )

    def native_source_route(operation: str, request: type, response: type) -> dict[str, object]:
        def content(model: type) -> dict[str, object]:
            return {"application/json": {"schema": {"$ref": f"#/components/schemas/{model.__name__}"}}}

        return {"post": {
            "operationId": operation,
            "security": [{"bearerAuth": []}],
            "requestBody": {"required": True, "content": content(request)},
            "responses": {
                "200": {"description": "Authorized native source result", "content": content(response)},
                "default": {"description": "Closed error envelope", "content": content(SidecarError)},
            },
        }}

    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Memorii Runtime Sidecar",
            "version": "1.0.0",
            "description": (
                "Loopback runtime sidecar: closed v1 state requests over the"
                " verified partition. Transport posture: loopback bind,"
                " browser-origin rejection, installation-issued bearer"
                " credentials. The intake route admits closed runtime"
                " commands durably with server-derived producer authority."
            ),
        },
        "servers": [{"url": "http://127.0.0.1", "description": "loopback only"}],
        "paths": {
            "/v1/runtime/source/capture": native_source_route(
                "captureNativeSource", NativeSourceCaptureRequest, RuntimeCommandReceipt,
            ),
            "/v1/runtime/source/recall": native_source_route(
                "recallNativeSource", NativeSourceRecallRequest, NativeSourceRecall,
            ),
            "/v1/runtime/memory/recall": native_source_route(
                "recallNativeMemory", NativeMemoryRecallRequest, NativeMemoryRecall,
            ),
            "/v1/runtime/memory/preference/recall": native_source_route(
                "recallNativePreference", NativePreferenceReadRequest, NativePreferenceRecall,
            ),
            "/v1/consolidation/decision": {
                "post": {
                    "operationId": "decideWriteback",
                    "security": [{"bearerAuth": []}],
                    "parameters": [{
                        "name": "Memorii-Operation-Origin", "in": "header", "required": True,
                        "description": "Original signed decision intent, encoded as ASCII JSON.",
                        "schema": {"type": "string", "maxLength": 8192},
                    }],
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {
                            "schema": {"$ref": "#/components/schemas/WritebackDecisionRequest"},
                        }},
                    },
                    "responses": {
                        "200": {
                            "description": "Verified host decision and delivery status",
                            "content": {"application/json": {
                                "schema": {"$ref": "#/components/schemas/WritebackDecisionReceipt"},
                            }},
                        },
                        "default": {
                            "description": "Closed error envelope",
                            "content": {"application/json": {
                                "schema": {"$ref": "#/components/schemas/SidecarError"},
                            }},
                        },
                    },
                }
            },
            "/v1/consolidation/read": {
                "post": {
                    "operationId": "readConsolidation",
                    "security": [{"bearerAuth": []}],
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {
                            "schema": {"$ref": "#/components/schemas/ConsolidationReadRequest"},
                        }},
                    },
                    "responses": {
                        "200": {
                            "description": "Scoped sealed consolidation result page",
                            "content": {"application/json": {
                                "schema": {"$ref": "#/components/schemas/ConsolidationReadPage"},
                            }},
                        },
                        "default": {
                            "description": "Closed error envelope",
                            "content": {"application/json": {
                                "schema": {"$ref": "#/components/schemas/SidecarError"},
                            }},
                        },
                    },
                }
            },
            "/v1/operations/prepare": {
                "post": {
                    "operationId": "prepareRuntimeCommand",
                    "security": [{"bearerAuth": []}],
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {
                            "schema": {"oneOf": [
                                {"$ref": "#/components/schemas/RuntimeCommandRequest"},
                                {"$ref": "#/components/schemas/WritebackDecisionRequest"},
                            ]},
                        }},
                    },
                    "responses": {
                        "200": {
                            "description": "Installation-signed operation origin to retain before intake",
                            "content": {"application/json": {
                                "schema": {"$ref": "#/components/schemas/OperationOrigin"},
                            }},
                        },
                        "default": {
                            "description": "Closed error envelope",
                            "content": {"application/json": {
                                "schema": {"$ref": "#/components/schemas/SidecarError"},
                            }},
                        },
                    },
                }
            },
            "/v1/runtime/state": {
                "post": {
                    "operationId": "readRuntimeState",
                    "security": [{"bearerAuth": []}],
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/SidecarRequest"}
                            }
                        },
                    },
                    "responses": {
                        "200": {
                            "description": "Authorized bounded envelope",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "$ref": "#/components/schemas/HarnessStateEnvelope"
                                    }
                                }
                            },
                        },
                        "default": {
                            "description": "Closed error envelope (no task-derived data)",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/SidecarError"}
                                }
                            },
                        },
                    },
                }
            },
            "/v1/runtime/intake": {
                "post": {
                    "operationId": "submitRuntimeCommand",
                    "security": [{"bearerAuth": []}],
                    "parameters": [{
                        "name": "Memorii-Operation-Origin",
                        "in": "header",
                        "required": True,
                        "description": "Original signed proof, encoded as ASCII JSON. Required for managed intake.",
                        "schema": {"type": "string", "maxLength": 8192},
                    }],
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "$ref": "#/components/schemas/SidecarIntakeRequest"
                                }
                            }
                        },
                    },
                    "responses": {
                        "200": {
                            "description": "Durable idempotent intake record",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "$ref": "#/components/schemas/SpoolRecord"
                                    }
                                }
                            },
                        },
                        "default": {
                            "description": "Closed error envelope (no task-derived data)",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/SidecarError"}
                                }
                            },
                        },
                    },
                }
            },
        },
        "components": {
            "securitySchemes": {
                "bearerAuth": {"type": "http", "scheme": "bearer"}
            },
            "schemas": {
                "SidecarRequest": schema(SidecarRequest),
                "NativeSourceCaptureRequest": schema(NativeSourceCaptureRequest),
                "NativeSourceRecallRequest": schema(NativeSourceRecallRequest),
                "NativeSourceRecall": schema(NativeSourceRecall),
                "NativeMemoryRecallRequest": schema(NativeMemoryRecallRequest),
                "NativeMemoryRecall": schema(NativeMemoryRecall),
                "NativePreferenceReadRequest": schema(NativePreferenceReadRequest),
                "NativePreferenceRecall": schema(NativePreferenceRecall),
                "RuntimeCommandReceipt": schema(RuntimeCommandReceipt),
                "SidecarIntakeRequest": schema(SidecarIntakeRequest),
                "RuntimeCommandRequest": schema(RuntimeCommandRequest),
                "OperationOrigin": schema(OperationOrigin),
                "ConsolidationReadRequest": schema(ConsolidationReadRequest),
                "ConsolidationReadPage": schema(ConsolidationReadPage),
                "WritebackDecisionRequest": schema(WritebackDecisionRequest),
                "WritebackDecisionReceipt": schema(WritebackDecisionReceipt),
                "SpoolRecord": schema(SpoolRecord),
                "HarnessStateEnvelope": schema(HarnessStateEnvelope),
                "SidecarError": schema(SidecarError),
            },
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="memorii-runtime-schema",
        description="Emit the deterministic OpenAPI schema for the runtime sidecar.",
    )
    parser.add_argument("--output", type=str, default="-")
    arguments = parser.parse_args(argv)
    document = build_openapi_document()
    text = json.dumps(document, indent=2, sort_keys=True) + "\n"
    if arguments.output == "-":
        sys.stdout.write(text)
    else:
        with open(arguments.output, "w", encoding="utf-8") as handle:
            handle.write(text)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
