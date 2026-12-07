"""Rank verified lodging candidates against the places in the dated itinerary."""

import asyncio
from math import asin, cos, radians, sin, sqrt

from ..config import AMAP_API_KEY
from .hotel_district import _destination_scope, _location, _query_amap, _records, convert_gps_locations


_MAX_PLACE_LOOKUPS = 6
_TRANSIT_OR_LODGING = ("酒店", "民宿", "客栈", "住宿", "机场", "火车站", "高铁站", "客运站", "地铁站")


def _name_key(name: str) -> str:
    return "".join(name.casefold().split())


def _planned_locations(days: list[dict]) -> dict[str, list[str]]:
    locations = {}
    for day in days:
        names = []
        for stop in day.get("schedule", []):
            name = stop.get("location")
            if isinstance(name, str) and (name := name.strip()) and not any(word in name for word in _TRANSIT_OR_LODGING):
                names.append(name)
        if names:
            locations[day["date"]] = list(dict.fromkeys(names))
    return locations


def _poi_location(poi: dict, city: str, province: str) -> str:
    result_city = poi.get("cityname")
    result_province = poi.get("pname")
    if isinstance(result_city, str) and result_city and result_city.removesuffix("市") != city.removesuffix("市"):
        return ""
    if province and isinstance(result_province, str) and result_province and result_province != province:
        return ""
    return _location(*str(poi.get("location", "")).split(","))


def _hotel_gps(hotel: dict) -> str:
    gps = hotel.get("gps_coordinates")
    return _location(gps.get("longitude"), gps.get("latitude")) if isinstance(gps, dict) else ""


def _distance_km(origin: str, destination: str) -> float:
    lng1, lat1 = map(lambda value: radians(float(value)), origin.split(","))
    lng2, lat2 = map(lambda value: radians(float(value)), destination.split(","))
    haversine = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 12742 * asin(sqrt(min(1.0, haversine)))


async def rank_hotels_for_itinerary(destination: str, days: list[dict], hotels: list[dict], pois: list[dict]) -> list[dict]:
    """Match actual daily stops, then rank by the mean of each day's first and last located stops."""
    city, province = _destination_scope(destination)
    planned = _planned_locations(days)
    gps_points = list(dict.fromkeys(point for hotel in hotels if (point := _hotel_gps(hotel))))[:40]
    if not (AMAP_API_KEY and city and planned and gps_points):
        return hotels

    points = {}
    for poi in pois:
        if isinstance(poi.get("name"), str) and (point := _poi_location(poi, city, province)):
            points.setdefault(_name_key(poi["name"]), set()).add(point)

    resolved = {key: next(iter(candidates)) for key, candidates in points.items() if len(candidates) == 1}
    # Look up missing trip endpoints first and bound the number of provider requests.
    ordered_names = [name for names in planned.values() for name in (names[0], names[-1])]
    missing = list(dict.fromkeys(name for name in ordered_names if _name_key(name) not in resolved))[:_MAX_PLACE_LOOKUPS]
    throttle = asyncio.Semaphore(3)

    async def lookup(name: str) -> tuple[str, str]:
        async with throttle:
            result = await _query_amap("place/text", {"keywords": name, "city": city, "citylimit": "true"})
        locations = {
            point for poi in _records(result, "pois")
            if isinstance(poi.get("name"), str) and _name_key(poi["name"]) == _name_key(name)
            and (point := _poi_location(poi, city, province))
        }
        return _name_key(name), next(iter(locations)) if len(locations) == 1 else ""

    converted, lookups = await asyncio.gather(
        convert_gps_locations(gps_points, _query_amap), asyncio.gather(*(lookup(name) for name in missing)),
    )
    resolved.update({name: point for name, point in lookups if point})
    if not converted or not resolved:
        return hotels

    daily_points = {}
    for day, names in planned.items():
        located = [(name, resolved[_name_key(name)]) for name in names if _name_key(name) in resolved]
        if located:
            daily_points[day] = located if len(located) == 1 else [located[0], located[-1]]
    if not daily_points:
        return hotels

    ranked = []
    for hotel in hotels:
        point = converted.get(_hotel_gps(hotel))
        if not point:
            ranked.append((float("inf"), hotel))
            continue
        matched_days = []
        shortest = (float("inf"), "")
        for day, anchors in daily_points.items():
            distances = [(_distance_km(point, other), name) for name, other in anchors]
            shortest = min(shortest, *distances)
            matched_days.append({
                "date": day, "places": [name for _, name in distances],
                "average_km": round(sum(km for km, _ in distances) / len(distances), 2),
            })
        score = sum(day["average_km"] for day in matched_days) / len(matched_days)
        ranked.append((score, {**hotel, "itinerary_proximity": {
            "average_km": round(score, 2), "days": matched_days,
            "nearest_place": shortest[1], "nearest_km": round(shortest[0], 2),
        }}))
    return [hotel for _, hotel in sorted(ranked, key=lambda item: item[0])]
