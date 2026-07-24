# travel_agent/mcp_servers/airport_mapper.py
"""目的地解析器 — 国家→城市→机场代码 三级转换"""

# 国家 → 默认枢纽城市
COUNTRY_TO_HUB = {
    "日本": "东京", "日本国": "东京", "japan": "Tokyo",
    "韩国": "首尔", "南韩": "首尔", "korea": "Seoul", "south korea": "Seoul",
    "法国": "巴黎", "france": "Paris",
    "英国": "伦敦", "英国": "伦敦", "uk": "London", "united kingdom": "London",
    "美国": "纽约", "美国": "纽约", "usa": "New York", "united states": "New York",
    "泰国": "曼谷", "thailand": "Bangkok",
    "新加坡": "新加坡", "singapore": "Singapore",
    "德国": "法兰克福", "germany": "Frankfurt",
    "意大利": "罗马", "italy": "Rome",
    "澳大利亚": "悉尼", "australia": "Sydney",
    "加拿大": "多伦多", "canada": "Toronto",
    "马来西亚": "吉隆坡", "malaysia": "Kuala Lumpur",
    "越南": "胡志明市", "vietnam": "Ho Chi Minh City",
    "印度": "德里", "india": "Delhi",
    "俄罗斯": "莫斯科", "russia": "Moscow",
    "西班牙": "马德里", "spain": "Madrid",
    "荷兰": "阿姆斯特丹", "netherlands": "Amsterdam",
    "瑞士": "苏黎世", "switzerland": "Zurich",
    "阿联酋": "迪拜", "uae": "Dubai", "dubai": "Dubai",
    "土耳其": "伊斯坦布尔", "turkey": "Istanbul",
    "菲律宾": "马尼拉", "philippines": "Manila",
    "印度尼西亚": "雅加达", "indonesia": "Jakarta",
    "巴西": "圣保罗", "brazil": "Sao Paulo",
    "墨西哥": "墨西哥城", "mexico": "Mexico City",
    "中国": "北京", "china": "Beijing",
}

