# MemOS 调研笔记

> 调研时间:2026-07-08
> 角色:自动调研(第 7 个对比目标的引入笔记)
> 目的:把 MemOS 作为 MEME 基准的对照目标之一,系统整理其定位、机制、与 MEME 的关系、已有数字、可跑的脚手架与建议的验证路径

---

## 1. 为什么选 MemOS 作为对比目标

项目原有 6 个对比目标(MEME-public、Mem0、Zep、Graphiti、MAGMA、MemSkill)在 MEME 上的分布是这样的:Mem0/Graphiti/Zep 是**通用生产级存储层**;MAGMA 是**有 MEME 自评**的图架构创新;MemSkill 是**RL 学记忆规则**;FluxMem / H-MEM 还没合并进来。整体来看,**没有一个目标同时具备"通用记忆平台 + 显式多模态 + 异步调度 + 反馈纠错"** 这套工程化能力。

MemOS 补的就是这个**位置空白**:

- 它不是"专门为 MEME 设计的解法"——所以不能期待它在 Cascade / Absence 上有突破;
- 它是"通用 Memory OS"——所以在 Exact Recall / Aggregation / Tracking 上,能给一个**真实生产系统的上限参考**;
- 它把 **KV-cache + LoRA 参数化记忆** 显式列为一等公民——给项目增加一个"非文本检索范式"的对照点;
- 它背后公司(MemTensor)同时维护 **OmniMemEval** 评测框架,提供**统一流水线下的横评数字**,能直接拿来作为基线参考。

简言之:把 MemOS 加进来不是为了解决 MEME 的 Cascade/Absence 难题,而是为了在"通用工程化能力"这个轴上,**有一个能跨 6 个公开 benchmark 与 14 个商用产品对标的强基线**。

---

## 2. MemOS 的定位与现有方案对照

| 维度 | **MemOS** | Mem0 | Graphiti | Zep | MAGMA | MemSkill |
|------|-----------|------|----------|-----|-------|----------|
| 记忆类型 | 5 类(textual / activation-KV / parametric-LoRA / skill / tree_text-图) | 向量 + 简单实体图 | 时序知识图谱 | 时序知识图谱(云) | 四图解耦(语义/时间/因果/实体) | RL 学规则 + 向量 |
| 多模态 | **原生支持**(文本/图像/tool trace/persona) | 仅文本 + 元数据 | 仅文本 | 仅文本 | 仅文本 | 仅文本 |
| 异步调度 | **MemScheduler**(Redis Streams,毫秒级) | 同步 | 同步 | 同步 | 同步 | 同步 |
| 反馈与纠错 | **自然语言反馈 + 按 ID 精确删除** | 仅 ID 删除 | 时序版本化 | 时序版本化 | 无 | 无 |
| 知识库 / 多 Cube | **多 MemCube** 隔离与组合 | 单租户 | 单图 | 单租户 | 单图 | 单租户 |
| MEME 数字 | **未跑** | ~3% Cascade / ~1% Absence | ~2% Cascade / ~1% Absence | (同 Graphiti 家族) | 29% Cascade / 47% Deletion | 未测 MEME |
| 其它强项基准 | LoCoMo 92.34 / LongMemEval 93.40 / OpenClaw 36.63→50.87% | LoCoMo 77.68(LongMemEval 56.00) | LongMemEval 79.80 | (共享 Graphiti 家族) | 暂无 | LongMemEval 超 Mem0 40%+ |
| 自演化 | **L1 trace / L2 policy / L3 world model / Skill** | 无 | 无 | 无 | 无 | 通过 RL |
| 工程化成熟度 | **高**(有 Cloud + Local 双产品,OpenClaw/Hermes Agent 集成) | 高 | 中 | 中(云服务) | 低(论文+开源) | 低(论文+开源) |

**关键判断**:

- **唯一同时覆盖"KV-cache + LoRA + skill"** 的方案——这是项目其它 5 个目标完全没有的轴;
- **唯一原生多模态 + 多 MemCube**——可以验证 MEME 之外的"Agent 真实使用场景"基线;
- **Cascade / Absence 没有专门设计**——和 Mem0 / Graphiti 一样属于"通用存储 + 检索"范式;
- **MAGMA** 是目前 6 个目标里唯一一个**有 MEME 自评且 Cascade 有突破**的,MemOS 进来不替代 MAGMA,只补"通用工程化"的另一极。

---

## 3. MemOS 与 MEME 基准的关系

### 3.1 任务级预期

