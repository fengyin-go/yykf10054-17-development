# 故障诊断台

本地分类模型根据设备运行参数和历史检修记录判断故障类型，展示判断依据并将低置信度预测交给人工研判。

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
| 设备台账 | `device` | 设备 | 设备编号、设备名称、设备类型 |
| 运行参数 | `parameter` | 参数 | 参数编号、参数名称、当前数值 |
| 诊断模型 | `model` | 模型 | 模型版本、训练日期、准确率值 |
| 诊断预测 | `prediction` | 预测 | 预测编号、设备编号、预测故障 |
| 人工研判 | `review` | 研判 | 研判编号、原预测项、研判意见 |
| 维修记录 | `repair_log` | 维修记录 | 记录编号、故障类型、报修时间 |
| 传感器校准 | `sensor` | 传感器 | 传感器编号、安装位置、校准日期 |
| 趋势分析 | `trend` | 趋势 | 趋势编号、参数编号、变化方向 |
| 振动监测 | `vibration` | 振动 | 监测编号、振动频率、振幅数值 |
| 温度热像 | `thermal` | 温度 | 热像编号、最高温度、异常区域 |
| 润滑油分析 | `lubrication` | 润滑油 | 油样编号、采样日期、粘度数值 |
| 部件关联 | `component` | 部件 | 部件编号、部件名称、适用设备 |
| 训练样本 | `training` | 样本 | 样本编号、故障现象、标注类型 |
| 纠错记录 | `feedback` | 纠错 | 纠错编号、错误预测、正确故障 |
| 停机记录 | `downtime` | 停机 | 停机编号、设备编号、停机时长 |
| 诊断规则 | `rule` | 规则 | 规则编号、规则条件、故障类型 |
| 告警策略 | `alarm` | 告警 | 策略编号、告警级别、通知方式 |
| 检修计划 | `plan` | 计划 | 计划编号、设备编号、计划日期 |
| 可靠性指标 | `mtbf` | 可靠性 | 指标编号、MTBF值、MTTR值 |
| 诊断审计 | `audit` | 审计 | 审计编号、诊断时间、模型版本 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 在装部件诊断（S11 场景）

部件关联目录只回答“哪些设备型号适用”，不能证明部件真的装在这台泵上。本特性把诊断落到
**实装记录（`install`）**：按 `设备编号 + 安装位置` 定位当前在装部件，用该实装记录名下的
采样特征（`sample`）对照失效类别画像计算**真实故障得分**（`app/diagnosis_engine.py`），
每条判定依据都落到分类实际使用的**诊断测点（`measure_point`）**，并校验测点与实装记录的
设备/位置一致。同型号但实装在别的泵或只在目录/库存里的部件不会进入候选。

页面入口：前端左侧「在装部件诊断」（`/diagnosis`，`frontend/src/views/DiagnosisView.vue`）。

### 新增领域模块（均为 `/api/{module}` 通用资源）

| key | 模块 | 说明 |
| --- | --- | --- |
| `install` | 实装记录 | 部件实例装在哪台设备、哪个位置、型号/实例号/失效类别、拆装与去向 |
| `measure_point` | 诊断测点 | 分类使用的测点，绑定设备、位置与对应实装记录 |
| `sample` | 采样记录 | 测点特征值，按 `安装记录编号` 归属到具体部件实例 |
| `commission` | 离机检验委托 | 换件前离机检验委托，锁定实际检验对象 |
| `inspection` | 检验结果 | 必须引用委托的实际检验对象才能办理 |

种子数据内置完整试验场景：`PUMP-101` 驱动端旧轴承 `INST-1001`（6314/C3）外圈异响、
非驱动端 `INST-1002`（6313/C3）为另一失效类别；`PUMP-202` 的 `INST-2001` 是同型号但
不在本泵；`PUMP-103` 旧件报废导致委托 `COMM-20261204-02` 已退回、待按新件 `INST-1032`
补诊；`PUMP-104` 旧件 `INST-1041` 拆下留存，委托 `COMM-20261207-01` 仍可按被拆件检验。

### 专用接口（`app/routers/diagnosis.py`，注册顺序先于通用资源路由）

- `GET /api/diagnosis/devices`、`GET /api/diagnosis/positions`：设备与安装位置树。
- `GET /api/diagnosis/candidates?设备编号=PUMP-101&安装位置=驱动端轴承位`
  （别名 `GET /api/component/candidates`，亦接受 `device/position/install_code`）：
  返回 `模型故障`（原模型结论，始终存在）、`疑似部件/candidates`（命中阈值 0.6，按
  `故障得分` 降序，含 `证据/判定依据`）、`部件排名/ranked`（全部实装部件）、
  `换件建议/replacement_suggestions`（无命中时为空）、`测点对应/correspondence`。
- `POST /api/diagnosis/query`：只读诊断，请求体同上。
- `POST /api/diagnosis/predict`（别名 `/diagnosis/save`、`/prediction/diagnose`）：
  运行诊断并把**附判定依据的疑似部件**持久化为 `prediction` 记录（含 `模型故障`、
  `使用测点`、`疑似部件`、`换件建议`、`测点对应`）。
- `GET /api/diagnosis/predictions/{key}/detail`（别名 `/api/prediction/{key}/detail`）：
  预测详情 + 测点实装对应核对 + 关联委托的实时处置去向 + 补诊记录。
- `GET /api/diagnosis/commissions`、`GET /api/diagnosis/commissions/{key}`。
- `POST /api/diagnosis/commissions`（别名 `/api/commission/accept`）：
  凭预测保存的疑似部件受理委托，锁定 `实际检验对象安装记录编号`。
- `POST /api/diagnosis/installations/{code}/replace`（别名 `/api/install/{code}/replace`、
  `POST /api/diagnosis/replace` 体传 `安装记录编号`）：登记替换；旧件
  `拆后去向=留存待检/移交检验` 时关联委托保持可按**被拆件**办理，`报废` 时委托自动
  `已退回` 并给出 `补诊安装记录编号`。通用动作 `POST /api/install/{id}/actions`
  的 `确认替换` 也会走同一编排。
- `POST /api/diagnosis/commissions/{code}/inspection-result`
  （别名 `/commission/{code}/result`）：提交检验结果；请求体
  `检验对象安装记录编号` 必须等于委托锁定的实际对象，否则返回 `ok:false` 且不办理；
  已退回/已完成委托同样拒绝。校验通过才写入 `inspection` 并把委托置为 `已完成`。
- `POST /api/diagnosis/supplement`（别名 `/prediction/supplement`）：按在装新件补诊；
  新件未采样时 `疑似部件=[]`、`换件建议=[]`，但响应与原预测详情仍保留原模型故障。
- `POST /api/diagnosis/commissions/{code}/return`（别名 `/commission/{code}/return`）：
  人工退回委托。

回归测试：`backend/tests/test_diagnosis_scenario.py`（23 个用例，独立临时库，覆盖上述
两条分支与对象引用规则）；`backend/tests/test_business.py` 为原有通用契约测试。

