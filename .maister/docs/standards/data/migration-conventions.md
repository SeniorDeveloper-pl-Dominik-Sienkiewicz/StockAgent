## Migration Conventions

### Migration Header
A migration opens with a `-- =====` banner block naming the file and what it changes, the migration it must run after, why, its permissions and whether it is idempotent. Example: `supabase/migrations/080_symbol_mutes.sql`.

### Re-runnable DDL
DDL is written to run twice safely: `CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`, `CREATE OR REPLACE FUNCTION`.
