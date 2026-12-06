"""Read-only capability inventory and source fingerprints; never import target modules."""
from __future__ import annotations

import hashlib
import platform
import sys
from importlib import metadata
from pathlib import Path

from scripts.agent_capability_contracts import MODULE, topological

MAX_MODULE_BYTES = 2 * 1024 * 1024


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def module_status(root, relative):
    path = root / relative
    if path.is_symlink() or path.parent.is_symlink():
        return {"status": "UNSAFE_PATH", "sha256": None}
    try:
        if not path.is_file():
            return {"status": "MISSING", "sha256": None}
        with path.open("rb") as stream:
            data = stream.read(MAX_MODULE_BYTES + 1)
        if len(data) > MAX_MODULE_BYTES:
            return {"status": "SIZE_LIMIT", "sha256": None}
        return {"status": "PRESENT", "sha256": sha(data)}
    except OSError:
        return {"status": "UNREADABLE", "sha256": None}


def package_version(name):
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def inventory(root, caps, *, lookup=package_version, python_version=None, system=None):
    root = Path(root).resolve(strict=True)
    if not root.is_dir() or (root / "scripts").is_symlink() or not (root / "scripts").is_dir():
        raise ValueError("expected trusted repository scripts directory")
    python_version = python_version if python_version is not None else sys.version_info[:2]
    system = system if system is not None else platform.system()
    supported_python = tuple(python_version) == (3, 12)
    known = {p for cap in caps.values() for p in cap["modules"]}
    discovered = {p.relative_to(root).as_posix() for p in (root / "scripts").glob("agent_*.py")
                  if MODULE.fullmatch(p.relative_to(root).as_posix())}
    packages = {}
    for name in sorted({p for cap in caps.values() for p in cap["packages"]}):
        try:
            version = lookup(name)
            packages[name] = {"status": "PRESENT" if version else "MISSING", "version": version}
        except (ValueError, OSError):
            packages[name] = {"status": "UNVERIFIED", "version": None}
    rows = {}
    for key in topological(caps, caps):
        cap = caps[key]
        sources = {p: module_status(root, p) for p in sorted(cap["modules"])}
        flags = ["SOURCE:" + p + ":" + v["status"] for p, v in sources.items() if v["status"] != "PRESENT"]
        flags += ["PACKAGE:" + p + ":" + packages[p]["status"] for p in cap["packages"]
                  if packages[p]["status"] != "PRESENT"]
        if not supported_python:
            flags.append("PYTHON_3_12_REQUIRED")
        if "MetaTrader5" in cap["packages"] and system != "Windows":
            flags.append("WINDOWS_REQUIRED")
        flags += ["PREREQUISITE:" + p for p in cap["requires"] if not rows[p]["inventory_ready"]]
        rows[key] = {"id": key, "version": cap["version"], "mode": cap["mode"],
                     "maturity": cap["maturity"], "description": cap["description"],
                     "requires": cap["requires"], "inputs": cap["inputs"],
                     "limitations": cap["limitations"], "validation": cap["validation"],
                     "modules": sources, "packages": {p: packages[p] for p in cap["packages"]},
                     "flags": sorted(flags), "inventory_ready": not flags}
    return {"python_major_minor": list(python_version), "platform": system,
            "registered_module_count": len(known), "discovered_module_count": len(discovered),
            "uncatalogued_modules": sorted(discovered - known),
            "missing_registered_modules": sorted(known - discovered),
            "package_compatibility_verified": False,
            "inventory_scope": "SOURCE_AND_DIRECT_DECLARED_PACKAGE_METADATA_ONLY",
            "capabilities": rows}
