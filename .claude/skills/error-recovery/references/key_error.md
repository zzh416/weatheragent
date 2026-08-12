# KeyError 恢复策略

## 特征
- 异常类型: `KeyError`
- 常见消息: `'field_name'`
- 发生场景: 访问 dict 中不存在的键

## 常见原因
1. LLM 返回的参数字段名与 Skill 期望不一致（如 `hotel_name` vs `hotel`）
2. 上游 Agent 未传递所需参数
3. 嵌套数据中缺少中间键

## 字段映射表

| 常见错误键 | 期望键 | 恢复方法 |
|-----------|--------|---------|
| `hotel_name` | `hotel` | 重命名为 `hotel` |
| `city_name` | `city` | 重命名为 `city` |
| `destination_city` | `destination` | 重命名为 `destination` |
| `start_date` | `check_in` | 重命名为 `check_in` |
| `end_date` | `check_out` | 重命名为 `check_out` |
| `location` | `city` | 重命名为 `city` |
| `place` | `destination` | 重命名为 `destination` |
| `query_text` | `query` | 重命名为 `query` |
| `search_term` | `keywords` | 重命名为 `keywords` |
| `poi_type` | `types` | 重命名为 `types` |
| `travelers_count` | `travelers` | 重命名为 `travelers` |
| `budget_total` | `budget` | 重命名为 `budget` |
| `preference` | `preferences` | 重命名为 `preferences` |
| `interests_list` | `interests` | 重命名为 `interests` |

## 恢复策略: field_mapping
1. 从错误消息中提取缺失的键名
2. 在字段映射表中查找对应关系
3. 也在 arguments 中查找包含已知关键词的键
4. 将值复制到正确键名下
5. 重新执行

## 兜底策略: default_value
如果无法映射，根据键名推断默认值：
- `city` / `destination` → 从 context 中提取
- `days` → 默认 3
- `travelers` → 默认 1
- `budget` → 默认 5000
