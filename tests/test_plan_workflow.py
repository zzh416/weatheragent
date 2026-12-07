import asyncio
import json
from datetime import date, timedelta
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from travel_agent.agents.base import AgentResult
from travel_agent.agents.planner import PlannerAgent, _with_daily_lodging
from travel_agent.schema.request import PlanForm


class PlannerWorkflowTests(IsolatedAsyncioTestCase):
    def test_lodging_stays_unnamed_without_a_verified_hotel_and_skips_day_trips(self):
        first = itinerary_day("2026-12-08", "六朝博物馆")
        last = itinerary_day("2026-12-09", "南京南站")
        last["schedule"][0].update(activity="乘高铁返程", transport="高铁")

        day_trip = {"days": [first]}
        self.assertEqual(_with_daily_lodging(day_trip, "查询到的酒店"), day_trip)
        plan = _with_daily_lodging({"days": [first, last]}, "")
        self.assertNotIn("location", plan["days"][0]["schedule"][0])
        self.assertIn("住宿待定", plan["days"][0]["schedule"][0]["tips"])
        self.assertEqual(plan["days"][1]["schedule"][1]["transport"], "高铁")

    async def test_history_and_room_type_do_not_constrain_hotel_search(self):
        form = PlanForm(destination="南京市，江苏省", notes="大床房  下雨天选择室内活动")
        for area in ("市南区", "大床房", "室内活动"):
            with self.subTest(area=area), patch("travel_agent.llm.client.call_llm_json", return_value=SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({"area_preference": area})))],
            )):
                intent = await PlannerAgent()._form_intent(form, "此前的住宿区域是市南区")
            self.assertEqual(intent["area_preference"], "")
            self.assertIn("大床房", intent["notes"])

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

    async def test_five_day_plan_runs_agents_in_parallel_and_uses_one_planning_call(self):
        travel_date = date.today() + timedelta(days=1)
        trip_dates = [(travel_date + timedelta(days=offset)).isoformat() for offset in range(5)]
        form = PlanForm(
            destination="杭州市，浙江省",
            start_date=travel_date,
            end_date=travel_date + timedelta(days=4),
            budget=2500,
            travelers=2,
        )
        planner = PlannerAgent()
        all_started = asyncio.Event()
        inputs = {}
        streamed = []

        def agent_result(name, payload, **metadata):
            async def run(task, context):
                inputs[name] = context
                if len(inputs) == 4:
                    all_started.set()
                await asyncio.wait_for(all_started.wait(), timeout=2)
                return AgentResult(agent_name=name, success=True, data=payload, metadata=metadata)

            return SimpleNamespace(run=run)

        agents = {
            "weather": agent_result(
                "weather",
                {"by_date": {travel_date.isoformat(): {"dayweather": "虚构晴天", "daytemp": "99"}}},
                status="unavailable",
                source="amap",
                verified=False,
            ),
            "hotel": agent_result(
                "hotel", {"hotels": [{"name": "湖滨酒店", "area": "湖滨商圈"}]},
                status="ok", source="other_verified_mcp", verified=True,
            ),
            "attraction": agent_result(
                "attraction", {"pois": [{"name": "城市博物馆", "type": "室内"}]},
                status="ok", source="amap", verified=True,
            ),
        }
        recommendation = agent_result("knowledge", {"topic": "城市文化"}, source="llm")
        itinerary = {
            "days": [itinerary_day(day, f"城市博物馆展区{index}") for index, day in enumerate(trip_dates)],
            "overview": "杭州五日游概览",
            "tips": ["请提前预约博物馆"],
        }
        first_day = itinerary["days"][0]["schedule"]
        first_day[:0] = [
            {"time": "上午", "activity": "乘高铁抵达杭州东站", "location": "杭州东站", "transport": "高铁"},
            {"time": "中午", "activity": "入住误选酒店", "location": "误选酒店", "transport": "从杭州东站步行5分钟"},
        ]
        first_day[-1].update(transport="从误选酒店步行5分钟", tips="返回误选酒店休息")
        ranked_hotels = [{"name": "湖滨酒店", "itinerary_proximity": {
            "average_km": 2.0, "days": [{"date": trip_dates[0]}],
            "nearest_place": "城市博物馆展区0", "nearest_km": 1.0,
        }}]
        with (
            patch.object(planner, "_analyze_intent", return_value=form.to_intent()) as legacy_parser,
            patch.object(planner, "_get_agents", return_value=agents),
            patch.object(planner, "_run_knowledge", side_effect=recommendation.run),
            patch.object(planner, "execute_skill", return_value=itinerary) as itinerary_skill,
            patch("travel_agent.agents.planner._verify_distances", return_value=[]),
            patch("travel_agent.agents.planner.rank_hotels_for_itinerary", return_value=ranked_hotels) as rank_lodging,
            patch("travel_agent.llm.client.call_llm_json") as separate_json,
            patch("travel_agent.llm.client.call_llm") as separate_answer,
            patch("travel_agent.llm.client.call_llm_stream", return_value=iter(())) as separate_stream,
        ):
            result = await planner.run("杭州五日游", {"form": form, "stream_callback": streamed.append})

        self.assertTrue(result.success, result.error)
        legacy_parser.assert_not_awaited()
        self.assertEqual(result.data["intent"]["days"], 5)
        self.assertEqual(inputs["weather"]["days"], 5)
        self.assertEqual(len({id(context) for context in inputs.values()}), 4)
        self.assertEqual(result.data["agent_status"]["weather"]["status"], "unavailable")
        self.assertEqual(result.data["hotels"]["hotels"][0]["name"], "湖滨酒店")
        self.assertEqual(result.data["attractions"]["pois"][0]["name"], "城市博物馆")
        self.assertEqual([day["date"] for day in result.data["schedule"]["days"]], trip_dates)
        self.assertTrue(all(day["weather_summary"] == "暂无已核实预报" for day in result.data["schedule"]["days"]))
        itinerary_skill.assert_awaited_once()
        _, itinerary_args, _ = itinerary_skill.await_args.args
        self.assertIs(itinerary_args["single_day"], False)
        self.assertEqual([day["date"] for day in itinerary_args["trip_days"]], trip_dates)
        self.assertNotIn("虚构晴天", str(itinerary_args["weather_data"]))
        self.assertIn("城市博物馆", str(itinerary_args["attractions"]))
        self.assertEqual(itinerary_args["hotel_anchor"], "")
        self.assertEqual(json.loads(itinerary_args["hotel"]), [])
        self.assertEqual([day["date"] for day in rank_lodging.await_args.args[1]], trip_dates)
        self.assertEqual(result.data["hotels"]["hotels"], ranked_hotels)
        plan_days = result.data["schedule"]["days"]
        first = plan_days[0]["schedule"]
        self.assertEqual(first[0]["location"], "杭州东站")
        self.assertEqual(first[1]["activity"], "建议办理入住或寄存行李")
        self.assertEqual(first[1]["location"], "湖滨酒店")
        self.assertNotIn("transport", first[2])
        self.assertEqual(plan_days[1]["schedule"][-1]["activity"], "返回酒店休息")
        self.assertEqual(plan_days[-1]["schedule"][0]["activity"], "办理退房")
        self.assertNotIn("误选酒店", result.data["final_answer"])
        self.assertIn("城市博物馆展区0周边可优先查看", result.data["final_answer"])
        self.assertIn("杭州五日游概览", result.data["final_answer"])
        self.assertIn("城市博物馆展区4", result.data["final_answer"])
        self.assertIn("请提前预约博物馆", result.data["final_answer"])
        self.assertNotIn("虚构晴天", result.data["final_answer"])
        self.assertEqual("".join(streamed), result.data["final_answer"])
        separate_json.assert_not_called()
        separate_answer.assert_not_called()
        separate_stream.assert_not_called()

    async def test_batch_repairs_only_missing_and_conflicting_days(self):
        planner = PlannerAgent()
        trip_dates = [f"2027-02-{day:02}" for day in range(5, 10)]
        first, missing, third, conflicting, last = trip_dates
        batch = {"days": [
            itinerary_day(third, "清河坊"),
            itinerary_day(first, "西湖"),
            itinerary_day(last, "良渚博物院"),
            itinerary_day(conflicting, " 西湖 "),
            itinerary_day("2027-02-10", "行程外的景点"),
        ]}

        async def generate(task, args, context, **kwargs):
            if not args["single_day"]:
                return batch, {"skill": "itinerary_generate"}
            day = args["dates"].split("~", 1)[0]
            place = {missing: "京杭大运河", conflicting: "浙江省博物馆"}[day]
            return {"days": [itinerary_day(day, place)]}, {"skill": "itinerary_generate"}

        with (
            patch.object(planner, "execute_task", side_effect=generate) as generation,
            patch("travel_agent.agents.planner._verify_distances", return_value=[]),
            patch("travel_agent.llm.client.call_llm_json"),
        ):
            schedule = await planner._phase2_schedule({
                "destination": "杭州市",
                "origin": "上海市",
                "dates": f"{first}~{last}",
                "notes": "晚上不安排太晚",
                "budget": 2500,
                "travelers": 2,
                "area_preference": "湖滨",
                "weather_data": {"by_date": {missing: {"dayweather": "小雨", "daytemp": "12"}}},
            })

        self.assertEqual([day["date"] for day in schedule["days"]], trip_dates)
        self.assertEqual([day["schedule"][0]["location"] for day in schedule["days"]], [
            "西湖", "京杭大运河", "清河坊", "浙江省博物馆", "良渚博物院",
        ])
        self.assertEqual(schedule["days"][1]["weather_summary"], "小雨，白天 12℃")
        self.assertEqual(generation.await_count, 3)
        batch_args = generation.await_args_list[0].args[1]
        self.assertIs(batch_args["single_day"], False)
        self.assertEqual(batch_args["origin"], "上海市")
        self.assertEqual(batch_args["hotel_anchor"], "湖滨")
        self.assertEqual(batch_args["notes"], "晚上不安排太晚")
        self.assertIn("2500", batch_args["budget_info"])
        for call in generation.await_args_list[1:]:
            repair_args = call.args[1]
            self.assertIs(repair_args["single_day"], True)
            self.assertIn(repair_args["dates"].split("~", 1)[0], {missing, conflicting})
            self.assertIn("西湖", repair_args["previous_days"])
            self.assertIn("良渚博物院", repair_args["previous_days"])

    async def test_unusable_batch_keeps_dates_without_fanning_out_to_single_day_calls(self):
        planner = PlannerAgent()
        trip_dates = [f"2027-02-{day:02}" for day in range(5, 10)]
        batch = {"days": [itinerary_day("2027-02-10", "行程外的景点"), {"date": trip_dates[0], "schedule": []}]}
        with (
            patch.object(planner, "execute_task", return_value=(batch, {"skill": "itinerary_generate"})) as generation,
            patch("travel_agent.agents.planner._verify_distances", return_value=[]),
            patch("travel_agent.llm.client.call_llm_json"),
        ):
            schedule = await planner._phase2_schedule({
                "destination": "杭州市", "dates": f"{trip_dates[0]}~{trip_dates[-1]}",
            })

        generation.assert_awaited_once()
        self.assertEqual([day["date"] for day in schedule["days"]], trip_dates)
        self.assertTrue(all(day["schedule"] == [] for day in schedule["days"]))

    async def test_batch_keeps_distinct_activities_and_replaces_only_the_repeated_sight(self):
        planner = PlannerAgent()
        first_date, second_date = "2027-02-05", "2027-02-06"
        second_day = itinerary_day(second_date, "西湖")
        second_day["schedule"].append({"time": "下午", "activity": "参观", "location": "浙江省博物馆"})
        batch = {"days": [itinerary_day(first_date, "西湖"), second_day]}
        with (
            patch.object(planner, "execute_task", return_value=(batch, {"skill": "itinerary_generate"})) as generation,
            patch("travel_agent.agents.planner._verify_distances", return_value=[]),
        ):
            schedule = await planner._phase2_schedule({
                "destination": "杭州市", "dates": f"{first_date}~{second_date}",
            })

        generation.assert_awaited_once()
        original = schedule["days"][0]["schedule"][0]
        flex_time, retained = schedule["days"][1]["schedule"]
        self.assertEqual(original["location"], "西湖")
        self.assertEqual(retained["location"], "浙江省博物馆")
        self.assertEqual(flex_time["time"], "上午")
        self.assertFalse(flex_time.get("location"))
        self.assertRegex(flex_time["activity"], "机动|自由活动")

    async def test_eight_day_plan_preserves_earlier_locations_across_batches(self):
        planner = PlannerAgent()
        trip_dates = [f"2027-02-{day:02}" for day in range(1, 9)]

        async def generate(task, args, context, **kwargs):
            days = [itinerary_day(day["date"], f"景点-{day['date']}") for day in args["trip_days"]]
            return {"days": days}, {"skill": "itinerary_generate"}

        with (
            patch.object(planner, "execute_task", side_effect=generate) as generation,
            patch("travel_agent.agents.planner._verify_distances", return_value=[]),
        ):
            schedule = await planner._phase2_schedule({
                "destination": "杭州市", "dates": f"{trip_dates[0]}~{trip_dates[-1]}",
            })

        self.assertEqual([day["date"] for day in schedule["days"]], trip_dates)
        self.assertEqual(generation.await_count, 2)
        primary_calls = [call.args[1] for call in generation.await_args_list]
        self.assertTrue(all(call["single_day"] is False for call in primary_calls))
        self.assertEqual([len(call["trip_days"]) for call in primary_calls], [7, 1])
        self.assertIn(f"景点-{trip_dates[0]}", primary_calls[1]["previous_days"])
        self.assertIn(f"景点-{trip_dates[6]}", primary_calls[1]["previous_days"])

    async def test_single_day_final_batch_is_repaired_when_its_sight_is_already_reserved(self):
        planner = PlannerAgent()
        trip_dates = [f"2027-02-{day:02}" for day in range(1, 9)]
        first_batch = {"days": [itinerary_day(day, f"景点-{day}") for day in trip_dates[:7]]}
        duplicate = {"days": [itinerary_day(trip_dates[-1], f"景点-{trip_dates[0]}")]}
        repaired = {"days": [itinerary_day(trip_dates[-1], "北高峰")]}
        with (
            patch.object(planner, "execute_task", side_effect=[
                (first_batch, {"skill": "itinerary_generate"}),
                (duplicate, {"skill": "itinerary_generate"}),
                (repaired, {"skill": "itinerary_generate"}),
            ]) as generation,
            patch("travel_agent.agents.planner._verify_distances", return_value=[]),
        ):
            schedule = await planner._phase2_schedule({
                "destination": "杭州市", "dates": f"{trip_dates[0]}~{trip_dates[-1]}",
            })

        self.assertEqual(generation.await_count, 3)
        repair_args = generation.await_args.args[1]
        self.assertIs(repair_args["single_day"], True)
        self.assertEqual(repair_args["trip_days"][0]["date"], trip_dates[-1])
        self.assertIn(f"景点-{trip_dates[0]}", repair_args["previous_days"])
        self.assertEqual(schedule["days"][-1]["schedule"][0]["location"], "北高峰")

    async def test_legacy_pending_date_uses_markdown_without_generating_a_dated_schedule(self):
        planner = PlannerAgent()
        workers = {
            name: SimpleNamespace(run=AsyncMock(return_value=AgentResult(
                agent_name=name, success=True, data={}, metadata={"status": "empty"},
            )))
            for name in ("weather", "hotel", "attraction")
        }
        answer = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="日期待定的攻略"))])
        with (
            patch.object(planner, "_analyze_intent", return_value={"destination": "杭州市", "dates": "待定"}),
            patch.object(planner, "_get_agents", return_value=workers),
            patch.object(planner, "_run_knowledge", side_effect=knowledge_result),
            patch.object(planner, "execute_task", return_value=(
                {"days": [itinerary_day("待定", "西湖")]}, {"skill": "itinerary_generate"},
            )) as generation,
            patch("travel_agent.llm.client.call_llm", return_value=answer) as legacy_answer,
        ):
            result = await planner.run("杭州市旅游，日期待定")

        self.assertTrue(result.success, result.error)
        self.assertEqual(result.data["schedule"], {})
        self.assertIn("日期待定的攻略", result.data["final_answer"])
        generation.assert_not_awaited()
        legacy_answer.assert_called_once()

    async def test_weather_timeout_retries_only_the_weather_branch(self):
        form = PlanForm(destination="杭州市")
        planner = PlannerAgent()
        retryable_weather = AgentResult(
            agent_name="weather", success=False, data={},
            metadata={"status": "unavailable", "retryable": True},
        )
        recovered_weather = AgentResult(
            agent_name="weather", success=True, data={"by_date": {"2026-12-03": {"dayweather": "阴"}}},
            metadata={"status": "ok", "source": "amap", "verified": True},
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
            patch.object(planner, "_run_knowledge", side_effect=knowledge_result),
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
            patch.object(planner, "_run_knowledge", side_effect=knowledge_result),
            patch.object(planner, "_phase3_answer", return_value="杭州攻略"),
        ):
            result = await planner.run("杭州旅游查询")

        self.assertTrue(result.success, result.error)
        self.assertEqual(set(result.data["search"]), set(queries))


async def knowledge_result(_request, arguments):
    return AgentResult(agent_name="planner", success=True, data={"topic": arguments["topic"]})


def itinerary_day(day, location):
    return {
        "date": day,
        "weather_summary": "虚构晴天",
        "schedule": [{"time": "上午", "activity": "参观", "location": location, "transport": "步行", "tips": ""}],
    }
