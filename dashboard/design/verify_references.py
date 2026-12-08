"""Read-only comparison of local design references; not a deployment gate."""
import argparse
import hashlib
import json
from pathlib import Path

MANIFEST = Path(__file__).with_name("reference_manifest.json")


def digest_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def verify(directory, artifacts):
    """Compare known filenames only; never infer approval or load HTML."""
    root = Path(directory)
    results = []
    for item in artifacts:
        name = item["name"]
        if Path(name).name != name or name in (".", "..") or "/" in name or chr(92) in name:
            raise ValueError("Invalid reference filename")
        path = root / name
        observed = None
        try:
            if path.is_symlink():
                status = "SYMLINK_REJECTED"
            elif not path.is_file():
                status = "MISSING"
            else:
                observed = digest_file(path)
                status = "MATCH" if observed == item["sha256"] else "MISMATCH"
        except OSError:
            status = "UNREADABLE"
        results.append({"name": name, "status": status, "observed_sha256": observed})
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory containing the four original local references")
    args = parser.parse_args(argv)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    results = verify(args.directory, manifest["artifacts"])
    print(json.dumps({"scope": "REFERENCE_BYTES_ONLY", "approval": "NOT_EVALUATED",
                      "ui_03_authorized": False, "results": results}, indent=2))
    return 0 if results and all(row["status"] == "MATCH" for row in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
