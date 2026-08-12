# MCP Error 恢复策略

## 特征
- 异常类型: `MCP Server 'xxx' 不可用`, `Connection closed`, `ConnectionError`
- 发生场景: MCP Server 进程未启动、API Key 未配置、网络不通

## 恢复方法

### mcp_fallback (推荐)
MCP 不可用时降级到 LLM 或本地计算：

| MCP Server | 降级方案 |
|-----------|---------|
| weather | LLM 知识回答天气 |
| amap | LLM 知识推荐景点 |
| hotel | LLM 知识推荐酒店 |
| flight | LLM 知识推荐航班 |
| web_search | LLM 知识回答 |
| budget | 本地公式计算 |

### retry
如果连接只是暂时的，可以重试：
- 第1次: 直接重试
- 第2次: 等待 2 秒再试
- 第3次: 等待 4 秒再试 → 失败则降级

## 恢复策略: mcp_fallback
1. 检查 error_memory 中该 MCP Server 的历史成功率
2. 如果最近 5 次全部失败 → 直接降级，不重试
3. 如果偶尔成功 → 重试 1 次再降级
4. 降级时设置 `_fallback: True` 标记