| MEME 任务 | MemOS 预期 | 理由 |
|-----------|-----------|------|
| **Exact Recall** | 接近 90%(对标 Dense / Mem0) | `general_text` 路径就是向量检索 + LLM 合成,机制等价 |
| **Aggregation** | ~70-75%(对标 Mem0/Dense) | 多实体聚合是"检索 + LLM 推理"题,MemOS 文本路径无特殊优化 |
| **Tracking** | `tree_text` 路径有结构优势(时序图) / `general_text` 路径与 Dense 持平 | `tree_text` 配 Neo4j,显式 history 边;但**未确认** MemOS 的图边是否带"实体状态变迁"语义,FluxMem 在 Deletion 上的 53% 来自**显式建模实体状态变迁** |
| **Deletion** | `tree_text` 可能略优 / `general_text` 持平 | MemOS v2.0 Stardust 加了"按 ID 精确删除"和"自然语言反馈纠错",**理论上**对 Deletion 有帮助,但这是"机制存在"≠"被 MEME 范式触发"——**未确认** adapter 路径是否在 ingest 阶段会把"删除指令"映射到 graph 上的过期边 |
| **Cascade** | 1-5%(baseline 量级) | 依赖链推理是**架构问题**,MemOS 没专门设计 CoT-decompose 路径做依赖分解(虽然 `MOS.cot_decompose()` 存在,但**未确认** 它对 MEME 的 cascade 规则有效) |
| **Absence** | ~1%(baseline 量级) | 同 Cascade,没有"隐性条件"专门建模 |

> 关于 Cascade / Absence 在 MemOS 上的可能性:虽然 `src/memos/mem_os/main.py:349` 暴露了 `MOS.cot_decompose(question)`,但它是为"长答案分步"设计的,**不确认**它对 MEME 的"实体级联依赖规则"有效。详见第 6 节"未解决"。

### 3.2 KV-cache / LoRA 路径为什么不接 MEME

MEME 的评测范式是:**`retrieve(检索上下文) → 统一 Answer LLM(gpt-4.1-mini) → Judge`**。这条管线要求 retrieve 阶段产出**可拼接到 prompt 的纯文本 context**。

- `act_mem`(KV-cache)产出的是 past-key-values 张量,只能在 **本地 HuggingFace / vLLM 后端**使用,没有"字符串 context"可以交给外部 Answer LLM;
- `para_mem`(LoRA)产出的是**可合并的 adapter 权重**,"检索"等价于"用合并后的模型做推理",同样违反 `retrieve → 统一 LLM` 契约;
- `skill_mem`是 RL 学到的策略,不是可检索的字符串。

这三条路径**在 MEME 评测范式下无解**——这是 MemOS 与 MEME 评测机制**结构性的不匹配**,而不是 adapter 实现问题。详见 `03_测试集与数据/MemOS_eval/memos_meme_adapter.py` 的模块 docstring,以及 `03_测试集与数据/MemOS_eval/README.md` 第 5 节"Quick smoke test"上方的"Why not KV-cache or LoRA"段。

---

## 4. MemOS 在其它基准上的数字与意义

### 4.1 关键数字(已确认)

| 来源 | Benchmark | MemOS 分数 | 排名 |
|------|-----------|-----------|------|
| MemOS 主 README | LoCoMo | 92.34 | 自我声明(早期单一评测) |
| MemOS 主 README | LongMemEval | 93.40 | 自我声明(早期单一评测) |
| MemOS 主 README | OpenClaw 5 任务 | 36.63% → 50.87% | 自报增益 |
| OmniMemEval 复现 | LoCoMo | **88.83** | **🥇 第 1**(次高 Cognee 83.48) |
| OmniMemEval 复现 | LongMemEval | **89.20** | **🥇 第 1**(次高 EverOS 80.40) |
| OmniMemEval 复现 | PersonaMem v2 | **40.58** | **🥇 第 1**(次高 Supermemory 39.64) |
| OmniMemEval 复现 | HaluMem | 80.91 | 第 4(冠军 EverOS 88.66) |
| OmniMemEval 复现 | BEAM 100K | 66.87 | 第 7(冠军 Viking 70.76) |
| OmniMemEval 复现 | BEAM 10M | 56.75 | 第 6(冠军 Hindsight 59.75) |

详细子项见 `04_对比分析/OmniMemEval_方案对比.md` 第 3.2 节。

### 4.2 强项 / 弱项区间

- **强项区间**:中短长度(<10K context token)+ 强结构化对话(LoCoMo / LongMemEval / PersonaMem v2)
  - LoCoMo context = 5,400 token(远低于 Cognee 32,532 / Hindsight 24,683)
  - LongMemEval SS-User / SS-Asst / SS-Pref 三项**全部 100%**
  - PersonaMem v2 上 Ask-to-Forget 子项 **57.82%**,显示反馈纠错机制对"主动遗忘"类指令确实有效果
