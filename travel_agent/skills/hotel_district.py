"""Resolve Chinese hotel districts from AMap administrative and address data."""

import asyncio
import re

import requests

from ..config import AMAP_API_KEY


_AMAP_BASE = "https://restapi.amap.com/v3"
_AMAP_RATE_LIMIT = "10021"
_MUNICIPALITIES = {"北京", "上海", "天津", "重庆"}
_MAX_HOTELS = 10
_ADDRESS_NUMBER = re.compile(r"(?:街|路|道|巷|弄|胡同)\S*\d+\s*号")
_AREA_SUFFIX = re.compile(r"(?:自治县|自治旗|区|县|市|旗)$")


async def resolve_district(destination: str, area: str) -> dict:
    """Resolve a named district within the destination city."""
    city, province = _destination_scope(destination)
    area = area.strip()
    not_found = {"status": "not_found", "name": "", "adcode": ""}
    unavailable = {"status": "unavailable", "name": "", "adcode": ""}
    if not area or area.endswith(("附近", "周边", "商圈", "地铁站")):
        return not_found
    if not city or not AMAP_API_KEY:
        return unavailable

    municipality = city.removesuffix("市") in _MUNICIPALITIES
    parent_name = province or city
    payload = await _query_amap("config/district", {
        "keywords": parent_name,
        "subdistrict": 2 if province or municipality else 1,
    })
    parents = _records(payload, "districts")
    level = "province" if province or municipality else "city"
    roots = [item for item in parents if _matches(item, parent_name, level)]
    if len(roots) != 1:
        return unavailable
    parent = roots[0]
    if province:
        cities = [item for item in _records(parent, "districts") if _matches(item, city, "city")]
        if len(cities) != 1:
            return unavailable
        parent = cities[0]

    if not isinstance(parent.get("districts"), list):
        return unavailable
    children = _records(parent, "districts")
    if municipality:
        for group in [item for item in children if item.get("name") == "市辖区"]:
            children.extend(_records(group, "districts"))
    districts = [item for item in children if item.get("level") == "district"]
    matches = [item for item in districts if item.get("name") == area]
    if not matches:
        matches = [item for item in districts if _AREA_SUFFIX.sub("", _text(item.get("name"))) == area]
    if not matches:
        return not_found
    if len(matches) != 1 or not _valid_adcode(matches[0].get("adcode")):
        return unavailable
    return {"status": "resolved", "name": matches[0]["name"], "adcode": matches[0]["adcode"]}


async def verify_hotel_districts(hotels: list[dict], destination: str) -> list[dict]:
    """Enrich candidates when original and converted positions agree, or an exact address resolves."""
    city, province = _destination_scope(destination)
    if not hotels or not city or not AMAP_API_KEY:
        return hotels

    throttle = asyncio.Semaphore(4)
    start_gate = asyncio.Lock()
    clock = asyncio.get_running_loop().time
    next_start = clock()

    async def get(path, params):
        nonlocal next_start
        async with throttle:
            async with start_gate:
                delay = next_start - clock()
                if delay > 0:
                    await asyncio.sleep(delay)
                next_start = clock() + 0.25
            return await _query_amap(path, params)

    def coordinates(hotel):
        point = hotel.get("gps_coordinates")
        if isinstance(point, dict):
            return _location(point.get("longitude"), point.get("latitude"))
        return ""

    candidates = hotels[:_MAX_HOTELS]
    points = [coordinates(hotel) for hotel in candidates]
    distinct_points = list(dict.fromkeys(point for point in points if point))
    converted = await convert_gps_locations(distinct_points, get)

    async def reverse(point):
        payload = await get("geocode/regeo", {"location": point, "extensions": "base"})
        data = payload.get("regeocode")
        component = data.get("addressComponent") if isinstance(data, dict) else None
        return _verified_district(component, city, province)

    lookups = list(dict.fromkeys(point for pair in converted.items() for point in pair))
    found = await asyncio.gather(*(reverse(point) for point in lookups))
    districts_by_point = dict(zip(lookups, found))

    async def verify(hotel, point):
        original = districts_by_point.get(point)
        adjusted = districts_by_point.get(converted.get(point))
        if original and adjusted and original["adcode"] == adjusted["adcode"]:
            return {**hotel, **adjusted, "district_source": "amap_reverse_geocode"}

        address = _text(hotel.get("address"))
        if _ADDRESS_NUMBER.search(address) and not address.endswith(("附近", "周边", "对面", "旁边")):
            payload = await get("geocode/geo", {"address": address, "city": city})
            addresses = _records(payload, "geocodes")
            if len(addresses) == 1 and addresses[0].get("level") in ("门牌号", "单元号"):
                district = _verified_district(addresses[0], city, province)
                if district:
                    return {**hotel, **district, "district_source": "amap_address_geocode"}
        return hotel

    verified = await asyncio.gather(*(verify(hotel, point) for hotel, point in zip(candidates, points)))
    return [*verified, *hotels[_MAX_HOTELS:]]


