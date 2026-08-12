# travel_agent/agents/planner.py
"""Planner Agent — 全链路：意图分析→3 Agent 并行查询→概况规划→逐天行程→最终回答"""

import asyncio
import json
import time
from .base import BaseAgent, AgentResult
from .weather_agent import WeatherAgent
from .hotel_agent import HotelAgent
from .attraction_agent import AttractionAgent


def _weekday_cn(weekday: int) -> str:
    return ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"][weekday]


def _extract_json(text: str, default: dict = None) -> dict:
    """三级 JSON 提取：直接解析 → 提取```json``` → 提取{...} → 模板兜底。"""
    if default is None: default = {}
    try: return json.loads(text)
    except (json.JSONDecodeError, TypeError): pass
    import re
    m = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', text, re.DOTALL)
    if m:
        try: return json.loads(m.group(1))
        except (json.JSONDecodeError, TypeError): pass
    m = re.search(r'(\{.*\}|\[.*\])', text, re.DOTALL)
    if m:
        try: return json.loads(m.group(1))
        except (json.JSONDecodeError, TypeError): pass
    return default


# ── 行程生成工具函数 ──

def _build_day_list(dates_str: str) -> list[dict]:
    parts = dates_str.split("~")
    if len(parts) != 2: return [{"date": dates_str, "day_index": 0}]
    import datetime as _dt
    try:
        s = _dt.date.fromisoformat(parts[0].strip())
        e = _dt.date.fromisoformat(parts[1].strip())
    except ValueError: return [{"date": dates_str, "day_index": 0}]
    days, wds = [], ["星期一","星期二","星期三","星期四","星期五","星期六","星期日"]
    while s <= e:
        days.append({"date": s.isoformat(), "day_index": len(days), "day_of_week": wds[s.weekday()]})
        s += _dt.timedelta(days=1)
    return days


def _zone_hint(idx: int, total: int, dest: str) -> str:
    if idx == 0: return "以到达和安顿为主，安排酒店周边轻松活动"
    if idx == total - 1: return "以轻松收尾为主，预留返程时间"
    return {1:"市中心核心景点", 2:"市中心次要景点/特色街区", 3:"近郊自然风光", 4:"远郊深度体验"}.get(idx, f"继续探索{dest}")


async def _verify_distances(dest: str, days: list[dict]) -> list[str]:
    """高德 geocode + 距离矩阵 → 驾车>90min 报警。"""
    places = set()
    for d in (days or []):
        for a in d.get("schedule", []):
            loc = a.get("location", "")
            if loc and len(loc) > 2: places.add(loc[:50])
    if len(places) < 2: return []
    from ..config import AMAP_API_KEY
    import requests as _req
    coords = {}
    for p in list(places)[:15]:
        try:
            r = _req.get("https://restapi.amap.com/v3/geocode/geo", params={"key": AMAP_API_KEY, "address": f"{dest}{p[:30]}", "city": dest}, timeout=3)
            gc = r.json().get("geocodes", [])
            if gc: coords[p] = gc[0]["location"]
        except Exception: continue
    if len(coords) < 2: return []
    locs = list(coords.values())[:10]
    ol = "|".join(locs)
    try:
        r = _req.get("https://restapi.amap.com/v3/distance", params={"key": AMAP_API_KEY, "origins": ol, "destination": ol, "type": "1"}, timeout=5)
        names = list(coords.keys())[:10]
        warnings = []
        for i, row in enumerate(r.json().get("results", [])):
            for j, el in enumerate(row.get("elements", [])):
                dur = int(el.get("duration", 0))
                if i != j and dur > 5400:
                    warnings.append(f"⚠️ {names[i]} → {names[j]} 驾车 {int(el.get('distance',0))//1000}km/{dur//60}min，应避免同日安排")
        return warnings[:5]
    except Exception: return []


