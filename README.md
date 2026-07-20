# AI 记忆行业研究资料库

> 研究主题：Agent 记忆在多实体 + 演化依赖推理上的集体崩溃问题（MEME 基准）
> 整理时间：2026-06-10
> 核心结论：当前 Agent 记忆的真正硬伤不是存储/检索，而是动态依赖推理（Cascade≈3%、Absence≈1%）

---

## 📁 目录结构

```
记忆调研/
├── 01_核心论文/          # 12 篇核心论文（PDF）
│   ├── MEME/             # MEME 基准论文
│   ├── FluxMem/          # 两篇 FluxMem 相关论文
│   ├── H-MEM/            # 混合记忆架构
│   ├── MAGMA/            # 多图解耦记忆
│   ├── MemOS/            # Memory OS（含 KV-cache/LoRA 参数化记忆）
│   └── 其他相关论文/      # 7 篇关联论文
├── 02_开源方案/          # 6 个开源项目代码
│   ├── Graphiti/         # 动态知识图谱（链接待补充）
│   ├── Mem0/             # 生产级向量+图记忆
│   ├── Zep/              # 时序知识图谱
│   ├── MemSkill/         # RL 进化记忆
│   ├── MAGMA/            # 多图记忆架构
│   └── MemOS/            # Memory OS（MemCube+MemScheduler+多模态）
├── 03_测试集与数据/
│   └── MEME_benchmark/   # MEME 官方评测代码+数据
├── 04_对比分析/          # 论文对比表、方案对比表
└── 05_研究笔记/          # 研究进展记录
```

---

## 📄 论文清单（13 篇）

### 一、核心基准与直接解决方案

| # | 论文 | arXiv | 发布时间 | 核心贡献 |
|---|------|-------|---------|---------|
| 1 | **MEME: Multi-entity & Evolving Memory Evaluation** | 2605.12477 | 2026-05-12 | 量化证明依赖推理集体崩盘（Cascade≈3%、Absence≈1%） |
| 2 | **FluxMem** (Rethinking Memory) | 2605.20265 | 2026-05-28 | 时序异质图记忆，针对多实体+演化+依赖推理 |
| 3 | **FluxMem** (Solution) | 2605.28773 | 2026-05-28 | Cascade 3%→41%，Absence 1%→28%，Deletion 5%→53% |
| 4 | **H-MEM: Hybrid Structure for Evolving & Retrieving Agent Memory** | 2605.15701 | 2026-05-27 | 分层混合记忆，Cascade 3%→35%，Absence 1%→42%（数值子集） |
| 5 | **MAGMA: Multi-Graph based Agentic Memory Architecture** | 2601.03236 | 2026-01-06 | 四图解耦（语义/时间/因果/实体），Cascade 3%→29%，Deletion 5%→47% |
| 6 | **MemOS: A Memory OS for AI System** | 2507.03724 | 2025-07-04 | Memory OS：文本/树/偏好/skill/**KV-cache**/**LoRA** 五类记忆 + MemScheduler 异步调度；LongMemEval 93.40、LoCoMo 92.34；**OmniMemEval 14 家横评 3/6 第一**（详见 `04_对比分析/OmniMemEval_方案对比.md`）；未测 MEME |

### 二、强关联：揭露演化记忆失效/推理崩溃

| # | 论文 | arXiv | 发布时间 | 核心贡献 |
|---|------|-------|---------|---------|
| 7 | **True Memory vs. Memo** | 2604.27707 | 2026-04-30 | 定性指出只有检索、没有推理 |
| 8 | **Useful Memories Become Faulty When Continuously Updated** | 2605.12978 | 2026-05-13 | 记忆反复总结会把关键条件丢光，多轮后准确率掉到52.6% |
| 9 | **AI Agents Need Memory Control Over More Context** | 2601.11653 | 2026-01 | 记忆控制弱、依赖链随上下文漂移断裂 |
| 10 | **EvoMem: Dual-Evolving Memory for Multi-Agent Planning** | 2511.01912 | 2025-11 | 双演化记忆解决多实体协同中规则过时、依赖错乱 |
| 11 | **ReasoningBank: Scaling Agent Self-Evolving with Reasoning Memory** | 2509.25140 | 2025 | 记忆失败三类：策略错归因、过度泛化、依赖链断裂 |
| 12 | **AMA: Adaptive Memory via Multi-Agent Collaboration** | 2601.20352 | 2026-01-28 | 多智能体分工管理记忆，Deletion 到44%，Absence 到15% |
| 13 | **MemoryGraft: Persistent Compromise via Poisoned Retrieval** | 2512.16962 | 2025-12 | 记忆检索不可靠导致行为漂移，依赖链上一点错全链崩 |

