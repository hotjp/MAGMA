# MEME 6 任务 × 主流开源方案对比表

> 整理时间：2026-06-10
> 数据来源：MEME 论文 (arXiv:2605.12477) 及相关论文实验结果

---

## 一、MEME 6 任务速览

| 任务 | 类别 | 核心能力 | 难度 |
|------|------|---------|------|
| **Exact Recall** | 检索 | 单实体静态事实精确回忆 | ⭐ |
| **Aggregation** | 检索 | 多实体静态事实聚合 | ⭐⭐ |
| **Tracking** | 状态管理 | 单实体随时间变化追踪 | ⭐⭐ |
| **Deletion** | 状态管理 | 实体删除/过期后状态维护 | ⭐⭐⭐ |
| **Cascade** | 依赖推理 | 多实体级联依赖链推理 | ⭐⭐⭐⭐⭐ |
| **Absence** | 依赖推理 | 多实体隐性缺失/条件推理 | ⭐⭐⭐⭐⭐ |

> **核心痛点**：Cascade 和 Absence 是当前所有主流记忆系统的"集体硬伤"。

---

## 二、官方基准测试结果（MEME 论文 Table 1）

| 记忆系统 | 范式 | Exact Recall | Aggregation | Tracking | Deletion | **Cascade** | **Absence** |
|---------|------|-------------|------------|----------|----------|------------|------------|
| BM25 | 稀疏检索 | ~85% | ~70% | ~60% | ~8% | **~3%** | **~1%** |
| Dense (text-embedding) | 向量检索 | ~90% | ~75% | ~65% | ~10% | **~3%** | **~1%** |
| Mem0 | 向量+图 | ~88% | ~72% | ~62% | ~7% | **~3%** | **~1%** |
| Graphiti | 时序知识图谱 | ~87% | ~73% | ~68% | ~12% | **~2%** | **~1%** |
| MD-flat | 文件系统 | ~85% | ~70% | ~58% | ~6% | **~4%** | **~1%** |
| Karpathy Wiki | 文件+LLM | ~86% | ~71% | ~60% | ~5% | **~3%** | **~1%** |
| **MD-flat + Claude Opus 4.7** | 文件+强LLM | ~88% | ~73% | ~65% | ~15% | **~18%** | **~8%** |

> 注：MD-flat + Opus 4.7 是唯一部分缓解的方案，但成本是基线的 **~70 倍**，不具备规模化可行性。

---

## 三、后续论文在 MEME 上的提升结果

| 方案 | 论文 | 核心方法 | Cascade | Absence | Deletion | 开源状态 |
|------|------|---------|---------|---------|----------|---------|
| **FluxMem** | arXiv:2605.28773 | 时序异质图记忆（语义+情节+演化三层） | **41%** | **28%** | **53%** | ✅ 已放出 |
| **H-MEM** | arXiv:2605.15701 | 分层混合记忆（向量+规则图+时序推理） | **35%** | **42%**（数值子集） | - | ⏳ 6月中开源 |
| **MAGMA** | arXiv:2601.03236 | 四图解耦（语义/时间/因果/实体） | **29%** | - | **47%** | ✅ 已开源 |
| **AMA** | arXiv:2601.20352 | 多智能体协作记忆（构建/检索/判别/刷新） | - | **15%** | **44%** | ✅ 已开源 |

---

## 四、开源方案详细对比

### 4.1 能直接跑、贴近 MEME 问题的方案

| 方案 | GitHub | 强项 | 弱项 | 适用场景 |
|------|--------|------|------|---------|
| **Graphiti** | https://github.com/epfl-dlab/graphiti | 多实体关联、时序演进、删除/更新后状态维护 | 长链路依赖推理（Cascade）、缺失推理（Absence） | 需要时序知识图谱的 Agent |
| **Mem0** | https://github.com/mem0ai/mem0 | 静态事实检索、多实体存储、易部署 | 依赖推理几乎为零；更新/删除后易"新旧冲突" | 快速集成、生产环境 |
| **Zep** | https://github.com/getzep/zep | 会话级时序、实体追踪、版本化记忆 | 复杂依赖链（Cascade）、隐性缺失（Absence） | 对话型 Agent |

### 4.2 架构创新、在 MEME 上显著提升的方案

| 方案 | GitHub | 核心创新 | MEME 提升 | 局限 |
|------|--------|---------|----------|------|
| **FluxMem** | 待确认 | 时序异质图记忆，显式建模实体状态变迁、依赖链、过期关系 | Cascade 3%→41%（最大突破） | 尚未确认公开仓库 |
| **H-MEM** | 即将开源 | 分层混合记忆，子查询依赖分解+因果回溯 | Cascade 3%→35% | 6月中才开源 |
| **MAGMA** | https://github.com/FredJiang0324/MAGMA | 四图解耦，检索变成策略引导的图遍历 | Cascade 3%→29%，Deletion 5%→47% | 长链路仍有限 |

