"""Postgres connections: ai_writer for the AI service, be_reader for the dev fake BE, ld_owner for admin."""
import psycopg

from leakdetect_ai.settings import env

PASSWORD_ENV = {"ai_writer": "AI_WRITER_PASSWORD", "be_reader": "BE_READER_PASSWORD", "ld_owner": "AI_DB_OWNER_PASSWORD"}


def connect(user: str = "ai_writer", dbname: str | None = None, autocommit: bool = False) -> psycopg.Connection:
    return psycopg.connect(host=env("AI_DB_HOST", "localhost"), port=env("AI_DB_PORT"),
                           dbname=dbname or env("AI_DB_NAME"), user=user, password=env(PASSWORD_ENV[user]),
                           options="-c timezone=Asia/Ho_Chi_Minh", autocommit=autocommit)


def app_schema() -> str:
    return env("AI_APP_SCHEMA", "app")
