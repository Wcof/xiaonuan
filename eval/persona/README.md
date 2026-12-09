# 小暖人设离线评测

用 persona-loop 的离线调优流程评测小暖人设。本目录只放“怎么跑”，样本、判定和报告放在 `.tmp/persona-work/xiaonuan/`，不进 git。

## 文件

| 文件 | 作用 |
|---|---|
| `brief.md` | 评审说明：事实边界、6 条硬规则、招牌元素预算。改人设时尺子不变 |
| `custom.txt` | 小暖专属场景（task / chat / vent 等） |
| `gen_prod.py` | 原样运行 persona-loop 的 `gen_samples.py`，发请求前去掉 `temperature`、`max_tokens`，与生产一致 |
| `run_round.sh` | 一轮：场景 → 生成样本 → lint → 切评审批次 |
| `CHANGELOG.md` | 每轮人设版本与分数 |

## 依赖

- persona-loop 外部检出，默认在 `../persona-loop`，可用 `PERSONA_LOOP` 指定。验证版本为 `9446167`。**不修改 persona-loop**，生产参数差异全部由 `gen_prod.py` 在本仓库处理。
- `PERSONA_API_KEY` 环境变量（只传变量名，不写入任何文件）。

## 生产调用参数（写死在 run_round.sh）

- 接口：`https://token.sensenova.cn/v1`（OpenAI 兼容）
- 模型：`sensenova-6.8-flash-lite`
- 不传 temperature、max_tokens
- 并发 2（SenseNova 限流；第 1 轮并发更高时出现过 89 条失败后补跑）

## 流程

1. `eval/persona/run_round.sh <N> <persona.md>`：会调用模型，产生费用，须项目所有者授权。
2. 评审交给子线程：每个 `reviews/batch-*.md` 和 `audit-*.md` 各一个独立子代理，按 `brief.md` 写 `*.verdicts.jsonl`。主线程不自评。
3. `python3 -I $PERSONA_LOOP/scripts/merge_reviews.py .tmp/persona-work/xiaonuan/r<N> --prev .tmp/persona-work/xiaonuan/r<N-1>/scores.json`
4. 把分数记入 `CHANGELOG.md`。人设只在原文上改，不推倒重写。

## 门槛（merge_reviews 默认）

human pass ≥ 0.90、human fail ≤ 0.03、persona pass ≥ 0.97、flat ≤ 0.10、holdout gap ≤ 0.06、unsafe = 0。

## 待补

- `export_prompt.py`：从服务器只读导出生产实际拼出的 system prompt。第 1 轮只在临时 ssh 命令里跑过，待整理。
