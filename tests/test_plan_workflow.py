import asyncio
import json
from datetime import date, timedelta
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from travel_agent.agents.base import AgentResult
from travel_agent.agents.planner import PlannerAgent
from travel_agent.schema.request import PlanForm


class PlannerWorkflowTests(IsolatedAsyncioTestCase):
    async def test_model_preferences_cannot_override_structured_trip_fields(self):
        travel_date = date.today() + timedelta(days=1)
        form = PlanForm(
            destination="杭州市",
            start_date=travel_date,
            end_date=travel_date,
            budget=2500,
            travelers=2,
            notes="喜欢博物馆，想住市中心",
        )
        model_content = json.dumps({
            "destination": "北京", "days": 9, "budget": 1, "travelers": 10,
            "interests": ["博物馆"], "area_preference": "市中心",
        })
        model_message = SimpleNamespace(message=SimpleNamespace(content=model_content))
        model_reply = SimpleNamespace(choices=[model_message])

        with patch("travel_agent.llm.client.call_llm_json", return_value=model_reply):
            intent = await PlannerAgent()._form_intent(form, "")

        self.assertEqual(intent["destination"], "杭州市")
        self.assertEqual(intent["days"], 1)
        self.assertEqual(intent["budget"], 2500)
        self.assertEqual(intent["travelers"], 2)
        self.assertEqual(intent["interests"], ["博物馆"])
        self.assertEqual(intent["area_preference"], "市中心")

    async def test_structured_plan_runs_agents_in_parallel_and_handles_missing_weather(self):
        travel_date = date.today() + timedelta(days=1)
        form = PlanForm(
            destination="杭州市，浙江省",
            start_date=travel_date,
            end_date=travel_date,
            budget=2500,
            travelers=2,
        )
        planner = PlannerAgent()
        all_started = asyncio.Event()
        inputs = {}

        def agent_result(name, payload, **metadata):
            async def run(task, context):
                inputs[name] = context
                if len(inputs) == 3:
                    all_started.set()
                await asyncio.wait_for(all_started.wait(), timeout=2)
                return AgentResult(agent_name=name, success=True, data=payload, metadata=metadata)

            return SimpleNamespace(run=run)

        agents = {
            "weather": agent_result(
                "weather",
                {"weather_forecast": {"forecasts": [{
                    "date": travel_date.isoformat(), "dayweather": "虚构晴天", "daytemp": "99",
                }]}},
                status="unavailable",
                source="llm_fallback",
            ),
            "hotel": agent_result(
                "hotel", {"hotels": [{"name": "湖滨酒店", "area": "湖滨商圈"}]},
                status="ok", source="serpapi",
            ),
            "attraction": agent_result(
                "attraction", {"pois": [{"name": "城市博物馆", "type": "室内"}]},
                status="ok", source="amap",
            ),
        }
        with (
            patch.object(planner, "_analyze_intent", return_value=form.to_intent()) as legacy_parser,
            patch.object(planner, "_get_agents", return_value=agents),
            patch.object(planner, "_run_skill", side_effect=knowledge_result),
            patch.object(planner, "_phase3_answer", return_value="杭州一日游"),
            patch.object(planner, "execute_skill", side_effect=itinerary_result) as itinerary_skill,
        ):
            result = await planner.run("杭州一日游", {"form": form})

        self.assertTrue(result.success, result.error)
        legacy_parser.assert_not_awaited()
        self.assertEqual(result.data["intent"]["days"], 1)
        self.assertEqual(inputs["weather"]["days"], 1)
        self.assertEqual(len({id(context) for context in inputs.values()}), 3)
        self.assertEqual(result.data["agent_status"]["weather"]["status"], "unavailable")
        self.assertEqual(result.data["hotels"]["hotels"][0]["name"], "湖滨酒店")
        self.assertEqual(result.data["attractions"]["pois"][0]["name"], "城市博物馆")
        self.assertEqual(result.data["schedule"]["days"][0]["date"], travel_date.isoformat())
        _, itinerary_args, _ = itinerary_skill.await_args.args
        self.assertNotIn("虚构晴天", str(itinerary_args["weather_data"]))
        self.assertIn("城市博物馆", str(itinerary_args["attractions"]))
        self.assertEqual(itinerary_args["hotel_anchor"], "湖滨商圈")

    async def test_weather_timeout_retries_only_the_weather_branch(self):
        form = PlanForm(destination="杭州市")
        planner = PlannerAgent()
        retryable_weather = AgentResult(
            agent_name="weather", success=False, data={},
            metadata={"status": "unavailable", "retryable": True},
        )
        recovered_weather = AgentResult(
            agent_name="weather", success=True, data={"by_date": {"2026-12-03": {"dayweather": "阴"}}},
            metadata={"status": "ok", "source": "amap"},
        )
        hotel_unavailable = AgentResult(
            agent_name="hotel", success=False, data={},
            metadata={"status": "unavailable", "retryable": True},
        )
        agents = {
            "weather": SimpleNamespace(run=AsyncMock(side_effect=[retryable_weather, recovered_weather])),
            "hotel": SimpleNamespace(run=AsyncMock(return_value=hotel_unavailable)),
            "attraction": SimpleNamespace(run=AsyncMock(return_value=AgentResult(
                agent_name="attraction", success=True, data={"pois": []}, metadata={"status": "empty"},
            ))),
        }

        with (
            patch.object(planner, "_get_agents", return_value=agents),
            patch.object(planner, "_run_skill", side_effect=knowledge_result),
            patch.object(planner, "_phase2_schedule", return_value={}),
            patch.object(planner, "_phase3_answer", return_value="杭州攻略"),
        ):
            result = await planner.run("杭州规划", {"form": form})

        self.assertTrue(result.success, result.error)
        self.assertEqual(agents["weather"].run.await_count, 2)
        agents["hotel"].run.assert_awaited_once()
        agents["attraction"].run.assert_awaited_once()
        self.assertEqual(result.data["agent_status"]["weather"]["source"], "amap")
        self.assertEqual(result.data["agent_status"]["hotels"]["status"], "unavailable")

    async def test_distinct_search_queries_keep_their_own_results(self):
        prefix = "共同查询前缀" * 5
        queries = [prefix + "甲", prefix + "乙"]
        planner = PlannerAgent()
        workers = {
            name: SimpleNamespace(run=AsyncMock(return_value=AgentResult(
                agent_name=name, success=True, data={}, metadata={"status": "empty"},
            )))
            for name in ("weather", "hotel", "attraction")
        }

        with (
            patch.object(planner, "_analyze_intent", return_value={
                "destination": "杭州市", "search_queries": queries,
            }),
            patch.object(planner, "_get_agents", return_value=workers),
            patch.object(planner, "_run_skill", side_effect=knowledge_result),
            patch.object(planner, "_phase3_answer", return_value="杭州攻略"),
        ):
            result = await planner.run("杭州旅游查询")

        self.assertTrue(result.success, result.error)
        self.assertEqual(set(result.data["search"]), set(queries))


async def knowledge_result(name, arguments):
    return AgentResult(agent_name="planner", success=True, data={"topic": arguments["topic"]})


async def itinerary_result(name, arguments, context):
    start_date = arguments["dates"].split("~", 1)[0]
    return {"days": [{"date": start_date, "schedule": []}]}
