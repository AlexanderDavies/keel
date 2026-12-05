-- Local development only: passwords are not secrets. Runs once as the bootstrap superuser (postgres) in the
-- application database. No role below is a superuser.
-- {{app_name_sql}}_owner owns the database and schemas and runs Flyway; {{app_name_sql}}_app is what the server
-- connects as (DML only, no DDL, no access to Flyway's history table); {{app_name_sql}}_monitor is what the telemetry
-- Collector scrapes as (pg_monitor only, no other grants).
CREATE ROLE {{app_name_sql}}_owner LOGIN PASSWORD 'local-only-owner';
CREATE ROLE {{app_name_sql}}_app LOGIN PASSWORD 'local-only-app';
CREATE ROLE {{app_name_sql}}_monitor LOGIN PASSWORD 'local-only-monitor';
GRANT pg_monitor TO {{app_name_sql}}_monitor;

ALTER DATABASE {{app_name_sql}} OWNER TO {{app_name_sql}}_owner;
ALTER SCHEMA public OWNER TO {{app_name_sql}}_owner;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO {{app_name_sql}}_app;

CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

ALTER DEFAULT PRIVILEGES FOR ROLE {{app_name_sql}}_owner IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {{app_name_sql}}_app;
ALTER DEFAULT PRIVILEGES FOR ROLE {{app_name_sql}}_owner IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO {{app_name_sql}}_app;

-- The default privileges above would also cover flyway_schema_history. Whenever it is created, take every
-- privilege on it back from the app role, so the app can neither read nor rewrite the migration history.
CREATE SCHEMA keel;
REVOKE ALL ON SCHEMA keel FROM PUBLIC;
CREATE FUNCTION keel.keel_protect_flyway_history() RETURNS event_trigger
LANGUAGE plpgsql AS $$
DECLARE cmd record;
BEGIN
  FOR cmd IN SELECT object_identity FROM pg_event_trigger_ddl_commands()
             WHERE command_tag = 'CREATE TABLE' AND object_identity LIKE '%.flyway\_schema\_history'
  LOOP
    EXECUTE format('REVOKE ALL ON TABLE %s FROM {{app_name_sql}}_app', cmd.object_identity);
  END LOOP;
END
$$;
CREATE EVENT TRIGGER keel_protect_flyway_history ON ddl_command_end
  WHEN TAG IN ('CREATE TABLE') EXECUTE FUNCTION keel.keel_protect_flyway_history();
