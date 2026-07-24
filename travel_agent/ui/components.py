# travel_agent/ui/components.py
"""UI 组件 — 行程卡片、预算饼图、行程时间线"""

import streamlit as st
import pandas as pd
import json


def render_travel_plan_card(title: str, icon: str, content: str, expanded: bool = False):
    """通用折叠卡片组件"""
    with st.expander(f"{icon} {title}", expanded=expanded):
        st.markdown(content)


def render_weather_card(weather_data: dict):
    """天气信息卡片"""
    if not weather_data:
        st.info("暂无天气数据（天气服务未配置）")
        return

    summary = weather_data.get("summary", "")
    weather_detail = weather_data.get("weather", {})

    # 清理 raw error messages
    if isinstance(summary, str) and '{"error"' in summary:
        summary = "天气数据暂时不可用，请根据出行季节和目的地自行判断穿着。"

    if summary:
        st.markdown(f"**天气总结**\n\n{summary}")

    if weather_detail and "forecast" in weather_detail:
        forecasts = weather_detail["forecast"]
        if forecasts:
            cols = st.columns(min(len(forecasts), 5))
            for i, day in enumerate(forecasts[:5]):
                with cols[i]:
                    date = day.get("date", "")[-5:]
                    st.metric(
                        label=date,
                        value=f"{day.get('avg_temp', '?')}°C",
                        delta=day.get("weather", ""),
                    )


def render_budget_chart(budget_data: dict):
    """预算饼图"""
    if not budget_data:
        st.warning("暂无预算数据")
        return

    summary = budget_data.get("budget_summary", {})
    breakdown = summary.get("breakdown", {})
    total = summary.get("total", 0)

    if breakdown:
        # 创建饼图数据
        chart_data = pd.DataFrame({
            "类别": list(breakdown.keys()),
            "金额": list(breakdown.values()),
        })
        # 过滤掉0值
        chart_data = chart_data[chart_data["金额"] > 0]

        if not chart_data.empty:
            col1, col2 = st.columns([3, 2])
            with col1:
                st.bar_chart(chart_data.set_index("类别"))
            with col2:
                for _, row in chart_data.iterrows():
                    pct = (row["金额"] / total * 100) if total > 0 else 0
                    st.metric(
                        label=row["类别"],
                        value=f"¥{row['金额']:,.0f}",
                        delta=f"{pct:.0f}%",
                    )

        st.markdown(f"**总计: ¥{total:,.0f}**")

    # 优化建议
    optimization = budget_data.get("optimization", {})
    if optimization and isinstance(optimization, dict):
        tips = optimization.get("tips", [])
        if tips:
            with st.expander("💡 预算优化建议", expanded=False):
                for tip in tips:
                    st.markdown(f"- {tip}")


def render_hotel_card(hotel_data: dict):
    """酒店推荐卡片"""
    if not hotel_data:
        st.warning("暂无酒店数据")
        return

    hotels = hotel_data.get("hotels", [])
    if not hotels:
        st.info("未找到酒店推荐，可尝试调整搜索条件")
        return

    for i, hotel in enumerate(hotels[:5]):
        name = hotel.get("name", "未知")
        price = hotel.get("price", "未知")
        rating = hotel.get("rating", "暂无")
        location = hotel.get("location", "")
        htype = hotel.get("type", "")

        col1, col2 = st.columns([3, 1])
        with col1:
            st.markdown(f"**{i+1}. {name}**")
            st.caption(f"{location} | {htype}")
        with col2:
            st.metric(label="价格/晚", value=price if price != "未知" else "?")
            if rating != "暂无":
                st.caption(f"评分: {rating}")
        st.divider()


def render_flight_card(flight_data: dict):
    """航班信息卡片"""
    if not flight_data:
        st.warning("暂无航班数据")
        return

    flights = flight_data.get("flights", {})
    if isinstance(flights, dict):
        flight_list = flights.get("flights", [])
    else:
        flight_list = flights

    if not flight_list:
        st.info("未找到航班信息")
        return

    for i, flight in enumerate(flight_list[:5]):
        price = flight.get("price", "未知")
        duration = flight.get("total_duration", 0)
        ftype = flight.get("type", "")
        layovers = flight.get("layover_cities", [])

        hours = duration // 60 if duration else 0
        mins = duration % 60 if duration else 0

        col1, col2, col3 = st.columns([2, 2, 1])
        with col1:
            airline = ""
            legs = flight.get("legs", [])
            if legs:
                airline = legs[0].get("airline", "")
                st.markdown(f"**{airline}**")
                st.caption(f"{legs[0].get('departure', '')} → {legs[-1].get('arrival', '')}")
        with col2:
            st.markdown(f"{ftype}")
            st.caption(f"飞行 {hours}h{mins}m")
            if layovers:
                st.caption(f"经停: {', '.join(layovers)}")
        with col3:
            st.metric(label="价格", value=price)
        st.divider()


