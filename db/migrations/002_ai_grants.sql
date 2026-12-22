-- ai_writer: the AI service (owns schema ai). be_reader: the app's BE (read-only on ai).
-- Roles are created by db/init/00_roles.sh (passwords from .env).
ALTER SCHEMA ai OWNER TO ai_writer;
DO $$ DECLARE r record; BEGIN
  FOR r IN SELECT format('%I.%I', schemaname, tablename) AS t FROM pg_tables WHERE schemaname = 'ai' LOOP
    EXECUTE 'ALTER TABLE ' || r.t || ' OWNER TO ai_writer';
  END LOOP;
  FOR r IN SELECT format('%I.%I', schemaname, viewname) AS t FROM pg_views WHERE schemaname = 'ai' LOOP
    EXECUTE 'ALTER VIEW ' || r.t || ' OWNER TO ai_writer';
  END LOOP;
END $$;
GRANT USAGE ON SCHEMA ai TO be_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA ai TO be_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE ai_writer IN SCHEMA ai GRANT SELECT ON TABLES TO be_reader;
REVOKE ALL ON ai.seq_counter FROM be_reader;
