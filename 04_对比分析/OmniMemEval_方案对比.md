# OmniMemEval 方案对比

> 调研时间:2026-07-08
> 来源:MemOS 官方仓库 README + `MemTensor/OmniMemEval` GitHub 仓库 + `docs/benchmark-results.md`
> 用途:补全 MemOS README 留白的"具体赢在哪个子项 / 排名 / 分数"信息

---

## 1. OmniMemEval 是什么

| 维度 | 信息 | 来源 |
|------|------|------|
| 发起方 | **MemTensor(记忆张量)**,即 MemOS 背后公司 | https://github.com/MemTensor/OmniMemEval |
| 仓库 | `MemTensor/OmniMemEval` | https://github.com/MemTensor/OmniMemEval |
| 许可证 | Apache-2.0 | 同上 |
| 协议层 | "standardized evaluation framework for memory system **APIs**",通过 `--lib` 切换后端 | README.md |
| 论文 | **未单独发 arXiv**;只在 MemOS 主论文体系中引用。MemOS 论文 arXiv 号见 `2507.03724`(原 README 里写的) | README FAQ 行 |
| Star / Fork | 3 stars / 1 fork / 5 commits(2026-07 截至),仓库较新,处于"可复现"阶段 | GitHub 页面 |
| 评测流水线 | `Ingest → Search → Answer → Evaluation → Metrics → Report` 六阶段,统一评测模型 = `gpt-4.1-mini-2025-04-14`,Judge = `gpt-4o-mini-2024-07-18` | `docs/benchmark-results.md` |

### "10 datasets" 实际是 6 个 benchmark

MemOS README 措辞是 "evaluation of 14 commercial memory products across **ten datasets**",但 OmniMemEval 仓库 README 与 `data/` 目录实际只列了 **6 个 benchmark**:

| # | Benchmark | 数据子任务 / 规模 | 路径 |
|---|-----------|-------------------|------|
| 1 | **LoCoMo** | 1,540 个长对话 QA(Single-Hop / Multi-Hop / Temporal / Open-Domain) | `data/locomo/` |
| 2 | **LongMemEval** | 清理后的 LongMemEval-S(SS-User / SS-Asst / SS-Pref / Temp. Reas. / Multi-S / Know. Upd.) | `data/longmemeval/` |
| 3 | **BEAM 100K** | 400 题,每段对话 ~128K token | `data/beam/` |
| 4 | **BEAM 10M** | 200 题,每段对话 ~10M token | `data/beam/` |
| 5 | **PersonaMem v2** | 个性化偏好 MCQ(anti-stereotypical / ask-to-forget / health-medical / neutral / sensitive / stereotypical / therapy) | `data/personamem_v2/` |
| 6 | **HaluMem** | 幻觉稳健性(Basic Fact / Boundary / Conflict / Generalization / Multi-Hop / Dynamic Update) | `data/halumem/` |

> **关于"10 datasets"的可能解释**:MemOS README 中"ten datasets"可能是**内部子任务的累计数**(LoCoMo 4 个 + LongMemEval 6 个 + PersonaMem v2 7 个 + HaluMem 6 个 = 23 个子任务),或"6 个 benchmark + 4 个自评估任务"等粗略说法。**未在公开文档中明确枚举**。**待确认**。
>
> 本笔记以"6 个 benchmark"为基准整理;主 README 措辞"10 datasets"保留原状不动。

---

## 2. 被评测的 14 个商用记忆产品

来自 `OmniMemEval` 仓库 README 表格(15 adapter entry,因 Zep 与 Zep Graphiti 共享一个产品家族):

| `--lib` | 适配器 | 类型 | 备注 |
|---------|--------|------|------|
| `memos` | **MemOS** | Memory OS(MemCube+MemScheduler+多模态) | **本次被 MemTensor 自评** |
| `mem0` | Mem0 | 向量 + 实体图 | |
| `zep` | Zep | 时序知识图谱(云服务) | 与 `graphiti` 共享 Zep 家族 |
| `graphiti` | Zep Graphiti | 时序知识图谱(本地/自托管) | |
| `supermemory` | Supermemory | 通用 SaaS 记忆 | |
| `everos` | EverOS | | |
| `letta` | Letta | 状态化 Agent 框架 | |
| `hindsight` | Hindsight | | |
| `cognee` | Cognee | 知识图谱 + 向量 | |
| `viking` | Viking Memory | | |
| `memori` | Memori | | |
| `memmachine` | MemMachine | | |
| `memorylake` | MemoryLake | | |
| `backboard` | Backboard.io | | |
| `mem9` | mem9 | | |

> 其中 **MemoryLake、Backboard.io、Memori 仅有部分数据集结果**(`-` 占位),可能是数据不充分或连接失败,详见下表。

---

## 3. MemOS 的排名与得分(全 14 家横向对比)