class PlannerAgent(BaseAgent):
    """Planner — 意图分析 → 3 Agent 并行 → 概况规划 → 逐天行程 → 最终回答"""

    name = "planner"
    description = "旅行规划主控 Agent"
    skill_names = ["poi_search", "knowledge_query", "itinerary_generate"]

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)
        self._sub_agents = {}

    def _get_agents(self) -> dict:
        if not self._sub_agents:
            self._sub_agents = {
                "weather": WeatherAgent(self.llm_client, self.mcp_manager),
                "hotel": HotelAgent(self.llm_client, self.mcp_manager),
                "attraction": AttractionAgent(self.llm_client, self.mcp_manager),
            }
        return self._sub_agents

    async def run(self, task: str, context: dict = None) -> AgentResult:
        if context is None: context = {}
        context["raw_query"] = task
        t0 = time.time()

        # 加载偏好记忆
        uid = context.get("user_id", "")
        mem_ctx = ""
        if uid and uid != "anonymous":
            try:
                from ..memory import MemoryManager
                mm = MemoryManager()
                mems = mm.search_memory(uid, min_importance=1)
                if mems: mem_ctx += "[偏好]\n" + "\n".join(f"- {m['memory_value']}" for m in mems[:5]) + "\n\n"
            except Exception: pass

        try:
            intent = await self._analyze_intent(task, mem_ctx)
            if "error" in intent:
                return AgentResult(agent_name=self.name, success=False, error=intent["error"])
            context.update(intent)

            # Phase 1: 3 Agent 并行
            results = await self._phase1(intent, context)
            context.update({f"{k}_data": v for k, v in results.items()})

            # Phase 2: 行程生成
            schedule_data = await self._phase2_schedule(context)
            context["schedule_data"] = schedule_data

            # Phase 3: 最终回答
            sc = context.get("stream_callback")
            answer = await self._phase3_answer(task, intent, results, schedule_data, sc)

            return AgentResult(agent_name=self.name, success=True, data={
                "intent": intent, "weather": results.get("weather", {}),
                "attractions": results.get("attraction", {}), "hotels": results.get("hotel", {}),
                "search": results.get("search", {}), "recommendation": results.get("recommendation", {}),
                "schedule": schedule_data, "final_answer": answer,
            }, metadata={"elapsed_seconds": round(time.time() - t0, 2)})
        except Exception as e:
            self.logger.error("规划异常", e)
            return AgentResult(agent_name=self.name, success=False, error=str(e))

    # ── Step 1: 意图分析 ──
    async def _analyze_intent(self, query: str, mem: str = "") -> dict:
        self.logger.start("Step 1: 意图分析")
        from datetime import date; from ..llm.client import call_llm_json
        today = date.today()
        sp = f"今天是 {today.year}年{today.month}月{today.day}日（{_weekday_cn(today.weekday())}）。\n{mem}提取旅行参数。返回 JSON：{{\"destination\":\"\",\"origin\":\"\",\"dates\":\"YYYY-MM-DD~YYYY-MM-DD\",\"days\":5,\"budget\":0,\"travelers\":1,\"interests\":[],\"area_preference\":\"\",\"budget_per_night\":0,\"missing_info\":[],\"search_queries\":[]}}"
        try:
            r = call_llm_json([{"role":"system","content":sp},{"role":"user","content":query}], temperature=0.3)
            intent = _extract_json(r.choices[0].message.content, {"error":"JSON解析失败"})
            if "error" in intent: return intent
            intent.setdefault("days",5); intent.setdefault("travelers",1); intent.setdefault("interests",[]); intent.setdefault("search_queries",[]); intent.setdefault("missing_info",[])
            d = intent.get("destination","")
            if d and not intent["search_queries"]: intent["search_queries"] = [f"{d}旅游攻略", f"{d}必去景点", f"{d}美食推荐"]
            dates = intent.get("dates","")
            if "~" in dates:
                p = dates.split("~"); intent["check_in"] = p[0].strip(); intent["check_out"] = p[1].strip() if len(p)>1 else ""
            self.logger.done("意图分析完成", {"dest":d,"days":intent.get("days")})
            return intent
        except Exception as e: return {"error": f"意图分析失败: {e}"}

    # ── Step 2: 3 Agent 并行查询 ──
    async def _phase1(self, intent: dict, ctx: dict) -> dict:
        self.logger.start("Phase 1: 3 Agent 并行查询")
        ag = self._get_agents(); d = intent.get("destination","")
        total_budget = intent.get("budget", 0) or 0
        days = intent.get("days", 5) or 5
        bpn = intent.get("budget_per_night", 0) or 0
        # 默认每晚预算 = 总预算/天数/2（住宿约占一半）
        if not bpn and total_budget > 0:
            bpn = total_budget // days // 2
        # 默认区域 = 目的地本身
        area = intent.get("area_preference", "") or d

        shared = {"destination":d,"dates":intent.get("dates",""),"interests":intent.get("interests",[]),
                  "check_in":intent.get("check_in",""),"check_out":intent.get("check_out",""),
                  "area_preference":area,"budget_per_night":bpn}

        tasks = {
            "weather": ("weather", ag["weather"].run(f"查询{d}天气", shared)),
            "hotel": ("hotel", ag["hotel"].run(f"搜索{d}酒店", shared)),
            "attraction": ("attraction", ag["attraction"].run(f"搜索{d}景点", shared)),
            "recommendation": ("recommendation", self._run_skill("knowledge_query", {"topic":f"{d}旅行穿衣/文化/安全/打包建议","extra_context":f"目的地:{d},日期:{intent.get('dates','')}"})),
        }
        # 联网搜索由 Planner 直接调 skill
        if intent.get("search_queries"):
            for q in intent["search_queries"][:3]:
                tasks[f"search_{q[:20]}"] = ("search", self._run_skill("knowledge_query",
                    {"topic": q, "extra_context": f"目的地: {d}"}))

        results = {}
        async def _do(name, coro, t=60):
            try: return name, await asyncio.wait_for(coro, timeout=t)
            except asyncio.TimeoutError: return name, AgentResult(agent_name=name, success=False, error="超时")
            except Exception as e: return name, AgentResult(agent_name=name, success=False, error=str(e))

        gathered = await asyncio.gather(*[_do(n, c) for n, c in tasks.values()], return_exceptions=True)
        for item in gathered:
            if isinstance(item, tuple) and len(item) == 2:
                n, r = item; results[n] = r.data if isinstance(r, AgentResult) and r.success and r.data else r

        self.logger.done("Phase 1 完成", {k: "ok" for k in results})
        return results

    async def _run_skill(self, name: str, args: dict) -> AgentResult:
        try: d = await self.execute_skill(name, args, {}); return AgentResult(agent_name="planner", success=True, data=d)
        except Exception as e: return AgentResult(agent_name="planner", success=False, error=str(e))

    # ── Step 3: 行程生成 ──
    async def _phase2_schedule(self, ctx: dict) -> dict:
        dest = ctx.get("destination",""); origin = ctx.get("origin",""); dates = ctx.get("dates","")
        interests = ctx.get("interests",[]); stream_cb = ctx.get("stream_callback")
        weather = ctx.get("weather_data",{}); attractions = ctx.get("attraction_data",{})
        hotel = ctx.get("hotel_data",{})
        if not dest or not dates: return {}

        day_list = _build_day_list(dates); total = len(day_list)
        # 从 weather_data 中提取 forecasts（兼容 weather_current/forecast 嵌套）
        ws = ""
        wf_data = weather.get("weather_forecast", weather) if isinstance(weather, dict) else {}
        if isinstance(wf_data, dict):
            forecasts = wf_data.get("forecasts", [])
            if forecasts and isinstance(forecasts, list):
                parts = []
                for f in forecasts[:7]:
                    if isinstance(f, dict):
                        d = f.get("date",""); dw = f.get("dayweather",""); dt = f.get("daytemp","")
                        nw = f.get("nightweather",""); nt = f.get("nighttemp","")
                        parts.append(f"{d}: {dw}/{nw} {dt}~{nt}°C")
                ws = "; ".join(parts) if parts else ""
            if not ws:
                ws = wf_data.get("summary", "") or ""
        if not ws or '{"error"' in str(ws):
            ws = "天气暂不可用"
        ws = ws[:300] if ws else "暂无"
        at = json.dumps(attractions, ensure_ascii=False)[:1000] if attractions else "暂无"
        its = ", ".join(interests) if interests else ""

        if total <= 1:
            r = await self._gen_day(dest, origin, day_list[0], total, ws, at, its, "")
            return {"days": [r]} if r else {}

        # 概况规划
        pc = ""
        try:
            from ..llm.client import call_llm_json
            resp = call_llm_json([
                {"role":"system","content":"为多日行程分配每日主题和节奏。返回: {\"plan\":[{\"day\":1,\"theme\":\"\",\"focus\":\"\",\"pace\":\"轻松/适中/紧凑\"}]}"},
                {"role":"user","content":f"{dest}{total}天|兴趣:{its}\n天气:{ws}\n景点:{at[:800]}\n要求:主题不同,节奏有张有弛。"}], temperature=0.3)
            p = json.loads(resp.choices[0].message.content)
            pc = "整体规划:\n"+"\n".join(f"  Day{x['day']}:{x.get('theme','')}({x.get('pace','适中')})-{x.get('focus','')}" for x in p.get("plan",[]))
            if stream_cb: stream_cb("\n## 概况规划完成\n")
        except Exception: pass

        # 逐天串行
        all_days, prev = {}, pc
        for d in day_list:
            r = await self._gen_day(dest, origin, d, total, ws, at, its, prev)
            if r:
                prev += f" 第{d['day_index']+1}天:" + json.dumps(r, ensure_ascii=False)[:200]
                all_days[d["day_index"]] = r
                if stream_cb: stream_cb(f"\n\n## Day {d['day_index']+1} 已生成\n")

        sorted_days = [all_days[i] for i in sorted(all_days.keys())]
        warns = []
        try: warns = await _verify_distances(dest, sorted_days)
        except Exception: pass
        self.logger.done("行程生成完成", {"days":len(sorted_days)})
        return {"destination":dest,"dates":dates,"days":sorted_days,"distance_warnings":warns}

    async def _gen_day(self, dest, origin, di, total, weather, attractions, interests, prev):
        zone = _zone_hint(di["day_index"], total, dest)
        r = await self.execute_skill("itinerary_generate", {
            "destination":dest,"origin":origin,"dates":f"{di['date']}~{di['date']}",
            "weather_data":weather,"attractions":attractions,"interests":interests,
            "single_day":True,"zone_hint":zone,"previous_days":prev[:500] if prev else "",
            "day_of_week":di.get("day_of_week",""),
        }, {})
        return r.get("days",[{}])[0] if isinstance(r,dict) and "days" in r else r

    # ── Step 4: 最终回答 ──
    async def _phase3_answer(self, query, intent, results, schedule, stream_cb=None) -> str:
        from ..llm.client import call_llm_stream, call_llm
        d = intent.get("destination",""); o = intent.get("origin","")
        dates = intent.get("dates",""); days = intent.get("days",5)
        b = intent.get("budget",0); its = intent.get("interests",[])

        def _s(data, n=500):
            if data is None: return "暂无"
            if hasattr(data,'data') and data.data is not None: data = data.data
            if isinstance(data,str): return data[:n]
            if isinstance(data,dict):
                if "error" in data and len(data)<=2: return "暂无"
                return json.dumps(data,ensure_ascii=False)[:n]
            return str(data)[:n]

        wt=_s(results.get("weather"),400); pt=_s(results.get("attraction"),600)
        ht=_s(results.get("hotel"),500); st=_s(results.get("search"),600)
        rt=_s(results.get("recommendation"),500); sch=_s(schedule,2000)

        if isinstance(schedule,dict) and schedule.get("distance_warnings"):
            sch += "\n\n[距离警告]\n"+"\n\n".join(schedule["distance_warnings"])

        up = (f"用户需求：{query}\n出发地：{o}|目的地：{d}|日期：{dates}|{days}天"
              +(f"|预算：{b}元" if b else "")+f"\n兴趣：{', '.join(its)}\n\n"
              f"天气：{wt}\n景点：{pt}\n酒店：{ht}\n搜索：{st}\n建议：{rt}\n行程：{sch}\n\n"
              f"生成一份简洁实用的{d}{days}天旅行攻略。Markdown，不超过2000字。")
        if len(up) > 4000: up = up[:4000]+"\n...(截断)"

        try:
            if stream_cb:
                full = ""
                for chunk in call_llm_stream([{"role":"system","content":"你是旅行规划师。基于数据生成攻略。Markdown格式。"},{"role":"user","content":up}], temperature=0.3):
                    full += chunk; stream_cb(chunk)
                return full
            r = call_llm([{"role":"system","content":"你是旅行规划师。基于数据生成攻略。Markdown。"},{"role":"user","content":up}], temperature=0.3)
            return r.choices[0].message.content
        except Exception as e: return f"生成失败: {e}\n\n数据已就绪。"


async def plan_travel(query: str, llm_client=None, mcp_manager=None) -> AgentResult:
    return await PlannerAgent(llm_client=llm_client, mcp_manager=mcp_manager).run(query)


def plan_travel_sync(query: str, llm_client=None, mcp_manager=None) -> AgentResult:
    return asyncio.run(plan_travel(query, llm_client, mcp_manager))
