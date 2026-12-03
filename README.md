# 海洋环境监测数据分析系统

海洋学家、监测工程师和数据分析师共同管理海洋监测站点，记录水质与生物多样性数据，分析生态环境变化趋势后按监测周期编制评估报告。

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
| 站点登记 | `station_register` | 监测站点 | 站点编号、站点名称、所属海域 |
| 水质监测 | `water_quality` | 水质数据 | 监测站点、水温读数、盐度读数 |
| 浮游生物调查 | `plankton_survey` | 浮游生物记录 | 调查站点、网具型号、采样深度 |
| 底栖生物调查 | `benthos_survey` | 底栖生物记录 | 调查站点、底质类型、采样工具 |
| 沉积物分析 | `sediment_analysis` | 沉积物样品 | 采样站点、采样深度、粒度组成 |
| 营养盐监测 | `nutrient_monitor` | 营养盐数据 | 监测站点、硝酸盐浓度、磷酸盐浓度 |
| 赤潮预警 | `red_tide_alert` | 赤潮记录 | 发生海域、优势藻种、藻密度 |
| 海气观测 | `meteorological_obs` | 气象数据 | 观测站点、风速读数、风向数据 |
| 海流测量 | `current_measure` | 海流数据 | 测量站点、流速数据、流向数据 |
| 生物多样性评估 | `biodiversity_index` | 评估记录 | 评估区域、Shannon指数、Simpson指数 |
| 污染源排查 | `pollution_source` | 排查记录 | 排查区域、污染类型、疑似来源 |
| 栖息地制图 | `habitat_map` | 栖息地图层 | 图层名称、覆盖海域、底质类型、边界深度区间 |

### 图层覆盖核验（底栖调查深度段验收）

栖息地制图发布前必须通过深度段覆盖核验，审核员凭图层验收凭据只发布已证实连续覆盖的图层：

- 底栖调查材料必须属于图层划定站位（图层`覆盖海域`即划定站位），邻站恰好达到同一深度不能作为覆盖；
- 凭据深度区间先合并再与图层`边界深度区间`比对，重叠深度只算一次；
- 留缺口的深度段必须能关联到底栖调查原样详情页（`底栖详情页`），并由底栖调查人员凭验收凭据领取现场复测；
- 凭据签收时固化深度区间与勘验记录快照，已签收凭据可随时复原当时记录；
- 邻层边界更正（`boundary_correction`）核定前不生效，两图层都继续使用原边界深度段；
  驳回维持原边界，通过才按争议段改划两层边界；
- 范围冲突不阻断原图层按原完整边界发布，但深度缺口未闭合时`发布图层`动作会被拦截。

核验接口统一挂在 `/api/coverage`：

| 接口 | 用途 |
| --- | --- |
| `GET /api/coverage/layers/{id}/report` | 覆盖报告：连续覆盖、真实缺口、邻站同深度材料、更正申请 |
| `GET /api/coverage/layers/{id}/readiness` | 发布前核对：原完整边界可否发布、现有签条、下一笔复测的站和深度 |
| `GET /api/coverage/layers/{id}/conflicts` | 未解除的深度段范围冲突 |
| `POST /api/coverage/credentials` | 凭本站底栖记录签收覆盖凭据（邻站、超段、重复均拒绝） |
| `GET /api/coverage/credentials/{id}/restore` | 复原凭据签收时的深度区间与勘验记录快照 |
| `POST /api/coverage/layers/{id}/resurveys` | 按真实缺口下发本站现场复测任务 |
| `POST /api/coverage/resurveys/{id}/claim`、`/complete` | 领取复测、回填复测底栖记录 |
| `POST /api/coverage/boundary-corrections`、`/{id}/review` | 邻层边界更正申请与复核员核定 |

配套的内部模块：`coverage_credential`（图层验收凭据）、`resurvey_task`（现场复测任务）、
`boundary_correction`（边界更正申请）。底栖生物记录新增`采样深度段`字段。
| 设备部署 | `equipment_deploy` | 设备记录 | 设备编号、设备类型、部署站点 |
| 数据校准 | `data_calibration` | 校准记录 | 仪器编号、校准项目、标准值 |
| 调查航次 | `research_voyage` | 航次档案 | 航次编号、调查海域、起止日期 |
| 模型模拟 | `model_simulation` | 模拟记录 | 模拟主题、模型类型、输入参数 |
| 评价报告 | `assessment_report` | 报告档案 | 报告标题、监测周期、评价海域 |
| 协作单位 | `cooperation_unit` | 协作档案 | 单位名称、协作内容、协作周期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 后端测试

```bash
cd backend
.venv/bin/python -m unittest discover -s tests
```

测试用独立临时 sqlite 库（`WORKBENCH_DB`）隔离数据，覆盖深度区间合并/缺口纯函数、
图层覆盖核验完整场景（含邻站拒收、复测闭环、凭据快照复原、边界更正核定与发布拦截）及接口层。
