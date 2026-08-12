# JSONDecodeError 恢复策略

## 特征
- 异常类型: `json.JSONDecodeError`, `json.decoder.JSONDecodeError`
- 常见消息: `Expecting value`, `Expecting property name`, `Invalid control character`

## 发生场景
1. LLM 返回的 JSON 被 markdown 代码块包裹 (```json ... ```)
2. JSON 字符串中包含未转义的换行符或控制字符
3. 字段值含非法字符（单引号代替双引号）
4. LLM 在 JSON 前后附加了解释文本

## 恢复方法

### 步骤1: 提取 JSON
```python
# 尝试从 markdown 代码块中提取
match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', text, re.DOTALL)
if match:
    text = match.group(1)

# 尝试找到 { 到 } 的区间
start = text.find('{')
end = text.rfind('}') + 1
if start >= 0 and end > start:
    text = text[start:end]
```

### 步骤2: 修复 JSON
```python
# 修复常见问题
text = text.replace("'", '"')           # 单引号→双引号
text = re.sub(r'(\w+):', r'"\1":', text) # 无引号键→加引号
text = text.replace('\n', '\\n')         # 转义换行
text = re.sub(r',\s*}', '}', text)       # 移除尾随逗号
```

### 步骤3: 重新解析
```python
try:
    return json.loads(text)
except:
    return None
```

## 恢复策略: json_repair
执行以上3步后重新尝试解析。如果仍然失败，返回错误。