def render_itinerary_timeline(itinerary_data: dict):
    """行程时间线"""
    if not itinerary_data:
        st.warning("暂无行程数据")
        return

    # 处理可能的嵌套结构
    itinerary = itinerary_data.get("itinerary", itinerary_data)

    if isinstance(itinerary, str):
        try:
            itinerary = json.loads(itinerary)
        except json.JSONDecodeError:
            st.markdown(itinerary)
            return

    days = itinerary.get("days", [])
    if not days:
        st.info("暂无每日行程安排")
        return

    for day_idx, day in enumerate(days):
        date = day.get("date", f"第{day_idx+1}天")
        dow = day.get("day_of_week", "")
        weather = day.get("weather_summary", "")

        with st.container():
            st.markdown(f"### 📅 {date} {dow}")
            if weather:
                st.caption(f"🌤️ {weather}")

            schedule = day.get("schedule", [])
            for slot in schedule:
                time = slot.get("time", "")
                activity = slot.get("activity", "")
                location = slot.get("location", "")
                transport = slot.get("transport", "")
                tips = slot.get("tips", "")
                food = slot.get("food", "")

                emoji_map = {"上午": "🌅", "中午": "🍽️", "下午": "🏙️", "晚上": "🌙"}
                emoji = emoji_map.get(time, "📍")

                st.markdown(f"{emoji} **{time}** — {activity}")
                if location:
                    st.caption(f"     📍 {location}")
                if transport:
                    st.caption(f"     🚇 {transport}")
                if food:
                    st.caption(f"     🍜 {food}")
                if tips:
                    st.caption(f"     💡 {tips}")

            st.divider()

    # 总体建议
    overall_tips = itinerary.get("overall_tips", [])
    if overall_tips:
        with st.expander("📌 总体建议", expanded=False):
            for tip in overall_tips:
                st.markdown(f"- {tip}")


def render_progress(active_agents: list[str], completed_agents: list[str]):
    """实时进度展示"""
    if any(active_agents):
        cols = st.columns(len(active_agents))
        for i, agent_name in enumerate(active_agents):
            with cols[i]:
                if agent_name in completed_agents:
                    st.success(f"✅ {agent_name}")
                else:
                    with st.spinner(f"🔄 {agent_name}..."):
                        pass


def render_search_results(search_data: dict):
    """搜索结果展示"""
    if not search_data:
        return

    results = search_data.get("search_results", {})
    if not results:
        return

    with st.expander("🔍 相关信息", expanded=False):
        for query, result in results.items():
            st.markdown(f"**Q: {query}**")
            if isinstance(result, dict):
                summary = result.get("summary", "")
                details = result.get("details", [])
                if summary:
                    st.markdown(summary)
                for d in details:
                    st.markdown(f"- {d}")
                tips = result.get("tips", [])
                for t in tips:
                    st.markdown(f"- 💡 {t}")
            else:
                st.markdown(str(result)[:500])
            st.divider()


