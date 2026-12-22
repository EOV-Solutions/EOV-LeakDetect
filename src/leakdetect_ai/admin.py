"""Admin commands.

  create-db NAME          new database with migrations + dev stub (throwaway DB for tests / experiments)
  dev-stub-extras         (re)create dev op logs and the fake BE tables in the configured DB (keeps readings)
  reset-ai-dev --yes      DEV ONLY: empty every ai.* table and the fake BE state of the configured DB
  maintenance on|off      notify answers 503 while on
"""
import argparse
import sys
from pathlib import Path

from leakdetect_ai.db import app_schema, connect
from leakdetect_ai.settings import DATA, ROOT, env

MIGRATIONS = sorted((ROOT / "db" / "migrations").glob("*.sql"))
STUB = ROOT / "db" / "dev_stub"
DEV_STUB = [STUB / "app_dev.sql", STUB / "seed_hanoi_meter_dma.sql", STUB / "seed_hanoi_op_logs.sql", STUB / "fake_be.sql"]
AI_TABLES = ["ai.event_version", "ai.series", "ai.dma_status", "ai.normal_profile", "ai.run", "ai.seq_counter", "ai.method", "ai.event_state",
             "ai.model_forecast", "ai.period_summary"]


def maintenance_flag() -> Path:
    return Path(env("AI_MAINTENANCE_FLAG", str(DATA / "MAINTENANCE")))


def apply_files(dbname: str | None, files) -> None:
    with connect("ld_owner", dbname=dbname, autocommit=True) as con:
        for f in files:
            con.execute(f.read_text(encoding="utf-8"))


def create_db(name: str) -> None:
    with connect("ld_owner", dbname="postgres", autocommit=True) as con:
        con.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        con.execute(f'CREATE DATABASE "{name}"')
        con.execute(f'GRANT CONNECT ON DATABASE "{name}" TO ai_writer, be_reader')
        con.execute(f'GRANT CREATE ON DATABASE "{name}" TO ai_writer')
    apply_files(name, MIGRATIONS)
    apply_files(name, DEV_STUB)


def drop_db(name: str) -> None:
    with connect("ld_owner", dbname="postgres", autocommit=True) as con:
        con.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def reset_ai_dev() -> None:
    if app_schema() != "app_dev":
        sys.exit("refusing: reset-ai-dev only runs against the dev stub (AI_APP_SCHEMA=app_dev)")
    with connect("ld_owner") as con:   # event_version is append-only for ai_writer; the owner may truncate
        con.execute(f"TRUNCATE {', '.join(AI_TABLES)} RESTART IDENTITY CASCADE")
        if con.execute("SELECT 1 FROM pg_namespace WHERE nspname = 'fake_be'").fetchone():
            con.execute("TRUNCATE fake_be.companies, fake_be.events, fake_be.alerts, fake_be.action_log,"
                        " fake_be.contract_violation, fake_be.deliveries RESTART IDENTITY")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("create-db").add_argument("name")
    sub.add_parser("dev-stub-extras")
    sub.add_parser("reset-ai-dev").add_argument("--yes", action="store_true")
    sub.add_parser("maintenance").add_argument("state", choices=["on", "off"])
    a = ap.parse_args()
    if a.cmd == "create-db":
        create_db(a.name)
    elif a.cmd == "dev-stub-extras":
        apply_files(None, [STUB / "seed_hanoi_op_logs.sql", STUB / "fake_be.sql"])
    elif a.cmd == "reset-ai-dev":
        if not a.yes:
            sys.exit("add --yes: this deletes every row of schema ai (and the fake BE state)")
        reset_ai_dev()
    elif a.cmd == "maintenance":
        if a.state == "on":
            maintenance_flag().parent.mkdir(parents=True, exist_ok=True)
            maintenance_flag().touch()
        else:
            maintenance_flag().unlink(missing_ok=True)
    print("ok")


if __name__ == "__main__":
    main()
