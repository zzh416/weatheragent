from contextlib import contextmanager
from hashlib import sha256
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from travel_agent.api import server
from travel_agent.api.task_manager import TaskManager
from travel_agent.auth import create_token
from travel_agent import memory


class ProfilesStub:
    def __init__(self):
        self.users = {}

    def register_user(self, username, password_hash):
        if username in self.users:
            return None
        user_id = f"test-user-{len(self.users) + 1}"
        self.users[username] = {"user_id": user_id, "password_hash": password_hash}
        return user_id

    def authenticate_user(self, username):
        return self.users.get(username)

    def get_username(self, user_id):
        return next((name for name, account in self.users.items() if account["user_id"] == user_id), None)


@contextmanager
def temporary_profiles():
    profiles = ProfilesStub()
    with patch.object(memory, "ProfileStore", return_value=profiles):
        yield profiles


class AuthEndpointTests(IsolatedAsyncioTestCase):
    async def test_existing_sha256_account_can_log_in_with_its_original_password(self):
        credentials = {"username": "旧版旅客", "password": "legacy-test-password"}
        salt = "0123456789abcdef0123456789abcdef"
        digest = sha256(f"{salt}{credentials['password']}".encode()).hexdigest()

        with temporary_profiles() as profiles:
            user_id = profiles.register_user(credentials["username"], f"{salt}:{digest}")
            self.assertIsNotNone(user_id)
            async with AsyncClient(transport=ASGITransport(app=server.app), base_url="https://test") as client:
                response = await client.post("/api/auth/login", json=credentials)

                self.assertEqual(response.status_code, 200)
                self.assertEqual((await client.get("/api/auth/me")).json(), {
                    "user_id": user_id,
                    "username": credentials["username"],
                })

    async def test_auth_cookie_lifecycle_and_planning(self):
        credentials = {"username": "测试旅客", "password": "local-test-password"}
        manager = TaskManager()

        async def complete_task(context):
            context.result = {"answer": "杭州测试攻略"}
            context.status = "done"
            context.emit("done", data={"result": context.result})

        with (
            temporary_profiles(),
            patch.object(server, "get_task_manager", return_value=manager),
            patch.object(server, "_run_plan", side_effect=complete_task) as run_plan,
        ):
            async with AsyncClient(transport=ASGITransport(app=server.app), base_url="https://test") as client:
                self.assertEqual((await client.get("/api/auth/me")).status_code, 401)

                registered = await client.post("/api/auth/register", json=credentials)
                self.assertEqual(registered.status_code, 200)
                profile = {"user_id": registered.json()["user_id"], "username": credentials["username"]}
                session_cookie = registered.headers.get("set-cookie", "").lower()
                for attribute in ("travel_session=", "httponly", "samesite=lax", "secure"):
                    self.assertIn(attribute, session_cookie)
                self.assertEqual((await client.get("/api/auth/me")).json(), profile)

                submitted = await client.post("/api/plan", json={"destination": "杭州市"})
                self.assertEqual(submitted.status_code, 200)
                task_id = submitted.json()["task_id"]
                path = f"/api/plan/{task_id}"
                event_stream = await client.get(f"{path}/stream")
                self.assertEqual(event_stream.status_code, 200)
                self.assertIn("杭州测试攻略", event_stream.text)
                self.assertEqual(manager.get(task_id).user_id, profile["user_id"])
                run_plan.assert_awaited_once()

                self.assertEqual((await client.post("/api/auth/logout")).status_code, 200)
                self.assertEqual((await client.get("/api/auth/me")).status_code, 401)
                self.assertEqual((await client.get(path)).status_code, 401)

                wrong_password = await client.post("/api/auth/login", json={**credentials, "password": "wrong"})
                self.assertEqual(wrong_password.status_code, 401)
                self.assertEqual((await client.get("/api/auth/me")).status_code, 401)

                logged_in = await client.post("/api/auth/login", json=credentials)
                self.assertEqual(logged_in.status_code, 200)
                self.assertEqual((await client.get("/api/auth/me")).json(), profile)
                self.assertEqual((await client.get(path)).json()["result"], {"answer": "杭州测试攻略"})

    async def test_unauthenticated_requests_cannot_start_or_read_tasks(self):
        manager = TaskManager()
        existing = manager.create("私人攻略", "existing-owner")
        existing.status = "done"
        existing.result = {"answer": "私人攻略的完整结果"}
        path = f"/api/plan/{existing.task_id}"

        with (
            patch.object(server, "get_task_manager", return_value=manager),
            patch.object(server, "_run_plan") as run_plan,
        ):
            async with AsyncClient(transport=ASGITransport(app=server.app), base_url="http://test") as client:
                for headers in ({}, {"Authorization": "Bearer invalid-token"}):
                    with self.subTest(headers=headers):
                        self.assertEqual((await client.post(
                            "/api/plan", json={"destination": "杭州市"}, headers=headers,
                        )).status_code, 401)
                        self.assertEqual((await client.get(path, headers=headers)).status_code, 401)
                        self.assertEqual((await client.get(f"{path}/stream", headers=headers)).status_code, 401)
            run_plan.assert_not_called()

    async def test_authenticated_user_cannot_read_another_users_task(self):
        manager = TaskManager()
        existing = manager.create("私人攻略", "travel-owner")
        existing.status = "done"
        existing.result = {"answer": "私人攻略的完整结果"}
        path = f"/api/plan/{existing.task_id}"

        with patch.object(server, "get_task_manager", return_value=manager):
            async with AsyncClient(transport=ASGITransport(app=server.app), base_url="http://test") as client:
                headers = {"Authorization": f"Bearer {create_token('another-user')}"}
                self.assertEqual((await client.get(path, headers=headers)).status_code, 404)
                self.assertEqual((await client.get(f"{path}/stream", headers=headers)).status_code, 404)
