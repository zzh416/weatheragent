# travel_agent/agents/search_agent.py
"""Search Agent — 联网搜索 + 知识查询（并行执行）"""

import asyncio
from .base import BaseAgent, AgentResult


class SearchAgent(BaseAgent):
    name = "search"
    description = "搜索 Agent — 联网搜索最新信息 + LLM 常识推理"
    skill_names = ["web_search", "knowledge_query"]

    def __init__(self, llm_client=None, mcp_manager=None):
        super().__init__(llm_client, mcp_manager)

    async def run(self, task: str, context: dict) -> AgentResult:
        """执行联网搜索和知识查询任务。

        context 期望包含:
            - queries: 搜索查询字符串列表
            - destination: 目的地城市
        """
        queries = context.get("queries", [task])
        if isinstance(queries, str):
            queries = [queries]

        destination = context.get("destination", "")

        try:
            self.add_trace_event("search_start", {"queries": queries})

            # 并行执行所有查询
            async def run_query(query: str):
                needs_web = any(kw in query for kw in ["政策", "签证", "活动", "新闻", "最新"])
                if needs_web:
                    return query, await self.execute_skill("web_search", {"query": query}, context)
                else:
                    return query, await self.execute_skill(
                        "knowledge_query",
                        {"topic": query, "extra_context": f"目的地: {destination}"},
                        context
                    )

            tasks = [run_query(q) for q in queries]
            gathered = await asyncio.gather(*tasks, return_exceptions=True)

            results = {}
            for item in gathered:
                if isinstance(item, Exception):
                    results["error"] = str(item)
                else:
                    q, r = item
                    results[q] = r

            self.logger.done("搜索完成", {"queries": queries, "results_count": len(results)})
            return AgentResult(
                agent_name=self.name,
                success=True,
                data={"search_results": results},
                sources=["web_search_mcp", "llm_knowledge"],
                reasoning=f"搜索了 {len(queries)} 个查询",
            )
        except Exception as e:
            self.logger.error("搜索异常", e)
            return AgentResult(agent_name=self.name, success=False, error=str(e))
