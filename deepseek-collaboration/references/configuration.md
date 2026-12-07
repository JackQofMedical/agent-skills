# 全局配置维护与最小验证

仅在用户要求部署、修复或核验配置时使用，日常调用无需重新部署。

## 检查与合并

1. 检查实际 Codex 版本和工具参数；按用户作用域读取 config、适用 AGENTS、代理和技能元数据。只读必要配置，不扫描其他项目或认证文件。
2. 创建可识别备份，记录修改前哈希与准确路径；写入前再次核对，并发变化先合并。使用最小差异，保留用户原有配置。
3. 主控沿用当前会话的模型和推理设置，不设目标型号；本技能只维护子代理配置，不为协作流程写入或修改顶层 `model`、`model_reasoning_effort`。保留用户已有的客户端模型偏好；子代理目标按 SKILL.md。字段以当前安装版本和官方文档为准。
4. 用户级配置在 `~/.codex/config.toml`；使用 `[agents]` 下的 `enabled`、`default_subagent_model`、`default_subagent_reasoning_effort`、`max_concurrent_threads_per_session`。本技能子 agent 目标为 `ccs-agent2api/deepseek-v4.1-flash`；用户选择子 agent 总上限为 6（不含主 agent）；分类上限见 SKILL.md 的角色表，由主 agent 在派发和复用时统一调度。分类限额是技能规则，不臆造对应 TOML 字段或声称客户端单独强制执行。仅在获准维护配置时合并，日常任务同时满足分类、总量和客户端可用上限。
5. 专用代理放入 `~/.codex/agents/`，名称为 `deepseek_explorer`、`deepseek_implementer`、`deepseek_tester`。独立 TOML 包含 `name`、`description`、`developer_instructions`、`model`、`model_reasoning_effort`。不要用角色文件的 sandbox 或 approval 字段声称建立独立权限边界。
6. `agents/openai.yaml` 描述 UI 和调用策略，不负责设置运行模型；保留自动发现与已有依赖。全局 AGENTS 用短指针指向技能，流程和交接定义保留在技能内。

合并不顺带更改 sandbox、审批、hooks、MCP、网络权限、项目 trust 或无关技能。项目配置和显式会话设置可能覆盖用户默认值；运行中会话是否刷新以实际行为为准。

## 最小验证

| 检查 | 证据 | 能证明的范围 |
| --- | --- | --- |
| 文件与语法 | 技能校验器、YAML/TOML 解析、diff、UTF-8、哈希 | 文件有效且范围正确 |
| 客户端加载 | 严格配置检查、配置读取、技能/代理列表或实际 prompt | 客户端识别字段与入口 |
| 只读委派 | 有界任务结果，主 agent 核对文件或符号 | 本次子 agent 调用完成 |
| 安全执行 | 隔离临时目录内夹具、验证命令与结果 | 本次实现和验证链路，不修改业务行为 |
| 路由与恢复 | 简单任务、冲突写入、重复失败、中断恢复的情境核验 | 规则可执行，模拟结果不是生产实测 |

按改动选择验证，已有有效证据可复用。工具没有 `agent_type` 时验证通用调用和职责消息；角色文件注册单独核验，不能称为已通过该角色创建 agent。请求参数、运行元数据、子 agent 自述分别标明，不用自述证明底层模型。

交付区分文件写入、客户端识别、实际运行和不可观测部分，提示必要会话刷新。回滚只恢复本次改动，后续用户修改先比对再合并；新增文件删除遵守逐个绝对路径核对规则。

来源：[OpenAI 官方 Subagents 文档](https://learn.chatgpt.com/docs/agent-configuration/subagents)；实际工具 schema 与安装版本用于判断当前可调用参数。网页教程作为工作流参考，不作为配置 API 的事实依据。