## 功能说明
综合天气、景点、交通、酒店等信息，生成详细的每日行程安排。

## 每日模板
- 上午：主要景点（精力最好时）
- 中午：当地特色美食
- 下午：次要景点或购物
- 晚上：夜景/夜市/特色餐厅

## 输出格式
```json
{
  "destination": "东京",
  "dates": "2026-07-10~2026-07-15",
  "days": [
    {
      "date": "2026-07-10",
      "day_of_week": "周五",
      "weather_summary": "晴 28°C",
      "schedule": [
        {"time": "上午", "activity": "...", "location": "...", "transport": "...", "tips": "..."},
        {"time": "中午", "activity": "...", "location": "...", "food": "...", "tips": "..."},
        {"time": "下午", "activity": "...", "location": "...", "transport": "...", "tips": "..."},
        {"time": "晚上", "activity": "...", "location": "...", "food": "...", "tips": "..."}
      ]
    }
  ],
  "overall_tips": ["建议购买地铁通票", "注意保管护照"]
}
```
