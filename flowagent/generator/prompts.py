"""System prompt builder for WorkflowGenerator.

Provides:
    build_system_prompt() -> str  — construct the LLM system prompt with:
        - Role definition
        - Output constraints
        - WorkflowSchema JSON Schema (injected at call time)
        - Two few-shot examples (sequential + parallel with depends_on)
"""

from __future__ import annotations

import json

from flowagent.core.schema import WorkflowSchema


# ---------------------------------------------------------------------------
# Few-shot examples (plain strings, NOT f-strings, to avoid double-escaping
# Jinja2 {{ }} template variables with Python string formatting)
# ---------------------------------------------------------------------------

_EXAMPLE_1_SEQUENTIAL = """\
示例 1：顺序执行（2 个 LLM 步骤）
用户描述：「先将文章摘要，再将摘要翻译成英文」
生成的 workflow.yaml：

name: summarize_and_translate
version: "1.0"
steps:
  - id: summarize
    agent: llm
    config:
      model: gpt-4o
    prompt: |
      请将以下文章内容做简洁摘要（200 字以内）：
      {{ state.input.content }}

  - id: translate
    agent: llm
    depends_on: [summarize]
    config:
      model: gpt-4o
    prompt: |
      请将下面的中文摘要翻译成英文：
      {{ state.summarize.output }}
"""

_EXAMPLE_2_PARALLEL_MERGE = """\
示例 2：并行执行后合并（depends_on 合并模式）
用户描述：「并行分析文本的情感和关键词，最后汇总结果」
生成的 workflow.yaml：

name: parallel_analysis
version: "1.0"
max_concurrency: 4
steps:
  - id: sentiment
    agent: llm
    config:
      model: gpt-4o
    prompt: |
      分析下面文本的情感倾向（正面/负面/中性），只返回一个词：
      {{ state.input.text }}

  - id: keywords
    agent: llm
    config:
      model: gpt-4o
    prompt: |
      提取下面文本的 5 个关键词，用逗号分隔：
      {{ state.input.text }}

  - id: summary
    agent: llm
    depends_on: [sentiment, keywords]
    config:
      model: gpt-4o
    prompt: |
      根据情感分析结果「{{ state.sentiment.output }}」
      和关键词「{{ state.keywords.output }}」，
      写一段 100 字的综合分析报告。
"""


def build_system_prompt() -> str:
    """Build the system prompt for WorkflowGenerator.

    Injects the WorkflowSchema JSON Schema and two few-shot examples
    (sequential and parallel-merge patterns) into the prompt.

    Returns:
        A complete system prompt string suitable for use as the ``system``
        message in an OpenAI chat completion request.
    """
    schema = WorkflowSchema.model_json_schema()
    schema_str = json.dumps(schema, indent=2, ensure_ascii=False)

    prompt_parts = [
        "你是一个工作流配置生成专家，根据用户的自然语言描述生成合法的 workflow.yaml 配置文件内容。",
        "",
        "【输出约束】",
        "- 只输出 YAML 内容，不加任何解释文字",
        "- 不要使用代码块标记（不要用 ```yaml 或 ``` 包裹）",
        "- 不要输出 <think> 标签或思考过程",
        "- 输出必须是可直接保存为 workflow.yaml 的合法 YAML",
        "",
        "【WorkflowSchema 定义（你生成的 YAML 必须符合此 schema）】",
        "```json",
        schema_str,
        "```",
        "",
        "【重要字段说明】",
        "- name: 工作流名称（必填）",
        "- version: 版本字符串（默认 \"1.0\"）",
        "- max_concurrency: 最大并发步骤数（默认 10）",
        "- steps: 步骤列表（必填，至少 1 个步骤）",
        "  - id: 步骤唯一标识符（必填，在工作流内不可重复）",
        "  - agent: 使用的 Agent 类型（必填，例如 llm、rule、notify）",
        "  - depends_on: 依赖的步骤 id 列表（默认为空，即可立即执行）",
        "  - prompt: 提示词模板，支持 Jinja2 语法（用 {{ state.步骤id.output }} 引用前序输出）",
        "  - config: 步骤配置字典（例如 model、temperature）",
        "",
        "【Few-shot 示例】",
        _EXAMPLE_1_SEQUENTIAL,
        _EXAMPLE_2_PARALLEL_MERGE,
        "【注意】",
        "- prompt 字段使用 YAML block scalar（即 prompt: |）避免与 YAML flow mapping 冲突",
        "- 引用前序步骤输出时使用 {{ state.步骤id.output }} 格式",
        "- depends_on 必须引用已存在的步骤 id，不能引用不存在的步骤",
        "- 每个步骤的 id 在整个工作流中必须唯一",
    ]

    return "\n".join(prompt_parts)
