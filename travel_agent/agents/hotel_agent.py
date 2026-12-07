# travel_agent/agents/hotel_agent.py
"""Hotel Agent — 酒店搜索（SerpAPI → LLM 降级）+ 条件筛选"""
from ..skills.hotel_district import resolve_district, verify_hotel_districts
from .base import BaseAgent, AgentResult


class HotelAgent(BaseAgent):
    name = "hotel"
    description = "酒店 Agent — 搜索 + 按预算/区域筛选"

    async def run(self, task: str, context: dict) -> AgentResult:
        dest = context.get("destination", "")
        if not dest:
            return AgentResult(
                agent_name=self.name, success=False, error="缺少目的地",
                metadata={"status": "unavailable", "source": "none"},
            )

        area = (context.get("area_preference") or "").strip()
        terms = tuple(term for term in (dest, area, *(context.get("interests") or [])) if isinstance(term, str) and term)
        search_args = {
            "destination": dest,
            "check_in": context.get("check_in", ""),
            "check_out": context.get("check_out", ""),
            "adults": context.get("travelers", 1),
        }
        if area:
            search_args["area_preference"] = area
        data, provenance = await self.execute_task(task, search_args, context, result_key="hotels", terms=terms)
        if provenance["source"] == "hotel":
            provenance["source"] = "serpapi"
        result = self.collection_result(data, provenance, "hotels", f"搜索了{dest}酒店")
        if not result.success or not result.data["hotels"]:
            return result
        if provenance["source"] == "llm":
            result.data["hotels"] = [
                {key: hotel[key] for key in ("name", "location", "type") if key in hotel}
                for hotel in result.data["hotels"]
            ]
            return result

        budget = context.get("budget_per_night") or 0
        if not (budget or area):
            return result

        place = context.get("destination_label") or dest
        district = await resolve_district(place, area) if area else {"status": "not_found"}
        filter_by_district = district["status"] in {"resolved", "unavailable"}
        filtered, filtering = await self.execute_task(f"按住宿条件筛选酒店。\n{task}", {
            "hotels_data": result.data["hotels"],
            "max_price": budget,
            "location_keyword": "" if filter_by_district else area,
        }, context, result_key="filtered", terms=terms)
        if isinstance(filtered, dict) and isinstance(filtered.get("filtered"), list) and not filtered.get("error"):
            result.data.update(filtered, hotels=filtered["filtered"])
            result.metadata["filter_skill"] = filtering["skill"]
            if not filtered["filtered"]:
                result.metadata["status"] = "empty"

        if filter_by_district:
            candidates = result.data["hotels"]
            target_code = district.get("adcode")
            if target_code and candidates:
                candidates = await verify_hotel_districts(candidates, place)

            matches = []
            unverified = []
            for hotel in candidates:
                code = hotel.get("adcode")
                if not target_code or not code or not hotel.get("district_source"):
                    unverified.append(hotel)
                elif code == target_code:
                    matches.append(hotel)
            result.data.update(hotels=matches, filtered=matches, count=len(matches), unverified_hotels=unverified)
            result.metadata.update(
                district_filter={
                    "status": district["status"],
                    "name": district.get("name") or area,
                    "adcode": target_code,
                    "unverified_count": len(unverified),
                    "outside_count": len(candidates) - len(matches) - len(unverified),
                },
                status="partial" if unverified else "ok" if matches else "empty",
            )

        return result