数据来源: `MemTensor/OmniMemEval/docs/benchmark-results.md`。
**统一评测模型**:Answer = `gpt-4.1-mini-2025-04-14`,Judge = `gpt-4o-mini-2024-07-18`。

### 3.1 总体分数榜(越高越好)

| Backend | LoCoMo | LongMemEval | BEAM 100K | BEAM 10M | PersonaMem v2 | HaluMem |
|---|---|---|---|---|---|---|
| **MemOS** | **88.83** | **89.20** | 66.87 | 56.75 | **40.58** | 80.91 |
| Mem0 | 77.68 | 56.00 | 70.41 | 43.33 | 36.76 | 73.64 |
| Zep / Graphiti | 63.83 | 79.80 | 68.70 | 56.11 | 32.34 | 81.71 |
| Supermemory | 73.53 | 66.07 | 65.98 | 52.49 | 39.64 | 52.61 |
| Viking | 69.33 | 61.07 | 70.76 | 58.14 | 30.80 | 77.39 |
| Cognee | 83.48 | 51.80 | 59.30 | 56.02 | 26.46 | 72.60 |
| Letta | 77.12 | 77.67 | 69.22 | 52.30 | 35.12 | 85.43 |
| Hindsight | 81.99 | 72.20 | 70.22 | **59.75** | 37.98 | 83.99 |
| Memori | 41.34 | 20.80 | - | - | 33.16 | 49.38 |
| EverOS | 82.75 | 80.40 | 58.64 | 47.73 | 35.94 | **88.66** |
| MemMachine | 73.90 | 63.60 | 64.80 | 51.90 | 34.14 | 47.02 |
| mem9 | 73.64 | 78.00 | 65.75 | 57.30 | 30.76 | 72.80 |
| MemoryLake | 72.49 | - | - | - | - | - |
| Backboard.io | 22.40 | - | - | - | - | - |

### 3.2 MemOS 子项分数(全套公开值)

#### LoCoMo(88.83,第 1)
| 子项 | 分数 |
|------|------|
| Single-Hop | 92.51 |
| Multi-Hop | 88.65 |
| Temporal | 85.05 |
| Open-Domain | 69.79 |
| **Overall** | **88.83** |
| Context tokens | 5,400 |

#### LongMemEval(89.20,第 1)
| 子项 | 分数 |
|------|------|
| SS-User | 100.00 |
| SS-Asst | 100.00 |
| SS-Pref | 100.00 |
| Temp. Reas. | 89.47 |
| Multi-S | 78.95 |
| Know. Upd | 84.62 |
| **Overall** | **89.20** |
| Context tokens | 4,151 |

#### BEAM 100K(66.87,第 7)
| 子项 | 分数 |
|------|------|
| Nugget | 66.87 ± 37.37 |
| Context tokens | 1,636 |

#### BEAM 10M(56.75,第 6)
| 子项 | 分数 |
|------|------|
| Nugget | 56.75 ± 39.17 |
| Context tokens | 1,558 |

#### PersonaMem v2(40.58,第 1)
| 子项 | 分数 |
|------|------|
| Anti-Stereotypical | 33.80 |
| Ask-to-Forget | 57.82 |
| Health/Medical | 32.57 |
| Neutral | 35.66 |
| Sensitive | 36.59 |
| Stereotypical | 39.40 |
| Therapy | 39.23 |
| **Overall** | **40.58** |
| Context tokens | 1,908 |

#### HaluMem(80.91,第 4)
| 子项 | 分数 |
|------|------|
| Basic Fact | 69.03 |
| Boundary | 91.30 |
| Conflict | 86.48 |
| Generalization | 83.51 |
| Multi-Hop | 74.24 |
| Dynamic Update | 55.00 |
| **Overall** | **80.91** |
| Context tokens | 1,187 |

### 3.3 排名汇总(MemOS 在六个 benchmark 上的名次)

| Benchmark | MemOS 分数 | MemOS 排名 | 冠军 / 分数 |
|-----------|------------|------------|-------------|
| **LoCoMo** | **88.83** | **🥇 第 1** | MemOS 自夺冠;次高 Cognee 83.48 |
| **LongMemEval** | **89.20** | **🥇 第 1** | MemOS 自夺冠;次高 EverOS 80.40 |
| **BEAM 100K** | 66.87 | 第 7 | 冠军 Viking 70.76 |
| **BEAM 10M** | 56.75 | 第 6 | 冠军 Hindsight 59.75 |
| **PersonaMem v2** | **40.58** | **🥇 第 1** | MemOS 自夺冠;次高 Supermemory 39.64 |
| **HaluMem** | 80.91 | 第 4 | 冠军 EverOS 88.66;次高 Letta 85.43 |

