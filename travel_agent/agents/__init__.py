# travel_agent/agents/__init__.py
from .base import BaseAgent, AgentResult
from .planner import PlannerAgent
from .weather_agent import WeatherAgent
from .attraction_agent import AttractionAgent
from .hotel_agent import HotelAgent
from .route_agent import RouteAgent
from .search_agent import SearchAgent
from .budget_agent import BudgetAgent
from .schedule_agent import ScheduleAgent
from .recommendation_agent import RecommendationAgent
from .evaluator_agent import EvaluatorAgent
from .coordinator_agent import CoordinatorAgent

# 兼容性别名: TrafficAgent → RouteAgent
TrafficAgent = RouteAgent

__all__ = [
    "BaseAgent", "AgentResult",
    "PlannerAgent", "CoordinatorAgent",
    "WeatherAgent", "AttractionAgent",
    "HotelAgent", "RouteAgent", "TrafficAgent",
    "SearchAgent", "BudgetAgent", "ScheduleAgent",
    "RecommendationAgent", "EvaluatorAgent",
]
