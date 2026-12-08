"""Deterministic, synthetic workload for the UI-02 toolkit comparison."""
from hashlib import sha256
import json

VIEWS = (
    "Resumen", "Cuentas y bróker", "Mercado", "Decisiones",
    "Operaciones", "Riesgo", "Cartera", "Rendimiento",
    "Memoria y datos", "Aprendizaje", "Sistema", "Administración",
)


def frame(index):
    if type(index) is not int or index not in (0, 1):
        raise ValueError("Expected fixture index 0 or 1")
    return {
        "scope": "SYNTHETIC",
        "permissions": {"demo_orders": False, "real_orders": False},
        "rows": [{"id": f"F-{i:03}", "value": (i * 17 + index * 3) % 101} for i in range(100)],
        "points": [(i * 13 + (i // 50) * 7 + index * 3) % 101 for i in range(1000)],
    }


def payload():
    return {"schema_version": 1, "views": list(VIEWS), "frames": [frame(0), frame(1)]}


def serialized():
    return json.dumps(payload(), ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def digest():
    return sha256(serialized().encode("ascii")).hexdigest()
