"""Offline bilingual diagnostic examples for UI-03 preparation.

Codes mirror existing LOCAL_SYSTEM_HEALTH_V1 review flags; this module
does not read health reports, probe hardware, infer incidents or control
processes. A future validated adapter is a separate gated integration.
"""
from enum import Enum
from types import MappingProxyType

from dashboard.presentation import Language


class Example(str, Enum):
    CPU_UNAVAILABLE = "CPU_UNAVAILABLE"
    HIGH_CPU_SAMPLE = "HIGH_CPU_SAMPLE"
    MEMORY_UNAVAILABLE = "MEMORY_UNAVAILABLE"
    HIGH_MEMORY_USAGE = "HIGH_MEMORY_USAGE"
    DISK_UNAVAILABLE = "DISK_UNAVAILABLE"
    LOW_DISK_HEADROOM = "LOW_DISK_HEADROOM"
    PID_REQUIRES_REVIEW = "PID_REQUIRES_REVIEW"
    JOURNAL_UNVERIFIED = "JOURNAL_UNVERIFIED"
    JOURNAL_NOT_IN_RESEARCH = "JOURNAL_NOT_IN_RESEARCH"
    ARCHIVE_REJECTIONS = "ARCHIVE_REJECTIONS"
    SESSION_BLOCKED = "SESSION_BLOCKED"
    SLOT_OVERDUE = "SLOT_OVERDUE"
    RECORDED_COVERAGE_GAPS = "RECORDED_COVERAGE_GAPS"
    NO_VALID_OBSERVATION = "NO_VALID_OBSERVATION"
    OBSERVATION_OLDER_THAN_20_MINUTES = "OBSERVATION_OLDER_THAN_20_MINUTES"


