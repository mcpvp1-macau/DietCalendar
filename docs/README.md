DietCalendar 文档索引
=====================

保留的文档 = 还在指导当前行为的东西。删掉的都是一次性实验记录，结论已经进了代码或技能。

## 必须保留（改代码前先看）

| 文件 | 用途 |
|---|---|
| `PLAN.md` | 项目总规划，不要改 |
| `DECISIONS.md` | 已定档的技术决策 |
| `RUNBOOK.md` | 部署、排障、回滚步骤 |
| `SEED_AUDIT.md` | 种子库来源审计 |
| `SEED_EXPANSION_PLAN.md` | 扩充清单（500 条，分 4 批） |
| `SEED_EXPANSION_AUDIT.md` | 每条 EST 的推算依据 |
| `VLM_PIPELINE_DECISION.md` | 图片编码管线定档（为什么只编码一次） |
| `PRD_MULTI_PHOTO.md` | 一餐多图的产品约定 |
| `T177-rough-evaluation.md` | 粗估 17 类的实测误差，改规则前重跑对比 |
| `T114/T116/T117/T118_SOURCE_AUDIT.md` | 种子各批次逐条来源 |

## 已删除（一次性实验，结论已落进代码）

- `ABC_UPLOAD_EVALUATION.md`、`REPORT_UPLOAD_COMPRESSION.md`、`T95_*`、`T96_*`、`T98_*`、`T99_*`、`T101_*`
  → 压缩×识别准确性五组对比实验，结论是「原图直传、只编码一次」，已实现在 `VLM_PIPELINE_DECISION.md` 和 `app/services/images.py`
- `*.jsonl`（T96/T98/T99/T101 原始模型输出）
  → 实验原始数据，共约 200 KB，结论无用后留档价值低
- `COMPOSITION_DESIGN.md`、`COMPOSITION_V2_DESIGN.md`
  → 今日构成卡的早期两版设计，最终版在 `app/static/styles.css` + 技能 `references/composition-card.md`
- `NUTRITION_DISPLAY_PLAN.md`、`REPLACE_FLOW_PLAN.md`、`ROUGH_BADGE_PLAN.md`
  → 三个已实现功能的方案稿，落地后无维护价值
- `ANALYSIS_FINAL.md`、`T93_ACCEPTANCE.md`、`VLM_REPRODUCIBILITY.md`、`UPLOAD_QUEUE_UX.md`、`DESIGN.md`
  → 已被后续决策取代；上传队列的现行规范在技能 `references/upload-queue-ux.md`

## 约定

- 新的方案稿走 `docs/<TOPIC>_DESIGN.md`，实现完成后只在索引里留一行，正文可以删
- 实验类文档（有原始数据的）默认不进仓库，结论写进对应 DESIGN 或技能