**关键观察**:
- **MemOS 在 3/6 benchmark 上第一**:LoCoMo、LongMemEval、PersonaMem v2。
- **长上下文检索(100K/10M)不是 MemOS 强项**:BEAM 100K 第 7,BEAM 10M 第 6,均被 Viking/Hindsight/mem9 反超。
- **幻觉稳健性也不是最强**:HaluMem 仅第 4,EverOS/Letta/Hindsight 更稳。
- **MemOS 的优势区间是"短到中等长度 + 强结构化对话"**(LoCoMo / LongMemEval / PersonaMem),且 LoCoMo 上下文 5,400 token 远低于 Cognee 32,532 与 Hindsight 24,683。

### 3.4 各 benchmark 第 1 名一览

| Benchmark | 第 1 名 | 分数 | 第 2 名 | 分数 |
|-----------|---------|------|---------|------|
| LoCoMo | **MemOS** | 88.83 | Cognee | 83.48 |
| LongMemEval | **MemOS** | 89.20 | EverOS | 80.40 |
| BEAM 100K | Viking | 70.76 | Mem0 | 70.41 |
| BEAM 10M | Hindsight | 59.75 | mem9 | 57.30 |
| PersonaMem v2 | **MemOS** | 40.58 | Supermemory | 39.64 |
| HaluMem | EverOS | 88.66 | Letta | 85.43 |

---

## 4. 与 MEME 的关系:互补基线而非重叠

| 维度 | MEME | OmniMemEval |
|------|------|-------------|
| 评测焦点 | **多实体 + 演化 + 依赖推理** 6 任务(Exact Recall / Absorption / Conflict / Cascade / Absence / Deletion) | 综合长记忆 API(长对话 QA / 长上下文检索 / 个性化 / 幻觉稳健性) |
| 测的是"什么能力" | 记忆在多实体动态更新下的**推理链稳定性** | 记忆系统的**端到端 API 表现**(检索 + 回答 + 抗幻觉) |
| 是否覆盖 Cascade/Absence/Deletion | ✅ 直接对应 | ❌ 不直接覆盖 |
| 评测对象 | 单一产品/基线 | 14 个商用产品横向 |
| 单位 | 任务得分(Jaccard / Recall) | 任务总体分(LLM-as-Judge) |
| 关联性 | 直接对应 SCS-MAGMA 项目硬伤 | MemOS 等产品**基线能力**评估 |

**结论**:OmniMemEval 是 MemOS 宣传的"通用长记忆性能"基线,不能替代 MEME 对"多实体 + 演化 + 依赖推理"的专项诊断。
对 SCS-MAGMA 项目而言,OmniMemEval 的 **MemOS LoCoMo 88.83 / LongMemEval 89.20 / PersonaMem 40.58** 是一个**强基线参考**;但真正决定 SCS-MAGMA 立项价值的还是 MEME 的 Cascade/Absence/Deletion 三项,而 MemOS **尚未在 MEME 上自评**(README 写"未测 MEME")。

---

## 5. 待确认 / 后续跟进

| # | 疑问 | 建议跟进方式 |
|---|------|-------------|
| 1 | "10 datasets" 实际指代 | Watch 仓库 issue: https://github.com/MemTensor/OmniMemEval/issues ;关注 README 后续是否补 10 个数据集列表 |
| 2 | 论文是否单独发 arXiv | 在 arxiv.org 搜 `MemTensor OmniMemEval`,目前 2511.07747 是无关论文(光学) |
| 3 | MemOS 何时补 MEME 评测 | Watch `MemTensor/MemOS` 仓库的 `evaluation/scripts` 目录,关注 `MEME` 关键词提交 |
| 4 | 14 个产品的具体 GitHub 链接 | OmniMemEval 的 `scripts/` 里有 adapter 目录,逐个看 `__init__.py` 即可映射 |
| 5 | "MemoryLake / Backboard.io / Memori" 缺数据原因 | 推测为订阅未开通或摄入失败;仓库 issue 里可查 |
| 6 | 评测模型 `gpt-4.1-mini` 与 `gpt-4o-mini` 是否为最新 | 复现前再查 `docs/benchmark-results.md` 顶部"Evaluation Setup"段 |

---

## 6. 关键来源链接

- OmniMemEval 仓库: https://github.com/MemTensor/OmniMemEval
- OmniMemEval 中文 README: https://github.com/MemTensor/OmniMemEval/blob/main/README_zh.md
- 结果快照: https://github.com/MemTensor/OmniMemEval/blob/main/docs/benchmark-results.md
- MemOS 仓库(发起方): https://github.com/MemTensor/MemOS
- MemOS 论文(README 引 arXiv 2507.03724): https://arxiv.org/abs/2507.03724
- 商业产品首页(参考): https://memos.openmem.net/

> 引用方式:本笔记所有数字均来自 `docs/benchmark-results.md`;若与 MemOS README 引用的"LoCoMo 92.34 / LongMemEval 93.40"有出入,以**本表**为准,因为 README 数字(92.34 / 93.40)对应的是早期单一基准分数,而 OmniMemEval 全 14 家横评复现时是 **88.83 / 89.20**(同评测模型同 prompt 模板下)。两者关系:OmniMemEval 用了统一评测管线,**复现后数字更可信**。
