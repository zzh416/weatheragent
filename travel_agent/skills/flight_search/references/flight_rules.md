## 功能说明
通过 SerpAPI Google Flights 搜索航班，返回航班列表包含航司、价格、时长、中转信息。

## 使用场景
- 用户需要预订往返机票
- 比价不同航司
- 选择直飞还是中转

## 输出格式
```json
{
  "departure": "北京",
  "arrival": "东京",
  "flights": [
    {
      "price": "¥2500",
      "total_duration": 210,
      "type": "直飞",
      "layovers": 0,
      "legs": [{"airline": "中国国航", "departure": "PEK 08:00", "arrival": "NRT 12:30"}]
    }
  ],
  "price_range": {"lowest": "¥2000", "typical": "¥2500-4000"}
}
```

## 推荐策略
- 优先推荐直飞航班
- 价格排序从低到高
- 标注行李额度和退改政策（如有）
