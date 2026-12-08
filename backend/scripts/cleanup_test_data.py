"""One-off clean-up of accounts and projects left behind by old test runs.

Keeps the admin account (ADMIN_USERNAME) and its projects. Ownerless projects
named with --adopt are moved under the admin account and kept. Deletes every
other account, every other project, and everything attached to them.

Dry run by default: prints what it would delete and changes nothing.

    python backend/scripts/cleanup_test_data.py          # report only
    python backend/scripts/cleanup_test_data.py --adopt 15 --yes    # delete, keeping project 15
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _ids(conn, sql: str, **params) -> list[int]:
    return [row[0] for row in conn.execute(text(sql), params)]


def _delete(conn, table: str, column: str, ids: list[int]) -> int:
    """Deletes rows whose `column` is in `ids`, in chunks to keep statements small."""
    total = 0
    for i in range(0, len(ids), 500):
        chunk = ids[i : i + 500]
        total += conn.execute(text(f"DELETE FROM {table} WHERE {column} IN ({','.join(map(str, chunk))})")).rowcount or 0
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--yes", action="store_true", help="actually delete (default is a dry run)")
    parser.add_argument("--adopt", type=int, nargs="*", default=[], help="ownerless project ids to move under admin and keep")
    args = parser.parse_args()

    url = os.environ.get("DATABASE_URL", "")
    if not url:
        raise SystemExit("DATABASE_URL is not set.")
    admin_name = os.environ.get("ADMIN_USERNAME", "admin").strip() or "admin"

    engine = create_engine(url)
    with engine.begin() as conn:
        admin_ids = _ids(conn, "SELECT id FROM users WHERE username = :n", n=admin_name)
        if not admin_ids:
            raise SystemExit(f"Admin account {admin_name!r} not found; refusing to delete anything.")
        keep_users = set(admin_ids)
        adopt = [pid for pid in args.adopt if _ids(conn, "SELECT id FROM projects WHERE id = :p AND owner_id IS NULL", p=pid)]

        all_users = _ids(conn, "SELECT id FROM users")
        drop_users = [u for u in all_users if u not in keep_users]
        drop_projects = [p for p in _ids(conn, "SELECT id FROM projects WHERE owner_id IS NULL") if p not in adopt]
        if drop_users:
            for i in range(0, len(drop_users), 500):
                chunk = ",".join(map(str, drop_users[i : i + 500]))
                drop_projects += _ids(conn, f"SELECT id FROM projects WHERE owner_id IN ({chunk})")
        drop_prompts: list[int] = []
        drop_execs: list[int] = []
        for i in range(0, len(drop_projects), 500):
            chunk = ",".join(map(str, drop_projects[i : i + 500]))
            drop_prompts += _ids(conn, f"SELECT id FROM prompts WHERE project_id IN ({chunk})")
        for i in range(0, len(drop_prompts), 500):
            chunk = ",".join(map(str, drop_prompts[i : i + 500]))
            drop_execs += _ids(conn, f"SELECT id FROM prompt_executions WHERE prompt_id IN ({chunk})")

        print(f"Admin account kept: {admin_name} (id {admin_ids[0]})")
        for pid in adopt:
            name = conn.execute(text("SELECT brand_name FROM projects WHERE id = :p"), {"p": pid}).scalar()
            print(f"Ownerless project kept and moved to admin: #{pid} {name}")
        print(
            f"Would delete: {len(drop_users)} of {len(all_users)} accounts, {len(drop_projects)} projects, "
            f"{len(drop_prompts)} prompts, {len(drop_execs)} answers"
        )

        if not args.yes:
            print("Dry run: nothing deleted. Re-run with --yes to delete.")
            return

        for pid in adopt:
            conn.execute(text("UPDATE projects SET owner_id = :u WHERE id = :p"), {"u": admin_ids[0], "p": pid})
        counts = {}
        for table in ("search_queries", "web_search_results", "brand_mentions", "execution_analyses"):
            counts[table] = _delete(conn, table, "execution_id", drop_execs)
        counts["prompt_executions"] = _delete(conn, "prompt_executions", "id", drop_execs)
        counts["prompts"] = _delete(conn, "prompts", "id", drop_prompts)
        counts["tracking_batches"] = _delete(conn, "tracking_batches", "project_id", drop_projects)
        counts["tracking_cycles"] = _delete(conn, "tracking_cycles", "project_id", drop_projects)
        counts["project_settings"] = _delete(conn, "project_settings", "project_id", drop_projects)
        counts["projects"] = _delete(conn, "projects", "id", drop_projects)
        for table in ("notifications", "notification_preferences", "user_api_keys", "password_reset_tokens"):
            counts[table] = _delete(conn, table, "user_id", drop_users)
        counts["users"] = _delete(conn, "users", "id", drop_users)
        for table, n in counts.items():
            print(f"  deleted {n} from {table}")
        print("Done.")


if __name__ == "__main__":
    main()
