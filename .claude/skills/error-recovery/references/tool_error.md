# Tool Error 恢复策略

## 特征
- 异常类型: `Tool 调用失败`, `Tool 参数异常`
- 发生场景: Tool 函数签名变化、参数类型不匹配

## 恢复方法

### 参数修复
检查 Tool 参数是否符合预期：
1. 类型转换: 字符串 "5" → 整数 5
2. 布尔转换: "true" → True
3. None 处理: None → ""

### 参数映射
如果 Tool 参数名变化：
1. 在 error_memory 中查历史修复
2. 尝试模糊匹配参数名

### Tool 重试
1. 第一次: 用修复后的参数重试
2. 第二次: 用默认参数重试
3. 第三次: 降级到 fallback_tool

### fallback_tool
如果用不了指定 Tool，使用替代方案：
- hotel_search 失败 → 用 knowledge_query 搜索酒店
- flight_search 失败 → 用 knowledge_query 搜索航班
- poi_search 失败 → 用 knowledge_query 搜索景点

## 恢复策略: retry / fallback_tool
