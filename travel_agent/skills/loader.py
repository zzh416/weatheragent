# travel_agent/skills/loader.py
"""SkillLoader — 渐进式披露的 Skill 加载器

新格式：每个 Skill 是一个目录，包含:
  SKILL.md           — 元数据（YAML frontmatter）+ 指令（body）
  references/*.md    — 知识资源（规则、经验、最佳实践）
  scripts/*.py       — 执行资源（Python async execute 函数）

加载层级（逐级深入）：
  Level 1: list_skills()        → 枚举包含 SKILL.md 的目录
  Level 2: 读取 SKILL.md 元数据，选中后加载正文
  Level 3: load_reference(name) → 加载选中技能的 references/ 下 .md 文件
  Level 4: load_script(name)    → 读取选中脚本源码并检查入口
  Level 5: execute(name, args)  → 编译 + 执行脚本
"""

import asyncio
import ast
import json
import os
import re
from collections.abc import Iterable
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any, Optional
from dataclasses import dataclass, field, replace

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError


LEGACY_RESULT_KEYS = {
    "poi.search": "pois",
    "hotel.search": "hotels",
    "hotel.filter": "filtered",
    "weather.forecast": "forecasts",
    "travel.knowledge": "summary",
    "itinerary.generate": "days",
}


@dataclass
class SkillMeta:
    """Skill 元数据（Level 2 产出）"""
    name: str
    description: str
    instruction: str = ""                              # SKILL.md body（指令文本）
    mcp_dependencies: list[str] = field(default_factory=list)
    tool_definition: dict = field(default_factory=dict)
    file_path: str = ""
    skill_id: str = ""
    capability: str = ""
    keywords: tuple[str, ...] = ()
    priority: int = 0
    allow_without_mcp: bool = False
    result_key: str = ""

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
        self._reference_cache: dict[str, dict[str | None, str]] = {}  # {skill_name: {ref_name: content}}
        self._script_cache: dict[str, dict[str, str]] = {}     # {skill_name: {script_name: code}}
        self._func_cache: dict[str, callable] = {}
        self._runtime_catalog: tuple[tuple[SkillMeta, Draft202012Validator], ...] | None = None

    # ================================================================
    # Level 1: 列出所有 Skill（扫描 SKILL.md）
    # ================================================================
    def list_skills(self) -> list[str]:
        """扫描包含 SKILL.md 的目录，返回 Skill 名称列表"""
        names = []
        if not os.path.isdir(self.skills_dir):
            return []
        for fname in sorted(os.listdir(self.skills_dir)):
            if not fname.startswith(("_", ".")) and self._get_skill_dir(fname):
                names.append(fname)
        return names

    # ================================================================
    # Level 2: 加载元数据和指令
    # ================================================================
    def _get_skill_dir(self, name: str) -> Optional[str]:
        """获取 Skill 目录路径（必须包含 SKILL.md）"""
        if not name or name in {".", ".."} or "/" in name or "\\" in name or ":" in name:
            return None
        skill_dir = os.path.join(self.skills_dir, name)
        manifest = os.path.join(skill_dir, "SKILL.md")
        if self._inside(skill_dir, self.skills_dir) and self._inside(manifest, skill_dir) and os.path.isfile(manifest):
            return skill_dir
        return None

    def load_metadata(self, name: str) -> Optional[SkillMeta]:
        """显式加载技能元数据和指令。"""
        meta = self._load_metadata(name)
        return replace(meta, instruction=self.load_instruction(name)) if meta else None

    def _load_metadata(self, name: str) -> Optional[SkillMeta]:
        """仅读取 SKILL.md 的 YAML frontmatter，供发现阶段使用。"""
        if name in self._meta_cache:
            return self._meta_cache[name]

        skill_dir = self._get_skill_dir(name)
        if not skill_dir:
            return None

        skill_md_path = os.path.join(skill_dir, "SKILL.md")
        try:
            data = yaml.safe_load(self._read_frontmatter(skill_md_path)) or {}
        except (OSError, UnicodeError, yaml.YAMLError, RecursionError):
            return None
        if not isinstance(data, dict):
            return None

        runtime = data.get("runtime", {})
        skill_name = data.get("name", name)
        description = data.get("description", "")
        dependencies = data.get("mcp_dependencies", [])
        definition = data.get("tool_definition", {})
        if not isinstance(runtime, dict) or not isinstance(definition, dict):
            return None
        if not isinstance(skill_name, str) or not isinstance(description, str):
            return None
        capability = runtime.get("capability", "")
        keywords = runtime.get("keywords", [])
        priority = runtime.get("priority", 0)
        allow_without_mcp = runtime.get("allow_without_mcp", False)
        if not isinstance(capability, str) or type(priority) is not int or type(allow_without_mcp) is not bool:
            return None
        capability = capability.strip()
        result_key = runtime.get("result_key", LEGACY_RESULT_KEYS.get(capability, capability))
        if not isinstance(result_key, str):
            return None
        if not self._valid_string_list(dependencies) or not self._valid_string_list(keywords):
            return None

        meta = SkillMeta(
            name=skill_name,
            description=description,
            mcp_dependencies=dependencies,
            tool_definition=definition,
            file_path=skill_md_path,
            skill_id=name,
            capability=capability,
            keywords=tuple(keyword.strip().casefold() for keyword in keywords),
            priority=priority,
            allow_without_mcp=allow_without_mcp,
            result_key=result_key.strip(),
        )
        self._meta_cache[name] = meta
        return meta

    def load_instruction(self, name: str) -> str:
        """返回 SKILL.md 的 body（指令文本）"""
        if name not in self._instruction_cache:
            meta = self._load_metadata(name)
            if not meta:
                return ""
            try:
                _, body = self._parse_skill_md(self._read_file(meta.file_path))
            except (OSError, UnicodeError):
                return ""
            self._instruction_cache[name] = body.strip()
        return self._instruction_cache[name]

    def load_all_metadata(self) -> dict[str, SkillMeta]:
        """加载所有 Skill 的元数据"""
        result = {}
        for name in self.list_skills():
            meta = self.load_metadata(name)
            if meta:
                result[name] = meta
        return result

    def runtime_skills(self) -> tuple[SkillMeta, ...]:
        """列出通过元数据检查的运行时技能。"""
        return tuple(skill for skill, _ in self._catalog())

    def discover(
        self,
        result_key: str,
        arguments: dict,
        *,
        terms: Iterable[str] = (),
        connected_servers: Iterable[str] = (),
        exclude: Iterable[str] = (),
    ) -> list[SkillMeta]:
        """按所需结果、参数、请求关键词和依赖连接状态查找最佳候选。"""
        result_key = LEGACY_RESULT_KEYS.get(result_key, result_key)
        connected = set(connected_servers)
        excluded = set(exclude)
        normalized_terms = tuple(term.casefold() for term in terms if isinstance(term, str))
        best_rank = None
        matches = []
        for skill, validator in self._catalog():
            if skill.result_key != result_key or skill.skill_id in excluded:
                continue
            available = connected.issuperset(skill.mcp_dependencies)
            if not available and not skill.allow_without_mcp:
                continue
            specificity = sum(any(keyword in term for term in normalized_terms) for keyword in skill.keywords)
            if skill.keywords and not specificity:
                continue
            if not validator.is_valid(arguments):
                continue
            rank = (available, specificity, skill.priority)
            if best_rank is None or rank > best_rank:
                matches = []
                best_rank = rank
            if rank == best_rank:
                matches.append(skill)
        return matches

    def _catalog(self) -> tuple[tuple[SkillMeta, Draft202012Validator], ...]:
        if self._runtime_catalog is None:
            index = []
            for name in self.list_skills():
                skill = self._load_metadata(name)
                if not skill or not skill.result_key or not skill.description.strip():
                    continue
                validator = self._argument_validator(skill)
                if validator is not None and self.list_scripts(name):
                    index.append((skill, validator))
            self._runtime_catalog = tuple(index)
        return self._runtime_catalog

    @staticmethod
    def _argument_validator(skill: SkillMeta) -> Draft202012Validator | None:
        schema = skill.tool_definition.get("parameters")
        if not isinstance(schema, dict) or schema.get("type") != "object":
            return None
        try:
            # Plain, self-contained schemas keep catalog validation off the network.
            wire_schema = json.dumps(schema, allow_nan=False)
            if re.search(r'"\$(?:ref|dynamicRef|recursiveRef)"\s*:', wire_schema):
                return None
            Draft202012Validator.check_schema(schema)
            return Draft202012Validator(schema)
        except (TypeError, ValueError, SchemaError, RecursionError):
            return None

    @staticmethod
    def _valid_string_list(values: Any) -> bool:
        return isinstance(values, list) and all(isinstance(value, str) and value.strip() for value in values)

    @staticmethod
    def _inside(path: str, root: str) -> bool:
        try:
            return Path(path).resolve().is_relative_to(Path(root).resolve())
        except (OSError, RuntimeError, ValueError):
            return False

    # ================================================================
    # Level 3: 加载 Reference（知识资源）
    # ================================================================
    def list_references(self, name: str) -> list[str]:
        """列出 Skill 的 references/ 下所有 .md 文件名（不含路径和扩展名）"""
        skill_dir = self._get_skill_dir(name)
        if not skill_dir:
            return []
        ref_dir = os.path.join(skill_dir, "references")
        if not os.path.isdir(ref_dir) or not self._inside(ref_dir, skill_dir):
            return []
        try:
            return [
                filename[:-3] for filename in sorted(os.listdir(ref_dir))
                if filename.endswith(".md") and self._reference_path(name, filename[:-3])
            ]
        except OSError:
            return []

    def _reference_path(self, name: str, ref_name: str) -> str | None:
        skill_dir = self._get_skill_dir(name)
        if not skill_dir or not ref_name or any(part in ref_name for part in ("/", "\\", ":")):
            return None
        ref_dir = os.path.join(skill_dir, "references")
        path = os.path.join(ref_dir, f"{ref_name}.md")
        if self._inside(ref_dir, skill_dir) and self._inside(path, ref_dir) and os.path.isfile(path):
            return path
        return None

    def load_reference(self, name: str, ref_name: str = None) -> str:
        """加载 Skill 的参考知识

        Args:
            name: Skill 名称
            ref_name: 指定 reference 名称（不含 .md）。为 None 时加载所有 references 合并返回。
        """
        cache = self._reference_cache.setdefault(name, {})
        if ref_name not in cache:
            if ref_name is None:
                parts = [self.load_reference(name, reference) for reference in self.list_references(name)]
                content = "\n\n".join(part for part in parts if part)
            else:
                path = self._reference_path(name, ref_name)
                try:
                    content = self._read_file(path) if path else ""
                except (OSError, UnicodeError):
                    content = ""
            cache[ref_name] = content
        return cache[ref_name]

    # ================================================================
    # Level 4: 加载 Script（可执行代码）
    # ================================================================
    def prepare_candidate(self, name: str) -> bool:
        """先加载选中候选的指令和参考资料，再读取源码检查入口。"""
        if f"{name}:__default__" in self._func_cache:
            return True

        self.load_instruction(name)
        self.load_reference(name)
        try:
            tree = ast.parse(self.load_script(name))
        except (OSError, UnicodeError, ValueError, SyntaxError, RecursionError):
            return False
        return any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "execute" for node in tree.body)

    def _script_path(self, name: str, script_name: str) -> str | None:
        skill_dir = self._get_skill_dir(name)
        if not skill_dir or not script_name or any(part in script_name for part in ("/", "\\", ":")):
            return None
        script_dir = os.path.join(skill_dir, "scripts")
        path = os.path.join(script_dir, f"{script_name}.py")
        if self._inside(script_dir, skill_dir) and self._inside(path, script_dir) and os.path.isfile(path):
            return path
        return None

    def list_scripts(self, name: str) -> list[str]:
        """列出 Skill 的 scripts/ 下所有 .py 文件名（不含路径和扩展名）"""
        skill_dir = self._get_skill_dir(name)
        if not skill_dir:
            return []
        script_dir = os.path.join(skill_dir, "scripts")
        if not os.path.isdir(script_dir) or not self._inside(script_dir, skill_dir):
            return []
        try:
            return [
                fname[:-3] for fname in sorted(os.listdir(script_dir))
                if fname.endswith(".py") and not fname.startswith("_") and self._script_path(name, fname[:-3])
            ]
        except OSError:
            return []

    def load_script(self, name: str, script_name: str = None) -> str:
        """加载 Skill 的可执行代码

        Args:
            name: Skill 名称
            script_name: 指定 script 名称（不含 .py）。为 None 时加载 scripts/ 下第一个 .py 文件。
        """
        if script_name is None:
            script_name = next(iter(self.list_scripts(name)), None)
        if script_name is None:
            return ""

        cache = self._script_cache.setdefault(name, {})
        if script_name not in cache:
            script_path = self._script_path(name, script_name)
            if script_path is None:
                return ""
            cache[script_name] = self._read_file(script_path)
        return cache[script_name]

    # ================================================================
    # Level 5: 编译 + 执行脚本
    # ================================================================
    def _compile(self, name: str, script_name: str | None, *, instruction: str, reference: str) -> Optional[callable]:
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

        sections = []
        if instruction:
            sections.append(f"## 当前技能指令\n{instruction}")
        if reference:
            sections.append(f"## 当前技能参考资料\n{reference}")
        guidance = "\n\n".join(sections)

        async def _async_llm_json(messages, temperature=0.3, model=None):
            """异步 LLM JSON 调用 — 在 exec 脚本中使用"""
            try:
                messages = self._with_skill_guidance(messages, guidance)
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
                                  *, provenance=None, list_key=None, mcp_timeout=2):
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

            def record(source, fetched_at=None, retryable=False, cached=False, fallback_reason=None):
                if provenance is not None:
                    provenance.update(
                        source=source, fetched_at=fetched_at,
                        retryable=retryable, cached=cached, fallback_reason=fallback_reason,
                    )

            record("none")
            cached = await asyncio.to_thread(_cache_get, key)
            if isinstance(cached, dict) and cached.get("fetched_at") and usable(cached.get("data")):
                record(server, cached["fetched_at"], cached=True)
                return cached["data"]

            fallback_reason = "provider_unavailable"
            retryable = False
            connected = getattr(mcp_manager, "connected_servers", None)
            if mcp_manager and (connected is None or server in connected):
                fallback_reason = "provider_error"
                try:
                    result = await asyncio.wait_for(
                        mcp_manager.call_tool(server, tool, mcp_args), timeout=mcp_timeout,
                    )
                    if usable(result):
                        fetched_at = datetime.now(timezone.utc).isoformat()
                        if result.get("cacheable") is not False:
                            await asyncio.to_thread(
                                _cache_set, key, {"data": result, "fetched_at": fetched_at}, cache_ttl,
                            )
                        record(server, fetched_at)
                        return result
                    details = {}
                    if server == "hotel" and isinstance(result, dict):
                        code = result.get("provider_error_code")
                        status = result.get("provider_http_status")
                        if isinstance(code, str) and re.fullmatch(r"serpapi_[a-z_]{1,40}", code):
                            details["provider_error_code"] = code
                        if type(status) is int and 100 <= status <= 599:
                            details["provider_http_status"] = status
                    _log_skill("warning", f"MCP {server}/{tool} 返回空值、错误或无效结构", **details)
                except asyncio.TimeoutError:
                    fallback_reason = "provider_timeout"
                    retryable = True
                    _log_skill("warning", f"MCP {server}/{tool} 超时({mcp_timeout}s)")
                except Exception:
                    _log_skill("warning", f"MCP {server}/{tool} 调用失败")
            else:
                _log_skill("warning", f"MCP {server}/{tool} 未连接")

            record("none", retryable=retryable, fallback_reason=fallback_reason)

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
                    record("llm", datetime.now(timezone.utc).isoformat(), fallback_reason=fallback_reason)
                    return data
            except Exception as e:
                _log_skill("error", f"LLM 降级也失败 ({type(e).__name__})", server=server, tool=tool)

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
        instruction = self.load_instruction(name)
        reference = self.get_reference_for_prompt([name])
        func = self._compile(name, script_name, instruction=instruction, reference=reference)
        if not func:
            return {"error": f"Skill '{name}' 脚本加载失败"}

        skill_context = {**context, "skill_instruction": instruction, "skill_reference": reference}
        try:
            result = func(arguments, skill_context)
            if asyncio.iscoroutine(result):
                result = await result
            return result
        except Exception as e:
            return {"error": f"Skill '{name}' 执行异常: {str(e)}"}

    # ================================================================
    # 工具定义 & 参考知识拼接（给 LLM / Agent）
    # ================================================================
    @staticmethod
    def _with_skill_guidance(messages: list[dict], guidance: str) -> list[dict]:
        if not guidance:
            return messages
        supplement = (
            "以下是当前技能的执行指导和参考资料。本次调用的输出格式和事实核验要求优先。"
            "资料示例仅供说明，资源加载标记由运行时处理。"
            f"\n\n{guidance}"
        )
        for index, message in enumerate(messages):
            if message.get("role") == "system" and isinstance(message.get("content"), str):
                enriched = {**message, "content": f"{message['content']}\n\n{supplement}"}
                return [*messages[:index], enriched, *messages[index + 1:]]
        return [{"role": "system", "content": supplement}, *messages]

    def get_tool_definitions(self, names: list[str] = None) -> list[dict]:
        """获取指定 Skill 列表的 Function Calling 工具定义"""
        if names is None:
            names = self.list_skills()
        tools = []
        for name in names:
            meta = self._load_metadata(name)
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

    @staticmethod
    def _read_frontmatter(filepath: str) -> str:
        with open(filepath, "r", encoding="utf-8") as manifest:
            if manifest.readline().rstrip() != "---":
                return ""
            lines = []
            for line in manifest:
                if line.rstrip() == "---":
                    return "".join(lines)
                lines.append(line)
        return ""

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
        self._runtime_catalog = None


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


