from hashlib import sha256
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, Mock, patch

from httpx import ASGITransport, AsyncClient

from travel_agent.agents.base import AgentResult
from travel_agent.api import server
from travel_agent.api.task_manager import TaskManager
from travel_agent.auth import create_token
from travel_agent.memory.preferences import PreferenceChange, preference_identity
from travel_agent.schema.request import PlanForm


class PlanPreferenceTests(TestCase):
    def test_replanning_same_city_and_departure_has_same_evidence_key(self):
        first = {"destination": "杭州市", "dates": "2027-03-05~2027-03-10"}
        revised = {"destination": "杭州", "check_in": "2027-03-05", "check_out": "2027-03-13"}
        another = {**revised, "check_in": "2027-04-05"}

        self.assertEqual(server._preference_trip_key(first), server._preference_trip_key(revised))
        self.assertNotEqual(server._preference_trip_key(first), server._preference_trip_key(another))


class PreferenceEndpointTests(IsolatedAsyncioTestCase):
    async def test_initial_lasting_preference_is_saved_without_recording_conflict(self):
        form = PlanForm(destination="杭州", notes="以后住宿选双床房")
        context = TaskManager().create(form.describe(), "owner", form)
        store = Mock()
        change = PreferenceChange("", "", "住宿选双床房")
        key = "pref_" + sha256(preference_identity(change.value).encode("utf-8")).hexdigest()

        with (
            patch("travel_agent.memory.ProfileStore", return_value=store),
            patch.object(server, "review_preferences", return_value=[change]),
        ):
            self.assertEqual(await server._record_plan_preferences(context, {}), [])

        store.save_memory.assert_called_once_with("owner", key, change.value, "preference", 5)
        store.record_preference_change.assert_not_called()

    async def test_confirm_access_and_payload_are_bound_to_completed_owner_task(self):
        tasks = TaskManager()
        context = tasks.create("杭州行程", "owner")
        context.status = "done"
        context.result = {"answer": "杭州攻略"}
        endpoint = f"/api/plan/{context.task_id}/preference"
        suggestion_id = "a" * 32
        owner = {"Authorization": f"Bearer {create_token('owner')}"}
        other = {"Authorization": f"Bearer {create_token('other')}"}
        store = Mock()
        store.resolve_preference_change.return_value = True

        with (
            patch.object(server, "get_task_manager", return_value=tasks),
            patch("travel_agent.memory.ProfileStore", return_value=store),
        ):
            async with AsyncClient(transport=ASGITransport(app=server.app), base_url="https://test") as client:
                self.assertEqual((await client.post(endpoint, json={"suggestion_id": suggestion_id, "save": True})).status_code, 401)
                self.assertEqual((await client.post(endpoint, json={"suggestion_id": suggestion_id, "save": True}, headers=other)).status_code, 404)
                self.assertEqual((await client.post(endpoint, json={"suggestion_id": suggestion_id, "save": True}, headers=owner)).status_code, 409)
                context.result["preference_suggestions"] = [{"id": suggestion_id, "value": "双床房"}]
                wrong = await client.post(endpoint, json={"suggestion_id": "c" * 32, "save": True}, headers=owner)
                self.assertEqual(wrong.status_code, 409)
                invalid = await client.post(endpoint, json={"suggestion_id": suggestion_id, "save": "true", "value": "大床房"}, headers=owner)
                self.assertEqual(invalid.status_code, 422)
                store.resolve_preference_change.assert_not_called()
                declined = await client.post(endpoint, json={"suggestion_id": suggestion_id, "save": False}, headers=owner)
                self.assertEqual(declined.json(), {"saved": False})

        store.resolve_preference_change.assert_called_once_with("owner", context.task_id, suggestion_id, False)

    async def test_plan_completion_offers_confirmable_preference_without_saving(self):
        tasks = TaskManager()
        form = PlanForm(destination="杭州", notes="住宿要两张单人床")
        context = tasks.create(form.describe(), "owner", form)
        store = Mock()
        change = PreferenceChange("room", "住宿选大床房", "住宿选双床房")
        suggestion = {"id": "b" * 32, "previous": change.previous, "value": change.value, "count": 3}
        store.record_preference_change.return_value = suggestion
        planner = Mock()
        planner.run = AsyncMock(return_value=AgentResult("planner", True, data={"final_answer": "杭州攻略"}))
        mcp = Mock(connect_all=AsyncMock(return_value={}), cleanup=AsyncMock())

        with (
            patch("travel_agent.memory.ProfileStore", return_value=store),
            patch.object(server, "review_preferences", return_value=[change]),
            patch("travel_agent.llm.client.get_client"),
            patch("travel_agent.agents.planner.PlannerAgent", return_value=planner),
            patch("travel_agent.mcp_clients.manager.MCPClientManager", return_value=mcp),
        ):
            await server._run_plan(context)

        self.assertEqual(context.status, "done")
        self.assertEqual(context.result["preference_suggestions"], [suggestion])
        events = [event async for event in tasks.stream_events(context.task_id)]
        self.assertIn('"preference_suggestions"', events[-1]["data"])
        store.record_preference_change.assert_called_once_with(
            "owner", context.task_id, server._preference_trip_key(form.to_intent()), change,
            requested_at=context.requested_at,
        )
        store.save_memory.assert_not_called()
        store.resolve_preference_change.assert_not_called()
