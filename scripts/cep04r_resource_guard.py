"""Offline resource guard for a future R2 supervisor; no process control."""
from scripts import cep04_monitor_adapter as monitor
from scripts import cep04_resource_journal as journal
from scripts.cep04_r2_launch_contract import MAX_SAMPLE_AGE

NS = 10**9


class ResourceStopRequired(ValueError):
    """Latched stop condition; no retry or authority."""


class ResourceGuard:
    """Consume bounded journal snapshots from an explicitly injected reader.

    A snapshot is not independent proof of persistence or source authenticity.
    Any invalid, stale, regressed or unhealthy snapshot permanently stops this
    instance. The caller must separately implement process termination.
    """

    def __init__(self, plan_sha256):
        self.plan_sha256 = journal.pin(plan_sha256)
        self._rows = ()
        self._now = None
        self._stopped = False

    def check(self, raw, now_ns):
        if self._stopped:
            raise ResourceStopRequired("resource stop already latched")
        try:
            journal.integer(now_ns, 1, 2**63 - 1)
            if self._now is not None and now_ns < self._now:
                raise ValueError("clock regression")
            report = journal.inspect_bytes(raw, self.plan_sha256)
            rows = tuple(report["samples"])
            if (not rows or report["uncommitted_tail_bytes"]
                    or report["status"] != "INCOMPLETE_REVIEW_REQUIRED"
                    or len(rows) < len(self._rows)
                    or rows[:len(self._rows)] != self._rows):
                raise ValueError("invalid or regressed monitor snapshot")
            previous = None
            for row in rows:
                stamp = row["utc_ns"]
                if (not monitor._healthy(row) or stamp > now_ns
                        or (previous is not None
                            and stamp - previous > MAX_SAMPLE_AGE * NS)):
                    raise ValueError("resource alert or monitor gap")
                previous = stamp
            if now_ns - rows[-1]["utc_ns"] > MAX_SAMPLE_AGE * NS:
                raise ValueError("stale monitor")
            self._rows = rows
            self._now = now_ns
        except Exception as exc:
            self._stopped = True
            raise ResourceStopRequired("resource review required") from exc
        return {"status": "RESOURCE_SCREEN_ONLY", "sample_count": len(rows),
                "acquisition_authorized": False, "training_authorized": False,
                "new_order_authorized": False}
