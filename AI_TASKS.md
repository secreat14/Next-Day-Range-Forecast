# 多 AI 任务管理

## 当前协调

- 模式：main 单写者开发，test_main 隔离测试；规则 04、14 为准。
- 权威索引：main 工作区（`大作业/`）根目录的 AI_TASKS.md；权威进度：同处的 TODO.md。
- 其他 worktree：`../大作业-modular-core`（分支 `refactor/modular-core`），只作参考，不作为状态记录。
- 人类协作者：Qizhuo Shen 通过 GitHub PR 提交代码。
- 当前写入占用：TASK-20261215-001（`speech_script.html`、`AI_TASKS.md`）。

## 活动任务

| 任务编号 | 执行者 | 范围 | 分支 | 状态 | 下一步 |
| --- | --- | --- | --- | --- | --- |
| TASK-20261215-001 | Claude Code（Opus 5.5） | 新增 `speech_script.html`：12 页演讲的中英对照讲稿（14:30，无配音）；第 11 页演示新增波动率滞后相空间图、残差直方图与统计摘要表（AMZN 2016 数字由 backtest.json 复算）；`presentation.html` 第 11 页第 4 步加入统计摘要表，第 5 页代码改为与源码一致；第 1/8/12 页及讲稿第 8 页把 MAE「持平」改为「略高」，与报告一致；第 12 页及讲稿的后续对比模型改为线性回归与梯度提升；README 补 `/api/history/status` 路由、重建耗时改为「几秒」、Serve 步骤列全浏览器端统计 | main | 已完成，未提交 | 用户排练后确认并提交 |

## 已归档

### TASK-20261211-001

- 执行者：Claude Code（Opus 5.5）；工作区为项目根目录；分支 main。
- 目标：按用户逐项要求调整看板界面，并让 `presentation.html` 与当前代码和已提交数据一致。
- 范围：`stock-dashboard/app/templates/index.html`、`stock-dashboard/app/static/js/dashboard.js`、`presentation.html`、`AI_TASKS.md`。
- 看板：隐藏 EN/中文 切换；切换隐藏时忽略已保存的中文设置；残差直方图按 |残差| 第 99 百分位定区间，超出部分计入两端并标注。
- 幻灯片：修正与回测数据不符的数字（封面 KPI、第 10 页改用 AAPL 2015 及其真实决策树）、类图与路由细节、第 2/6/8/9/11/12 页措辞；第 8 页增加 MAE；隐藏语言切换；每页按屏幕自动缩放。所有数字均可由当前代码和 `app/static/history/*.json` 复现，不引用已删除的探索性实验。
- 验证：pytest 90 项通过；无头 Chrome 核对 QQQ 2015 直方图、语言设置，以及 12 页在 1440×900、1280×720、1920×1080 下无溢出。
- 状态：实现完成；由用户提交到 main，未推送前请以 `git log` 为准。

### TASK-20261210-001

- 执行者：Claude Code（Opus 5.5）；工作区为项目根目录；分支 main。
- 目标：按用户要求补齐规范所需的项目文件。
- 允许范围：根状态文件、`rules/`、入口文件、`services/stock-dashboard/` 说明、`docs/`、`scripts/sync-docs-version.mjs`、`.gitignore`，以及本地被忽略的 `logs/`、`local-secrets/` 骨架。
- 禁止范围：业务代码、测试、旧分支、release、生产操作。
- 规范来源：https://github.com/extendmachine/AI_rules.git `main` `4dcee49`（0.1.5），从本机副本复制，并用 `git ls-remote` 核对过远程 SHA。
- 验证：在 `d0e3244` 上运行现有 pytest，90 项通过；本次新增文件做了静态检查。
- 状态：已提交并推送 main；后续事项记录在 TODO.md。
