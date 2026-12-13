-- Creates the application database.
-- Run as a PostgreSQL superuser, connected to any other database:
--   psql -U postgres -d postgres -f 01_create_database.sql
-- The application reads the name from POSTGRES_DB in .env (default adaptive_qa).

CREATE DATABASE adaptive_qa
    ENCODING 'UTF8'
    TEMPLATE template0;
