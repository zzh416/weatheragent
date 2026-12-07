## 功能说明
当前天气 Skill 调用高德 `maps_weather` 获取城市预报，行程的逐日预报使用 Open-Meteo。

## 使用场景
- 用户询问"现在某地天气怎么样"
- 出发前查看目的地当前天气状况
- 行程规划时需要当天天气参考

## 输出格式
```json
{
  "city": "城市名",
  "temperature": 25.0,
  "feels_like": 27.0,
  "humidity": 65,
  "weather": "clouds",
  "description": "多云",
  "summary": "东京 当前多云，气温25.0°C，体感27.0°C，湿度65%"
}
```

## 注意事项
- 城市名支持中英文
- 温度单位为摄氏度
- 如果城市不存在，返回 error 信息