def render_agent_trace(trace: list, metadata: dict = None):
    """Agent 调用链追踪展示"""
    if not trace:
        return

    with st.container():
        st.markdown("### 🔗 Agent 调用链")

        # 元数据概要
        if metadata:
            cols = st.columns(3)
            with cols[0]:
                st.metric("总耗时", f"{metadata.get('elapsed_seconds', 0):.1f}s")
            with cols[1]:
                st.metric("精炼轮数", metadata.get('refine_rounds', 0))
            with cols[2]:
                st.metric("最终评分", f"{metadata.get('final_score', '-')}/100")

        st.markdown("---")

        # 时间线展示
        for i, step in enumerate(trace):
            event = step.get("event", "未知")
            detail = step.get("detail", {})
            timestamp = step.get("timestamp", 0)

            # 友好的事件名称映射
            event_labels = {
                "coordinator_start": "🎯 开始协调",
                "planner_start": "📋 开始规划",
                "planner_done": "✅ 规划完成",
                "evaluator_start": "🔍 开始评估",
                "evaluator_done": "📊 评估完成",
                "refine_start": "🔄 开始精炼",
                "refine_done": "✨ 精炼完成",
                "weather_start": "🌤️ 天气查询开始",
                "attraction_start": "🏛️ 景点搜索开始",
                "hotel_start": "🏨 酒店搜索开始",
                "route_start": "✈️ 路线查询开始",
                "search_start": "🔍 信息搜索开始",
                "budget_start": "💰 预算计算开始",
                "schedule_start": "📅 行程生成开始",
                "recommendation_start": "💡 建议生成开始",
                "evaluator_start": "🔍 评估开始",
                "skill_executed": "⚡ Skill 执行",
                "poi_search_done": "📍 POI 搜索完成",
                "flight_search_done": "✈️ 航班搜索完成",
                "city_route_done": "🚇 路线规划完成",
            }

            label = event_labels.get(event, event)
            icon = "🟢" if "done" in event or "completed" in event else "🔵"

            # 提取关键信息
            extra = ""
            if detail:
                if "destination" in detail:
                    extra = f" → {detail['destination']}"
                elif "skill" in detail:
                    extra = f" [{detail['skill']}]"
                elif "score" in detail:
                    extra = f" (评分: {detail['score']})"
                elif "round" in detail:
                    extra = f" (第{detail['round']}轮)"
                elif "queries" in detail:
                    extra = f" ({len(detail['queries'])}个查询)"
                elif "route_type" in detail:
                    extra = f" [{detail['route_type']}]"

            st.markdown(f"{icon} **{label}**{extra}")
            if extra:
                st.caption(f"     {extra.strip()}")


def render_evaluation_score(evaluation: dict):
    """评估分数展示"""
    if not evaluation:
        return

    score = evaluation.get("score", 0)
    passed = evaluation.get("passed", False)
    checks = evaluation.get("checks", {})
    suggestions = evaluation.get("suggestions", [])

    # 根据分数选择颜色
    if score >= 85:
        color = "green"
        emoji = "🌟"
    elif score >= 70:
        color = "orange"
        emoji = "👍"
    else:
        color = "red"
        emoji = "⚠️"

    with st.container():
        st.markdown(f"### {emoji} 行程质量评估")

        # 总分
        col1, col2 = st.columns([1, 3])
        with col1:
            st.markdown(f"## :{color}[{score}/100]")
        with col2:
            status_text = "✅ 达标" if passed else "❌ 未达标"
            st.markdown(f"**状态: {status_text}**")

        # 各项检查
        if checks:
            st.markdown("#### 检查明细")
            check_labels = {
                "time_conflict": "⏰ 时间冲突",
                "route_reasonability": "🗺️ 路线合理性",
                "weather_risk": "🌧️ 天气风险",
                "budget_overrun": "💰 预算超支",
                "opening_hours": "🕐 营业时间",
            }

            check_cols = st.columns(len(checks))
            for i, (check_name, check_score) in enumerate(checks.items()):
                with check_cols[i]:
                    label = check_labels.get(check_name, check_name)
                    st.metric(label=label, value=f"{check_score}/20")

            # 进度条
            import pandas as pd
            chart_data = pd.DataFrame({
                "检查项": [check_labels.get(k, k) for k in checks.keys()],
                "得分": list(checks.values()),
            })
            st.bar_chart(chart_data.set_index("检查项"))

        # 改进建议
        if suggestions:
            st.markdown("#### 💡 改进建议")
            for s in suggestions:
                st.markdown(f"- {s}")


def render_recommendations(recommendation_data: dict):
    """旅行建议展示"""
    if not recommendation_data:
        return

    recommendations = recommendation_data.get("recommendations", {})
    clothing_advice = recommendation_data.get("clothing_advice", "")
    topics = recommendation_data.get("topics", [])

    if clothing_advice:
        st.markdown(f"**👔 穿衣建议:** {clothing_advice}")

    if not recommendations:
        return

    st.markdown("#### 🧳 旅行建议")

    for query, result in recommendations.items():
        title = query.split("旅行")[0].strip() if "旅行" in query else query[:30]
        with st.expander(title):
            if isinstance(result, dict):
                content = result.get("summary", result.get("content", str(result)))
                st.markdown(content)
            else:
                st.markdown(str(result)[:500])


