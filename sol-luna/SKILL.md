---
name: sol-luna
description: Coordinate bounded subagent work with GPT-6.1 Sol leading and GPT-6 Luna at xhigh handling exploration, implementation, and verification. Use for multi-step development or debugging, research, and document work with separable subtasks where delegation improves progress or keeps large intermediate results out of the main context, even without an explicit $sol-luna invocation. Also use when the user requests multi-agent collaboration. Handle simple self-contained work directly.
---

# Sol–Luna 分层协作

## 触发与目标

支持显式调用 `$sol-luna`，也支持根据任务内容自动选择。以下情形值得委派：存在可独立回答的调查问题、多个可分开负责的工作单元，或需要将大量检索结果、测试日志和中间探索留在子 agent 中。

简单问答、单处小修改、仅一步操作由主 agent 直接完成。用户要求单 agent、禁止委派，或当前更高优先级指令限制委派时，按该约束执行。自动选择表示允许考虑本技能，不表示每次请求都必须创建子 agent。

本技能在适用且委派有价值时，明确要求主 agent 使用下述子 agent 工作流。委派只服务于当前已授权任务，继续遵守适用的 AGENTS.md、文件管理、环境、sandbox 和审批边界。

## 模型与角色

- **主 agent：gpt-6.1-sol**，保留目标、约束、任务拆分、重大决策、风险、整合与最终验收。主 agent 的推理等级沿用用户当前设置。
- **所有子 agent：gpt-6-luna，reasoning_effort 为 xhigh**。角色通过任务消息指定，不依赖旧的自定义代理配置。

| 子 agent 角色 | 职责 | 写入边界 |
| --- | --- | --- |
| explore | 定位入口、调用链、配置，检索或整理可核验来源 | 只读 |
| implement | 完成边界明确、可回滚的代码或文档修改 | 仅负责的明确路径和区域 |
| test | 执行指定测试、构建、复现和日志分析 | 仅明确允许的测试文件及测试产物；生产实现由 implement 负责 |

技能不能切换正在运行的主 agent 模型。若当前主 agent 不是目标模型，明确说明实际情况，不声称已经切换；保持用户的会话选择。技能内显式指定子 agent 参数，无需改动全局 config.toml 或用户级代理文件。

## 创建子 agent

使用当前客户端的 `spawn_agent` 子 agent 工具。采用不固定模型的通用 `default` 角色，传入以下参数；把任务职责写在完整委派消息中：

```json
{
  "task_name": "bounded_task",
  "agent_type": "default",
  "fork_turns": "none",
  "model": "gpt-6-luna",
  "reasoning_effort": "xhigh",
  "message": "完整 TASK 委派包，见 references/handoff.md"
}
```

- 使用 `fork_turns: none`，以显式模型和推理等级创建子 agent；委派包必须自包含，不能假定子 agent 看过父对话。
- 自定义代理文件中的模型和推理设置可能优先于调用参数；本工作流采用通用角色并显式传参，以保持目标配置一致。
- 只有客户端实际支持所需模型、推理等级及参数时才创建。若工具拒绝配置，报告实际错误，由主 agent 继续可执行工作；不默默更换模型或降低推理等级。
- 使用当前聊天内的子 agent。只有用户另行明确要求独立聊天时，才使用创建聊天的工具；不能把子 agent 委派改成创建用户可见聊天。
- 通用角色的职责约束来自消息，不等同于客户端强制的只读 sandbox；explore 和 test 必须守界，Sol 必须验收范围。

## 工作流程

### 1. 定义可验证任务

Sol 确认目标、现状、约束和验收标准，再选择有价值的最小委派单元。首次委派前读取 [references/handoff.md](references/handoff.md)，按 TASK 格式填写明确读写路径、必要事实、禁止范围、完成标准、验证方法和适用的回滚方式。

写任务必须明确文件或模块所有权，并告知子 agent：**你不是唯一在工作区工作的 agent；保留并适应他人的修改，禁止覆盖或回退他人的工作。** 子 agent 不擅自扩大权限、需求或作重大架构决定；发现重大歧义时返回 Sol。后续拆分由 Sol 统一编排。

### 2. 安排依赖与并发

- 互不依赖的只读调查可并行；明确互不重叠的写入可按实际隔离条件并行。
- 修改相同文件或相同代码区域的任务串行。存在修改与测试依赖时，先完成修改，再对确认版本测试。
- 并发数量服从当前客户端可用槽位与配置，不修改全局上限，不为凑数量创建任务。
- 派出任务后，Sol 继续处理独立工作，使用客户端的消息、等待和状态工具收集实际结果。
- 同一任务优先复用已有子 agent。需要继续执行时使用 `followup_task`；仅传递信息时使用 `send_message`。具体行为以当前工具说明为准。

### 3. 证据验收与返工

子 agent 按 RESULT 格式返回。Sol 核验 task_id、revision、实际变更或 diff、关键来源、命令、退出码、范围合规与未解决项。“已启动测试”不能算“测试通过”，子 agent 的完成声明不能代替验收。

证据不足或范围不符时，使用 FOLLOWUP 增加 revision，只传递变化的事实、范围或验收条件，并要求返回对应版本。验证与改动风险相称，不为低影响可逆修改添加无意义测试。

长日志和中间产物按当前项目规则写入 `.agents/work/` 下的 logs、temp、extracted 或 rendered 等目录；交接只保留必要摘要、路径和证据。

### 4. 主 agent 决策与交付

跨子系统架构、迁移或协议变更、不可逆操作、安全/权限/并发/一致性风险及重大长期权衡交由 Sol 决策。Luna 提供调查证据和可选方案；Sol 根据缺口收窄调查、验证假设或取得确实缺少的用户决定，不自动创建另一种模型的升级 agent。

Sol 整合已验收结果，完成当前用户请求。最终说明实际成果、相关变更、验证结果及重要未验证项；区分观察事实与分析。按任务复杂度报告子任务状态，无需向用户倾倒完整协议或日志。

## 工具不可用

子 agent 工具不可用或目标配置不受支持时，Sol 直接推进当前授权范围内的工作，并简要说明委派未执行。只有用户需要人工分发时才输出可复制的委派包；未执行的包不能记为已完成任务。
