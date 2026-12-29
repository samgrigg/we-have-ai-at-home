"""Replaceable scheduling boundary and a serialized in-memory implementation."""

from copy import deepcopy
from datetime import datetime
from threading import RLock
from typing import Protocol


class CalendarConflict(Exception):
    """A stale revision, unavailable resource, or mismatched operation."""


class CalendarUnavailable(Exception):
    """The backend cannot definitively complete a request."""


class CalendarPort(Protocol):
    capabilities: set[str]

    def available(self, start: str, end: str, exclude_id: str | None = None) -> bool: ...
    def lookup(self, customer_id: str) -> list[dict]: ...
    def create(self, proposal: dict, operation_id: str) -> dict: ...
    def reschedule(
        self, booking_id: str, proposal: dict, revision: int, operation_id: str
    ) -> dict: ...
    def cancel(self, booking_id: str, revision: int, operation_id: str) -> dict: ...
    def reconcile(self, operation_id: str) -> dict | None: ...


def overlaps(start, end, other_start, other_end):
    return datetime.fromisoformat(start) < datetime.fromisoformat(other_end) and (
        datetime.fromisoformat(other_start) < datetime.fromisoformat(end)
    )


class FakeCalendar:
    capabilities = {
        "read_busy",
        "lookup_appointments",
        "create",
        "reschedule",
        "cancel",
        "reconcile_operation",
    }

    def __init__(self, fixtures):
        customers = {customer["id"]: customer for customer in fixtures["customers"]}
        self._appointments = {
            item["id"]: deepcopy(item)
            | {
                "name": customers[item["customer_id"]]["name"],
                "phone": customers[item["customer_id"]]["phone"],
            }
            for item in fixtures["appointments"]
        }
        self._blocks = deepcopy(fixtures["shop_blocks"])
        self._receipts = {}
        self._lock = RLock()
        self.effects = []
        self.attempts = []

    @property
    def appointments(self):
        with self._lock:
            return deepcopy(self._appointments)

    def add_block(self, start, end):
        with self._lock:
            self._blocks.append({"start": start, "end": end})

    def available(self, start, end, exclude_id=None):
        with self._lock:
            if datetime.fromisoformat(start) >= datetime.fromisoformat(end):
                return False
            for item in self._appointments.values():
                if (
                    item["status"] == "confirmed"
                    and item["id"] != exclude_id
                    and overlaps(start, end, item["start"], item["occupied_until"])
                ):
                    return False
            return not any(overlaps(start, end, b["start"], b["end"]) for b in self._blocks)

    def lookup(self, customer_id):
        with self._lock:
            return deepcopy(
                [
                    item
                    for item in self._appointments.values()
                    if item["customer_id"] == customer_id and item["status"] == "confirmed"
                ]
            )

    def _replay(self, operation_id, request):
        if operation_id in self._receipts:
            receipt = self._receipts[operation_id]
            if receipt["request"] != request:
                raise CalendarConflict("Operation ID was already used for different input.")
            return deepcopy(receipt["record"])
        return None

    def _record(self, operation_id, request, before, after):
        self._receipts[operation_id] = {"request": deepcopy(request), "record": deepcopy(after)}
        self.effects.append(
            {
                "action": request[0],
                "operation_id": operation_id,
                "before": deepcopy(before),
                "after": deepcopy(after),
            }
        )
        return deepcopy(after)

    def create(self, proposal, operation_id):
        with self._lock:
            request = ["create", proposal]
            self.attempts.append({"action": "create", "operation_id": operation_id})
            replay = self._replay(operation_id, request)
            if replay is not None:
                return replay
            if not self.available(proposal["start"], proposal["occupied_until"]):
                raise CalendarConflict("Slot is no longer available.")
            record = deepcopy(proposal) | {
                "id": f"NEW-{len(self._appointments) + 1:04d}",
                "revision": 1,
                "status": "confirmed",
            }
            self._appointments[record["id"]] = record
            return self._record(operation_id, request, None, record)

    def _existing(self, booking_id, revision):
        existing = self._appointments.get(booking_id)
        if (
            existing is None
            or existing["status"] != "confirmed"
            or existing["revision"] != revision
        ):
            raise CalendarConflict("Appointment changed; review it again.")
        return existing

    def reschedule(self, booking_id, proposal, revision, operation_id):
        with self._lock:
            request = ["reschedule", booking_id, proposal, revision]
            self.attempts.append({"action": "reschedule", "operation_id": operation_id})
            replay = self._replay(operation_id, request)
            if replay is not None:
                return replay
            existing = self._existing(booking_id, revision)
            if proposal["customer_id"] != existing["customer_id"]:
                raise CalendarConflict("Cannot change an appointment's owner.")
            if not self.available(proposal["start"], proposal["occupied_until"], booking_id):
                raise CalendarConflict("Replacement is unavailable; original remains.")
            before = deepcopy(existing)
            record = deepcopy(proposal) | {
                "id": booking_id,
                "revision": revision + 1,
                "status": "confirmed",
            }
            self._appointments[booking_id] = record
            return self._record(operation_id, request, before, record)

    def cancel(self, booking_id, revision, operation_id):
        with self._lock:
            request = ["cancel", booking_id, revision]
            self.attempts.append({"action": "cancel", "operation_id": operation_id})
            replay = self._replay(operation_id, request)
            if replay is not None:
                return replay
            existing = self._existing(booking_id, revision)
            before = deepcopy(existing)
            record = deepcopy(existing) | {"status": "cancelled", "revision": revision + 1}
            self._appointments[booking_id] = record
            return self._record(operation_id, request, before, record)

    def reconcile(self, operation_id):
        with self._lock:
            self.attempts.append({"action": "reconcile", "operation_id": operation_id})
            receipt = self._receipts.get(operation_id)
            return deepcopy(receipt["record"]) if receipt else None
