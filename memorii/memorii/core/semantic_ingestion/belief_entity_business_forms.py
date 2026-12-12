"""Finite clause grammars, with every variable operand bound at its own offset."""

from __future__ import annotations

import re
from dataclasses import dataclass

from memorii.core.semantic_ingestion.belief_entity_business_shapes import BUSINESS_SHAPES, BusinessKind

# Labels can nominate a role, but never distinguish an entity. Keep noun
# phrases bounded and exclude clause operators from variable product lists.
_NAME = r"[A-ZÀ-ÖØ-Þ][\w-]{0,39}(?: [A-ZÀ-ÖØ-Þ][\w-]{0,39}){0,5}"
_KEY = r"[A-Z][A-Z0-9]{0,15}(?:-[A-Z0-9]{1,16}){1,4}"
_COUNT = r"(?:0|[1-9][0-9]{0,8})"
_POSITIVE = r"[1-9][0-9]{0,8}"
_TIME = r"(?:[01]?[0-9]|2[0-3]):[0-5][0-9]"
_CLOCK = r"(?:[1-9]|1[0-2])(?::[0-5][0-9])? [ap]\.m\."
_GATE = r"(?:north|south|east|west|main|side|rear|front|loading) gate"
_NOUN = r"(?!(?:not|no|never|except|excluding|and|or|nor|only|but|if|without|unless|may|might|is|are|was|were|y|o|ni|sin|pero|excepto)\b)[a-zà-öø-ÿ][\w-]{0,31}"
_PRODUCT = rf"{_NOUN}(?: {_NOUN}){{0,4}}"
_SITE = r"(?:shop|depot|branch|warehouse|yard)"
_RENTAL = rf"(?P<operator>We|{_NAME}) (?:rent|lease|offer) (?P<product>{_PRODUCT}) from (?:the )?(?P<site>{_NAME}) {_SITE}"
_LIST = rf"{_PRODUCT}(?:, {_PRODUCT}){{0,8}},? and {_PRODUCT}"
_NUMBER_WORDS = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty",
)
NUMERALS = {word: value for value, word in enumerate(_NUMBER_WORDS)}
SPANISH_NUMERALS = {word: value for value, word in enumerate((
    "cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once", "doce",
))}
ACCOUNT_NAME = re.compile(_NAME)
_AMOUNT = rf"(?:{_COUNT}|(?i:{'|'.join(_NUMBER_WORDS)}))"


@dataclass(frozen=True)
class BusinessForm:
    kind: BusinessKind
    pattern: re.Pattern[str]
    paired: bool


def _form(kind: BusinessKind, pattern: str, *, paired: bool = False) -> BusinessForm:
    compiled = re.compile(pattern + r"(?=\s|\Z)")
    roles = BUSINESS_SHAPES[kind].roles
    names = (*roles, *(f"next_{role}" for role in roles)) if paired else roles
    if kind == "ranking":
        names = ("accounts", "size", "cue")
    if tuple(compiled.groupindex) != names:
        raise ValueError(f"unbound or out-of-order business form operands for {kind}")
    return BusinessForm(kind, compiled, paired)


def _pair(kind: BusinessKind, prefix: str, member: str, separator: str, *, suffix: str = r"\.") -> tuple[BusinessForm, ...]:
    # Sibling roles are never inherited across the conjunction.
    return (
        _form(kind, prefix + member + suffix),
        _form(kind, prefix + member + separator + member.replace("(?P<", "(?P<next_") + suffix, paired=True),
    )