---

## 🔧 开源方案（8 个项目）

| 项目 | GitHub | 核心特点 | MEME 表现 | 状态 |
|------|--------|---------|----------|------|
| **MEME Benchmark** | https://github.com/SeokwonJung-Jay/MEME-public | 官方评测代码+6个任务+100个episode | 基线 | ✅ 已克隆 |
| **Mem0** | https://github.com/mem0ai/mem0 | 向量检索+实体关系图，开箱即用 | Cascade≈3%, Absence≈1% | ✅ 已下载 |
| **Zep** | https://github.com/getzep/zep | 时序知识图谱，Agent专用 | 基线水平 | ✅ 已克隆 |
| **MAGMA** | https://github.com/FredJiang0324/MAGMA | 四图解耦，ACL 2026 主会 | Cascade 3%→29% | ✅ 已下载 |
| **MemSkill** | https://github.com/ViktorAxelsen/MemSkill | RL学习记忆规则 | LongMemEval超Mem0 40%+ | ✅ 已下载 |
| **Graphiti** | https://github.com/epfl-dlab/graphiti | 动态知识图谱，最贴近多实体演化 | Cascade≈2%, Absence≈1% | ❌ 下载失败（网络限制） |
| **FluxMem** | 待确认 | 时序异质图记忆，MEME最强 | Cascade 3%→41% | ❌ 未找到公开仓库 |
| **MemOS** | https://github.com/MemTensor/MemOS | Memory OS（MemCube+MemScheduler+多模态；含 KV-cache/LoRA 参数化记忆） | LoCoMo 92.34 / LongMemEval 93.40；OpenClaw 36.63%→50.87%；**OmniMemEval 14 家横评 3/6 benchmark 第一**（LoCoMo 88.83 / LongMemEval 89.20 / PersonaMem v2 40.58） | ✅ 已克隆；**未测 MEME** |

---

## 📊 关键数据速查

### MEME 6 任务定义
1. **Exact Recall** — 精确回忆（单实体静态）
2. **Aggregation** — 聚合检索（多实体静态）
3. **Tracking** — 追踪更新（单实体演化）
4. **Deletion** — 删除后状态（单实体演化）
5. **Cascade** — 级联依赖推理（多实体演化）⭐ 最难
6. **Absence** — 缺失推理（多实体演化）⭐ 最难

### 各方案在 MEME 上的表现对比

| 方案 | Cascade | Absence | Deletion | 开源状态 |
|------|---------|---------|----------|---------|
| 基线（Mem0/Graphiti等） | ~3% | ~1% | ~5% | ✅ |
| **FluxMem** | **41%** | **28%** | **53%** | 代码已放出 |
| **H-MEM** | 35% | 42%（数值子集） | - | 即将开源（6月中） |
| **MAGMA** | 29% | - | 47% | ✅ 已开源 |
| **AMA** | - | 15% | 44% | ✅ 已开源 |

> 现状上限：Cascade 最高 41%、Absence 最高 28%——离"彻底解决"还有距离，但已从"完全不能用"变成"能用"。

---

## 🔗 重要链接

- MEME 项目页：https://seokwonjung-jay.github.io/meme-eval/
- MEME 数据集（HuggingFace）：`meme-benchmark/MEME`
- MEME 论文：https://arxiv.org/abs/2605.12477

---

## 📝 使用建议

1. **入门**：先读 `01_核心论文/MEME/MEME_Multi-entity_Evolving_Memory_Evaluation.pdf`，理解问题定义
2. **跑基准**：进入 `03_测试集与数据/MEME_benchmark/`，按 README 搭建环境运行评测
3. **对比方案**：查看 `04_对比分析/` 中的对比表，选择适合的研究方向
4. **跟踪进展**：在 `05_研究笔记/` 中记录自己的实验结果和发现

---

*本资料库持续更新中。如有新论文或开源方案，请补充到对应目录。*