def render_agent_logs():
    """实时 Agent 执行日志"""
    from ..utils.logger import LOG_EVENTS

    if not LOG_EVENTS:
        st.info("暂无日志")
        return

    # 按 level 着色
    level_colors = {
        "START": "#17becf",
        "LLM": "#ff7f0e",
        "SKILL": "#9467bd",
        "DATA": "#2ca02c",
        "DONE": "#1f9e1f",
        "ERROR": "#d62728",
        "INFO": "#7f7f7f",
    }
    level_icons = {
        "START": "▶️",
        "LLM": "🤖",
        "SKILL": "⚡",
        "DATA": "📊",
        "DONE": "✅",
        "ERROR": "❌",
        "INFO": "ℹ️",
    }

    # 转为 DataFrame 方便展示
    events_list = list(LOG_EVENTS)
    if not events_list:
        return

    # 用表格展示最新 100 条
    rows = []
    for evt in reversed(list(events_list)[-100:]):
        icon = level_icons.get(evt.get("level", "INFO"), "•")
        rows.append({
            "时间": evt.get("timestamp", ""),
            "来源": evt.get("tag", ""),
            "事件": f"{icon} {evt.get('message', '')}",
        })

    import pandas as pd
    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, height=400, hide_index=True)

    # 详情查看
    st.markdown("---")
    st.markdown("### 📋 详细日志")
    for evt in reversed(list(events_list)[-50:]):
        level = evt.get("level", "INFO")
        color = level_colors.get(level, "#7f7f7f")
        icon = level_icons.get(level, "•")

        with st.expander(f"{icon} [{evt.get('timestamp', '')}] [{evt.get('tag', '')}] {evt.get('message', '')[:80]}", expanded=False):
            if evt.get("data"):
                data = evt["data"]
                if isinstance(data, dict):
                    st.json(data)
                else:
                    st.text(str(data)[:1000])
            if evt.get("elapsed"):
                st.caption(f"耗时: {evt['elapsed']}")


def render_error_analysis():
    """Error Recovery 错误分析面板"""
    from ..error_recovery import get_collector, get_analyzer

    collector = get_collector()
    analyzer = get_analyzer()

    summary = analyzer.get_session_summary()
    if summary["total_errors"] == 0:
        st.success("本次请求无错误记录")
        return

    # 概览
    st.markdown(f"### 本次共 {summary['total_errors']} 个错误")

    cols = st.columns(3)
    with cols[0]:
        st.metric("按类型", len(summary["by_type"]), "类")
    with cols[1]:
        st.metric("涉及Agent", len(summary["by_agent"]), "个")
    with cols[2]:
        st.metric("涉及Skill", len(summary["by_skill"]), "个")

    # 分类统计
    st.markdown("#### 错误类型分布")
    type_df = pd.DataFrame({
        "类型": list(summary["by_type"].keys()),
        "次数": list(summary["by_type"].values()),
    })
    st.bar_chart(type_df.set_index("类型"))

    # Agent 分布
    st.markdown("#### 涉及 Agent")
    for agent, count in summary["by_agent"].items():
        st.markdown(f"- **{agent}**: {count} 个错误")

    # Skill 分布
    if summary["by_skill"]:
        st.markdown("#### 涉及 Skill")
        for skill, count in summary["by_skill"].items():
            st.markdown(f"- **{skill}**: {count} 个错误")

    # 逐条分析
    st.markdown("---")
    st.markdown("### 逐条分析")

    for analysis in analyzer.analyze_session():
        severity_color = {
            "low": "blue",
            "medium": "orange",
            "high": "red",
            "critical": "violet"
        }.get(analysis.severity, "grey")

        with st.expander(
            f"[{analysis.severity.upper()}] {analysis.error_type}: {analysis.root_cause[:60]}...",
            expanded=(analysis.severity in ("high", "critical"))
        ):
            st.markdown(f"**根因**: {analysis.root_cause}")
            st.markdown(f"**建议**: {analysis.suggestion}")
            if analysis.can_auto_fix:
                st.info(f"可自动修复: {analysis.auto_fix_strategy}")
            else:
                st.warning("当前无法自动修复，需人工处理")
            st.caption(f"Error ID: {analysis.error_id}")

    # 错误日志文件位置
    from datetime import datetime
    today = datetime.now().strftime("%Y-%m-%d")
    st.markdown("---")
    st.caption(f"错误日志已保存到: `logs/errors/{today}.jsonl`")
