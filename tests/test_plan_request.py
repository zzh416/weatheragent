import asyncio
from datetime import date, timedelta
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from travel_agent.api import server
from travel_agent.api.task_manager import TaskManager
from travel_agent.auth import create_token
from travel_agent.schema.request import PlanForm


def sample_form(**overrides):
    start = date.today() + timedelta(days=1)
    payload = {
        "destination": "杭州市，浙江省",
        "origin": "上海市",
        "start_date": start.isoformat(),
        "end_date": (start + timedelta(days=2)).isoformat(),
        "budget": 2500,
        "travelers": 2,
        "notes": "想参观博物馆，行程轻松一些",
    }
    return {**payload, **overrides}


class PlanFormTests(TestCase):
    def test_days_include_start_and_end_dates(self):
        plan = PlanForm.model_validate(sample_form())

        self.assertEqual(plan.days, 3)
        self.assertEqual(plan.destination, "杭州市，浙江省")
        self.assertEqual(plan.travelers, 2)

    def test_same_day_trip_has_one_day(self):
        payload = sample_form()
        payload["end_date"] = payload["start_date"]

        self.assertEqual(PlanForm.model_validate(payload).days, 1)

    def test_invalid_form_values(self):
        for overrides in (
            {"destination": "  "},
            {"end_date": "2026-02-30"},
            {"end_date": (date.today() - timedelta(days=1)).isoformat()},
            {"budget": -1},
            {"travelers": 0},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(ValidationError):
                PlanForm.model_validate(sample_form(**overrides))

    def test_date_pending_trips_keep_the_existing_default(self):
        payload = sample_form()
        payload.pop("start_date")
        payload.pop("end_date")

        plan = PlanForm.model_validate(payload)

        self.assertEqual(plan.days, 5)
        self.assertEqual(plan.to_intent()["dates"], "")

    def test_intent_preserves_display_name_and_normalizes_lookup_city(self):
        payload = sample_form()
        intent = PlanForm.model_validate(payload).to_intent()

        self.assertEqual(intent["destination"], "杭州市")
        self.assertEqual(intent["destination_label"], payload["destination"])
        self.assertEqual(intent["check_in"], payload["start_date"])
        self.assertEqual(intent["check_out"], payload["end_date"])


class PlanEndpointTests(IsolatedAsyncioTestCase):
    async def test_structured_and_legacy_requests_create_independent_tasks(self):
        manager = TaskManager()

        async def complete_task(context):
            context.status = "done"

        with (
            patch.object(server, "get_task_manager", return_value=manager),
            patch.object(server, "_run_plan", side_effect=complete_task),
        ):
            async with AsyncClient(
                transport=ASGITransport(app=server.app),
                base_url="http://test",
                headers={"Authorization": f"Bearer {create_token('form-owner')}"},
            ) as client:
                form_response = await client.post("/api/plan", json=sample_form())
                legacy_response = await client.post("/api/plan", json={"query": "杭州三日游"})
                invalid_response = await client.post("/api/plan", json=sample_form(travelers=0))

        self.assertEqual(form_response.status_code, 200)
        self.assertEqual(legacy_response.status_code, 200)
        self.assertEqual(invalid_response.status_code, 422)
        form_task = manager.get(form_response.json()["task_id"])
        legacy_task = manager.get(legacy_response.json()["task_id"])
        self.assertIsNotNone(form_task)
        self.assertIsNotNone(legacy_task)
        self.assertIsNot(form_task, legacy_task)
        self.assertEqual(form_task.user_id, "form-owner")
        self.assertEqual(legacy_task.user_id, "form-owner")
        self.assertEqual(form_task.form.days, 3)
        self.assertIsNone(legacy_task.form)
        self.assertEqual(legacy_task.query, "杭州三日游")

    async def test_sse_releases_one_terminal_event_for_each_task(self):
        manager = TaskManager()
        first = manager.create("杭州", "hangzhou-owner")
        second = manager.create("南京", "nanjing-owner")

        for context, label in ((first, "杭州任务完成"), (second, "南京任务完成")):
            context.log(label)
            context.result = {"final_answer": label}
            context.status = "done"
            context.emit("done", data={"result": context.result})

        with patch.object(server, "get_task_manager", return_value=manager):
            async with AsyncClient(transport=ASGITransport(app=server.app), base_url="http://test") as client:
                responses = await asyncio.gather(*(
                    client.get(
                        f"/api/plan/{context.task_id}/stream",
                        headers={"Authorization": f"Bearer {create_token(context.user_id)}"},
                    )
                    for context in (first, second)
                ))

        for response in responses:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.text.count("event: done"), 1)
            self.assertIn("\nevent: log", response.text)
            self.assertNotIn("data: event:", response.text)
        self.assertIn("杭州任务完成", responses[0].text)
        self.assertNotIn("南京任务完成", responses[0].text)
        self.assertIn("南京任务完成", responses[1].text)
        self.assertNotIn("杭州任务完成", responses[1].text)
