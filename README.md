# 实验记录协作台

实验室人员协同管理实验方案、试剂配制批次和观测记录，按项目归属核对实验结论。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 实验项目 | `project` | 实验项目 | 项目名称、立项日期、研究目标 |
| 实验方案 | `protocol` | 实验方案 | 方案编号、方案版本、适用范围 |
| 试剂配制 | `reagent` | 试剂配制 | 试剂名称、配制日期、批次编号 |
| 样本登记 | `sample` | 样本 | 样本编号、样本类型、采集日期 |
| 观测记录 | `observation` | 观测记录 | 观测时间、观测指标、测量数值 |
| 仪器校准 | `instrument` | 仪器校准 | 仪器名称、校准日期、校准结果 |
| 实验结论 | `conclusion` | 实验结论 | 结论编号、关联方案、结论摘要 |
| 偏差记录 | `deviation` | 偏差记录 | 偏差描述、发现时间、影响评估 |
| 温控日志 | `temperature` | 温控日志 | 记录时间、设定温度、实际温度 |
| 耗材领用 | `consumable` | 耗材领用 | 耗材名称、领用数量、领用日期 |
| 标本制作 | `specimen` | 标本制作 | 标本编号、来源样本、制作方法 |
| 培养监测 | `culture` | 培养监测 | 培养基批号、接种日期、生长状态 |
| 灭菌记录 | `sterilization` | 灭菌记录 | 灭菌方法、灭菌温度、持续时间 |
| 溶液标定 | `solution` | 溶液标定 | 溶液名称、标定日期、标定浓度 |
| 检测方法 | `method` | 检测方法 | 方法编号、方法来源、适用范围 |
| 方法验证 | `validation` | 方法验证 | 验证方法、验证参数、回收率值 |
| 废液处理 | `waste` | 废液处理 | 废液类型、产生日期、处理方式 |
| 安全巡检 | `safety` | 安全巡检 | 巡检日期、巡检区域、隐患描述 |
| 标准物质 | `reference` | 标准物质 | 物质名称、证书编号、定值日期 |
| 同行评审 | `review` | 同行评审 | 评审编号、评审意见、评审日期 |

## 标本批量更签

标本制作页支持多选标本发起「更签」：选中标本后点击「批量更签」，填写每份标本的
原标签号，建立一张更签单（更签回执）。签发时逐份标本按它**实际的来源样本**出签，
新标签、旧标签换签结论和样本交接清单记录在同一次写事务里提交。

- 更签单状态：`待签发` → `部分签发` → `已完成`；因标本改归属而未签发的记为 `来源变更`。
- 中断与续签：签发中断时，已经发出的标签号保留在更签单里，`签发中` 的标本恢复为
  `待签发`；点击「继续原更签单」只签发剩余标本，已成功的标签号不会重复签发。
- 样本登记页的「更签登记」只显示本次更签实际已发出新签的标本；未选中、来源变更和
  签发后才改归属的标本分别列出，不会混作原样本的新签。
- 旧标签查询：标本制作页「旧标签查询」或 `GET /api/specimen/labels/{标签号}`
  返回原标本、原样本、本次更签的实际结论和新签引用，样本员扫旧签即可办理核收。
- 样本交接清单：`GET /api/specimen/handover?source_sample=样本编号`，每次签发一条，
  与实际核收的标本一一对应。

相关接口：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/specimen/relabel-orders` | 建立更签单（`values` 含 `来源样本`、`items`、`旧标签号`） |
| POST | `/api/specimen/relabel-orders/{id}/issue` | 批量签发未签标本；`interrupt_after` 可模拟中断 |
| POST | `/api/specimen/relabel-orders/{id}/resume` | 中断恢复后继续原更签单 |
| GET | `/api/specimen/labels/{标签号}` | 旧标签溯源（原标本与更签结论） |
| GET | `/api/sample/{样本编号}/specimen-register` | 样本页更签登记（已有新签/未签发/来源变更/已移出） |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
