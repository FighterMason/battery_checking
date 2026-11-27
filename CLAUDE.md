# 电池包智能识别与入库报告系统 — 开发约束

## 项目概况

电池包入库识别系统 Demo：机器人采图 → 照片接收 → 铭牌 OCR → 人工复核 → PDF 报告签发 → 历史追溯。
技术栈：FastAPI + PostgreSQL + MinIO（后端单体）、Vue3 + Element Plus（前端）、Docker Compose 部署。

## 文档体系（唯一来源，改动必须同步）

- `docs/requirements/` — 需求设计说明书（基线，变更需评审）
- `docs/api/` — OpenAPI 接口契约（**接口变更的唯一入口，先改契约再改代码**）
- `docs/architecture/技术架构设计.md` — 技术架构（选型、分层、机制、部署、ADR）
- `docs/README.md` — 文档索引与同步规则

## 强制规则

### 1. 文档-代码一致性（最高优先级）

每次代码改动，必须同步更新对应文档，且与代码在**同一次提交**中完成：

| 改动 | 同步文档 |
|---|---|
| 接口新增/变更/删除 | `docs/api/` OpenAPI 文件（先改契约） |
| 数据表/字段/约束 | 架构文档 §6.1 + Alembic 迁移 |
| 状态机/错误码 | 架构文档 §4.2，与需求 §2.3/§15 编码表对齐 |
| 模块/目录结构 | 架构文档 §3.2（后端）/ §7.1（前端） |
| 选型/方案权衡 | 架构文档 §2.1 + §13 ADR 表追加一行 |
| 部署/配置项 | 架构文档 §10 + `.env.example` |

命名对齐：表名、字段、状态码、错误码以需求文档与 OpenAPI 契约为准，不一致时修正代码而非文档（除非契约本身经评审变更）。

### 2. 前后端严格分离

- 前后端只通过 `/api/v1` HTTP 通信；前端不得直连 DB/MinIO/文件系统，后端不输出业务 HTML。
- `frontend/` 与 `backend/` 独立工程、独立构建、独立测试，互不 import。
- TypeScript 类型与 Pydantic 模型各自维护、各自对齐 OpenAPI 契约。
- 权限以后端逐接口校验为准，前端路由守卫仅是体验层。

### 3. 后端架构纪律

- **状态机收口**：任务状态流转只经 `domain/task/state_machine.py` 的 transition()，禁止直接 UPDATE status。
- **幂等收口**：Idempotency-Key 由中间件统一处理，创建任务与写幂等记录同事务。
- **异步收口**：OCR/PDF/缩略图不在 Web 请求线程执行；走 Worker + 启动恢复扫描。
- **存储收口**：文件只经 `infra/storage/` 的 StorageService 进出 MinIO，DB 只存 storageKey，物理路径不出库。
- **留痕**：OCR 原值（rawValue）任何接口只读；字段修改必写 field_change_log；关键操作必发审计事件。

### 4. 工程约束

- 配置一律走环境变量（`core/config.py` + `.env`），代码中不出现环境特定值和密钥。
- 时间用带时区 ISO 8601 字符串出接口；ID 用字符串；空值用 null / []。
- 错误响应使用稳定 code + requestId，HTTP 状态按语义，不全部返回 200。
- 测试对应需求 §21 验收用例编号（如 test_ac_rel_01），便于追溯。

## 常用命令

```bash
docker compose up -d --build                              # 全量构建启动
docker compose exec backend python scripts/init_demo.py   # 初始化演示数据
docker compose exec backend python scripts/seed_demo_data.py  # 灌入 7 场景演示任务（§20.3）
docker compose exec backend pytest                        # 后端测试
```
