# travel_agent/skills/loader.py
"""SkillLoader — 渐进式披露的 Skill 加载器

新格式：每个 Skill 是一个目录，包含:
  SKILL.md           — 元数据（YAML frontmatter）+ 指令（body）
  references/*.md    — 知识资源（规则、经验、最佳实践）
  scripts/*.py       — 执行资源（Python async execute 函数）

加载层级（逐级深入）：
  Level 1: list_skills()        → 扫描目录名（无 I/O 缓存 SKILL.md 外）
  Level 2: load_metadata(name)  → 解析 SKILL.md YAML frontmatter + instruction
  Level 3: load_reference(name) → 加载 references/ 下 .md 文件
  Level 4: load_script(name)    → 加载 scripts/ 下 .py 文件
  Level 5: execute(name, args)  → 编译 + 执行脚本
"""

import os
import re
import yaml
import asyncio
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any, Optional
from dataclasses import dataclass, field


@dataclass
class SkillMeta:
    """Skill 元数据（Level 2 产出）"""
    name: str
    description: str
    instruction: str = ""                              # SKILL.md body（指令文本）
    mcp_dependencies: list[str] = field(default_factory=list)
    tool_definition: dict = field(default_factory=dict)
    file_path: str = ""

    def to_tool_def(self) -> dict:
        """转为 OpenAI Function Calling 工具定义"""
        td = self.tool_definition
        return {
            "type": "function",
            "function": {
                "name": td.get("name", self.name),
                "description": td.get("description", self.description),
                "parameters": td.get("parameters", {"type": "object", "properties": {}, "required": []}),
            }
        }