# Category, title ES/EN, interpretation ES/EN, safe next review ES/EN.
_COPY = MappingProxyType({
    Example.CPU_UNAVAILABLE: ("resources",
        ("CPU sin medición", "CPU measurement unavailable"),
        ("No existe una medición válida de CPU.", "No valid CPU measurement exists."),
        ("Revisar el informe original; no interpretar como 0 %.", "Review the original report; do not interpret as 0%.")),
    Example.HIGH_CPU_SAMPLE: ("resources",
        ("Uso elevado de CPU", "High CPU sample"),
        ("Una muestra breve supera el umbral del monitor; no demuestra carga sostenida.",
         "A short sample reaches the monitor threshold; it does not establish sustained load."),
        ("Revisar mediciones sostenidas antes de agregar tareas.", "Review sustained measurements before adding tasks.")),
    Example.MEMORY_UNAVAILABLE: ("resources",
        ("RAM sin medición", "Memory measurement unavailable"),
        ("La capacidad disponible no pudo establecerse.", "Available capacity could not be established."),
        ("Revisar mediciones válidas antes de iniciar otra tarea.", "Review valid measurements before starting another task.")),
    Example.HIGH_MEMORY_USAGE: ("resources",
        ("Presión de memoria RAM", "High memory usage"),
        ("El uso observado alcanza el umbral del monitor; no identifica el proceso responsable.",
         "Observed usage reaches the monitor threshold; it does not identify the responsible process."),
        ("Revisar la memoria libre y no iniciar tareas adicionales durante una captura.",
         "Review free memory and avoid adding tasks during a capture.")),
    Example.DISK_UNAVAILABLE: ("resources",
        ("Disco sin medición", "Disk measurement unavailable"),
        ("No se conoce el espacio disponible del volumen observado.", "Free space on the observed volume is unknown."),
        ("Revisar el volumen correcto sin borrar evidencia.", "Review the correct volume without deleting evidence.")),
    Example.LOW_DISK_HEADROOM: ("resources",
        ("Espacio de disco limitado", "Low disk headroom"),
        ("El volumen observado alcanza el límite de capacidad del monitor.", "The observed volume reaches the monitor capacity threshold."),
        ("Preservar originales y revisar capacidad antes de agregar tareas.", "Preserve originals and review capacity before adding tasks.")),
    Example.PID_REQUIRES_REVIEW: ("process",
        ("Proceso sin confirmar", "Process requires review"),
        ("La observación del PID no confirma identidad ni respuesta del colector.",
         "The PID observation does not confirm collector identity or responsiveness."),
        ("Consultar evidencia del proceso; no reiniciar ni terminar automáticamente.", "Review process evidence; do not restart or terminate automatically.")),
    Example.JOURNAL_UNVERIFIED: ("evidence",
        ("Registro sin verificar", "Journal unverified"),
        ("No se pudo verificar el historial; no implica que esté vacío.", "History could not be verified; this does not mean it is empty."),
        ("Preservar el original y revisar una copia autorizada.", "Preserve the original and review an authorized copy.")),
    Example.JOURNAL_NOT_IN_RESEARCH: ("evidence",
        ("Estado distinto de investigación", "Journal not in research"),
        ("El estado observado no coincide con RESEARCH; no determina el modo actual del bróker.",
         "The observed state is not RESEARCH; it does not determine the broker's current mode."),
        ("Consultar el checkpoint y la autorización del operador.", "Review the checkpoint and operator authorization.")),
    Example.ARCHIVE_REJECTIONS: ("evidence",
        ("Observaciones rechazadas", "Archive rejections"),
        ("El historial contiene observaciones que no superaron validación.", "History contains observations that did not pass validation."),
        ("Examinar los motivos; no incorporar registros rechazados.", "Review reasons; do not include rejected records.")),
    Example.SESSION_BLOCKED: ("capture",
        ("Sesión bloqueada", "Session blocked"),
        ("El registro indica un bloqueo de sesión; no demuestra que el proceso haya terminado.",
         "The journal indicates a session block; it does not prove the process has exited."),
        ("Preservar evidencia y solicitar revisión; no eliminar bloqueos ni reintentar.", "Preserve evidence and request review; do not remove locks or retry.")),
    Example.SLOT_OVERDUE: ("capture",
        ("Intervalo de captura vencido", "Capture slot overdue"),
        ("El siguiente intervalo supera la tolerancia del plan observado.", "The next slot exceeds the observed plan's grace period."),
        ("Revisar reloj, plan y registro; no rellenar ni repetir intervalos.", "Review clock, plan and journal; do not backfill or repeat slots.")),
    Example.RECORDED_COVERAGE_GAPS: ("capture",
        ("Brechas de captura", "Capture coverage gaps"),
        ("El historial registra intervalos perdidos o bloqueados.", "History records missed or blocked slots."),
        ("Conservar las brechas explícitas y revisar el informe original.", "Keep gaps explicit and review the original report.")),
    Example.NO_VALID_OBSERVATION: ("evidence",
        ("Sin observación válida", "No valid observation"),
        ("No se encontró una observación válida en el historial examinado.", "No valid observation was found in the examined history."),
        ("Revisar alcance y procedencia; no inferir desconexión de MT5.", "Review scope and provenance; do not infer MT5 disconnection.")),
    Example.OBSERVATION_OLDER_THAN_20_MINUTES: ("evidence",
        ("Observación antigua", "Old observation"),
        ("La última observación válida supera veinte minutos según el monitor.", "The last valid observation exceeds twenty minutes according to the monitor."),
        ("Revisar tiempos y cobertura; no mostrarla como vigente.", "Review timestamps and coverage; do not display it as current.")),
})


def diagnostic_examples():
    """Stable example codes, not actual incident counts."""
    return tuple(Example)


def present_example(example: Example, language: Language = Language.ES):
    if not isinstance(example, Example) or not isinstance(language, Language):
        raise TypeError("Expected typed offline example and language")
    category, title, meaning, review = _COPY[example]
    index = 0 if language is Language.ES else 1
    return {
        "schema_version": 1,
        "scope": "SYNTHETIC_DIAGNOSTIC_EXAMPLE",
        "code": example.value,
        "category": category,
        "language": language.value,
        "title": title[index],
        "interpretation": meaning[index],
        "review_guidance": review[index],
        "notice": ("Ejemplo ilustrativo; no es un incidente detectado."
                   if index == 0 else "Illustrative example; not a detected incident."),
        "actual_incident_confirmed": False,
        "observed_at_utc": None,
        "connection": "UNKNOWN",
        "automatic_recovery_authorized": False,
        "new_order_authorized": False,
        "resource_acquisition_authorized": False,
    }
