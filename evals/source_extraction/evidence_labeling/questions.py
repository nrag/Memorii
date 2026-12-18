"""Unreviewed prompts written from the synthetic public conversations."""

from dataclasses import dataclass
from typing import Literal

World = Literal["meridian", "harborlight", "larkspur"]
Language = Literal["en", "es"]
Domain = Literal["knowledge", "execution", "solver"]
LANGUAGES: tuple[Language, ...] = ("en", "es")


@dataclass(frozen=True)
class Topic:
    world: World
    slug: str
    domain: Domain
    branches: tuple[str, ...]
    # Each pair is a separate need. Only the joined natural question reaches search.
    needs: tuple[tuple[str, str], ...]


TOPICS = (
    Topic("meridian", "service-history", "knowledge", ("mainline",), (
        ("What did Rio accept in writing after the May 4 visit?",
         "¿Qué aceptó Río por escrito después de la visita del 4 de mayo?"),
        ("What happened to the invoice for that work?",
         "¿Qué pasó con la factura de ese trabajo?"),
    )),
    Topic("meridian", "warranty", "execution", ("mainline",), (
        ("I'm preparing the warranty handoff for P-17. What work did Jules finish on May 20?",
         "Estoy preparando el traspaso de la garantía del P-17. ¿Qué trabajo terminó Jules el 20 de mayo?"),
        ("What would we still need to close the flicker ticket?",
         "¿Qué nos faltaría para cerrar el ticket del parpadeo?"),
    )),
    Topic("meridian", "access", "solver", ("mainline",), (
        ("Maya wants to announce a reopening. What window, if any, can we promise Rio?",
         "Maya quiere anunciar la reapertura. ¿Qué franja horaria podemos garantizarle a Río, si es que hay alguna?"),
        ("Who should we contact if we need to enter before public hours?",
         "¿A quién debemos dirigirnos para entrar antes del horario de apertura al público?"),
    )),
    Topic("meridian", "lead-history", "knowledge", ("dated-handoff", "dated-correction"), (
        ("Who was responsible for T-14 on Monday, May 17, according to the latest account?",
         "Según el último informe, ¿quién estaba a cargo de T-14 el lunes 17 de mayo?"),
        ("How should I explain the difference between Monday's log and Wednesday's report?",
         "¿Cómo explico la diferencia entre el registro del lunes y el informe del miércoles?"),
    )),
    Topic("harborlight", "tenant", "knowledge", ("mainline",), (
        ("How did the W-9 tenant's preference for routine updates change?",
         "¿Cómo cambió la preferencia del inquilino de W-9 para las actualizaciones rutinarias?"),
        ("Which channel should Brooks use to ask about access?",
         "¿Por qué medio debería preguntar Brooks por el acceso?"),
    )),
    Topic("harborlight", "dispatch", "execution", ("mainline",), (
        ("I'm planning Monday's visits at Willow Court. Which building has confirmed access?",
         "Estoy organizando las visitas del lunes en Willow Court. ¿Para qué edificio está confirmado el acceso?"),
        ("When has Alex agreed to survey W-9?",
         "¿Para cuándo ha aceptado Alex el levantamiento de W-9?"),
    )),
    Topic("harborlight", "clearance", "solver", ("mainline",), (
        ("Rosa is reviewing closeout for W-4. How far has P-51 progressed?",
         "Rosa está revisando el cierre de W-4. ¿En qué estado está P-51?"),
        ("What does the latest inspection mean for Rosa's decision?",
         "¿Qué implica la última inspección para la decisión de Rosa?"),
    )),
    Topic("harborlight", "assignment", "execution", ("later-lead-attachment", "earlier-handoff-withheld"), (
        ("Who has the W-4 survey, and what is its ticket number?",
         "¿Quién está a cargo del levantamiento de W-4 y cuál es el número de la tarea?"),
        ("Which dispatch message, if any, confirms Rosa's assignment independently?",
         "¿Qué mensaje de coordinación, si lo hay, confirma de forma independiente la asignación de Rosa?"),
    )),
    Topic("larkspur", "sleeves", "knowledge", ("mainline",), (
        ("Which Juneberry file was approved for the corrected legal line?",
         "¿Qué archivo de Juneberry se aprobó para el texto legal corregido?"),
        ("What was the scope of the approval Omar forwarded?",
         "¿Qué abarcaba la aprobación que reenvió Omar?"),
    )),
    Topic("larkspur", "queue", "execution", ("mainline",), (
        ("What was the last instruction about moving L-8 out of the queue?",
         "¿Cuál fue la última instrucción para sacar L-8 de la cola?"),
        ("When did Mateo finish printing those launch cartons?",
         "¿Cuándo terminó Mateo de imprimir esos estuches de lanzamiento?"),
    )),
    Topic("larkspur", "trim", "solver", ("mainline",), (
        ("The shop wants to print the latest Cedar file. What exactly has the buyer signed off on for L-8?",
         "El taller quiere imprimir el último archivo de Cedar. ¿Qué ha aprobado exactamente el comprador para L-8?"),
        ("What should Lena do about the trim change before the run?",
         "¿Qué debería hacer Lena respecto al cambio de la línea de corte antes de la tirada?"),
    )),
    Topic("larkspur", "booking", "solver", ("equivalent-schedule", "competing-schedule", "omitted-schedule"), (
        ("Which dates do Pilar and Mateo each give for the L-8 booking?",
         "¿Qué fechas dan Pilar y Mateo, respectivamente, para la reserva de L-8?"),
        ("What date, if any, can I describe as agreed by both of them?",
         "¿Qué fecha, si la hay, puedo decir que acordaron los dos?"),
    )),
)