- **弱项区间**:超长上下文检索(>100K token) + 极端幻觉稳健性
  - BEAM 100K(每段对话 ~128K token):第 7,被 Viking / Mem0 / Hindsight / Letta 反超
  - BEAM 10M(每段对话 ~10M token):第 6,被 Hindsight 反超
  - HaluMem 上 Dynamic Update 子项仅 **55.00%**(对比 Basic Fact 69.03% / Conflict 86.48%),说明"动态更新后的事实检索"仍是相对短板

### 4.3 数字差异说明(必须保留的诚实)

主 README 写的 **LoCoMo 92.34 / LongMemEval 93.40** 与 OmniMemEval 全 14 家统一复现的 **88.83 / 89.20** 不一致。原因(来自 `04_对比分析/OmniMemEval_方案对比.md` 末尾说明):

- README 数字是**早期单一基准**(评测模型 / prompt 模板未对齐 14 家统一协议)
- OmniMemEval 复现数字是**统一评测模型 `gpt-4.1-mini-2025-04-14` + Judge `gpt-4o-mini-2024-07-18`** 同 prompt 模板下的结果

**两个数字都有效,但语境不同**。后续在本项目内引用时,统一以 OmniMemEval 复现数字为基准(更接近"可复现"的真实水平)。

---

## 5. 当前可用的工具链

| 类型 | 路径 | 状态 |
|------|------|------|
| 已克隆仓库 | `02_开源方案/MemOS/` | ✅ 已克隆(MemOS 2.0 Stardust) |
| 论文 | arXiv:2507.03724(2025-07-04) | ✅ 已收录(主论文体系) |
| OmniMemEval 仓库 | `https://github.com/MemTensor/OmniMemEval` | 已引用为外部基线,未本地克隆(未确认是否需要) |
| **Adapter(脚手架)** | `03_测试集与数据/MemOS_eval/memos_meme_adapter.py` | ✅ 已写,`MemOSForMEME` 类 |
| **Adapter README** | `03_测试集与数据/MemOS_eval/README.md` | ✅ 已写,含安装 / 配置 / 跑分 / smoke test 流程 |
| **一等公民 agent(待建)** | `03_测试集与数据/MEME_benchmark/code/agents/memos_memory.py` | ⏳ 即将创建,subclass MEME 的 `BaseMemorySystem` |
| 评测模型 | `gpt-4.1-mini`(与 MEME 原生对齐) | 需 OPENAI_API_KEY |
| 存储后端 | Qdrant(`general_text`)或 Neo4j(`tree_text`) | 需本地 docker 起容器 |
| 现有 baseline 对比表 | `04_对比分析/MEME_6任务_方案对比表.md` | ✅ 已含 MemOS 备忘块 |
| 现有 OmniMemEval 对比表 | `04_对比分析/OmniMemEval_方案对比.md` | ✅ 已含 14 家完整横评 |

### 5.1 跑 MEME 还需要的步骤

1. **环境变量**:`OPENAI_API_KEY`(必需)、`MOS_CHAT_MODEL`、`MOS_EMBEDDER_MODEL`、`MOS_TEXT_MEM_TYPE`、`MEMOS_TOP_K`——见 `03_测试集与数据/MemOS_eval/README.md` 第 2 节
2. **MemOS 安装**:`cd 02_开源方案/MemOS && poetry install --extras all`(或 `make install` 或 `pip install -e`)
3. **Qdrant 容器**(`general_text` 路径):`docker run -d --name qdrant_meme -p 6333:6333 qdrant/qdrant:latest`
4. **Neo4j 容器**(`tree_text` 路径,可选):复用 MEME `docker-compose` 已提供的实例
5. **写 `memos_memory.py`**:在 MEME 的 `code/agents/` 下 subclass `BaseMemorySystem`,把 `MemOSForMEME` 包成 MEME 期望的 4 个方法(`ingest_session` / `retrieve` / `get_memory_snapshot` / `reset`)
6. **跑 MEME judge**:`judge.py` 本身是 system-agnostic,直接复用

---

## 6. 建议的验证实验路线

### 阶段 A:单 episode smoke test(半天)

- 目标:确认 adapter 端到端通,先别看分数
- 输入:`MEME_benchmark/code/data/filler32k_pl/episode_001.json`
- 路径:`MOS_TEXT_MEM_TYPE=general_text`
- 通过标准:`ingest_session` 不抛异常,`retrieve` 返回非空 context,`reset` 后状态干净
- 命令模板见 `03_测试集与数据/MemOS_eval/README.md` 第 3 节的 pseudocode

### 阶段 B:四任务批量(1-2 天)

- 任务范围:`ER / Agg / Tr / Del` 四个(adapter 当前已支持的)
- 路径:**先** `general_text`、**后** `tree_text`,两次跑出两个数字矩阵
- 期望(基于 MEME 论文 text-retrieval 聚类区间):
  - `general_text`:ER ~85-90% / Agg ~70-75% / Tr ~60-68% / Del ~5-12%
  - `tree_text`:ER 同上、Tr / Del **可能略优**(`tree_text` 自带 history 边)
