---
description: 扫描项目中所有 Python 文件的每个函数，为缺少 docstring 的函数添加简要注释（方法+功能）
allowed-tools: [Read, Write, Edit, Bash, Glob, Grep]
---

# 函数注释补充 Skill

当用户调用此 skill 时（如"给函数加注释"、"补全 docstring"、"add-docstrings"），
扫描项目所有 `.py` 文件，为每个缺少 docstring 的函数添加简要注释。

## 排除范围

- `.venv/`、`__pycache__/`、`.git/`、`.idea/`
- `node_modules/`、`logs/`、`*.db`

## 注释格式

```python
def function_name(arg1: type, arg2: type) -> ReturnType:
    """用[方法/技术]实现[功能描述]。

    Args:
        arg1: 参数说明。
        arg2: 参数说明。

    Returns:
        返回值说明。
    """
```

对简单函数、单行函数，用简化格式：

```python
def helper(x: int) -> int:
    """用[方法]计算[结果]。"""
```

基本原则：
- 每个函数必须有 docstring
- 一行说清"用什么方法做什么事"
- 参数和返回值有类型注解时，Args/Returns 可省略
- 注释用中文

## 扫描策略

1. 用 `Glob` 列出所有 `travel_agent/**/*.py` 和 `app.py`
2. 分批次处理（每次 3-4 个文件并行）
3. 对每个文件，识别所有 `def` 和 `async def` 函数/方法
4. 检查是否已有 docstring（紧跟在 `def` 后的 `"""..."""` 或 `'''...'''`）
5. 缺则补充，已有则跳过

## 报告格式

处理完每个文件后输出：

```
📄 agents/planner.py
  ✅ _weekday_cn() — 已有注释
  ✅ PlannerAgent.__init__() — 已有注释
  🔧 PlannerAgent._analyze_intent() — 补充: 用 LLM JSON 模式提取用户旅行需求参数
  🔧 PlannerAgent._execute_phase1() — 补充: 用 asyncio.gather 并行执行天气/景点/酒店/搜索/建议 Agent
  ...
```

## 完成报告

全部处理完后输出：

```
=== 函数注释补充完成 ===
扫描文件: N 个
函数总数: M 个
已有注释: X 个
本次补充: Y 个
跳过(特殊方法等): Z 个
```
