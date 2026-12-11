# 当前进度

## 已完成

- 2026-12-03 `d0e3244`：模块化重构后的看板（`core/` + `app/`）、Yahoo/Alpaca 双行情源、Kaggle 回测、修复行情缺口和看板恢复问题。
- 2026-12-10：TASK-20261210-001 引入 AI 项目规范 0.1.5，补齐根状态文件、`rules/`、服务说明和 `docs/`。

## 正在进行

- 无。

## Git 分支管理

- main：版本 0.1.0；代码基线 `d0e3244`，本次在其上只增加文档和规范文件。
- test_main：未创建。
- release：未创建，未发布。
- 规范外的旧分支（只记录，未经用户决定不删除、改名或强推）：
  - `dashboard/initial-import`：远程 `9b35a7f` 是 PR #1 的合并提交，它的代码树与 `07093d9` 完全相同，main 已包含这些内容；本地分支仍停在 `412a140`。
  - `refactor/modular-core`：本地 `d0e3244`（与 main 相同），远程 `07093d9`；本地另有 worktree `../大作业-modular-core` 检出该分支。
- 协作者 Qizhuo Shen 通过 PR 向远程提交代码，推送前需先 fetch 检查。

## 验证状态

- 2026-12-10：在 `d0e3244` 上用现有 pytest 测试（`cd stock-dashboard && .venv/bin/python -m pytest -q`），90 项通过。没有 test_main 隔离测试记录。
- 本次新增文档只做了静态检查（链接、版本页脚、忽略项），未改动业务代码。

## 下一步（待用户决定或后续任务）

1. **页面底部版本号**：`app/templates/index.html` 尚未显示版本，需要由服务从根 `VERSION` 注入（规范第 16 节）。
2. **日志落盘**：`server.py` 目前只把日志输出到终端，需要写入 `logs/stock-dashboard/stock-dashboard-YYYY-MM-DD.log` 并保留 30 天（规范第 6 节）。
3. **凭据位置**：Alpaca 凭据目前从 `stock-dashboard/.env` 读取，规范要求放在 `local-secrets/`；迁移要改 `config.py` 和 README，需确认是否与协作者的约定冲突。
4. **测试位置**：`stock-dashboard/tests/`、`pytest.ini` 和 `requirements.txt` 中的 pytest 依赖都在 main。规范要求测试内容只放 test_main，但课程作业可能要求测试随代码一起提交，需用户决定是否保留为项目例外（如保留，写入 `rules/project/`）。
5. **旧分支处置**：由用户决定是否删除 `dashboard/initial-import`、`refactor/modular-core` 及对应 worktree。
6. **官方网址核对**：`services/stock-dashboard/REFERENCES.md` 中的网址标记为「未核实」，需联网核对后填写日期。
7. 主工作区 `stock-dashboard/` 下残留旧版本的被忽略文件（`.data/market.sqlite3`、`logs/stock-dashboard/2026-11-24.log`），新代码不再使用，可由用户决定是否清理。

## 已知问题

- Yahoo Finance 的 chart 接口不是公开文档化的 API，随时可能变化或限流。

## 最近记录

- 2026-12-10：TASK-20261210-001（Claude Code，Opus 5.5）引入规范 0.1.5 并补齐项目文件；未改动业务代码，未创建 test_main/release。
