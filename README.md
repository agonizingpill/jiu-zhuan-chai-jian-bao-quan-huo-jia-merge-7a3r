# 旧砖拆建保全货架合并

西汀砖材回收站按拆建来源和孔形记录回收旧砖，返潮复查完成后封存到保全货架。

## 现场工作与联系人

模拟客户为西汀砖材回收站。砖垛拆除来源、孔形测量、批量压缩分簇、货架合垛；非承重与新近返潮垛禁止合栈。

- 拆建来源凭单 `demolitions`，字段为 `street`（来源街道）、`survey`（拆检通告）、`load_grade`（用途级别）、`allowed`（已放行拆建）。模型约束位于 `backend/domain/demolitions_model.py`，规则位于 `demolitions_service.py`。
- 量砖尺台账 `measures`，字段为 `label`（量具名称）、`status`（在用/停用）、`slope`、`intercept`（校正关系 校正值=斜率×实测+截距）、`calibration_seq`（校正版次）。校正单 `measure_calibrations` 留存每次拟合的标准砖样本与结果。模型约束位于 `backend/domain/measures_model.py`，规则位于 `measures_service.py`，拟合算子在 `calibration.py`。
- 砖垛孔形实测 `brick_stacks`，字段为 `origin`（拆建凭单）、`measure`（登记所用尺号）、`length`（按当前校正关系入账的单砖长 mm）、`raw_length`（该尺原始读数）、`calibration_seq`（入账时校正版次）、`perforation`（孔隙比）、`wet`（含湿率 %）、`weighed`（水分复检）、`pieces`（砖数）、`merged`（已合垛）。模型约束位于 `backend/domain/brick_stacks_model.py`，规则位于 `brick_stacks_service.py`。
- 货架分簇候选 `rack_candidates`，字段为 `member`（试配砖垛）、`pair`（同组砖垛）、`cluster_size`（同簇总垛数）、`token`（计算号）、`voided`（偏尺旧读数作废标记）。模型约束位于 `backend/domain/rack_candidates_model.py`，规则位于 `rack_candidates_service.py`。
- 合垛货架卡 `rack_merges`，字段为 `candidate`（参考候选）、`rack`（保全货架）、`pieces`（合计砖数）、`operator_note`（交接标签）。签架瞬间砖长固化在 `rack_merge_snapshots`，之后尺再校正也不改快照。模型约束位于 `backend/domain/rack_merges_model.py`，规则位于 `rack_merges_service.py`。

团队为模拟的11 人保全砖材班，负责拆建回收物登记与合垛。

工头在拆源清单和堆场板对照砖垛。孔形相近的料堆难手选，返潮复测被旧纸签覆盖，合垛完容易找不到两垛来源。

拆源许可、砖垛规格和复测值进入合架台，库员按原垛和合计块数做保全归位。

### 一天的业务操作

1. 08:10 核查拆建凭证 SX-431。
2. 09:00 用 RULER-1 记录砖垛 BR-X 的砖长 194 mm，孔隙比 0.17。
3. 10:15 复核初始湿度 9%。
4. 11:20 用 BIRCH 对同用途参考垛分簇。
5. 13:00 湿度不足以放行，货架未占用。
6. 14:30 复核员标出 RULER-1 偏尺，该尺停用，旧读数的未签候选作废。
7. 15:00 用同尺量三种标准砖拟合校正关系，未合垛全部换算后恢复试配。
8. 15:10 复测湿度 3.6%，柜位 K-17 成功锁定两垛。

### 量砖尺偏尺与校正规则

- 堆场登记砖垛必须记尺号；`raw_length` 留存尺的原始读数，`length` 按该尺当前校正关系换算后入账。
- 复核员标出偏尺后量具 `status=suspended`：停用该尺新读数，引用该尺读数的未签试配候选统一置 `voided`，作废候选不能签架。
- 校正需用同一把尺量至少三种已知长度的标准砖，按实测与标准长度做普通最小二乘拟合（`backend/domain/calibration.py`），样本不足或无离散度时整笔回滚，不写任何数据。
- 校正与登记并发：两者都锁定量具行串行化。校正成功后该尺名下未合垛读数全部用上校正值并递增校正版次，试配才恢复；之后登记的新垛直接按校正值入账。已合垛砖垛不再换算。
- 校正失败后用同一校正单号重试是幂等的，不会重复换算或重复改数。
- 签架时把两垛当时的入账砖长、原始读数和校正版次写入 `rack_merge_snapshots`；已签货架卡始终可查签架时的砖长，不受后续校正影响。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

打开 `http://127.0.0.1:18326`。FastAPI OpenAPI 在 `http://127.0.0.1:19326/docs`。
Compose 运行 Nginx、Python FastAPI、独立 Redis 消费进程、SQL 数据库和 Redis，SQL 与 Redis 使用命名卷。
本机开发时，在 Python 3.11 环境安装 `backend/requirements.txt` 后从 backend 目录运行 `uvicorn core.app:app`。须提供 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`，`SEED_DEMO` 控制演示初始化。

| 演示账号 | 权限 |
|---|---|
| operator@demo.test | 提交领域记录和计算请求 |
| reviewer@demo.test | 提交记录并执行有业务约束的复核操作 |
| viewer@demo.test | 浏览业务台账 |

三个本地演示账号均使用 `DemoC0de!2026`。角色在 `backend/core/roles.py` 和 `frontend/src/store.js` 中声明。计算状态在 worker、queueing、API 和同一前端 store 中使用。

## 页面与接口

| 业务任务 | FastAPI 路由 | 页面 |
|---|---|---|
| 拆建来源凭单 | `/demolitions` /demolitions/confirm-release | `frontend/src/pages/demolitions.js` |
| 砖垛孔形实测 | `/brick_stacks` /brick_stacks/survey-stack，/brick_stacks/confirm-moisture | `frontend/src/pages/brick_stacks.js` |
| 量具尺与校正 | `/measures` /measures/register，/measures/flag-bias，/measures/calibrate；校正单 `/measure_calibrations` | `frontend/src/pages/measures.js` |
| 货架分簇候选 | `/rack_candidates` /rack_candidates/suggest-pair，/rack_candidates/record-candidate | `frontend/src/pages/rack_candidates.js` |
| 合垛货架卡 | `/rack_merges` /rack_merges/pack-rack；签架砖长快照 `/rack_merge_snapshots` | `frontend/src/pages/rack_merges.js` |

SQL 实体与约束在 `backend/domain` 下维护。前端使用原生 ES modules。核心算子为 Birch。在孔隙比和砖长标准化空间逐批更新 BIRCH 子簇，返回当前同簇最邻近参考垛。

后端 `backend/tests` 提供无外部服务的回归测试（临时 SQLite + 内存假队列）：`python tests/test_calibration.py` 校验校正拟合边界，`test_measure_flow.py` 覆盖停用、作废、校正恢复、幂等重试与签架快照全流程，`test_api_smoke.py` 走完整 HTTP 与角色权限链路。

模拟读数与审查范围仅用于保全操作演练。现有库存通过内置种子初始化。

[MIT](LICENSE)
