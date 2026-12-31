CREATE TABLE household_calendar_registry (
    singleton BOOLEAN PRIMARY KEY DEFAULT true CHECK (singleton),
    revision UUID NOT NULL,
    configuration JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE household_calendar_snapshot (
    singleton BOOLEAN PRIMARY KEY DEFAULT true CHECK (singleton),
    registry_revision UUID NOT NULL,
    snapshot JSONB NOT NULL,
    refreshed_by UUID NOT NULL REFERENCES users(id),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
