-- First migration, added by wire-postgres: proves Flyway runs as the owner when the server starts.
-- Nothing reads it; drop it in a later migration once a real table exists.
CREATE TABLE wiring_check (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  checked_at timestamptz NOT NULL DEFAULT now()
);