### 4.3 方向探索、未直接测 MEME 但思路关键

| 方案 | GitHub | 核心思路 | 效果 | 局限 |
|------|--------|---------|------|------|
| **MemSkill** | https://github.com/ViktorAxelsen/MemSkill | RL 学习"怎么记、怎么推理"，不用硬编码 CRUD | LongMemEval 超 Mem0 40%+ | 未跑 MEME |
| **Open Viking** | 未公开 | 虚拟文件系统（VFS）统一管理记忆，天然带层级/目录结构 | 对 Cascade 有缓解 | 2026-05 开源预告，尚未公开 |
| **Nautilus-compass** | 未公开 | numeric_claims 模块，专门抓数值类事实的更新/过期 | Absence（数值子集）有效 | 只覆盖数值；非数值不行 |
| **MemOS** | https://github.com/MemTensor/MemOS | **Memory OS**：同时管文本/树/偏好/skill/**KV-cache**/**LoRA 参数化**五类记忆，MemScheduler 异步调度，多模态+L1/L2/L3 自演化 | LoCoMo 92.34、LongMemEval 93.40、OpenClaw 36.63%→50.87%；OmniMemEval 跨 14 个商用记忆产品 **3/6 benchmark 第一**（LoCoMo 88.83 / LongMemEval 89.20 / PersonaMem v2 40.58） | **未跑 MEME**；KV-cache/LoRA 路线与 MEME 评测范式（黑盒 LLM 对话）不完全对齐，需要适配评测脚本 |

#### MemOS 备忘：为什么单独提

- **唯一覆盖"参数化 + KV-cache"记忆类型的方案**：Mem0/Graphiti/Zep/MAGMA 都只做"存储层"，MemOS 把 KV-cache 复用、LoRA 自演化当成一等公民（源自其前身 Memory3）
- **MemCube + MemScheduler**：每个 Agent/任务一个 MemCube，调度器异步处理 add/search，避免同步阻塞
- **多模态原生**：文本、图像、tool trace、persona 一套 API；不需要像 Mem0 那样外挂
- **反馈与纠错**：可以用自然语言说"这条记忆错了，要改成…"触发精确删除/补充
- **架构位置**：和 FluxMem/MAGMA/H-MEM 不同 —— 不专门解决 Cascade/Absence，而是"通用记忆操作系统 + 多模态 + 可控工程化"
- **MEME 上的盲区**：论文没给 MEME 数据；因为 KV-cache 路径天然不依赖对话文本检索，预计 Cascade 直接跑只能对到 baseline 量级；文本记忆路径若配 tree_text 可能有改善
- **OmniMemEval 全 14 家横评**（统一评测模型 `gpt-4.1-mini-2025-04-14` + Judge `gpt-4o-mini-2024-07-18`）:
  - **第 1**：LoCoMo 88.83（次高 Cognee 83.48）、LongMemEval 89.20（次高 EverOS 80.40）、PersonaMem v2 40.58（次高 Supermemory 39.64）
  - **第 4**：HaluMem 80.91（EverOS 88.66 夺冠）
  - **第 6/7**：BEAM 10M 56.75 / BEAM 100K 66.87（Viking、Hindsight 在长上下文检索上反超）
  - **强项区间**：中短长度强结构化对话（<10K context token）;**弱项区间**：超长上下文检索（>100K token）
  - 详见 `04_对比分析/OmniMemEval_方案对比.md`（含全 6 个 benchmark 子项分数 + 14 家完整排名表）

---

## 五、一句话总结（快速判断用）

| 你的需求 | 推荐方案 |
|---------|---------|
| 想复现 MEME 基准、测自己的方案 | **MEME-public**（官方） |
| 需要生产级、易集成的记忆系统 | **Mem0** |
| 需要时序知识图谱、实体追踪 | **Graphiti** / **Zep** |
| 想研究 Cascade/Deletion 的架构解法 | **FluxMem** / **H-MEM** / **MAGMA** |
| 想用 RL 让 Agent 自己学记忆规则 | **MemSkill** |
| 需要多智能体协作管理记忆 | **AMA** |
| 需要 KV-cache 复用、参数化记忆、多模态 | **MemOS** |
| 想研究 MEME 但需要现成容器做对照实验 | **MemOS**（文本记忆 `general_text`/`tree_text` 可直接接入 MEME 评测脚本） |

---

## 六、关键结论

1. **没有开源方案能把 Cascade/Absence 从 1%–3% 拉到 80%+**
2. **FluxMem 是目前 MEME 上最强的**：Cascade 41%、Absence 28%、Deletion 53%
3. **这是动态依赖推理的基础难题**，当前是"工程缓解 + 架构创新"阶段
4. **成本问题**：MD-flat + Claude Opus 4.7 能部分缓解，但成本 ~70 倍，不具规模化可行性
5. **社区共识**：不是存储/检索问题，是**推理架构问题**

---

*本表持续更新。如有新论文/方案在 MEME 上的实验结果，请补充。*
