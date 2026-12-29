"""Offline structural and semantic validation for the detailing bootstrap contract."""

import argparse
import json
import math
from collections.abc import Collection
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from jsonschema import Draft202012Validator, FormatChecker

PACKAGE_DIR = Path(__file__).resolve().parents[1] / "docs/bootstrap/maple-street"
SCHEMA_PATH = PACKAGE_DIR / "business.schema.json"
DEFAULT_CONFIG = PACKAGE_DIR / "business.json"

REQUIRED_CAPABILITIES = {
    "read_busy",
    "lookup_appointments",
    "create",
    "reschedule",
    "cancel",
    "reconcile_operation",
}
BOOK_FIELDS = {
    "name",
    "callback_phone",
    "service_id",
    "vehicle_category",
    "condition",
    "selected_start",
}
CONFIRMATION_FIELDS = {
    "service_id",
    "vehicle_category",
    "selected_start_with_timezone",
    "price_cents",
    "service_minutes",
    "drop_off_arrangement",
}
MESSAGE_FIELDS = {"name", "callback_phone", "brief_message"}
REQUIRED_HANDOFFS = {
    "caller_requests_staff",
    "unsupported_vehicle",
    "special_condition",
    "custom_work",
    "discount_request",
    "complaint",
    "guaranteed_result_request",
    "recurring_booking",
    "multiple_vehicles_or_operations",
    "historical_or_in_progress_change",
    "repeated_confusion",
    "verification_failure",
    "calendar_unavailable",
}
PROHIBITED_PROMISES = {
    "guaranteed_stain_or_odor_removal",
    "exact_pickup_time",
    "discount",
    "specific_callback_deadline",
    "mobile_service",
}


@dataclass(frozen=True)
class ValidationIssue:
    path: str
    code: str
    message: str


def _pointer(parts):
    return "".join("/" + str(part).replace("~", "~0").replace("/", "~1") for part in parts)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"Non-finite JSON number is not allowed: {value}")


def _finite_float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("JSON number exceeds the finite numeric range.")
    return number


def load_json(path: Path):
    """Reject ambiguous duplicate keys and Python's nonstandard NaN/Infinity syntax."""
    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=_unique_object,
        parse_constant=_reject_constant,
        parse_float=_finite_float,
    )


@lru_cache(maxsize=1)
def schema_validator():
    schema = load_json(SCHEMA_PATH)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def _normalize(value):
    return " ".join(value.split()).casefold()


