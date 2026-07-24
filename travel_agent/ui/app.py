# travel_agent/ui/app.py
"""AI 旅行智能助手 — Streamlit UI (v2: CoordinatorAgent + Agent Trace)"""

import sys
import os
import asyncio

# 确保项目路径可导入
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import streamlit as st

from travel_agent.config import EVALUATION_THRESHOLD, MAX_REFINE_ROUNDS
from travel_agent.agents.coordinator_agent import CoordinatorAgent
from travel_agent.llm.client import get_client
from travel_agent.mcp_clients.manager import MCPClientManager
from travel_agent.ui.components import (
    render_weather_card,
    render_budget_chart,
    render_hotel_card,
    render_flight_card,
    render_itinerary_timeline,
    render_search_results,
    render_agent_trace,
    render_evaluation_score,
    render_recommendations,
    render_agent_logs,
    render_error_analysis,
)

# 提前初始化 Error Recovery（Streamlit 主进程，stdout 不会被 MCP 误读）
from travel_agent.error_recovery import init_error_recovery
init_error_recovery()

st.set_page_config(
    page_title="AI 旅行智能助手",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ============================================================
# 初始化
# ============================================================
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "last_plan" not in st.session_state:
    st.session_state.last_plan = None

# LLM Client (懒加载)
@st.cache_resource
def get_llm():
    return get_client()

# MCP Manager (懒加载)
@st.cache_resource
def get_mcp():
    return MCPClientManager()

# ============================================================
# 侧边栏
# ============================================================
with st.sidebar:
    st.markdown("# ✈️ AI 旅行智能助手")
    st.markdown("---")

    st.markdown("## 🎯 功能说明")
    st.markdown("""
    - **天气查询** — 目的地实时天气和预报
    - **景点推荐** — 基于兴趣的 POI 搜索
    - **酒店搜索** — 按预算和位置筛选
    - **航班查询** — 机票比价
    - **预算规划** — 费用汇总与优化
    - **行程生成** — 逐日行程安排
    - **质量评估** — 自动检查行程合理性
    - **旅行建议** — 穿衣/文化/安全/打包清单
    """)

    st.markdown("---")
    st.markdown("## 📝 示例问题")
    examples = [
        "我准备7月去东京玩5天，预算8000元，喜欢动漫和美食，帮我规划",
        "下周去北京出差3天，帮我看看天气和酒店",
        "暑假带家人去曼谷玩7天，预算12000，推荐适合亲子的行程",
        "想去巴黎看奥运，8月出发，预算2万，求攻略",
    ]
    for ex in examples:
        if st.button(ex[:50] + "...", key=f"ex_{hash(ex) % 10000}"):
            st.session_state.pending_query = ex

    st.markdown("---")
    st.markdown("## ⚙️ 设置")
    budget_input = st.number_input("默认预算 (CNY)", value=8000, step=1000)
    days_input = st.number_input("默认天数", value=5, min_value=1, max_value=30)
    eval_threshold = st.slider("评估阈值", value=EVALUATION_THRESHOLD, min_value=0, max_value=100)
    st.markdown("---")
    st.caption("Powered by Qwen-Plus | Multi-Agent + MCP + Evaluator")

# ============================================================
# 主界面
# ============================================================
st.title("✈️ AI 旅行智能助手 v2")
st.markdown("告诉我你的旅行计划，我来帮你——天气、景点、酒店、航班、预算、行程一站搞定！")

# ============================================================
# 聊天历史
# ============================================================
for msg in st.session_state.chat_history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# ============================================================
# 用户输入
# ============================================================
user_query = st.chat_input("描述你的旅行计划，例如：7月去东京玩5天...")

# 处理示例按钮的查询
if "pending_query" in st.session_state and st.session_state.pending_query:
    user_query = st.session_state.pending_query
    st.session_state.pending_query = None

if user_query:
    # 显示用户消息
    with st.chat_message("user"):
        st.markdown(user_query)
    st.session_state.chat_history.append({"role": "user", "content": user_query})

    # 执行 Coordinator
    with st.chat_message("assistant"):
        progress_placeholder = st.empty()
        result_placeholder = st.empty()

        with progress_placeholder.container():
            st.markdown("### 🔄 正在为你规划旅行...")
            progress_bar = st.progress(0, text="需求分析中...")

        try:
            llm = get_llm()
            mcp = get_mcp()

            progress_bar.progress(10, text="正在分析需求...")

            # 使用 CoordinatorAgent (v2)
            coordinator = CoordinatorAgent(
                llm_client=llm,
                mcp_manager=mcp,
                evaluation_threshold=eval_threshold,
                max_refine_rounds=MAX_REFINE_ROUNDS,
            )

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                progress_bar.progress(20, text="正在查询天气、景点、酒店...")
                result = loop.run_until_complete(coordinator.run(user_query, {
                    "budget": budget_input,
                    "days": days_input,
                }))
            finally:
                loop.close()

            # 清除进度条
            progress_placeholder.empty()

            if result.success and result.data:
                data = result.data
                final_answer = data.get("final_answer", "行程规划完成！")

                # 评估得分
                evaluation = data.get("evaluation", {})
                if evaluation:
                    render_evaluation_score(evaluation)

                # 主回答
                with result_placeholder.container():
                    st.markdown(final_answer)

                    # 详细信息
                    st.markdown("---")
                    st.markdown("## 📋 旅行计划详情")

                    tabs = st.tabs([
                        "🌤️ 天气", "🏨 酒店", "✈️ 交通",
                        "💰 预算", "📅 行程", "🔍 信息",
                        "💡 建议", "📊 Trace", "📋 日志", "🔧 错误"
                    ])

                    with tabs[0]:
                        render_weather_card(data.get("weather", {}))

                    with tabs[1]:
                        render_hotel_card(data.get("hotels", {}))

                    with tabs[2]:
                        render_flight_card(data.get("route", data.get("traffic", {})))

                    with tabs[3]:
                        budget_info = data.get("budget", {})
                        if hasattr(budget_info, 'data'):
                            budget_info = budget_info.data
                        render_budget_chart(budget_info)

                    with tabs[4]:
                        schedule = data.get("schedule", {})
                        if hasattr(schedule, 'data'):
                            schedule = schedule.data
                        render_itinerary_timeline(schedule)

                    with tabs[5]:
                        render_search_results(data.get("search", {}))

                    with tabs[6]:
                        render_recommendations(data.get("recommendation", {}))

                    with tabs[7]:
                        trace = coordinator.get_trace()
                        render_agent_trace(trace, result.metadata)

                    with tabs[8]:
                        render_agent_logs()

                    with tabs[9]:
                        render_error_analysis()

                st.session_state.chat_history.append({
                    "role": "assistant",
                    "content": final_answer,
                })
                st.session_state.last_plan = data

            else:
                error_msg = result.error or "规划失败，请重试"
                result_placeholder.error(f"抱歉，规划过程中遇到问题：{error_msg}")
                st.session_state.chat_history.append({
                    "role": "assistant",
                    "content": f"规划失败: {error_msg}",
                })

        except Exception as e:
            progress_placeholder.empty()
            result_placeholder.error(f"系统错误: {str(e)}")
            st.session_state.chat_history.append({
                "role": "assistant",
                "content": f"系统错误: {str(e)}",
            })
