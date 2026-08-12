# ValidationError 恢复策略

## 特征
- 异常类型: `TypeError`, `ValueError`, `AttributeError`
- 发生场景: 参数类型不匹配、缺少必需字段、对象无预期属性

## 恢复方法

### default_value
根据参数名自动补充默认值：

| 参数名 | 默认值 | 说明 |
|--------|--------|------|
| `city` | 从 context.destination 提取 | 目的地 |
| `days` | 3 | 天数 |
| `check_in` | 当天日期 | 入住 |
| `check_out` | 当天+3天 | 退房 |
| `travelers` | 1 | 人数 |
| `budget` | 5000 | 预算 |
| `keywords` | context.interests | 搜索词 |
| `temperature` | 0.3 | LLM 温度 |
| `max_results` | 5 | 最多结果 |
| `radius` | 1000 | 搜索半径 |
| `mode` | "transit" | 出行方式 |

### field_mapping
如果参数存在但名称不对，尝试从 context 中找到最匹配的键：
```python
for key in context:
    if target_name in key.lower() or key.lower() in target_name:
        return context[key]
```

## 恢复策略: default_value
1. 检查 arguments 中是否有相似键（模糊匹配）
2. 检查 context 中是否有对应值
3. 使用上表中的默认值