ENGLISH = (
    _form("loading_assignment", rf"Worker (?P<person>{_KEY}) leads loading at site (?P<site>{_KEY})\."),
    _form("site_operator", rf"Organization (?P<operator>{_KEY}) operates site (?P<site>{_KEY})\."),
    _form("service_area", rf"Organization (?P<operator>{_KEY}) serves region (?P<region>{_KEY})\."),
    _form("rental_count", rf"Site (?P<site>{_KEY}) has (?P<quantity>{_COUNT}) (?P<unit>rental units)\."),
    _form("repair_routing", rf"Site (?P<site>{_KEY}) routes repairs to workshop (?P<destination>{_KEY})\."),
    _form("gate_request", rf"Customer (?P<account>{_KEY}) requests gate (?P<route>{_KEY}) for deliveries\."),
    _form("recorded_unload", rf"Equipment (?P<asset>{_KEY}) was unloaded at site (?P<site>{_KEY}) on (?P<day>[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}})\."),
    _form("single_site_operation", _RENTAL + r"\."),
    _form("site_operation", _RENTAL + rf" and (?:the )?(?:smaller |larger )?(?P<other_site>{_NAME}) {_SITE}\."),
    _form("territory", rf"(?P<operator>Both|Both sites|Both depots) (?:cover|serve) (?:the )?(?P<region>{_NAME}(?: in {_NAME})?)\."),
    _form("workshop", rf"(?:Bring|Return|Send) (?:any|each) (?:machine|unit) that (?P<condition>needs workshop (?:work|repairs)) (?:back )?to (?P<site>{_NAME})\."),
    _form("loading_lead", rf"(?:I'm|I am) (?P<person>{_NAME}), the (?P<site>{_NAME}) (?P<role>loading (?:lead|supervisor))\."),
    _form("signing_role", rf"I (?P<action>sign outbound releases?) on the (?P<site>{_NAME}) job cards\."),
    _form("tag_request", r"For a (?P<condition>load request), (?:please )?(?:give|send) me the (?P<object>tag on the actual machine)\."),
    _form("board_practice", r"(?:If|When) I (?P<condition>accept (?:the|a) load (?:on the|by) radio), (?:I'll|I will|I) "
          rf"(?P<action>(?:put|record|log) (?:that|it) (?:in|on) the board)(?: so (?:{_NOUN} ){{1,6}}{_NOUN})?\."),
    _form("floor_report", rf"If I (?P<condition>(?:spot|see|notice) a problem on the floor), (?:I'll|I will|I) send (?P<recipient>{_NAME}) "
          r"the (?P<location>bay), the (?P<object>(?:asset )?tag),? and (?P<observation>what I (?:actually )?saw)\."),
    _form("inspection_practice", r"(?:I'll|I will|I) (?:write|record) (?P<observation>what I checked) and (?P<clock>when), "
          r"(?:plus|including) (?P<limitation>anything I (?:couldn't|could not) reproduce)\."),
    _form("report_recipient", rf"(?P<recipient>{_NAME}) can use (?P<object>my report) when (?:he|she|they) (?P<condition>reviews? release)\."),
    _form("loan_terms", rf"(?P<owner>We|{_NAME}) (?:still )?own the "
          rf"(?P<product>loan {_PRODUCT}|{_PRODUCT} on loan to {_NAME}) and bill for the "
          rf"(?P<basis>days you use them), (?P<days>{_POSITIVE}) days from (?:our|the) (?P<trigger>monthly statement)\."),
    _form("loan_permission", r"You (?:can|may) rent (?P<product>them|the loan machines) to (?P<recipient>approved customers) "
          r"(?:once|after) (?P<condition>your depot clears them)\."),
    _form("payment", r"Pay (?P<recipient>routine suppliers) when (?P<trigger>their (?:own )?invoice or statement comes due), "
          r"(?P<condition>even if the customer (?:hasn't|has not) paid yet|regardless of customer payment)\."),
    _form("deposit", rf"(?:Use|Require|Take) a (?P<percent>{_COUNT})% deposit for (?P<product>special-order {_PRODUCT})\."),
    *_pair("supply", "", rf"(?P<vendor>{_NAME}) (?:handles|supplies|provides) (?P<product>{_PRODUCT}) and (?P<other_product>{_PRODUCT})", r",? and "),
    _form("accounts", rf"(?P<window>{_NAME}) (?:planning numbers|totals|figures): (?P<quantity>{_COUNT}) (?P<population>active customer accounts)\."),
    _form("ranking", rf"(?P<accounts>{_NAME}(?:, {_NAME}){{0,10}},? and {_NAME}) are (?:our|the) (?P<size>{_AMOUNT}) "
          r"(?:biggest|largest|top) accounts (?P<cue>in that order|in descending order)\."),
    _form("delivery_rate", rf"We (?:usually|typically) run about (?P<usual>{_COUNT}) (?P<unit>delivery stops) (?:a|per) week and plan for "
          rf"(?P<planned>{_COUNT}) during the (?P<weeks>{_POSITIVE}) busiest weeks, about (?P<annual>{_COUNT}) (?:a|per) week (?P<window>over the year)\."),
    _form("separate_returns", r"(?P<object>Returns) are on a (?P<action>separate run list)\."),
    *_pair("inventory", r"(?:Physical rental fleet count|Rental fleet count|Rental inventory) is ",
           rf"(?P<quantity>{_COUNT}) (?:in|at) (?P<site>{_NAME})", r",? and "),
    _form("supplier_subsets", rf"(?P<quantity>{_AMOUNT}) (?P<location>here|there) and (?P<other_quantity>{_AMOUNT}) "
          rf"(?P<other_location>here|there) belong to (?P<owner>suppliers)(?:, so (?:don't|do not) include those in our owned fleet)?\."),
    _form("catalogue", rf"The (?:count|fleet|inventory) includes (?P<products>{_LIST})\."),
    _form("excluded_products", rf"(?P<products>[A-Z][a-z-]{{1,31}} (?:{_PRODUCT} )?and {_PRODUCT}) are counted separately\."),
    _form("visit_route", rf"For (?P<day>today|tomorrow)'s (?P<asset>{_KEY}) delivery, (?:please )?use the (?P<route>{_GATE})(?: (?:off|near|beside) (?:the )?{_PRODUCT})?\."),
    _form("reserved_route", rf"The (?P<route>{_GATE}) is for (?P<product>{_PRODUCT})\."),
    _form("text_request", r"(?:Could|Can|Would) you text (?P<recipient>me) when (?P<condition>the truck is (?:actually )?on its way)\?"),
    _form("route_change", rf"(?:I've|I have|I) (?:corrected|updated) (?P<day>today|tomorrow)'s (?P<asset>{_KEY}) route on the board to "
          rf"(?P<destination>{_NAME})'s (?P<route>{_GATE})\."),
    _form("notification_intent", rf"(?:I'll|I will) text (?P<recipient>{_NAME}) (?P<trigger>then|when the truck leaves)\."),
    _form("departure", rf"(?P<asset>{_KEY}) (?:just )?(?:left|departed from) (?P<site>{_NAME})\."),
    _form("driver_route", rf"The driver has the (?P<route>{_GATE})(?: and should be there around {_AMOUNT})?\."),
    _form("unload", rf"(?P<asset>{_KEY}) (?:is|was|has been) unloaded at (?P<destination>{_NAME})\."),
    _form("signature", rf"(?P<signer>{_NAME}) signed the (?P<object>delivery (?:ticket|receipt)) at (?P<clock>{_TIME})\."),
    _form("routing_default", rf"(?:Please keep|Keep) the (?P<route>{_GATE}) and a (?P<action>dispatch text) as our defaults for the "
          r"(?P<window>rest of (?:harvest|the season))\."),
    _form("loan_asset", rf"(?P<vendor>{_NAME})'s (?P<asset>{_KEY}) is the (?P<product>(?:{_POSITIVE}-ton )?{_PRODUCT}) "
          rf"on loan at (?:your|the) (?P<site>{_NAME}) (?:depot|shop|branch)\."),
    _form("replacement", rf"Our (?P<performer>service tech(?:nician)?) (?:fitted|installed) a (?P<object>replacement {_PRODUCT}) "
          rf"(?P<day>today|yesterday) and (?:put|recorded|entered) the (?P<field>(?:required |fitted |replacement )?serial(?: number)?) on (?:job|service) card (?P<card>{_KEY})\."),
    _form("booking_route", rf"Use (?:their|the) (?P<route>{_GATE}) and text (?P<recipient>{_NAME}) when (?P<condition>the truck leaves)\."),
    _form("walkaround", rf"(?:I'm done with|I finished|I completed) (?P<asset>{_KEY})'s (?P<action>loading walkaround) and verified the (?P<object>(?:asset )?tag)\."),
    _form("parked_bay", rf"(?:It's|It is) parked in bay (?P<location>{_POSITIVE})\."),
    _form("serial_unverified", r"I (?:didn't|did not) verify the (?P<object>guard-latch serial|latch serial)\."),
    _form("floor_bay", rf"(?:There's|There is|I found|I saw) an? {_PRODUCT} (?:under|beneath|beside|near) (?P<asset>{_KEY})(?:'s {_PRODUCT})? in bay (?P<location>{_POSITIVE})\."),
    _form("inspection_bay", rf"I (?:checked|examined|inspected) the {_PRODUCT}(?: and {_PRODUCT})? on (?P<asset>{_KEY}) "
          rf"in bay (?P<location>{_POSITIVE})\. (?:They|The {_PRODUCT}) were (?:dry|wet|clean|intact) (?:when I looked at|at) (?P<clock>{_TIME})\."),
    _form("inspection_bay", rf"I (?:checked|examined|inspected) (?P<asset>{_KEY}) in bay (?P<location>{_POSITIVE}) at (?P<clock>{_TIME})\."),
    _form("intake_change", r"We (?:moved|shifted) (?P<day>Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)'s "
          rf"(?P<object>{_PRODUCT} intake) to the (?P<window>afternoon|morning|evening)\."),
    _form("change_request", rf"(?:Can|Could) you bring the (?P<product>{_PRODUCT}) at (?P<clock>{_CLOCK}) instead of (?P<previous_clock>{_CLOCK}|[1-9]|1[0-2])\?"),
    _form("clearance_question", r"Please tell me whether (?:you've|you have) (?P<action>cleared) the (?P<object>machine|unit)(?:, too)?\."),
    _form("correction", rf"(?P<booking>{_KEY}) revision (?P<revision>{_POSITIVE}) changes the (?P<asset>{_KEY}) booking on "
          rf"(?P<day>[A-Z][a-z]{{2,8}} [A-Z][a-z]{{2,8}} (?:[1-9]|[12][0-9]|3[01])) from (?P<previous_clock>{_CLOCK}) to (?P<clock>{_CLOCK})"),
)

