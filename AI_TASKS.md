# 多 AI 任务管理

## 当前协调

- 模式：main 单写者开发，test_main 隔离测试；规则 04、14 为准。
- 权威索引：main 工作区（`大作业/`）根目录的 AI_TASKS.md；权威进度：同处的 TODO.md。
- 其他 worktree：`../大作业-modular-core`（分支 `refactor/modular-core`），只作参考，不作为状态记录。
- 人类协作者：Qizhuo Shen 通过 GitHub PR 提交代码。
- 当前写入占用：无。

## 活动任务

| 任务编号 | 执行者 | 范围 | 分支 | 状态 | 下一步 |
| --- | --- | --- | --- | --- | --- |
| 无 | - | - | - | 无活动任务 | 见 TODO.md「下一步」 |

## 已归档

### TASK-20261210-001

- 执行者：Claude Code（Opus 5.5）；工作区为项目根目录；分支 main。
- 目标：按用户要求补齐规范所需的项目文件。
- 允许范围：根状态文件、`rules/`、入口文件、`services/stock-dashboard/` 说明、`docs/`、`scripts/sync-docs-version.mjs`、`.gitignore`，以及本地被忽略的 `logs/`、`local-secrets/` 骨架。
- 禁止范围：业务代码、测试、旧分支、release、生产操作。
- 规范来源：https://github.com/extendmachine/AI_rules.git `main` `4dcee49`（0.1.5），从本机副本复制，并用 `git ls-remote` 核对过远程 SHA。
- 验证：在 `d0e3244` 上运行现有 pytest，90 项通过；本次新增文件做了静态检查。
- 状态：已提交并推送 main；后续事项记录在 TODO.md。
