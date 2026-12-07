"""Copy existing account and preference data into PostgreSQL once."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from travel_agent.memory import ProfileStore


DEFAULT_SOURCE = Path(__file__).resolve().parents[1] / "travel_agent" / "memory" / "user_profiles.db"


def migrate_profiles(source: Path, destination: ProfileStore) -> tuple[int, int]:
    """Read a consistent snapshot and insert missing records in one transaction."""
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as legacy:
        legacy.row_factory = sqlite3.Row
        legacy.execute("BEGIN")
        users = [dict(row) for row in legacy.execute(
            "SELECT user_id, username, password_hash, created_at FROM users"
        )]
        preferences = [dict(row) for row in legacy.execute(
            "SELECT user_id, memory_key, memory_value, memory_type, importance, created_at, updated_at "
            "FROM user_memories"
        )]

    inserted_users = 0
    inserted_preferences = 0
    with destination.engine.begin() as conn:
        for user in users:
            inserted = conn.execute(text("""
                INSERT INTO users (user_id, username, password_hash, created_at)
                VALUES (:user_id, :username, :password_hash, :created_at)
                ON CONFLICT DO NOTHING
                RETURNING user_id
            """), user).scalar_one_or_none()
            if inserted is not None:
                inserted_users += 1
                continue
            same_user = conn.execute(text("""
                SELECT 1 FROM users WHERE user_id = :user_id AND username = :username
            """), user).scalar_one_or_none()
            if same_user is None:
                raise ValueError("旧账号和 PostgreSQL 中的账号标识冲突，迁移数据未写入。")

        if preferences:
            inserted_preferences = conn.execute(text("""
                INSERT INTO user_memories (user_id, memory_key, memory_value, memory_type,
                                           importance, created_at, updated_at)
                VALUES (:user_id, :memory_key, :memory_value, :memory_type,
                        :importance, :created_at, :updated_at)
                ON CONFLICT (user_id, memory_key) DO NOTHING
            """), preferences).rowcount

    return inserted_users, inserted_preferences


def main() -> None:
    parser = argparse.ArgumentParser(description="将旧账号和偏好迁移到 DATABASE_URL 指定的 PostgreSQL 数据库。")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE, help="旧数据库文件的路径")
    args = parser.parse_args()
    if not args.source.is_file():
        parser.exit(1, "找不到旧数据库文件，请检查 --source。\n")
    try:
        users, preferences = migrate_profiles(args.source, ProfileStore())
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
    except sqlite3.Error:
        parser.exit(1, "无法读取旧数据库的账号和偏好。\n")
    except SQLAlchemyError:
        parser.exit(1, "无法写入 PostgreSQL，请检查 DATABASE_URL 和数据库权限。\n")
    print(f"迁移完成。新增账号 {users} 个，新增偏好 {preferences} 条。")


if __name__ == "__main__":
    main()