class SkillLoader:
    """渐进式 Skill 加载器

    用法:
        loader = SkillLoader("path/to/skills")
        # Level 1: 列出所有 Skill 名称
        names = loader.list_skills()
        # Level 2: 加载某个 Skill 的元数据和指令
        meta = loader.load_metadata("weather_current")
        instruction = loader.load_instruction("weather_current")
        # Level 3: 加载参考知识
        refs = loader.list_references("weather_current")
        ref = loader.load_reference("weather_current", "weather_rules")
        # Level 4-5: 列出脚本，执行
        scripts = loader.list_scripts("weather_current")
        result = await loader.execute("weather_current", {"city": "Tokyo"}, context)
    """

    def __init__(self, skills_dir: str = None):
        """设置 Skill 目录路径并初始化元数据、指令、参考知识、脚本和已编译函数的五级缓存字典。"""
        if skills_dir is None:
            skills_dir = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                ".claude", "skills"
            )
        self.skills_dir = skills_dir
        # 缓存
        self._meta_cache: dict[str, SkillMeta] = {}
        self._instruction_cache: dict[str, str] = {}
        self._reference_cache: dict[str, dict[str, str]] = {}  # {skill_name: {ref_name: content}}
        self._script_cache: dict[str, dict[str, str]] = {}     # {skill_name: {script_name: code}}
        self._func_cache: dict[str, callable] = {}

    # ================================================================
    # Level 1: 列出所有 Skill（扫描 SKILL.md）
    # ================================================================
    def list_skills(self) -> list[str]:
        """扫描包含 SKILL.md 的目录，返回 Skill 名称列表"""
        names = []
        if not os.path.isdir(self.skills_dir):
            return []
        for fname in sorted(os.listdir(self.skills_dir)):
            full_path = os.path.join(self.skills_dir, fname)
            if os.path.isdir(full_path) and os.path.isfile(os.path.join(full_path, "SKILL.md")):
                # 跳过特殊目录
                if not fname.startswith("_") and not fname.startswith("."):
                    names.append(fname)
        return names

    # ================================================================
    # Level 2: 加载元数据和指令
    # ================================================================
    def _get_skill_dir(self, name: str) -> Optional[str]:
        """获取 Skill 目录路径（必须包含 SKILL.md）"""
        skill_dir = os.path.join(self.skills_dir, name)
        if os.path.isdir(skill_dir) and os.path.isfile(os.path.join(skill_dir, "SKILL.md")):
            return skill_dir
        return None

    def load_metadata(self, name: str) -> Optional[SkillMeta]:
        """解析 SKILL.md 的 YAML frontmatter，body 存入 instruction"""
        if name in self._meta_cache:
            return self._meta_cache[name]

        skill_dir = self._get_skill_dir(name)
        if not skill_dir:
            return None

        skill_md_path = os.path.join(skill_dir, "SKILL.md")
        raw = self._read_file(skill_md_path)
        frontmatter_str, body = self._parse_skill_md(raw)

        try:
            data = yaml.safe_load(frontmatter_str) or {}
        except yaml.YAMLError:
            return None

        instruction = body.strip() if body else ""

        meta = SkillMeta(
            name=data.get("name", name),
            description=data.get("description", ""),
            instruction=instruction,
            mcp_dependencies=data.get("mcp_dependencies", []),
            tool_definition=data.get("tool_definition", {}),
            file_path=skill_md_path,
        )
        self._meta_cache[name] = meta
        self._instruction_cache[name] = instruction
        return meta

    def load_instruction(self, name: str) -> str:
        """返回 SKILL.md 的 body（指令文本）"""
        if name in self._instruction_cache:
            return self._instruction_cache[name]
        meta = self.load_metadata(name)
        if meta:
            return meta.instruction
        return ""

    def load_all_metadata(self) -> dict[str, SkillMeta]:
        """加载所有 Skill 的元数据"""
        result = {}
        for name in self.list_skills():
            meta = self.load_metadata(name)
            if meta:
                result[name] = meta
        return result

    # ================================================================
    # Level 3: 加载 Reference（知识资源）
    # ================================================================
    def list_references(self, name: str) -> list[str]:
        """列出 Skill 的 references/ 下所有 .md 文件名（不含路径和扩展名）"""
        skill_dir = self._get_skill_dir(name)
        if not skill_dir:
            return []
        ref_dir = os.path.join(skill_dir, "references")
        if not os.path.isdir(ref_dir):
            return []
        refs = []
        for fname in sorted(os.listdir(ref_dir)):
            if fname.endswith(".md"):
                refs.append(fname[:-3])  # 去掉 .md
        return refs

    def load_reference(self, name: str, ref_name: str = None) -> str:
        """加载 Skill 的参考知识

        Args:
            name: Skill 名称
            ref_name: 指定 reference 名称（不含 .md）。为 None 时加载所有 references 合并返回。
        """
        cache_key = name
        if cache_key not in self._reference_cache:
            self._reference_cache[cache_key] = {}

        if ref_name and ref_name in self._reference_cache[cache_key]:
            return self._reference_cache[cache_key][ref_name]

        skill_dir = self._get_skill_dir(name)
        if not skill_dir:
            return ""

        ref_dir = os.path.join(skill_dir, "references")
        if not os.path.isdir(ref_dir):
            return ""

        if ref_name:
            # 加载单个 reference
            ref_path = os.path.join(ref_dir, f"{ref_name}.md")
            if os.path.isfile(ref_path):
                content = self._read_file(ref_path)
                self._reference_cache[cache_key][ref_name] = content
                return content
            return ""
        else:
            # 加载所有 references 合并返回（向后兼容 BaseAgent.get_reference()）
            if None in self._reference_cache[cache_key]:
                return self._reference_cache[cache_key][None]

            parts = []
            for fname in sorted(os.listdir(ref_dir)):
                if fname.endswith(".md"):
                    content = self._read_file(os.path.join(ref_dir, fname))
                    parts.append(content)
            merged = "\n\n".join(parts)
            self._reference_cache[cache_key][None] = merged
            return merged

    # ================================================================
    # Level 4: 加载 Script（可执行代码）
    # ================================================================
    def list_scripts(self, name: str) -> list[str]:
        """列出 Skill 的 scripts/ 下所有 .py 文件名（不含路径和扩展名）"""
        skill_dir = self._get_skill_dir(name)
        if not skill_dir:
            return []
        script_dir = os.path.join(skill_dir, "scripts")
        if not os.path.isdir(script_dir):
            return []
        scripts = []
        for fname in sorted(os.listdir(script_dir)):
            if fname.endswith(".py") and not fname.startswith("_"):
                scripts.append(fname[:-3])  # 去掉 .py
        return scripts

    def load_script(self, name: str, script_name: str = None) -> str:
        """加载 Skill 的可执行代码

        Args:
            name: Skill 名称
            script_name: 指定 script 名称（不含 .py）。为 None 时加载 scripts/ 下第一个 .py 文件。
        """
        cache_key = name
        if cache_key not in self._script_cache:
            self._script_cache[cache_key] = {}

        if script_name and script_name in self._script_cache[cache_key]:
            return self._script_cache[cache_key][script_name]

        skill_dir = self._get_skill_dir(name)
        if not skill_dir:
            return ""

        script_dir = os.path.join(skill_dir, "scripts")
        if not os.path.isdir(script_dir):
            return ""

        if script_name:
            script_path = os.path.join(script_dir, f"{script_name}.py")
            if os.path.isfile(script_path):
                code = self._read_file(script_path)
                self._script_cache[cache_key][script_name] = code
                return code
            return ""
        else:
            # 加载第一个 .py 文件
            for fname in sorted(os.listdir(script_dir)):
                if fname.endswith(".py") and not fname.startswith("_"):
                    code = self._read_file(os.path.join(script_dir, fname))
                    self._script_cache[cache_key][fname[:-3]] = code
                    return code
            return ""

    # ================================================================
    # Level 5: 编译 + 执行脚本
    # ================================================================
    def _compile(self, name: str, script_name: str = None) -> Optional[callable]:
        """通过 exec 编译脚本代码为可执行函数并缓存"""
        cache_key = f"{name}:{script_name or '__default__'}"
        if cache_key in self._func_cache:
            return self._func_cache[cache_key]

        code = self.load_script(name, script_name)
        if not code:
            return None

        # 将 __builtins__ 和常用模块注入命名空间
        # 包括异步 LLM 调用辅助，避免同步调用阻塞事件循环
        import json as _json_mod
        from ..llm.client import call_llm_json as _sync_llm_json

        async def _async_llm_json(messages, temperature=0.3, model=None):
            """异步 LLM JSON 调用 — 在 exec 脚本中使用"""
            try:
                return await asyncio.to_thread(_sync_llm_json, messages, temperature, model)
            except Exception as e:
                raise RuntimeError(f"LLM 调用失败: {e}") from e

        def _log_skill(level, msg, **ctx):
            """轻量级日志包装器，供 skill 脚本在 except 块中调用"""
            import logging as _logging
            _logger = _logging.getLogger(f"skill.{name}")
            log_fn = getattr(_logger, level, _logger.warning)
            ctx_str = " ".join(f"{k}={v}" for k, v in ctx.items()) if ctx else ""
            log_fn(f"{msg} {ctx_str}".strip())

        def _cache_get(key):
            try:
                from ..memory.session_cache import get_session_cache
                return get_session_cache().get(f"skill:{key}")
            except Exception:
                return None

        def _cache_set(key, value, ttl):
            try:
                from ..memory.session_cache import get_session_cache
                get_session_cache().set(f"skill:{key}", value, ttl)
            except Exception:
                pass

        async def try_mcp_or_llm(mcp_manager, server, tool, mcp_args,
                                  system_prompt=None, user_content="", error_result=None,
                                  *, provenance=None, list_key=None):
            """调用 MCP，并在允许时使用模型建议。仅缓存来源明确的工具结果。"""
            cache_ttl = 21600 if server == "hotel" else 1800
            serialized_args = _json_mod.dumps(mcp_args, sort_keys=True, ensure_ascii=False)
            key = f"provider:{server}:{tool}:{sha256(serialized_args.encode()).hexdigest()}"

            def usable(payload):
                return (
                    isinstance(payload, dict)
                    and bool(payload)
                    and not payload.get("error")
                    and (list_key is None or isinstance(payload.get(list_key), list))
                )

            def record(source, fetched_at=None, retryable=False, cached=False):
                if provenance is not None:
                    provenance.update(
                        source=source, fetched_at=fetched_at,
                        retryable=retryable, cached=cached,
                    )

            record("none")
            cached = await asyncio.to_thread(_cache_get, key)
            if isinstance(cached, dict) and cached.get("fetched_at") and usable(cached.get("data")):
                record(server, cached["fetched_at"], cached=True)
                return cached["data"]

            if mcp_manager:
                try:
                    result = await asyncio.wait_for(
                        mcp_manager.call_tool(server, tool, mcp_args), timeout=2
                    )
                    if usable(result):
                        fetched_at = datetime.now(timezone.utc).isoformat()
                        await asyncio.to_thread(
                            _cache_set, key, {"data": result, "fetched_at": fetched_at}, cache_ttl,
                        )
                        record(server, fetched_at)
                        return result
                    _log_skill("warning", f"MCP {server}/{tool} 返回空值、错误或无效结构")
                except asyncio.TimeoutError:
                    record("none", retryable=True)
                    _log_skill("warning", f"MCP {server}/{tool} 超时(2s)")
                except Exception:
                    _log_skill("warning", f"MCP {server}/{tool} 调用失败")
            else:
                _log_skill("warning", f"MCP Manager 不可用，无法查询 {server}/{tool}")

            if system_prompt is None:
                return error_result if error_result is not None else {"error": f"{server}/{tool} 调用失败"}

            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ]
            try:
                resp = await _async_llm_json(messages, temperature=0.3)
                content = resp.choices[0].message.content
                # 去掉可能的 markdown 代码块包裹
                content = content.strip()
                if content.startswith("```"):
                    lines = content.split("\n")
                    content = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
                data = _json_mod.loads(content)
                if usable(data):
                    record("llm", datetime.now(timezone.utc).isoformat())
                    return data
            except Exception as e:
                _log_skill("error", f"LLM 降级也失败: {e}", server=server, tool=tool)

            if error_result is not None:
                return error_result
            return {"error": f"{server}/{tool} 调用失败"}

        exec_globals = {
            "asyncio": asyncio,
            "__builtins__": __builtins__,
            "json": _json_mod,
            "async_llm_json": _async_llm_json,
            "logger": _log_skill,
            "try_mcp_or_llm": try_mcp_or_llm,
        }
        exec(code, exec_globals)
        func = exec_globals.get("execute")
        if func:
            self._func_cache[cache_key] = func
        return func

    async def execute(self, name: str, arguments: dict, context: dict, script_name: str = None) -> Any:
        """加载并执行 Skill 脚本

        Args:
            name: Skill 名称
            arguments: 工具调用参数
            context: 上下文（含 mcp_manager, llm_client, tool_registry 等）
            script_name: 指定脚本名称（不含 .py）。为 None 时使用默认脚本。

        Returns:
            脚本执行结果
        """
        func = self._compile(name, script_name)
        if not func:
            return {"error": f"Skill '{name}' 脚本加载失败"}

        try:
            result = func(arguments, context)
            if asyncio.iscoroutine(result):
                result = await result
            return result
        except Exception as e:
            return {"error": f"Skill '{name}' 执行异常: {str(e)}"}

    # ================================================================
    # 工具定义 & 参考知识拼接（给 LLM / Agent）
    # ================================================================
    def get_tool_definitions(self, names: list[str] = None) -> list[dict]:
        """获取指定 Skill 列表的 Function Calling 工具定义"""
        if names is None:
            names = self.list_skills()
        tools = []
        for name in names:
            meta = self.load_metadata(name)
            if meta:
                tools.append(meta.to_tool_def())
        return tools

    def get_reference_for_prompt(self, names: list[str]) -> str:
        """将多个 Skill 的 Reference 拼接为系统提示词"""
        parts = []
        for name in names:
            ref = self.load_reference(name)  # 加载所有 references 合并
            if ref:
                parts.append(f"## {name}\n{ref}")
        return "\n\n".join(parts)

    # ================================================================
    # 内部方法
    # ================================================================
    def _read_file(self, filepath: str) -> str:
        """读取文件内容，UTF-8 编码。"""
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read()

    def _parse_skill_md(self, raw: str) -> tuple[str, str]:
        """解析 SKILL.md，返回 (frontmatter_yaml_str, body_markdown_str)"""
        match = re.match(r'^---\s*\n(.*?)\n---\s*\n?(.*)', raw, re.DOTALL)
        if match:
            return match.group(1), match.group(2)
        return "", raw

    def clear_cache(self) -> None:
        """清除缓存（开发时热重载用）。"""
        self._meta_cache.clear()
        self._instruction_cache.clear()
        self._reference_cache.clear()
        self._script_cache.clear()
        self._func_cache.clear()


# 默认加载器（指向 skills 目录）
_default_loader: Optional[SkillLoader] = None


def get_loader(skills_dir: Optional[str] = None) -> SkillLoader:
    """获取全局 SkillLoader 单例。

    Args:
        skills_dir: Skills 目录路径，为 None 时使用默认路径。

    Returns:
        SkillLoader 实例。
    """
    global _default_loader
    if _default_loader is None or skills_dir is not None:
        _default_loader = SkillLoader(skills_dir)
    return _default_loader


