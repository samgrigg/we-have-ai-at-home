# Bootstrap configuration contract v0.1.0

`business.schema.json` is the JSON Schema Draft 2020-12 contract for `business.json`.
`scripts/validate_bootstrap.py` applies the schema and the semantic rules below, offline.
It changes no configuration, calls no models, and reads no live calendar.

This contract supports the current fixed-location, one-bay, one-vehicle-per-call experiment.
It is not a general conversation-graph language or a production publication service.
The five workflow handlers are supplied by the harness. Their permitted actions and
exit behavior are a harness contract, not executable behavior created by this validator.

## Validation order and output

1. Parse strict JSON. Reject duplicate object keys, malformed input, non-finite numbers,
   and floating-point overflow rather than silently accepting an ambiguous configuration.
2. Check the schema itself, then validate the instance with date-format checking enabled.
   Collect structural errors and stop before semantic checks if any exist.
3. Apply semantic checks to the structurally valid configuration.
4. Optionally compare requirements to a trusted adapter capability manifest.

All errors block acceptance. There are no implicit defaults, repairs, or ignored unknown
fields. Results include a stable error code, a JSON Pointer path (`""` means the document
root), and a human-readable explanation. The CLI exits 0 when valid and 1 on invalid
configuration or unreadable input. `--json` emits `{ "valid": ..., "errors": [...] }`.

## Structural checks

Every fixed object rejects unknown properties and requires its declared fields. Extensible
maps are limited to named vehicle categories and service variants, with identifier rules.
The schema bounds collection sizes, text lengths, prices in integer cents, durations,
notice periods, clarification attempts, and booking horizons. Each week must declare all
seven days; an empty hours list means closed. Hours use 24-hour `HH:MM` pairs. Date overrides
use actual ISO calendar dates, replacing rather than adding to that date's normal hours.
`24:00` and overnight intervals are unsupported in this version.

Each service has either a list of included tasks or references to included services, not
both. It must declare a price and service duration for each vehicle category. Composite
packages use their explicitly configured prices and durations: prices are not inferred by
summing component prices, and validation does not impose a pricing or efficiency policy.

`format_version` is fixed to `0.1.0`; unsupported versions fail. `package_version` identifies
an office policy revision independently and uses a three-part numeric version. Status is
limited to a synthetic manual baseline or a synthetic compiled candidate. Metadata does
not prove owner approval or that a package's version has increased since a prior publication.

## Safeguards that configuration cannot disable

The bootstrap harness supports a narrower set of behavior than arbitrary boolean flags
would suggest. The schema therefore uses constants for these invariants:

- A single model interpretation pass per completed turn; no model tool execution or
  model-authorized identity state.
- Explicit confirmation for calendar operations and messages, final utterances before
  writes, renewed confirmation after material corrections, and message readback.
- Trusted on-file-phone verification and exact appointment selection before changes;
  caller ID alone cannot authorize disclosure or mutation.
- Preservation of the original appointment on a failed reschedule.
- Live conflict checks, stable operation IDs, reconciliation before retry, and success
  statements only after backend success. Outages cannot mean an empty calendar.
- Cleanup occupancy within shop hours, one resource/vehicle/appointment operation, no
  partial multi-booking execution, and bounded clarification/verification attempts.
- No automated payments, cancellation fees, or exact pickup-time guarantee. Durations
  remain estimates; special conditions and unsupported requests go to confirmed messages.

An onboarding compiler may adjust supported policy values such as hours, package names,
prices, durations, notice, and horizon. It cannot enable unsupported behavior by changing
these constants. Expanding behavior requires a reviewed harness and contract change.
The adapter name is an identifier rather than a Google-only enum, keeping the backend swappable.

## Semantic checks