- 与已有 baseline 对照:把数字填进 `04_对比分析/MEME_6任务_方案对比表.md` 的"6 任务 × 主流方案"那张主表

### 阶段 C:Cascade / Absence 增强(可选,3-5 天)

- 当前 adapter 对 Cas / Abs 是 **TODO**(见 `03_测试集与数据/MemOS_eval/README.md` 第 5 节)
- 尝试接 `MOS.cot_decompose(question)` + `MOS.get_sub_answers()` 路径
- 预期上限:`~10-15%` Cascade(参考 adapter README 第 5 节末尾的判断),与 FluxMem 的 41% / H-MEM 的 35% 仍有量级差距
- 价值:验证"通用 Memory OS 路径 + 简单 CoT 分解"能逼近哪种程度;作为 SCS-MAGMA 自研方案的基线

### 阶段 D:对比汇总

- 在 `04_对比分析/` 下补一份 `MEME_7任务_方案对比表.md`(把 MemOS 数字加进来,与 6 方案对齐)
- 在 `05_研究笔记/研究进展.md` 的"目前最有效的方案"表里,加 MemOS 的一行(`general_text` / `tree_text` 两行)
- 把"MemOS 在 6 个公开 benchmark 上的强/弱项"沉淀为正式结论(对应第 4 节内容)

---

## 7. 未解决 / 待跟进

| # | 事项 | 风险 | 建议 |
|---|------|------|------|
| 1 | **OmniMemEval 论文是否独立发 arXiv** | 影响"复现数字"的引用可信度 | 搜 `MemTensor OmniMemEval`;目前 `2511.07747` 是无关论文(光学) |
| 2 | **主 README 数字与 OmniMemEval 复现数字的差异**(92.34 vs 88.83) | 引用时需统一 | 本项目内以**复现数字**为准,见 `04_对比分析/OmniMemEval_方案对比.md` 末尾 |
| 3 | **`MOS.cot_decompose()` 对 MEME cascade 规则的有效性** | 决定阶段 C 是否值得做 | 阶段 B 跑完后再决定,不要先做 |
| 4 | **MemOS 是否会自己跑 MEME 评测** | 如果官方补了,可省自评 | Watch `MemTensor/MemOS` 仓库 `evaluation/scripts/` 目录,关注 `MEME` 关键词 |
| 5 | **`tree_text` 的图边是否带"实体状态变迁"语义** | 决定 Deletion 任务能否在 `tree_text` 上有突破 | 读 `02_开源方案/MemOS/src/memos/mem_os/text_mem/tree_text/` 下源码;或先跑 Deletion 任务看实际数字 |
| 6 | **adapter 的 `get_memory_snapshot()` 在 MEME judge 流程里是否被调用** | 影响 `memos_memory.py` 实现的完整度 | 读 `MEME_benchmark/code/eval/run_agent.py` 与 `judge.py` 的调用关系,确认需要哪些 method |
| 7 | **`tree_text` 配 Neo4j 的启动开销** | 影响是否在阶段 B 就跑 `tree_text` | 阶段 A 用 `general_text` 先验通,阶段 B 再决定是否值得花时间起 Neo4j |

---

## 8. 参考链接汇总

### 论文 / 仓库

- MemOS 论文:https://arxiv.org/abs/2507.03724
- MemOS 仓库(已克隆):`02_开源方案/MemOS/` —— https://github.com/MemTensor/MemOS
- MemOS 在线文档:https://memos-docs.openmem.net/home/overview/
- OmniMemEval 仓库:https://github.com/MemTensor/OmniMemEval
- OmniMemEval 中文 README:https://github.com/MemTensor/OmniMemEval/blob/main/README_zh.md
- OmniMemEval 结果快照:https://github.com/MemTensor/OmniMemEval/blob/main/docs/benchmark-results.md
- MemOS 商业首页:https://memos.openmem.net/

### 项目内交叉引用

- `04_对比分析/MEME_6任务_方案对比表.md` —— 6 任务 × 主流方案主对比表(已含 MemOS 备忘块,见第 4.3 节)
- `04_对比分析/OmniMemEval_方案对比.md` —— 14 家商用记忆产品横评(本笔记第 4 节数字来源)
- `04_对比分析/论文对比与引用清单.md` —— 论文交叉引用
- `03_测试集与数据/MemOS_eval/memos_meme_adapter.py` —— MEME 适配器源码
- `03_测试集与数据/MemOS_eval/README.md` —— 适配器使用说明
- `03_测试集与数据/MEME_benchmark/code/agents/` —— 一等公民 agent 待建位置
- `05_研究笔记/研究进展.md` —— 总体研究进展(待同步本笔记结论)

---

> 更新日期:2026-07-08  作者:[你的角色](自动调研)
