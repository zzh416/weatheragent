---
description: Check and repair every function in every Python file of the project
allowed-tools: [Read, Write, Edit, Bash, Glob, Grep]
---

# Code Repair Skill

When the user invokes this skill (e.g., "检查项目", "code repair", "修复代码"), systematically scan every Python source file in the project and inspect each function/method for the following issues, then repair them.

## Scope

Scan all `.py` files in the project, excluding:
- `.venv/` directory (third-party packages)
- `__pycache__/` directories
- Files matching `__pycache__`, `.git`, `.idea`, test fixtures

## Inspection Checklist (per function/method)

For every function and method found in each file, check these items:

### 1. Missing Docstrings
- Every `def` and `async def` (including class methods) should have a docstring.
- Magic methods like `__init__`, `__str__`, `__repr__` are exempt if the class already has a class-level docstring.
- Single-line well-named private methods (`_helper()`) and property getters may be left undocumented if the logic is self-evident.
- Add concise docstrings in Chinese (matching the project convention) describing what the function does, its parameters, and return value.

### 2. Missing or Incomplete Type Hints
- All function parameters should have type annotations.
- All return values should have type annotations (`-> Type`).
- Use `typing` module types (`List`, `Dict`, `Optional`, `Union`, etc.).
- For callbacks or complex types, use `Callable` or `Any`.

### 3. Bare `except:` Clauses
- Replace `except:` or `except Exception:` with specific exception types.
- At minimum, use `except Exception as e:` if the specific exception is unknown.

### 4. `print()` Statements (Production Code)
- Replace `print()` debugging statements with `logging` (`logger.info()`, `logger.debug()`, `logger.warning()`).
- If the module has no logger, add `logger = logging.getLogger(__name__)` at module level.
- Keep `print()` only in CLI entry points, scripts, or Streamlit UI where intentional.

### 5. Unused Imports
- Remove any import that is never referenced in the file.
- Be careful with imports used only in type hints (string annotations or `TYPE_CHECKING` blocks).

### 6. Potentially Dangerous Patterns
- Mutable default arguments (`def foo(lst=[])` → `def foo(lst=None)`)
- Undefined names or missing imports
- `is` comparisons with literals (`x is 5` → `x == 5`)
- Overwriting built-in names (`list`, `dict`, `id`, `type`, `input`, etc.)

### 7. Error Handling Gaps
- I/O operations (file reads, network calls) without try/except
- Functions that can return `None` but callers don't check
- Missing `with` statements for resource management (file handles, etc.)

## Repair Workflow

1. **List all Python files** in the project (excluding `.venv/`, `__pycache__/`, `.git/`).
2. **Process files in batches** - read 2-3 files in parallel, inspect all functions.
3. **For each function**, run through the checklist above.
4. **Report findings** to the user as each file is processed:
   ```
   📄 agent/llm_interface.py
     ✅ generate() - OK
     ⚠️ _classify_error() - 缺少返回值类型注解
     🔧 _retry_with_backoff() - 修复: 添加 docstring
   ```
5. **Apply fixes** using Edit tool for each issue found.
6. **After all files are processed**, print a summary report:
   - Total files scanned
   - Total functions checked
   - Issues found and fixed (by category)
   - Any issues that were skipped (with reasons)

## Repair Principles

- **Be conservative**: Don't change working logic. Only fix clear defects and style issues.
- **Match project conventions**: Use Chinese docstrings, follow existing patterns.
- **Don't over-engineer**: Don't add complex abstractions or error handling for impossible scenarios.
- **One concern per edit**: Fix each issue with a single, targeted Edit call.
- **Preserve behavior**: The code must work exactly the same after repair.

## Example Fixes

Before:
```python
def search(query, top_k, threshold=None):
    results = db.query(query)
    return results[:top_k]
```

After:
```python
def search(query: str, top_k: int, threshold: Optional[float] = None) -> List[Dict]:
    """检索与查询最相关的文档。

    Args:
        query: 搜索查询字符串。
        top_k: 返回的最大文档数。
        threshold: 相关性分数阈值，低于此值的文档将被过滤。

    Returns:
        相关文档列表，每个文档以字典形式表示。
    """
    results = db.query(query)
    return results[:top_k]
```