| Code | Acceptance rule |
| --- | --- |
| `SEM_TIMEZONE` | The timezone resolves through the installed IANA timezone database. |
| `SEM_GRID` | The start-time grid divides a 1,440-minute local day evenly. |
| `SEM_HOURS` | Each interval opens before it closes; intervals are sorted and don't overlap. Adjacent intervals form a continuous opening. |
| `SEM_EXCEPTION_DATE` | At most one hours override exists for any local date. |
| `SEM_NO_OPEN_HOURS` | At least one recurring weekly opening exists. |
| `SEM_ALIAS` | Vehicle aliases are unique across and within categories after case folding and whitespace normalization. |
| `SEM_ELIGIBILITY` | Supported vehicle aliases aren't also unsupported, and the allowed condition isn't also a staff-review condition. |
| `SEM_SERVICE_ID` | Service IDs are unique. |
| `SEM_SERVICE_NAME` | Display names remain unique after case and whitespace normalization. |
| `SEM_VARIANTS` | Each service's variant keys exactly match the declared vehicle category IDs. |
| `SEM_SERVICE_REFERENCE` | Composite service references name existing services. |
| `SEM_SERVICE_CYCLE` | Composite references contain no direct or indirect cycle. |
| `SEM_UNSCHEDULABLE` | Every service/category combination can fit service plus cleanup in at least one recurring opening, at a grid-aligned start. Split windows separated by a closure cannot be combined. |
| `SEM_BOOK_FIELDS` | Booking collects name, callback, service, vehicle category, condition eligibility, and selected start. |
| `SEM_CONFIRMATION_FIELDS` | Booking readback covers service, category, timezone-qualified start, price, duration, and drop-off arrangement. |
| `SEM_MESSAGE_FIELDS` | A message requires name, callback, and message text. |
| `SEM_CAPABILITIES` | Configuration requires busy-time reads, appointment lookup, creation, rescheduling, cancellation, and operation reconciliation. |
| `SEM_HANDOFFS` | All thirteen bootstrap handoff reasons remain covered. |
| `SEM_PROMISES` | The five unsupported promises remain explicitly prohibited. |
| `SEM_ADAPTER_CAPABILITIES` | When supplied, the trusted adapter manifest covers every required capability. |

`SCHEMA` denotes a structural or fixed-contract error. `INPUT` denotes an input/parsing error.
Errors are sorted deterministically by path, code, and message. Schema messages come from
the JSON Schema library; consumers should use the error code and path rather than parse prose.

## What a pass does not establish

Static validation cannot prove the configuration matches the owner's intentions, that its
free-text descriptions are accurate, that response wording obeys the policies, or that the
runtime actually enforces declared safeguards. It doesn't compare this package to
previous versions, fixtures, or call expectations. Those need their own checks and review.

The optional capability manifest is an input from trusted deployment code, not a claim to
accept from the onboarding model. Without it, capability availability is not checked; even
with it, credentials, connectivity, adapter implementation, and real reschedule guarantees
are not verified. A Google adapter must never advertise a guarantee it cannot provide.

At runtime the harness must check requested local dates/times, notice and horizon at the
current clock, date overrides, DST ambiguity/nonexistent times, live conflicts including
cleanup, ownership and verification, confirmation freshness, revision/concurrency state,
write outcomes, and persisted messages. Recurring weekly feasibility is only a static
sanity check, not proof that a slot is available within a particular call's booking horizon.

Passing this validator is one prerequisite for testing a compiled package. It does not
run the 30 conversation scenarios or establish the 80% hypothesis. Keep configuration
validation tests separate from conversation evaluation and future held-out call sets.

## Commands

From the repository root, install the locked development dependencies if needed:

```sh
uv sync --frozen --default-index https://pypi.org/simple
```

Validate the checked-in manual baseline, or another compiler-produced candidate:

```sh
.venv/bin/python scripts/validate_bootstrap.py
.venv/bin/python scripts/validate_bootstrap.py path/to/candidate.json --json
```

Optionally supply a trusted adapter's reported capabilities. Missing capabilities fail:

```sh
.venv/bin/python scripts/validate_bootstrap.py --capabilities read_busy,lookup_appointments,create,reschedule,cancel,reconcile_operation
```

Run the isolated validator tests; no database, Google account, or model key is required:

```sh
.venv/bin/python -m pytest -q tests/test_bootstrap_config.py
.venv/bin/ruff check scripts/validate_bootstrap.py tests/test_bootstrap_config.py
.venv/bin/ruff format --check scripts/validate_bootstrap.py tests/test_bootstrap_config.py
```

The implementation uses [JSON Schema Draft 2020-12](https://json-schema.org/draft/2020-12)
and explicitly enables the [`jsonschema` format checker](https://python-jsonschema.readthedocs.io/en/stable/validate/).
