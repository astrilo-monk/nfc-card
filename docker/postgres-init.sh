#!/bin/sh
# Creates the application role as a NON-superuser without BYPASSRLS, so the row-level
# security policies created by the migrations actually apply to the app's queries.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<-EOSQL
  CREATE ROLE reviewapp LOGIN PASSWORD '${APP_DB_PASSWORD}' NOSUPERUSER NOBYPASSRLS NOCREATEROLE;
  CREATE DATABASE reviewpilot OWNER reviewapp;
EOSQL
