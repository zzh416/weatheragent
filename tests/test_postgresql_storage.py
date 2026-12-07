import asyncio
import os
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from sqlalchemy import text

from scripts.migrate_sqlite_to_postgres import migrate_profiles
from travel_agent.agents.attraction_agent import AttractionAgent
from travel_agent.agents.hotel_agent import HotelAgent
from travel_agent.agents.weather_agent import WeatherAgent
from travel_agent.auth import hash_password, verify_password
from travel_agent.memory import ProfileStore, SessionCache
from travel_agent.memory.database import get_database_engine
from travel_agent.memory.preferences import PreferenceChange
from travel_agent.skills.loader import SkillLoader


class PostgreSQLConfigurationTests(TestCase):
    def test_database_configuration_requires_postgresql(self):
        for url in ("", "sqlite:///test.db"):
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "(?i)postgresql"):
                get_database_engine(url)


@skipUnless(os.getenv("TEST_DATABASE_URL"), "需要 TEST_DATABASE_URL 来验证 PostgreSQL 集成")
class PostgreSQLStorageTests(TestCase):
    def setUp(self):
        self.admin_engine = get_database_engine(os.environ["TEST_DATABASE_URL"])
        self.schema = f"weatheragent_test_{uuid4().hex}"
        with self.admin_engine.begin() as conn:
            conn.exec_driver_sql(f"CREATE SCHEMA {self.schema}")
        self.addCleanup(self.drop_schema)
        self.database_url = self.admin_engine.url.update_query_dict({
            "options": f"-csearch_path={self.schema}",
        }).render_as_string(hide_password=False)

    def drop_schema(self):
        get_database_engine(self.database_url).dispose()
        with self.admin_engine.begin() as conn:
            conn.exec_driver_sql(f"DROP SCHEMA {self.schema} CASCADE")

    def test_profiles_and_ttl_cache_share_postgresql_engine(self):
        profiles = ProfileStore(self.database_url)
        cache = SessionCache(self.database_url)
        other_worker_cache = SessionCache(self.database_url)
        user_id = profiles.register_user("集成测试旅客", hash_password("synthetic-test-password"))

        self.assertIs(profiles.engine, cache.engine)
        self.assertIsNotNone(user_id)
        self.assertIsNone(profiles.register_user("集成测试旅客", "duplicate"))
        self.assertTrue(verify_password("synthetic-test-password", profiles.authenticate_user("集成测试旅客")["password_hash"]))
        profiles.save_memory(user_id, "interest", "文化")
        profiles.save_memory(user_id, "interest", "博物馆", importance=5)
        self.assertEqual([row["memory_value"] for row in profiles.get_all_memories(user_id)], ["博物馆"])

        cache.set("hotel", {"hotels": [{"name": "示例", "price": 280}]})
        self.assertEqual(other_worker_cache.get("hotel"), {"hotels": [{"name": "示例", "price": 280}]})
        cache.set("hotel", {"hotels": []})
        self.assertEqual(other_worker_cache.get("hotel"), {"hotels": []})
        with cache.engine.begin() as conn:
            conn.execute(text("UPDATE session_cache SET expires_at = now() - interval '1 second' WHERE cache_key = 'hotel'"))
        self.assertIsNone(cache.get("hotel"))
        cache.set("weather", {"weather": "晴"})
        with cache.engine.connect() as conn:
            keys = conn.execute(text("SELECT cache_key FROM session_cache")).scalars().all()
        self.assertEqual(keys, ["weather"])
        cache.delete("weather")
        self.assertIsNone(cache.get("weather"))

    def test_query_agents_share_postgresql_cache_when_mcp_is_disconnected(self):
        payloads = {
            "hotel": {"hotels": [{"name": "测试酒店"}]},
            "weather": {"forecasts": [{"date": "2026-12-02", "weather": "晴"}]},
            "amap": {"pois": [{"name": "测试景点"}]},
        }
        connected = SimpleNamespace(connected_servers=tuple(payloads), call_tool=AsyncMock(
            side_effect=list(payloads.values()),
        ))
        disconnected = SimpleNamespace(connected_servers=(), call_tool=AsyncMock())
        cache = SessionCache(self.database_url)

        async def run_queries(manager, worker_cache):
            loader = SkillLoader()
            with (
                patch("travel_agent.memory.session_cache.get_session_cache", return_value=worker_cache),
                patch("travel_agent.agents.weather_agent._forecast_today", return_value=date(2026, 12, 2)),
            ):
                return [
                    await agent(mcp_manager=manager, skill_loader=loader).run(task, {"destination": "杭州"})
                    for agent, task in ((HotelAgent, "杭州住宿"), (WeatherAgent, "杭州天气"), (AttractionAgent, "杭州景点"))
                ]

        fresh = asyncio.run(run_queries(connected, cache))
        with cache.engine.connect() as conn:
            rows = conn.execute(text("""
                SELECT split_part(cache_key, ':', 3) AS provider, value
                FROM session_cache WHERE expires_at > statement_timestamp()
            """)).all()
        self.assertEqual({row.provider: row.value["data"] for row in rows}, payloads)

        reused = asyncio.run(run_queries(disconnected, SessionCache(self.database_url)))
        self.assertEqual(connected.call_tool.await_count, len(payloads))
        disconnected.call_tool.assert_not_awaited()
        for initial, cached in zip(fresh, reused):
            self.assertTrue(initial.success, initial.error)
            self.assertFalse(initial.metadata["cached"])
            self.assertTrue(cached.success, cached.error)
            self.assertTrue(cached.metadata["cached"])
            self.assertTrue(cached.metadata["verified"])
            self.assertEqual(cached.metadata["fetched_at"], initial.metadata["fetched_at"])
            self.assertEqual(cached.data, initial.data)

    def test_independent_conflicts_require_three_trips_and_separate_confirmation(self):
        store = ProfileStore(self.database_url)
        user_id = store.register_user("偏好确认用户", "test-password")
        other_id = store.register_user("另一个用户", "test-password")
        store.save_memory(user_id, "legacy", "住宿选大床房；优先坐高铁；喜欢参观博物馆", "preference")
        room = PreferenceChange("legacy", "住宿选大床房", "住宿选双床房")
        transit = PreferenceChange("legacy", "优先坐高铁", "优先坐飞机")
        for number in (1, 2):
            for change in (room, transit):
                self.assertIsNone(store.record_preference_change(user_id, f"task{number}", f"trip{number}", change))
        self.assertIsNone(store.record_preference_change(user_id, "retry", "trip1", room))

        room_offer = store.record_preference_change(user_id, "task3", "trip3", room)
        transit_offer = store.record_preference_change(user_id, "task3", "trip3", transit)
        self.assertEqual(room_offer["count"], 3)
        self.assertEqual(transit_offer["count"], 3)
        self.assertEqual(store.record_preference_change(user_id, "task3", "trip3", room), room_offer)
        self.assertFalse(store.resolve_preference_change(other_id, "task3", room_offer["id"], True))
        self.assertIn("大床房", store.get_all_memories(user_id)[0]["memory_value"])

        self.assertTrue(store.resolve_preference_change(user_id, "task3", room_offer["id"], True))
        self.assertTrue(store.resolve_preference_change(user_id, "task3", room_offer["id"], True))
        self.assertTrue(store.resolve_preference_change(user_id, "task3", transit_offer["id"], False))
        self.assertFalse(store.resolve_preference_change(user_id, "task3", transit_offer["id"], True))
        self.assertEqual(
            store.get_all_memories(user_id)[0]["memory_value"], "住宿选双床房；优先坐高铁；喜欢参观博物馆",
        )
        self.assertIsNone(store.record_preference_change(user_id, "task4", "trip4", room))
        self.assertIsNone(store.record_preference_change(user_id, "task4", "trip4", transit))

    def test_preference_window_and_stale_confirmation(self):
        store = ProfileStore(self.database_url)
        user_id = store.register_user("过期证据用户", "test-password")
        change = PreferenceChange("activity", "偏好博物馆", "偏好户外徒步")
        self.assertIsNone(store.record_preference_change(user_id, "missing", "trip0", change))
        store.save_memory(user_id, change.memory_key, change.previous, "preference")
        for number in (1, 2):
            self.assertIsNone(store.record_preference_change(user_id, f"task{number}", f"trip{number}", change))
        with store.engine.begin() as conn:
            conn.execute(text("""
                UPDATE user_preference_observations SET observed_at = now() - interval '91 days'
                WHERE user_id = :uid AND task_id = 'task1'
            """), {"uid": user_id})
        self.assertIsNone(store.record_preference_change(user_id, "task3", "trip3", change))
        pending = store.record_preference_change(user_id, "task4", "trip4", change)
        self.assertEqual(pending["count"], 3)

        store.save_memory(user_id, change.memory_key, "偏好艺术展", "preference")
        self.assertFalse(store.resolve_preference_change(user_id, "task4", pending["id"], True))
        self.assertEqual(store.get_all_memories(user_id)[0]["memory_value"], "偏好艺术展")

    def test_replanning_replaces_evidence_and_invalidates_unsupported_suggestion(self):
        store = ProfileStore(self.database_url)
        user_id = store.register_user("同一行程重规划", "test-password")
        store.save_memory(user_id, "room", "住宿选大床房", "preference")
        twin = PreferenceChange("room", "住宿选大床房", "住宿选双床房")
        suite = PreferenceChange("room", "住宿选大床房", "住宿选套房")
        original_time = datetime.now(timezone.utc)
        for number in (1, 2):
            self.assertIsNone(store.record_preference_change(user_id, f"task{number}", f"trip{number}", twin,
                                                             requested_at=original_time))
        offer = store.record_preference_change(user_id, "task3", "trip3", twin)
        self.assertEqual(offer["count"], 3)

        revised_time = original_time + timedelta(seconds=1)
        self.assertIsNone(store.record_preference_change(user_id, "revised", "trip1", suite,
                                                         requested_at=revised_time))
        self.assertIsNone(store.record_preference_change(user_id, "late", "trip1", twin,
                                                         requested_at=original_time))
        self.assertFalse(store.resolve_preference_change(user_id, "task3", offer["id"], True))
        with store.engine.connect() as conn:
            rows = conn.execute(text("""
                SELECT value FROM user_preference_observations WHERE user_id = :uid AND trip_key = 'trip1'
            """), {"uid": user_id}).scalars().all()
        self.assertEqual(rows, [suite.value])

        back_to_saved = PreferenceChange("room", "住宿选大床房", "住宿选大床房")
        self.assertIsNone(store.record_preference_change(user_id, "reverted", "trip1", back_to_saved,
                                                         requested_at=revised_time + timedelta(seconds=1)))
        self.assertNotIn(suite, store.recent_preference_candidates(user_id))
        self.assertEqual(store.get_all_memories(user_id)[0]["memory_value"], "住宿选大床房")

    def test_legacy_accounts_and_preferences_are_imported_once(self):
        profiles = ProfileStore(self.database_url)
        password_hash = hash_password("synthetic-old-password")
        with TemporaryDirectory() as directory:
            source = Path(directory) / "legacy.db"
            with closing(sqlite3.connect(source)) as db, db:
                db.executescript("""
                    CREATE TABLE users (user_id TEXT, username TEXT, password_hash TEXT, created_at TEXT);
                    CREATE TABLE user_memories (user_id TEXT, memory_key TEXT, memory_value TEXT,
                        memory_type TEXT, importance INTEGER, created_at TEXT, updated_at TEXT);
                """)
                db.execute("INSERT INTO users VALUES (?, ?, ?, ?)", ("legacy-id", "旧账号", password_hash, "2026-07-01"))
                db.execute("INSERT INTO user_memories VALUES (?, ?, ?, ?, ?, ?, ?)", (
                    "legacy-id", "interest", "室内景点", "preference", 5, "2026-07-01", "2026-07-02",
                ))
            original = source.read_bytes()
            self.assertEqual(migrate_profiles(source, profiles), (1, 1))
            profiles.save_memory("legacy-id", "interest", "山区徒步")
            self.assertEqual(migrate_profiles(source, profiles), (0, 0))
            self.assertEqual(source.read_bytes(), original)

        self.assertEqual(profiles.authenticate_user("旧账号"), {"user_id": "legacy-id", "password_hash": password_hash})
        self.assertEqual([row["memory_value"] for row in profiles.get_all_memories("legacy-id")], ["山区徒步"])

    def test_existing_postgresql_table_without_a_sequence_gets_identity(self):
        engine = get_database_engine(self.database_url)
        with engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE user_memories (
                    id INTEGER PRIMARY KEY, user_id TEXT NOT NULL, memory_key TEXT NOT NULL,
                    memory_value TEXT NOT NULL, memory_type TEXT, importance INTEGER,
                    created_at TEXT, updated_at TEXT, UNIQUE (user_id, memory_key)
                )
            """))
            conn.execute(text("""
                INSERT INTO user_memories (id, user_id, memory_key, memory_value)
                VALUES (41, 'existing-user', 'original', '旧偏好')
            """))

        profiles = ProfileStore(self.database_url)
        profiles.save_memory("existing-user", "first", "新偏好")
        ProfileStore(self.database_url).save_memory("existing-user", "second", "另一条偏好")
        with engine.connect() as conn:
            ids = conn.execute(text("SELECT id FROM user_memories ORDER BY id")).scalars().all()
        self.assertEqual(ids, [41, 42, 43])
