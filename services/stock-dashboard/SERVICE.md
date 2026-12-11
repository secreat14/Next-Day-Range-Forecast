# stock-dashboard 服务说明

## 职责

本机 Python 服务：拉取美股/ETF 日线、缓存到 SQLite、训练随机森林预测下一交易日振幅，构建 Kaggle 历史回测文件，并提供看板网页和 JSON 接口。

## 不负责

- 交易下单或账户操作（Alpaca 只读取行情）。
- 公网访问、用户登录、多用户隔离。
- 实时报价；只使用已完成交易日的日线（收盘后 20 分钟才算完成）。

## 目录结构

代码在仓库的 `stock-dashboard/`：

| 路径 | 内容 |
| --- | --- |
| `server.py` | 组装依赖并启动服务 |
| `config.py` | 命令行参数、路径，以及从 `.env` 读取 Alpaca 凭据 |
| `core/` | 业务逻辑：模型、交易日历、SQLite 存储、预测、回测、服务编排、行情源 |
| `app/` | 标准库 HTTP 服务、页面模板、CSS/JS、回测 JSON |
| `data/kaggle/` | 回测使用的 6 个 Kaggle 行情文件（已提交） |
| `data/.live/` | 实时行情 SQLite 缓存（被 Git 忽略） |
| `tests/` | pytest 测试（位置待定，见根 TODO.md） |

## 启动与停止

```sh
cd stock-dashboard
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python server.py [--port 18765] [--provider auto|yahoo|alpaca]
```

在 macOS 上也可以双击 `run-dashboard.command`。在终端按 Ctrl+C 停止。需要 Python 3.11 或更高版本。

## 健康检查

- `GET http://127.0.0.1:18765/api/instruments` 返回 200 和 JSON 数组。
- `GET /api/history/status` 返回 `{"state": "ready"}` 表示回测文件可用（其他状态：`building`、`missing`、`failed`）。

## 日志

- 现状：`logging.basicConfig` 只输出到终端，级别为 INFO；请求日志为 DEBUG 级别。外部接口失败时会记录 HTTP 状态和原因，不记录凭据。
- 规范目标（未实现，见 TODO）：写入 `logs/stock-dashboard/stock-dashboard-YYYY-MM-DD.log`，一天一个文件，保留 30 天。

## 依赖服务

| 依赖 | 用途 | 必需 |
| --- | --- | --- |
| Yahoo Finance chart 接口 | 默认日线来源 | 未配置 Alpaca 时必需 |
| Alpaca Market Data API | 日线来源（SIP feed） | 可选，需要 Paper API key |
| 本机 SQLite | 行情缓存 | 是（自动创建） |

## Python 依赖

记录在 `stock-dashboard/requirements.txt`：numpy、pandas、pandas-market-calendars（NYSE 交易日历）、scikit-learn（随机森林）、pytest 和 pytest-cov（测试）。环境放在项目内的 `stock-dashboard/.venv/`。

## 数据管理

- 实时行情：每个行情源一个 SQLite 文件（`market.sqlite3`、`market-alpaca.sqlite3`），可随时删除，下次请求时重新拉取。
- 回测结果：`app/static/history/*.json` 已提交；启动时根据数据、代码和库版本的指纹判断是否需要重建。

## 文档入口

- 接口：`CONTRACT.md`，人工审阅页为根目录 `docs/api-interfaces.html`。
- 部署：`DEPLOY.md`；外部来源：`REFERENCES.md`。
- 架构与流程：仓库根 `README.md`。
