# Anti-Scam Detection 示例

演示使用 FlowAgent `rule` + `notify` agents 构建反诈骗关键词检测工作流。

## 快速运行

```bash
# 验证配置
flowagent validate examples/anti_scam/workflow.yaml

# 执行工作流
flowagent run examples/anti_scam/workflow.yaml

# 生成 Mermaid DAG 可视化
python -c "
from flowagent.core.schema import load_workflow
from flowagent.observe import generate_mermaid
schema = load_workflow('examples/anti_scam/workflow.yaml')
print(generate_mermaid(schema))
"

# 开发模式（热加载）
flowagent dev examples/anti_scam/workflow.yaml
```

## 工作流结构

1. **extract_text** — 使用 rule agent 验证输入文本存在
2. **check_keywords** — 规则匹配检测诈骗关键词
3. **notify_result** — notify agent 发送告警（on_failure: warn，连接失败不中断）

## 说明

此示例使用 `rule` 和 `notify` agents，无需 LLM API Key 即可完整运行，
适合验证框架基础功能的端到端可用性。
