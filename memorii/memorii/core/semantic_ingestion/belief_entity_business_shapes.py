"""Closed, language-neutral shapes for attributed business statements."""

from __future__ import annotations

from typing import Literal, NamedTuple

BusinessFamily = Literal["identity", "site", "measure", "policy", "request", "event"]
BusinessModality = Literal["reported", "conditional", "requested", "questioned", "denied"]
BusinessKind = Literal[
    "site_operation", "single_site_operation", "territory", "supply", "loan_asset", "loading_lead", "signing_role",
    "accounts", "ranking", "delivery_rate", "separate_returns", "inventory", "supplier_subsets",
    "catalogue", "excluded_products", "workshop", "tag_request", "board_practice", "floor_report",
    "inspection_practice", "report_recipient", "loan_terms", "loan_permission", "payment", "deposit",
    "reserved_route", "visit_route", "text_request", "routing_default", "booking_route", "change_request",
    "clearance_question", "route_change", "notification_intent", "departure", "driver_route", "unload",
    "signature", "replacement", "walkaround", "parked_bay", "serial_unverified", "floor_bay",
    "inspection_bay", "intake_change", "correction",
    "loading_assignment", "site_operator", "service_area", "rental_count", "repair_routing", "gate_request", "recorded_unload",
]
BusinessRoleName = Literal[
    "operator", "product", "site", "other_site", "region", "vendor", "other_product", "asset", "person", "role",
    "action", "window", "quantity", "population", "account", "cue", "usual", "unit", "planned",
    "weeks", "annual", "object", "location", "other_quantity", "other_location", "owner", "products", "condition",
    "recipient", "observation", "clock", "limitation", "basis", "days", "trigger", "percent", "route", "day",
    "previous_clock", "destination", "signer", "performer", "field", "card", "booking", "revision",
]


class BusinessShape(NamedTuple):
    family: BusinessFamily
    roles: tuple[BusinessRoleName, ...]
    modality: BusinessModality = "reported"


BUSINESS_SHAPES: dict[BusinessKind, BusinessShape] = {
    "loading_assignment": BusinessShape("identity", ("person", "site")),
    "site_operator": BusinessShape("site", ("operator", "site")),
    "service_area": BusinessShape("site", ("operator", "region")),
    "rental_count": BusinessShape("measure", ("site", "quantity", "unit")),
    "repair_routing": BusinessShape("policy", ("site", "destination"), "conditional"),
    "gate_request": BusinessShape("request", ("account", "route"), "requested"),
    "recorded_unload": BusinessShape("event", ("asset", "site", "day")),
    "site_operation": BusinessShape("site", ("operator", "product", "site", "other_site")),
    "single_site_operation": BusinessShape("site", ("operator", "product", "site")),
    "territory": BusinessShape("site", ("operator", "region")),
    "supply": BusinessShape("site", ("vendor", "product", "other_product")),
    "loan_asset": BusinessShape("site", ("vendor", "asset", "product", "site")),
    "loading_lead": BusinessShape("identity", ("person", "site", "role")),
    "signing_role": BusinessShape("identity", ("action", "site")),
    "accounts": BusinessShape("measure", ("window", "quantity", "population")),
    "ranking": BusinessShape("measure", ("account", "cue")),
    "delivery_rate": BusinessShape("measure", ("usual", "unit", "planned", "weeks", "annual", "window")),
    "separate_returns": BusinessShape("measure", ("object", "action")),
    "inventory": BusinessShape("measure", ("quantity", "site")),
    "supplier_subsets": BusinessShape("measure", ("quantity", "location", "other_quantity", "other_location", "owner")),
    "catalogue": BusinessShape("measure", ("products",)),
    "excluded_products": BusinessShape("measure", ("products",)),
    "workshop": BusinessShape("policy", ("condition", "site"), "conditional"),
    "tag_request": BusinessShape("policy", ("condition", "object"), "conditional"),
    "board_practice": BusinessShape("policy", ("condition", "action"), "conditional"),
    "floor_report": BusinessShape("policy", ("condition", "recipient", "location", "object", "observation"), "conditional"),
    "inspection_practice": BusinessShape("policy", ("observation", "clock", "limitation"), "conditional"),
    "report_recipient": BusinessShape("policy", ("recipient", "object", "condition"), "conditional"),
    "loan_terms": BusinessShape("policy", ("owner", "product", "basis", "days", "trigger"), "conditional"),
    "loan_permission": BusinessShape("policy", ("product", "recipient", "condition"), "conditional"),
    "payment": BusinessShape("policy", ("recipient", "trigger", "condition"), "conditional"),
    "deposit": BusinessShape("policy", ("percent", "product"), "conditional"),
    "reserved_route": BusinessShape("policy", ("route", "product"), "conditional"),
    "visit_route": BusinessShape("request", ("day", "asset", "route"), "requested"),
    "text_request": BusinessShape("request", ("recipient", "condition"), "requested"),
    "routing_default": BusinessShape("request", ("route", "action", "window"), "requested"),
    "booking_route": BusinessShape("request", ("route", "recipient", "condition"), "requested"),
    "change_request": BusinessShape("request", ("product", "clock", "previous_clock"), "requested"),
    "clearance_question": BusinessShape("request", ("action", "object"), "questioned"),
    "route_change": BusinessShape("event", ("day", "asset", "destination", "route")),
    "notification_intent": BusinessShape("event", ("recipient", "trigger"), "conditional"),
    "departure": BusinessShape("event", ("asset", "site")),
    "driver_route": BusinessShape("event", ("route",)),
    "unload": BusinessShape("event", ("asset", "destination")),
    "signature": BusinessShape("event", ("signer", "object", "clock")),
    "replacement": BusinessShape("event", ("performer", "object", "day", "field", "card")),
    "walkaround": BusinessShape("event", ("asset", "action", "object")),
    "parked_bay": BusinessShape("event", ("location",)),
    "serial_unverified": BusinessShape("event", ("object",), "denied"),
    "floor_bay": BusinessShape("event", ("asset", "location")),
    "inspection_bay": BusinessShape("event", ("asset", "location", "clock")),
    "intake_change": BusinessShape("event", ("day", "object", "window")),
    "correction": BusinessShape("event", ("booking", "revision", "asset", "day", "previous_clock", "clock")),
}


def numeric_role(kind: BusinessKind, role: BusinessRoleName) -> bool:
    return role in {"percent", "quantity", "other_quantity", "usual", "planned", "weeks", "annual", "days", "revision"} or (
        role == "location" and kind in {"parked_bay", "floor_bay", "inspection_bay"}
    )
