## 功能说明
综合天气、景点、交通和住宿信息安排指定日期的活动。天气由后端单独展示。

## 每日模板
- 上午：主要景点（精力最好时）
- 中午：当地特色美食
- 下午：次要景点或购物
- 晚上：夜景/夜市/特色餐厅

## JSON 结构示例

每个要求的日期只出现一次。位置字段填写一个具体地点，无法确定时留空。

```json
{
  "overview": "简要概览",
  "tips": ["简短贴士"],
  "days": [
    {
      "date": "YYYY-MM-DD",
      "theme": "当天主题",
      "schedule": [
        {"time": "上午", "activity": "主要活动", "location": "", "transport": "", "tips": ""},
        {"time": "中午", "activity": "用餐安排", "location": "", "transport": "", "tips": ""},
        {"time": "下午", "activity": "次要活动", "location": "", "transport": "", "tips": ""},
        {"time": "晚上", "activity": "轻松活动", "location": "", "transport": "", "tips": ""}
      ]
    }
  ]
}
```
