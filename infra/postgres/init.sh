#!/bin/bash
set -eu
psql -v ON_ERROR_STOP=1 -U postgres -v app="$STUDIO_PASS" -v server="$TEMPORAL_PASS" <<'SQL'
SELECT format('CREATE ROLE studio LOGIN PASSWORD %L', :'app')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='studio') \gexec
SELECT format('CREATE ROLE temporal LOGIN PASSWORD %L', :'server')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='temporal') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', dbname, ownername)
FROM (VALUES ('studio','studio'),('temporal','temporal'),('temporal_visibility','temporal')) AS db(dbname,ownername)
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname=dbname) \gexec
REVOKE CONNECT ON DATABASE studio, temporal, temporal_visibility FROM PUBLIC;
GRANT CONNECT ON DATABASE studio TO studio;
GRANT CONNECT ON DATABASE temporal, temporal_visibility TO temporal;
SQL