SPANISH = (
    _form("loading_assignment", rf"El empleado (?P<person>{_KEY}) dirige la carga en la sede (?P<site>{_KEY})\."),
    _form("site_operator", rf"La empresa (?P<operator>{_KEY}) opera la sede (?P<site>{_KEY})\."),
    _form("service_area", rf"La empresa (?P<operator>{_KEY}) atiende la región (?P<region>{_KEY})\."),
    _form("rental_count", rf"La sede (?P<site>{_KEY}) tiene (?P<quantity>{_COUNT}) (?P<unit>unidades de alquiler)\."),
    _form("repair_routing", rf"La sede (?P<site>{_KEY}) deriva las reparaciones al taller (?P<destination>{_KEY})\."),
    _form("gate_request", rf"El cliente (?P<account>{_KEY}) solicita la puerta (?P<route>{_KEY}) para las entregas\."),
    _form("recorded_unload", rf"El equipo (?P<asset>{_KEY}) se descargó en la sede (?P<site>{_KEY}) el (?P<day>[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}})\."),
    _form("single_site_operation", rf"(?P<operator>Nosotros) alquilamos (?P<product>{_PRODUCT}) desde el (?:taller|almacén) de (?P<site>{_NAME})\."),
    _form("site_operation", rf"(?P<operator>Nosotros) alquilamos (?P<product>{_PRODUCT}) desde el taller de (?P<site>{_NAME}) y el almacén de (?P<other_site>{_NAME})\."),
    _form("territory", rf"(?P<operator>Ambos|Ambos centros) (?:cubren|atienden) (?:el |la )?(?P<region>{_NAME}(?: en {_NAME})?)\."),
    _form("loading_lead", rf"Soy (?P<person>{_NAME}), (?:el|la) responsable de (?P<site>{_NAME}) para (?P<role>carga)\."),
    *_pair("supply", "", rf"(?P<vendor>{_NAME}) (?:suministra|provee) (?P<product>{_PRODUCT}) y (?P<other_product>{_PRODUCT})", r",? y "),
    _form("accounts", rf"(?P<window>{_NAME}), cifras de planificación: (?P<quantity>{_COUNT}) (?P<population>cuentas de clientes activas)\."),
    _form("ranking", rf"(?P<accounts>{_NAME}(?:, {_NAME}){{0,10}} y {_NAME}) son nuestras (?P<size>{_COUNT}|{'|'.join(SPANISH_NUMERALS)}) "
          r"cuentas (?:más grandes|principales) (?P<cue>en ese orden|en orden descendente)\."),
    *_pair("inventory", r"El (?:inventario de alquiler|recuento de la flota de alquiler) es de ",
           rf"(?P<quantity>{_COUNT}) en (?P<site>{_NAME})", " y "),
    _form("deposit", rf"(?:Usa|Exige|Cobra) un depósito del (?P<percent>{_COUNT})% para (?P<product>{_PRODUCT} de pedido especial)\."),
    _form("workshop", rf"(?:Lleva|Envía) toda máquina que (?P<condition>necesite reparación) a (?P<site>{_NAME})\."),
    _form("text_request", r"¿Puedes enviar(?P<recipient>me) un mensaje cuando (?P<condition>salga el camión)\?"),
    _form("departure", rf"(?P<asset>{_KEY}) (?:salió|acaba de salir) de (?P<site>{_NAME})\."),
    _form("unload", rf"(?P<asset>{_KEY}) fue descargad[oa] en (?P<destination>{_NAME})\."),
    _form("signature", rf"(?P<signer>{_NAME}) firmó el (?P<object>comprobante de entrega) a las (?P<clock>{_TIME})\."),
)