def _minutes(value):
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def validate_config(
    config: object, *, available_capabilities: Collection[str] | None = None
) -> list[ValidationIssue]:
    """Return errors without modifying input, querying calendars, or applying defaults.

    available_capabilities is an optional trusted adapter manifest, not evidence of a
    working connection. All semantic checks are skipped if structural validation fails.
    """
    issues = [
        ValidationIssue(_pointer(error.absolute_path), "SCHEMA", error.message)
        for error in schema_validator().iter_errors(config)
    ]
    if issues:
        return sorted(issues, key=lambda issue: (issue.path, issue.code, issue.message))

    def add(path, code, message):
        issues.append(ValidationIssue(path, code, message))

    def require_members(actual, required, path, code):
        missing = required - set(actual)
        if missing:
            add(path, code, "Missing required entries: " + ", ".join(sorted(missing)))

    try:
        ZoneInfo(config["business"]["timezone"])
    except (ZoneInfoNotFoundError, ValueError):
        add(
            "/business/timezone",
            "SEM_TIMEZONE",
            "Timezone must resolve in the IANA timezone database.",
        )

    scheduling = config["scheduling"]
    grid = int(scheduling["start_grid_minutes"])
    if 1440 % grid:
        add(
            "/scheduling/start_grid_minutes",
            "SEM_GRID",
            "Start grid must divide 1440 minutes evenly.",
        )

    # Exceptions replace that date's hours; [] explicitly closes the date.
    schedules = [
        (f"/scheduling/weekly_hours/{day}", hours)
        for day, hours in scheduling["weekly_hours"].items()
    ]
    seen_dates = set()
    for index, exception in enumerate(scheduling["date_exceptions"]):
        path = f"/scheduling/date_exceptions/{index}"
        if exception["date"] in seen_dates:
            add(
                path + "/date", "SEM_EXCEPTION_DATE", "Only one override is allowed per local date."
            )
        seen_dates.add(exception["date"])
        schedules.append((path + "/hours", exception["hours"]))

    valid_windows = {}
    for path, intervals in schedules:
        windows = [(_minutes(start), _minutes(end)) for start, end in intervals]
        previous_end = -1
        invalid = False
        for index, (start, end) in enumerate(windows):
            if start >= end or start < previous_end:
                add(
                    f"{path}/{index}",
                    "SEM_HOURS",
                    "Hours must be same-day, opening before closing, sorted, and non-overlapping.",
                )
                invalid = True
            previous_end = max(previous_end, end)
        # Contiguous intervals form one opening, so a booking may span their boundary.
        merged = []
        if not invalid:
            for start, end in windows:
                if merged and merged[-1][1] == start:
                    merged[-1] = (merged[-1][0], end)
                else:
                    merged.append((start, end))
        valid_windows[path] = merged

    weekly_windows = [
        window
        for path, windows in valid_windows.items()
        if path.startswith("/scheduling/weekly_hours/")
        for window in windows
    ]
    if not weekly_windows:
        add(
            "/scheduling/weekly_hours",
            "SEM_NO_OPEN_HOURS",
            "At least one recurring open interval is required.",
        )

    categories = config["vehicle_categories"]
    aliases = {}
    for category, names in categories.items():
        for index, name in enumerate(names):
            normalized = _normalize(name)
            if normalized in aliases:
                add(
                    f"/vehicle_categories/{category}/{index}",
                    "SEM_ALIAS",
                    "Vehicle aliases must be unique after case and whitespace normalization.",
                )
            aliases[normalized] = category
    for index, name in enumerate(config["eligibility"]["unsupported_vehicles"]):
        if _normalize(name) in aliases:
            add(
                f"/eligibility/unsupported_vehicles/{index}",
                "SEM_ELIGIBILITY",
                "A vehicle alias cannot be both directly supported and unsupported.",
            )
    if (
        config["eligibility"]["allowed_condition"]
        in config["eligibility"]["staff_review_conditions"]
    ):
        add(
            "/eligibility/allowed_condition",
            "SEM_ELIGIBILITY",
            "The routinely allowed condition cannot also require staff review.",
        )

    service_by_id = {}
    service_names = set()
    for index, service in enumerate(config["services"]):
        path = f"/services/{index}"
        if service["id"] in service_by_id:
            add(path + "/id", "SEM_SERVICE_ID", "Service IDs must be unique.")
        service_by_id[service["id"]] = service
        name = _normalize(service["name"])
        if name in service_names:
            add(
                path + "/name",
                "SEM_SERVICE_NAME",
                "Service names must be unambiguous after normalization.",
            )
        service_names.add(name)
        if set(service["variants"]) != set(categories):
            add(
                path + "/variants",
                "SEM_VARIANTS",
                "Variant keys must exactly match the vehicle category IDs.",
            )
        for category, variant in service["variants"].items():
            occupied_minutes = variant["service_minutes"] + scheduling["cleanup_buffer_minutes"]
            if not any(
                ((start + grid - 1) // grid) * grid + occupied_minutes <= end
                for start, end in weekly_windows
            ):
                add(
                    path + f"/variants/{category}/service_minutes",
                    "SEM_UNSCHEDULABLE",
                    "Service plus cleanup must fit at a grid-aligned start in recurring hours.",
                )

    for index, service in enumerate(config["services"]):
        for child_index, child in enumerate(service.get("includes_services", [])):
            if child not in service_by_id:
                add(
                    f"/services/{index}/includes_services/{child_index}",
                    "SEM_SERVICE_REFERENCE",
                    "Included service must name an existing service ID.",
                )

    visited, active = set(), set()

    def visit(service_id):
        if service_id in active:
            add(
                "/services",
                "SEM_SERVICE_CYCLE",
                "Composite service references must not form a cycle.",
            )
            return
        if service_id in visited or service_id not in service_by_id:
            return
        active.add(service_id)
        for child in service_by_id[service_id].get("includes_services", []):
            visit(child)
        active.remove(service_id)
        visited.add(service_id)

    for service_id in service_by_id:
        visit(service_id)

    workflows = config["workflows"]
    for actual, required, path, code in [
        (
            workflows["book"]["required_fields"],
            BOOK_FIELDS,
            "/workflows/book/required_fields",
            "SEM_BOOK_FIELDS",
        ),
        (
            workflows["book"]["confirmation_fields"],
            CONFIRMATION_FIELDS,
            "/workflows/book/confirmation_fields",
            "SEM_CONFIRMATION_FIELDS",
        ),
        (
            workflows["message"]["required_fields"],
            MESSAGE_FIELDS,
            "/workflows/message/required_fields",
            "SEM_MESSAGE_FIELDS",
        ),
        (
            scheduling["required_capabilities"],
            REQUIRED_CAPABILITIES,
            "/scheduling/required_capabilities",
            "SEM_CAPABILITIES",
        ),
        (config["handoff"]["triggers"], REQUIRED_HANDOFFS, "/handoff/triggers", "SEM_HANDOFFS"),
        (
            config["handoff"]["promises_not_authorized"],
            PROHIBITED_PROMISES,
            "/handoff/promises_not_authorized",
            "SEM_PROMISES",
        ),
    ]:
        require_members(actual, required, path, code)

    if available_capabilities is not None:
        require_members(
            available_capabilities,
            set(scheduling["required_capabilities"]),
            "/scheduling/required_capabilities",
            "SEM_ADAPTER_CAPABILITIES",
        )
    return sorted(issues, key=lambda issue: (issue.path, issue.code, issue.message))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path, nargs="?", default=DEFAULT_CONFIG)
    parser.add_argument("--json", action="store_true", help="Emit machine-readable results.")
    parser.add_argument(
        "--capabilities",
        help="Comma-separated trusted adapter capabilities; no live probe is performed.",
    )
    args = parser.parse_args(argv)
    capabilities = (
        None if args.capabilities is None else set(filter(None, args.capabilities.split(",")))
    )
    try:
        issues = validate_config(load_json(args.config), available_capabilities=capabilities)
    except (OSError, ValueError) as error:
        issues = [ValidationIssue("", "INPUT", str(error))]
    if args.json:
        print(
            json.dumps(
                {"valid": not issues, "errors": [asdict(issue) for issue in issues]}, indent=2
            )
        )
    elif issues:
        for issue in issues:
            print(f"{issue.code} {issue.path or '/'}: {issue.message}")
    else:
        print(f"Valid bootstrap configuration: {args.config}")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