# 城市名 → Google Flights 都会区代码（优先使用，搜索该城市所有机场）
CITY_TO_CODE = {
    # 中国
    "北京": "PEK", "beijing": "PEK", "pek": "PEK", "首都": "PEK",
    "上海": "SHA", "shanghai": "SHA", "sha": "SHA", "pvg": "PVG", "浦东": "PVG", "虹桥": "SHA",
    "广州": "CAN", "guangzhou": "CAN", "can": "CAN",
    "深圳": "SZX", "shenzhen": "SZX", "szx": "SZX",
    "成都": "CTU", "chengdu": "CTU", "ctu": "CTU",
    "香港": "HKG", "hongkong": "HKG", "hong kong": "HKG", "hkg": "HKG",

    # 日本 — 使用都会区代码 (Google Flights 兼容)
    "东京": "TYO", "tokyo": "TYO", "tyo": "TYO", "hnd": "HND", "nrt": "NRT", "成田": "NRT",
    "大阪": "OSA", "osaka": "OSA", "osa": "OSA", "kix": "KIX",
    "名古屋": "NGO", "nagoya": "NGO",
    "札幌": "SPK", "sapporo": "SPK", "cts": "CTS",
    "福冈": "FUK", "fukuoka": "FUK",
    "冲绳": "OKA", "okinawa": "OKA", "那霸": "OKA",
    "京都": "OSA", "kyoto": "OSA",

    # 韩国
    "首尔": "SEL", "seoul": "SEL", "sel": "SEL", "icn": "ICN",
    "釜山": "PUS", "busan": "PUS",
    "济州": "CJU", "jeju": "CJU",

    # 东南亚
    "曼谷": "BKK", "bangkok": "BKK", "bkk": "BKK",
    "新加坡": "SIN", "singapore": "SIN", "sin": "SIN",
    "吉隆坡": "KUL", "kuala lumpur": "KUL",
    "胡志明市": "SGN", "ho chi minh": "SGN",
    "河内": "HAN", "hanoi": "HAN",
    "马尼拉": "MNL", "manila": "MNL",
    "雅加达": "JKT", "jakarta": "JKT",
    "巴厘岛": "DPS", "bali": "DPS",

    # 欧洲 — 都会区代码
    "伦敦": "LON", "london": "LON", "lon": "LON", "lhr": "LHR",
    "巴黎": "PAR", "paris": "PAR", "par": "PAR", "cdg": "CDG",
    "法兰克福": "FRA", "frankfurt": "FRA",
    "罗马": "ROM", "rome": "ROM", "rom": "ROM",
    "马德里": "MAD", "madrid": "MAD",
    "阿姆斯特丹": "AMS", "amsterdam": "AMS",
    "苏黎世": "ZRH", "zurich": "ZRH",
    "莫斯科": "MOW", "moscow": "MOW",
    "伊斯坦布尔": "IST", "istanbul": "IST",
    "巴塞罗那": "BCN", "barcelona": "BCN",
    "米兰": "MIL", "milan": "MIL",
    "柏林": "BER", "berlin": "BER",
    "维也纳": "VIE", "vienna": "VIE",
    "雅典": "ATH", "athens": "ATH",

    # 北美 — 都会区代码
    "纽约": "NYC", "new york": "NYC", "nyc": "NYC", "jfk": "JFK",
    "洛杉矶": "LAX", "los angeles": "LAX", "lax": "LAX",
    "旧金山": "SFO", "san francisco": "SFO", "sfo": "SFO",
    "芝加哥": "CHI", "chicago": "CHI",
    "多伦多": "YTO", "toronto": "YTO",
    "温哥华": "YVR", "vancouver": "YVR",
    "西雅图": "SEA", "seattle": "SEA",
    "波士顿": "BOS", "boston": "BOS",
    "华盛顿": "WAS", "washington": "WAS",

    # 大洋洲
    "悉尼": "SYD", "sydney": "SYD", "syd": "SYD",
    "墨尔本": "MEL", "melbourne": "MEL",
    "奥克兰": "AKL", "auckland": "AKL",

    # 中东
    "迪拜": "DXB", "dubai": "DXB", "dxb": "DXB",
    "多哈": "DOH", "doha": "DOH",
    "德里": "DEL", "delhi": "DEL",
    "孟买": "BOM", "mumbai": "BOM",
}

# 已废弃：旧的单机场映射（保留兼容）
CITY_TO_AIRPORT = CITY_TO_CODE


def resolve_destination(destination: str) -> str:
    """将目的地解析为机场/都会区代码。

    解析链: 纯代码 → 城市名 → 国家名(→都会区代码) → 原始值

    Google Flights 优先使用都会区代码(TYO/OSA/LON/PAR/NYC)而非单机场代码。

    Args:
        destination: 目的地名称（中文或英文）或机场代码。

    Returns:
        机场/都会区代码。
    """
    if not destination or not isinstance(destination, str):
        return destination

    original = destination.strip()

    # 1. 已经是纯 IATA/都会区代码（3-4 大写字母）
    if original.isalpha() and original.isupper() and 3 <= len(original) <= 4:
        return original

    # 2. 精确匹配城市 → 都会区代码
    key = original.lower()
    if key in CITY_TO_CODE:
        return CITY_TO_CODE[key]
    if original in CITY_TO_CODE:
        return CITY_TO_CODE[original]

    # 3. 国家 → 枢纽城市 → 都会区代码
    if key in COUNTRY_TO_HUB:
        hub = COUNTRY_TO_HUB[key]
        return CITY_TO_CODE.get(hub.lower(), original.upper())
    if original in COUNTRY_TO_HUB:
        hub = COUNTRY_TO_HUB[original]
        return CITY_TO_CODE.get(hub.lower(), original.upper())

    # 4. 模糊匹配
    for city, code in CITY_TO_CODE.items():
        if len(city) >= 3 and (city in key or key in city):
            return code

    # 5. 兜底
    return original.upper() if original.isascii() else original
