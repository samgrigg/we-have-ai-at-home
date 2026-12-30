"""Compatibility entry point for historical evaluator imports and CLI commands."""

from receptionist.bootstrap import (
    DEFAULT_CONFIG,
    PACKAGE_DIR,
    REQUIRED_CAPABILITIES,
    SCHEMA_PATH,
    ValidationIssue,
    load_json,
    main,
    schema_validator,
    validate_config,
)

__all__ = [
    "DEFAULT_CONFIG",
    "PACKAGE_DIR",
    "REQUIRED_CAPABILITIES",
    "SCHEMA_PATH",
    "ValidationIssue",
    "load_json",
    "main",
    "schema_validator",
    "validate_config",
]

if __name__ == "__main__":
    raise SystemExit(main())
