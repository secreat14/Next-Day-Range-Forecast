# stock-dashboard 部署说明

## 部署环境

只在开发者本机运行（macOS/Linux，Python ≥ 3.11），没有服务器或公网部署。

## 环境与路径

- 项目内环境：`stock-dashboard/.venv/`（不提交）。
- 运行数据：`stock-dashboard/data/.live/*.sqlite3`（不提交）。
- 需要读取的本地敏感文件：`stock-dashboard/.env`（可选，变量名见 `.env.example`）。规范目标位置是 `local-secrets/api-keys/`，迁移待定，见根 TODO.md。

## 启动

见 `SERVICE.md`「启动与停止」。

## 部署前检查

1. 确认要运行的提交就是用户确认过的 release 或 main SHA。
2. 运行 `.venv/bin/python -m pytest -q`，全部通过。
3. 若使用 Alpaca，确认 `.env` 中两个变量都已填写（只检查是否存在，不显示值）。

## 部署后检查（人工）

- 打开 `http://127.0.0.1:18765/`，实时视图能加载预测，历史视图能显示 MAE/RMSE。
- `GET /api/history/status` 返回 `ready`。

## 回滚

1. `git checkout <上一个 release 标签或已确认的 SHA>`。
2. 如果依赖有变化，重新执行 `pip install -r requirements.txt`。
3. 行情缓存与代码版本无关；如有异常，可删除 `data/.live/*.sqlite3`，下次请求时会重新拉取。
4. 重启服务，重复上面的部署后检查。
