# DeepSeek协作 交接协议

`deepseek-collaboration-handoff/v1` 是本技能的应用层交接格式，不是客户端底层 Multi-Agent 协议版本。只传递目标、授权边界、已知事实、证据、变更、验证和待决事项。

## TASK：首次委派

为任务分配稳定 task_id。父对话不自动传入，填写子 agent 实际需要的背景，不只引用它无法看到的消息。

```yaml
protocol: deepseek-collaboration-handoff/v1
type: TASK
task_id: DS-unique-id
revision: 1
role: explore | implement | test
goal: 本次唯一目标
scope:
  read: [允许读取的绝对路径]
  write: [] # 只读任务为空；写任务列出明确路径与文件或模块所有权
constraints:
  - 禁止范围、用户硬约束及适用规则
context:
  - 必要背景、已观察事实和精确来源；不依赖隐藏对话
acceptance:
  - 可判定的完成标准
verify:
  - 工作目录、验证命令或人工检查方法，以及需要返回的证据
rollback: 写任务的恢复方式；只读任务写不适用
return_format: 本文件的 RESULT 格式
```

长任务按需增加以下可选字段，仍兼容 `deepseek-collaboration-handoff/v1`；简单任务无需填写空模板：

```yaml
depends_on: [] # 前置 task_id/revision 及必须满足的条件
input_revision: 相关文件哈希、提交加未提交差异或输入清单
artifacts: 一次性产物与日志的允许目录
stop_conditions: [] # 预算、真实阻塞、重复失败后的返回条件
```

写任务附上共享工作区提示：你不是唯一在工作区工作的 agent；保留并适应他人的修改，禁止覆盖或回退他人的工作。

关键目标或授权边界缺失时返回 blocked，列出缺口；不要自行补全重大假设或扩大扫描范围。

## RESULT：执行结果

```yaml
protocol: deepseek-collaboration-handoff/v1
type: RESULT
task_id: DS-unique-id
revision: 1
role: explore | implement | test
status: passed | partial | blocked
summary: 一句话实际结果
evidence:
  - 文件与行号、符号、官方来源，或命令与关键输出
changed_files: [] # 无修改时为空；有修改时列出绝对路径
key_changes: [] # 关键变化
validation:
  - command: 实际执行的命令或检查方法
    cwd: 实际工作目录
    exit_code: null # 命令填写实际退出码；人工检查使用 null
    result: 实际结果；未执行或尚在运行必须明示
scope_compliance: true
unresolved: []
risks: []
```

需要恢复或追踪测试版本时，RESULT 可补充 `input_revision`、`tested_revision`、`artifacts`、`next_action`。运行中的命令返回实际句柄与日志位置，状态用 partial，不写成 passed；子 agent 不以自身口述作为底层模型或权限生效的证据。

passed 表示子任务满足契约，仍需主 agent 验收。关键测试记录应足以确定验证的是哪份变更；测试产物写入项目允许的位置，大日志只返回路径、退出码及关键输出。

## FOLLOWUP：增量返工

复用原 task_id，增加 revision。复用已有子 agent 时可以引用它已看到的结果；新子 agent 必须获得完整 TASK 和必要事实。

```yaml
protocol: deepseek-collaboration-handoff/v1
type: FOLLOWUP
task_id: DS-unique-id
revision: 2
delta:
  - 新证据、收窄后的范围、修正验收条件或补充验证
context_ref:
  - 子 agent 已收到的结果或可读取的文件与符号
```

task_id 或 revision 不匹配时，主 agent 先同步任务版本，再接受结果。增量消息继承未修改的原 TASK 字段，不能隐式扩大写入范围。