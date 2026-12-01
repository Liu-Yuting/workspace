# 个人 AI 开发工作台（PDW）

单 Git 仓库，两个独立开发项目：`backend/`（Python / FastAPI）与 `forntend/`（Vue 3 / Vite）。
两者各自维护依赖与运行进程，**不做统一编排**——各终端干各终端的事。

设计依据见 `文档/设计/个人 AI 开发工作台 V1/`，开发排期见 `计划/个人_AI_开发工作台_开发实施计划.xlsx`。

---

## 1. 环境前提

| 组件 | 版本 / 位置 | 说明 |
| ---- | ----------- | ---- |
| Python | ≥ 3.12 | 后端 venv 在 `backend/.venv`，用 `uv` 管理 |
| uv | — | 后端依赖与 lockfile 工具 |
| Node | 26.13.1 | Windows 系统 Node（fnm 管理），**不用 WSL 的 Node** |
| pnpm | 12.18.0 | 前端包管理器，与 Node 同在 Windows |
| Docker | WSL 中 | PostgreSQL / Redis 由 WSL 里已有的配置提供，本文档不改动它 |

> 前端曾在 WSL 用 pnpm 装依赖，symlink 与 Windows Node 不兼容。现统一用 Windows Node + pnpm，
> `node_modules` 已用 Windows 重装。

---

## 2. 启动步骤（分终端）

### 终端 A — 数据库与缓存（WSL）

按你 WSL 中已有的 Docker 配置启动 PostgreSQL 与 Redis，保持服务监听 `localhost:5432` / `localhost:6379`。
本仓库不提供 compose 文件，也不改动 WSL 侧配置。

### 终端 B — 后端（Windows）

```bash
cd backend
uv run uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

`uv run` 自动使用 `backend/.venv`；配置从 `backend/.env` 读取（见 `backend/.env.example` 的变量说明）。

### 终端 C — 前端（Windows）

```bash
cd forntend
pnpm dev
```

Vite 默认监听 `http://localhost:5173`。

---

## 3. 端口表

| 端口 | 服务 | 访问范围 | 说明 |
| ---- | ---- | -------- | ---- |
| 8000 | 后端 API（uvicorn） | 本机 `127.0.0.1` | REST / SSE / WSS 入口 |
| 5173 | 前端 dev server（Vite） | 本机 | 浏览器入口 |
| 5432 | PostgreSQL | 本机 | DSN 见 `PDW_DATABASE_URL` |
| 6379 | Redis | 本机 | DSN 见 `PDW_REDIS_URL` |

---

## 4. 健康检查端点

契约 `contracts/openapi.yaml` 定义了三个端点（TAD V26.1106.7 §2.3）：

| 端点 | 用途 | 检查项 |
| ---- | ---- | ------ |
| `GET /health/live` | 存活探针（免认证） | 进程可响应 |
| `GET /health/ready` | 就绪探针 | PG 连通、Redis 连通、Alembic 版本匹配 |
| `GET /health/components` | 详情页 | 各组件状态 |

> 当前 `backend/main.py` 是骨架（只有 `/` 与 `/hello/{name}`），上述端点在 M0 实现阶段落地。
> 本阶段冒烟用 `GET /` 验证后端进程存活。

---

## 5. 冒烟验证

```bash
# 后端进程存活（当前骨架）
curl http://127.0.0.1:8000/

# 前端 dev server
curl http://127.0.0.1:5173/

# 数据库 / 缓存连通（在 WSL 侧）
pg_isready -h localhost -p 5432
redis-cli -h localhost -p 6379 ping
```

三项都返回成功即表示本地环境就绪。

---

## 6. 质量门禁

提交前由 pre-commit 自动执行两个 hook（配置见 `.pre-commit-config.yaml`）：

1. **密钥扫描**：宽版正则扫描暂存区，命中 key / token / secret 即拒绝提交。
2. **质量门禁**：`backend/scripts/check_all.py`，串起 ruff → mypy → import-linter → OpenAPI → pytest → eslint → vue-tsc。

本地手动跑：

```bash
cd backend
uv run python scripts/check_all.py          # 全部门禁
uv run python scripts/check_all.py --backend-only
uv run python scripts/check_all.py --frontend-only
uv run python -m pytest                     # 只跑测试
```

安装钩子：`uv run pre-commit install`（仓库根执行）。

**C3 契约快照**：运行时 `/openapi.json` 快照落到 `contracts/openapi.runtime.json` 并提交后，
OpenAPI 检查会自动启用 C3 快照 diff；文件不存在则跳过。M0 后端实现 `/openapi.json` 后启用。

---

## 7. 升级顺序（TAD V26.1106.7 §3.3）

```
1. 备份（PG + 文件卷），记录 data_backups
2. 停 worker（停止领取新任务），等待在跑任务收尾或超时
3. alembic upgrade head（先在临时库演练）
4. 启动新版本 api / worker / web
5. 健康检查 + DBD V26.1106.8 §7 隔离检查清单 + 冒烟测试
6. 观察 Outbox / 任务指标 30 分钟
7. 失败：按 TAD V26.1106.2 §7.3 恢复（含 publishing 复位）
```

破坏性 DDL 走 **expand → migrate → contract** 三段，保证旧代码在迁移中间态仍可运行。