async def convert_gps_locations(points: list[str], query) -> dict[str, str]:
    """Convert GPS coordinates to the coordinate system used by AMap POIs."""
    if not points:
        return {}
    payload = await query("assistant/coordinate/convert", {"locations": "|".join(points), "coordsys": "gps"})
    converted = [_location(*part.split(",")) for part in _text(payload.get("locations")).split(";")]
    return {point: other for point, other in zip(points, converted) if other} if len(converted) == len(points) else {}


async def _query_amap(path: str, params: dict) -> dict:
    payload = await asyncio.to_thread(_get_amap, path, params)
    if payload.get("infocode") == _AMAP_RATE_LIMIT:
        await asyncio.sleep(1.05)
        return await asyncio.to_thread(_get_amap, path, params)
    return payload


def _get_amap(path: str, params: dict) -> dict:
    try:
        response = requests.get(
            f"{_AMAP_BASE}/{path}", params={**params, "key": AMAP_API_KEY},
            timeout=(2, 3), allow_redirects=False,
        )
        response.raise_for_status()
        payload = response.json()
        if isinstance(payload, dict):
            if str(payload.get("status")) == "1":
                return payload
            if str(payload.get("infocode")) == _AMAP_RATE_LIMIT:
                return {"infocode": _AMAP_RATE_LIMIT}
    except (requests.RequestException, ValueError):
        pass
    return {}


def _destination_scope(destination: str) -> tuple[str, str]:
    city, _, province = destination.replace("，", ",").partition(",")
    city, province = city.strip(), province.strip()
    if province.removesuffix("市") in _MUNICIPALITIES:
        return province, ""
    return city, province


def _records(payload: dict, key: str) -> list[dict]:
    records = payload.get(key)
    return [item for item in records if isinstance(item, dict)] if isinstance(records, list) else []


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _matches(item: dict, name: str, level: str) -> bool:
    suffix = "省" if level == "province" and name.removesuffix("市") not in _MUNICIPALITIES else "市"
    return item.get("level") == level and _text(item.get("name")).removesuffix(suffix) == name.removesuffix(suffix)


def _valid_adcode(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9]{6}", value))


def _location(*components) -> str:
    if len(components) != 2 or any(isinstance(value, bool) for value in components):
        return ""
    try:
        longitude, latitude = map(float, components)
    except (TypeError, ValueError, OverflowError):
        return ""
    if -180 <= longitude <= 180 and -90 <= latitude <= 90:
        return f"{longitude:.6f},{latitude:.6f}"
    return ""


def _verified_district(component, city: str, province: str) -> dict | None:
    if not isinstance(component, dict):
        return None
    district = _text(component.get("district"))
    adcode = component.get("adcode")
    country = _text(component.get("country"))
    result_city = _text(component.get("city"))
    result_province = _text(component.get("province"))
    city = city.removesuffix("市")
    if city in _MUNICIPALITIES:
        result_city = result_province
    if (
        district and _valid_adcode(adcode) and country in ("", "中国")
        and result_city.removesuffix("市") == city
        and (not province or result_province.removesuffix("省") == province.removesuffix("省"))
    ):
        return {"district": district, "adcode": adcode}
    return None
