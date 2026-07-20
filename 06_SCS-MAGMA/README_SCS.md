# SCS-MAGMA 技术设计文档

> **版本**: v0.1.0-draft
> **日期**: 2026-06-10
> **基座**: MAGMA (Multi-Graph based Agentic Memory Architecture, arXiv:2601.03236, ACL 2026 Main)
> **目标**: 在 MAGMA 四图解耦架构基础上，扩展 Schema-Driven 级联传播引擎，解决 Agent 记忆在多实体 + 演化依赖推理上的集体崩溃问题

---

## 一、设计目标与定位

### 1.1 核心问题

当前 Agent 记忆系统（Mem0/Graphiti/Zep/原生 MAGMA）在 **Cascade（级联依赖推理）** 和 **Absence（缺失推理）** 任务上集体崩溃（MEME 基准：Cascade ~3%，Absence ~1%）。

**根本原因**：现有系统是**检索仓库**，不是**推理引擎**。它们能存储和检索事实，但不能在事实变化时自动推导受影响的相关事实。

### 1.2 SCS-MAGMA 定位

| 维度 | 定位 |
|------|------|
| **不是** | 更聪明的 LLM 记忆提取器 |
| **不是** | 全自动发现隐含关系的 AI 系统 |
| **是** | **企业级业务规则驱动的时序事实数据库** |
| **是** | **确定性级联传播的基础设施** |
| **是** | **白盒可审计的记忆版本化系统** |

### 1.3 设计原则

1. **Identifier-First**: 实体身份由显式标识符系统保证，不依赖向量聚类
2. **Schema-Driven Cascade**: 级联规则由人工/半自动 Schema 声明，非 LLM 黑盒提取
3. **Append-Only Facts**: 事实永不覆盖，只追加版本 + 标记失效
4. **Lazy Propagation**: 级联更新标记 STALE + 查询时轻量验证，非即时全图遍历
5. **Layer Decoupling**: 上游工程 / 级联引擎 / Schema 图谱三层独立演进

---

## 二、架构总览

```
┌─────────────────────────────────────────────────────────────┐
│  Layer 3: Upstream Engineering (上游工程层)                   │
│  ─────────────────────────────────────────                  │
│  职责: 实体识别、意图分类、向量编码、事实提取提案                │
│  实现: 可替换 (spaCy NER + 规则 / LLM / 企业 ID 系统)          │
│  输出: FactProposal {subject_id, predicate, object, confidence}│
└──────────────────────┬──────────────────────────────────────┘
                       │ API: ingest_fact(FactProposal)
                       ▼
┌─────────────────────────────────────────────────────────────┐
│  Layer 2: SCS-MAGMA Cascade Engine (级联记忆引擎)             │
│  ─────────────────────────────────────────                  │
│  职责: 事实版本化存储、级联传播执行、时序查询裁决               │
│  基座: MAGMA 四图存储 (NetworkX/Neo4j) + 新增模块             │
│                                                             │
│  核心新增模块:                                                │
│  • SchemaDrivenCausalGraph (Schema 驱动因果图)               │
│  • VersionedFactStore (版本化事实存储)                      │
│  • LazyCascadeEngine (惰性级联传播引擎)                       │
│  • TemporalQueryResolver (时序查询裁决器)                     │
└──────────────────────┬──────────────────────────────────────┘
                       │ API: query_schema(), get_knowledge()
                       ▼
┌─────────────────────────────────────────────────────────────┐
│  Layer 1: Schema & Knowledge Graph (模式与知识图谱层)          │
│  ─────────────────────────────────────────                  │
│  职责: 实体类型定义、级联规则声明、外部知识库对接               │
│  实现: Neo4j / YAML 配置 / 关系型规则表                        │
│                                                             │
│  核心组件:                                                    │
│  • EntityTypeSchema (实体类型模式)                           │
│  • CascadeRuleRegistry (级联规则注册表)                        │
│  • ExternalKnowledgeAPI (外部知识库接口)                      │
└─────────────────────────────────────────────────────────────┘
```

---

## 三、MAGMA 基座能力复用

### 3.1 MAGMA 已有基础设施（直接复用）

| MAGMA 模块 | 文件路径 | SCS-MAGMA 复用方式 |
|-----------|---------|-------------------|
| **GraphDBInterface** | `memory/graph_db.py` | ✅ 直接复用，作为存储抽象层 |
| **NetworkXGraphDB** | `memory/graph_db.py` | ✅ 直接复用，开发/测试环境 |
| **因果图边类型** | `LinkType.CAUSAL` + `LEADS_TO/ENABLES/PREVENTS` | ✅ 直接复用，扩展 Schema 驱动注入 |
| **图遍历引擎** | `traverse()` + `find_causal_paths()` DFS | ✅ 直接复用，作为级联传播基础 |
| **时序链** | `get_temporal_chain()` + `PRECEDES/SUCCEEDS` | ✅ 直接复用，事实版本化索引 |
| **约束过滤** | `TraversalConstraints` | ✅ 直接复用，级联截断控制 |
| **四图存储** | Semantic/Temporal/Causal/Entity Graphs | ✅ 复用 Causal + Entity，Semantic/Temporal 降级为辅助 |

### 3.2 MAGMA 缺失能力（SCS-MAGMA 新增）

| 缺失能力 | MAGMA 现状 | SCS-MAGMA 改造 |
|---------|-----------|---------------|
| **因果边来源** | LLM 从文本提取（黑盒） | Schema 声明 + 统计验证（白盒） |
| **事实版本化** | 图节点属性直接覆盖 | Append-Only 事实时间线 |
| **级联传播状态机** | 无（查询时图遍历） | STALE / PENDING_CONFIRMATION / INVALIDATED |
| **惰性物化缓存** | 无（每次查询重算） | 事件驱动预计算 + 查询时轻量验证 |
| **上游解耦接口** | 内置 LLM 提取 | 接收外部 FactProposal |

---

## 四、核心模块详细设计

### 4.1 Module 1: SchemaDrivenCausalGraph (Schema 驱动因果图)

**基座**: MAGMA `CausalGraph` + `LinkType.CAUSAL`

**改造目标**: 因果边不再由 LLM 从文本提取，而是由 Schema 规则注入。

#### 4.1.1 数据结构

```python
# 新增: Schema 驱动的因果边
@dataclass
class SchemaCausalEdge(Link):
    """Schema 驱动的因果规则边"""
    rule_id: str                          # 规则标识符
    source_predicate: str                 # 源属性 (如 physical_location)
    target_predicate: str                 # 目标属性 (如 insurance_location)
    mechanism: CascadeMechanism           # 传播机制
    confidence_transfer: float            # 置信度传递系数 (0-1)
    requires_confirmation: bool         # 是否需要用户确认
    description: str                    # 规则描述 (可解释性)
    
    # 继承自 MAGMA Link
    link_type: LinkType = LinkType.CAUSAL
    properties: Dict[str, Any] = field(default_factory=dict)

class CascadeMechanism(Enum):
    DEFAULT_SAME = "default_same"         # 同值传递: A=X → B=X
    INVALIDATE = "invalidate"             # 旧值失效，新值未知
    DERIVE_FROM = "derive_from"           # 从外部知识库推导
    CUSTOM_FUNCTION = "custom_function"   # 自定义函数推导
```

#### 4.1.2 Schema 规则配置示例 (YAML)

```yaml
# schema/person_location.yaml
EntityType: Person
Predicates:
  physical_location:
    domain: GeoEntity
    cascade_affects:
      - predicate: insurance_location
        mechanism: default_same
        confidence_transfer: 0.85
        requires_confirmation: true
        description: "工作地变更通常伴随社保缴纳地变更"
        
      - predicate: tax_jurisdiction
        mechanism: default_same
        confidence_transfer: 0.90
        requires_confirmation: true
        description: "居住地决定纳税管辖地"
        
      - predicate: commute_duration
        mechanism: invalidate
        confidence_transfer: 0.0
        requires_confirmation: false
        description: "搬家后通勤时长必然变化，旧值失效"
        
      - predicate: commute_mode
        mechanism: invalidate
        confidence_transfer: 0.0
        requires_confirmation: false
        description: "搬家后通勤方式可能变化"

  employment_status:
    domain: EmploymentType
    cascade_affects:
      - predicate: insurance_location
        mechanism: derive_from
        confidence_transfer: 0.75
        requires_confirmation: true
        description: "在职状态影响社保缴纳地规则"
        external_lookup: "employment_insurance_policy"
```

#### 4.1.3 与 MAGMA 的集成

```python
# 文件: memory/schema_causal_graph.py

from .graph_db import NetworkXGraphDB, Link, LinkType, LinkSubType

class SchemaDrivenCausalGraph(NetworkXGraphDB):
    """
    扩展 MAGMA NetworkXGraphDB，支持 Schema 驱动的因果边注入。
    复用 MAGMA 的图存储、遍历、序列化能力。
    """
    
    def __init__(self, schema_registry: SchemaRegistry):
        super().__init__()
        self.schema = schema_registry
        self.rule_edges: Dict[str, SchemaCausalEdge] = {}
    
    def inject_schema_rules(self, entity_type: str, predicate: str):
        """
        从 Schema 注册表读取规则，注入因果图。
        替代 MAGMA 原有的 LLM 提取逻辑。
        """
        rules = self.schema.get_cascade_rules(entity_type, predicate)
        
        for rule in rules:
            # 创建 SchemaCausalEdge
            edge = SchemaCausalEdge(
                rule_id=rule.id,
                source_predicate=rule.source_predicate,
                target_predicate=rule.target_predicate,
                mechanism=rule.mechanism,
                confidence_transfer=rule.confidence_transfer,
                requires_confirmation=rule.requires_confirmation,
                description=rule.description,
                link_type=LinkType.CAUSAL,
                properties={
                    "sub_type": LinkSubType.LEADS_TO.value,
                    "confidence_score": rule.confidence_transfer,
                    "is_schema_rule": True,
                    "rule_id": rule.id
                }
            )
            
            # 存储到规则索引
            self.rule_edges[rule.id] = edge
            
            # 注意: 不立即创建图边。
            # Schema 边是"元规则"，在事实变化时动态实例化。
    
    def instantiate_cascade(self, 
                          subject_id: str,
                          changed_predicate: str,
                          new_value: Any) -> List[SchemaCausalEdge]:
        """
        当事实变化时，实例化相关的 Schema 规则为图遍历路径。
        返回需要传播的因果边列表。
        """
        # 1. 查找 subject_id 的实体类型
        entity_type = self.get_entity_type(subject_id)
        
        # 2. 从 Schema 获取该实体类型 + 变化属性的级联规则
        rules = self.schema.get_cascade_rules(entity_type, changed_predicate)
        
        # 3. 实例化为可遍历的图边
        instantiated = []
        for rule in rules:
            edge = self.rule_edges.get(rule.id)
            if edge:
                # 动态设置源/目标节点 ID
                edge.source_node_id = f"{subject_id}:{changed_predicate}"
                edge.target_node_id = f"{subject_id}:{rule.target_predicate}"
                instantiated.append(edge)
        
        return instantiated
```

---

### 4.2 Module 2: VersionedFactStore (版本化事实存储)

**基座**: MAGMA `EntityNode` + `EventNode`

**改造目标**: 图节点属性从覆盖式更新改为 Append-Only 事实时间线。

#### 4.2.1 数据结构

```python
# 新增: 版本化事实记录
@dataclass
class FactRecord:
    """不可变的事实记录"""
    fact_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    subject_id: str = ""                    # 实体标识符
    predicate: str = ""                     # 属性名
    object_value: Any = None                # 属性值
    object_type: str = "string"             # 值类型
    
    timestamp: datetime = field(default_factory=datetime.now)
    valid_from: datetime = field(default_factory=datetime.now)
    valid_until: Optional[datetime] = None  # null = 未失效
    
    source: str = ""                        # 来源记忆 ID
    provenance: ProvenanceType = ProvenanceType.OBSERVED
    confidence: float = 1.0
    
    previous_fact_id: Optional[str] = None   # 链式回溯
    replaced_by: Optional[str] = None      # 被哪个事实替代
    
    derivation_path: List[str] = field(default_factory=list)  # 级联推导路径
    status: FactStatus = FactStatus.ACTIVE

class ProvenanceType(Enum):
    OBSERVED = "observed"           # 用户直接陈述
    DERIVED = "derived"             # 系统级联推导
    IMPORTED = "imported"           # 外部系统导入
    CONFIRMED = "confirmed"         # 用户确认推导结果

class FactStatus(Enum):
    ACTIVE = "active"               # 当前有效
    STALE = "stale"                 # 上游事实变化，待重算
    PENDING_CONFIRMATION = "pending"  # 推导结果，待用户确认
    INVALIDATED = "invalidated"     # 被明确否定
    EXPIRED = "expired"             # 超过有效期
```

#### 4.2.2 与 MAGMA 的集成

```python
# 文件: memory/versioned_fact_store.py

from .graph_db import EntityNode, NetworkXGraphDB

class VersionedEntityNode(EntityNode):
    """
    扩展 MAGMA EntityNode，添加事实时间线。
    复用 MAGMA 的节点 ID、类型、属性存储。
    """
    
    def __init__(self, entity_id: str, entity_type: str):
        super().__init__(
            node_id=entity_id,
            node_type=NodeType.ENTITY,
            attributes={"entity_type": entity_type}
        )
        # 新增: 按 predicate 分组的事实时间线
        self.fact_timelines: Dict[str, List[FactRecord]] = defaultdict(list)
    
    def append_fact(self, fact: FactRecord):
        """
        Append-Only 写入事实。
        不覆盖旧事实，只追加新版本 + 标记旧版本失效。
        """
        predicate = fact.predicate
        timeline = self.fact_timelines[predicate]
        
        # 1. 标记旧事实失效（如果有）
        if timeline:
            latest = timeline[-1]
            if latest.status == FactStatus.ACTIVE:
                latest.valid_until = fact.timestamp
                latest.replaced_by = fact.fact_id
                latest.status = FactStatus.STALE if fact.provenance == ProvenanceType.DERIVED else FactStatus.EXPIRED
                fact.previous_fact_id = latest.fact_id
        
        # 2. 追加新事实
        timeline.append(fact)
        
        # 3. 更新 MAGMA 父类的 attributes（兼容原有查询）
        # 但只更新"当前活跃值"，保留历史在 fact_timelines
        self.attributes[f"{predicate}_current"] = {
            "value": fact.object_value,
            "fact_id": fact.fact_id,
            "confidence": fact.confidence,
            "status": fact.status.value
        }
    
    def resolve_at_time(self, predicate: str, query_time: datetime) -> Optional[FactRecord]:
        """
        时序裁决: 查询 query_time 时刻的最新有效事实。
        这是核心查询算法。
        """
        timeline = self.fact_timelines.get(predicate, [])
        if not timeline:
            return None
        
        # 二分查找: 找到 valid_from <= query_time < valid_until 的事实
        # 或 valid_from 最大且 <= query_time 的事实
        candidates = [
            f for f in timeline
            if f.valid_from <= query_time
            and (f.valid_until is None or f.valid_until > query_time)
            and f.status in [FactStatus.ACTIVE, FactStatus.STALE, FactStatus.PENDING_CONFIRMATION]
        ]
        
        if not candidates:
            # 回退: 取 query_time 之前最新的事实（即使已失效）
            candidates = [f for f in timeline if f.valid_from <= query_time]
        
        return max(candidates, key=lambda f: f.valid_from) if candidates else None
```

---

### 4.3 Module 3: LazyCascadeEngine (惰性级联传播引擎)

**基座**: MAGMA `traverse()` + `find_causal_paths()`

**改造目标**: 从"查询时全图遍历"改为"事件驱动预计算 + 查询时轻量验证"。

#### 4.3.1 核心算法

```python
# 文件: memory/lazy_cascade_engine.py

from .graph_db import NetworkXGraphDB, TraversalConstraints
from .schema_causal_graph import SchemaDrivenCausalGraph
from .versioned_fact_store import VersionedFactStore, FactRecord, FactStatus

class LazyCascadeEngine:
    """
    惰性级联传播引擎。
    
    核心设计:
    1. 事实变化时: 标记受影响事实为 STALE，触发后台预计算
    2. 查询时: 检查 STALE 事实的物化缓存，轻量验证后返回
    3. 未命中缓存: 回退到 MAGMA 图遍历（保证正确性下限）
    """
    
    def __init__(self,
                 causal_graph: SchemaDrivenCausalGraph,
                 fact_store: VersionedFactStore,
                 max_propagation_depth: int = 3,
                 min_confidence_threshold: float = 0.3):
        self.cg = causal_graph
        self.fs = fact_store
        self.max_depth = max_propagation_depth
        self.min_conf = min_confidence_threshold
        
        # 物化缓存: (subject_id, predicate) -> MaterializedFact
        self.materialized_cache: Dict[Tuple[str, str], MaterializedFact] = {}
        
        # 待处理队列: 后台异步预计算
        self.pending_queue: deque = deque()
    
    def on_fact_change(self, fact: FactRecord):
        """
        事实变化事件处理器。
        均摊复杂度 O(1): 只标记 STALE，不立即传播。
        """
        subject_id = fact.subject_id
        predicate = fact.predicate
        
        # 1. 从 Schema 获取级联规则
        cascade_edges = self.cg.instantiate_cascade(
            subject_id, predicate, fact.object_value
        )
        
        # 2. 对每个受影响属性，标记 STALE
        for edge in cascade_edges:
            target_predicate = edge.target_predicate
            
            # 读取目标属性的当前事实
            target_facts = self.fs.get_timeline(subject_id, target_predicate)
            if target_facts:
                latest = target_facts[-1]
                if latest.status == FactStatus.ACTIVE:
                    # 标记为 STALE，但不立即重算
                    latest.status = FactStatus.STALE
                    latest.metadata["stale_trigger"] = fact.fact_id
                    latest.metadata["stale_time"] = datetime.now()
            
            # 3. 加入后台预计算队列
            self.pending_queue.append({
                "subject_id": subject_id,
                "target_predicate": target_predicate,
                "trigger_fact": fact,
                "rule_edge": edge,
                "priority": fact.confidence * edge.confidence_transfer
            })
        
        # 4. 触发后台预计算（异步，不阻塞）
        # 实际实现: asyncio.create_task 或线程池
        self._schedule_background_compute()
    
    def _compute_derived_fact(self, task: Dict) -> Optional[FactRecord]:
        """
        后台预计算推导事实。
        """
        subject_id = task["subject_id"]
        target_predicate = task["target_predicate"]
        trigger = task["trigger_fact"]
        edge = task["rule_edge"]
        
        # 根据 mechanism 计算推导值
        if edge.mechanism == CascadeMechanism.DEFAULT_SAME:
            derived_value = trigger.object_value
            confidence = trigger.confidence * edge.confidence_transfer
            
        elif edge.mechanism == CascadeMechanism.INVALIDATE:
            derived_value = None  # UNKNOWN
            confidence = 0.0
            
        elif edge.mechanism == CascadeMechanism.DERIVE_FROM:
            # 调用外部知识库
            derived_value = self._external_lookup(subject_id, target_predicate, trigger)
            confidence = trigger.confidence * edge.confidence_transfer * 0.8
            
        else:
            return None
        
        # 创建推导事实
        derived = FactRecord(
            subject_id=subject_id,
            predicate=target_predicate,
            object_value=derived_value,
            provenance=ProvenanceType.DERIVED,
            confidence=confidence,
            derivation_path=[trigger.fact_id, edge.rule_id],
            status=FactStatus.PENDING_CONFIRMATION if edge.requires_confirmation else FactStatus.ACTIVE
        )
        
        # 写入物化缓存
        self.materialized_cache[(subject_id, target_predicate)] = MaterializedFact(
            fact=derived,
            computed_at=datetime.now(),
            valid_until=None,
            derivation_path=[trigger.fact_id, edge.rule_id]
        )
        
        return derived
    
    def query(self, subject_id: str, predicate: str, query_time: datetime) -> QueryResult:
        """
        查询接口。
        核心路径: 读取物化缓存 -> 轻量验证 -> 返回
        回退路径: MAGMA 图遍历
        """
        # 1. 检查物化缓存
        cache_key = (subject_id, predicate)
        cached = self.materialized_cache.get(cache_key)
        
        if cached and cached.is_valid(query_time):
            # 2. 轻量验证: 推导路径是否仍有效
            if self._validate_derivation_path(cached.derivation_path, query_time):
                return QueryResult(
                    value=cached.fact.object_value,
                    confidence=cached.fact.confidence,
                    status=cached.fact.status,
                    source="materialized_cache",
                    derivation_path=cached.derivation_path
                )
        
        # 3. 回退: 时序事实存储直接查询
        fact = self.fs.resolve_at_time(subject_id, predicate, query_time)
        if fact:
            return QueryResult(
                value=fact.object_value,
                confidence=fact.confidence,
                status=fact.status,
                source="fact_timeline",
                derivation_path=fact.derivation_path
            )
        
        # 4. 最终回退: MAGMA 图遍历（原有能力）
        return self._fallback_graph_traversal(subject_id, predicate)
    
    def _validate_derivation_path(self, path: List[str], query_time: datetime) -> bool:
        """
        轻量验证: 检查推导路径上的所有源事实是否仍有效。
        复杂度 O(path_length), 通常 < 5。
        """
        for fact_id in path:
            if fact_id.startswith("rule_"):
                continue  # Schema 规则永不过期
            fact = self.fs.get_fact_by_id(fact_id)
            if not fact or fact.status == FactStatus.INVALIDATED:
                return False
            if fact.valid_until and fact.valid_until <= query_time:
                return False
        return True
```

---

### 4.4 Module 4: TemporalQueryResolver (时序查询裁决器)

**职责**: 处理复杂查询场景，如"用户去年住哪？"、"如果我没搬家，社保在哪？"

```python
# 文件: memory/temporal_query_resolver.py

class TemporalQueryResolver:
    """
    时序查询裁决器。
    处理时间旅行查询、反事实查询、置信度裁决。
    """
    
    def __init__(self, fact_store: VersionedFactStore, cascade_engine: LazyCascadeEngine):
        self.fs = fact_store
        self.ce = cascade_engine
    
    def resolve(self, 
              subject_id: str,
              predicate: str,
              query_time: datetime,
              query_type: QueryType = QueryType.CURRENT) -> QueryResult:
        """
        统一查询入口。
        """
        if query_type == QueryType.CURRENT:
            return self._resolve_current(subject_id, predicate, query_time)
        elif query_type == QueryType.HISTORICAL:
            return self._resolve_historical(subject_id, predicate, query_time)
        elif query_type == QueryType.COUNTERFACTUAL:
            return self._resolve_counterfactual(subject_id, predicate, query_time)
        else:
            raise ValueError(f"Unknown query type: {query_type}")
    
    def _resolve_current(self, subject_id, predicate, query_time):
        """
        当前状态查询: 取 query_time 时刻最新有效事实。
        """
        # 优先查物化缓存（级联推导值）
        result = self.ce.query(subject_id, predicate, query_time)
        
        # 如果推导值是 PENDING_CONFIRMATION 且置信度低，提示不确定性
        if result.status == FactStatus.PENDING_CONFIRMATION and result.confidence < 0.5:
            result.certainty = "INFERRED_UNCONFIRMED"
            result.suggestion = "此信息为系统推断，建议确认"
        
        return result
    
    def _resolve_historical(self, subject_id, predicate, query_time):
        """
        历史状态查询: 时间旅行。
        例: "我去年住哪？" -> query_time = 2023-06-01
        """
        # 直接查事实时间线，取 query_time 时刻的最新事实
        fact = self.fs.resolve_at_time(subject_id, predicate, query_time)
        return QueryResult(
            value=fact.object_value if fact else None,
            confidence=fact.confidence if fact else 0.0,
            status=fact.status if fact else FactStatus.EXPIRED,
            source="historical_timeline"
        )
    
    def _resolve_counterfactual(self, subject_id, predicate, query_time):
        """
        反事实查询: "如果我没搬家，社保在哪？"
        注: SCS-MAGMA 对反事实支持有限，这是架构性短板。
        """
        # 简化实现: 取搬家前的事实
        # 完整实现需要 CounterfactualWorld 快照（见 SCS v2 设计）
        current_location = self.fs.resolve_at_time(subject_id, "physical_location", query_time)
        
        if current_location:
            # 找到上一次 location 变化前的事实
            previous = self.fs.get_previous_fact(current_location)
            if previous:
                # 模拟级联: 如果 location 仍是旧值
                return QueryResult(
                    value=previous.object_value,  # 旧城市
                    confidence=previous.confidence * 0.6,  # 降低置信
                    status=FactStatus.COUNTERFACTUAL,
                    source="counterfactual_simulation",
                    note="此为假设情景模拟，非实际状态"
                )
        
        return QueryResult(value=None, confidence=0.0, status=FactStatus.UNKNOWN)
```

---

## 五、与 MAGMA 的集成接口

### 5.1 上游适配层 (Upstream Adapter)

```python
# 文件: adapters/upstream_adapter.py

class SCSMAGMAAdapter:
    """
    让 MAGMA 接收 Identifier-First 的上游输入。
    将上游的 FactProposal 转换为 MAGMA 内部数据结构。
    """
    
    def __init__(self,
                 magma_engine: MAGMAMemoryEngine,  # MAGMA 原有引擎
                 cascade_engine: LazyCascadeEngine,
                 fact_store: VersionedFactStore):
        self.magma = magma_engine
        self.ce = cascade_engine
        self.fs = fact_store
    
    def ingest(self, proposal: FactProposal) -> IngestResult:
        """
        上游事实提案入口。
        """
        # 1. 创建/获取 MAGMA 实体节点
        entity_node = self.magma.entity_graph.get_or_create(proposal.subject_id)
        
        # 2. 包装为 VersionedEntityNode（如果不已是）
        if not isinstance(entity_node, VersionedEntityNode):
            entity_node = VersionedEntityNode(
                entity_id=proposal.subject_id,
                entity_type=proposal.subject_type
            )
            self.magma.entity_graph.add_node(entity_node)
        
        # 3. 创建事实记录
        fact = FactRecord(
            subject_id=proposal.subject_id,
            predicate=proposal.predicate,
            object_value=proposal.object.value,
            object_type=proposal.object.type,
            confidence=proposal.confidence,
            source=proposal.source.memory_id,
            provenance=ProvenanceType.OBSERVED
        )
        
        # 4. 写入版本化存储
        entity_node.append_fact(fact)
        
        # 5. 触发级联传播
        self.ce.on_fact_change(fact)
        
        return IngestResult(
            fact_id=fact.fact_id,
            cascaded_predicates=self.ce.get_pending_cascades(fact.fact_id)
        )
    
    def query(self, 
            subject_id: str,
            predicates: List[str],
            query_time: Optional[datetime] = None) -> QueryResultSet:
        """
        查询入口。
        组装当前活跃事实集，供上游 Agent 使用。
        """
        if query_time is None:
            query_time = datetime.now()
        
        results = {}
        for predicate in predicates:
            result = self.ce.query(subject_id, predicate, query_time)
            results[predicate] = result
        
        return QueryResultSet(
            subject_id=subject_id,
            query_time=query_time,
            facts=results,
            active_facts={
                p: r for p, r in results.items()
                if r.status in [FactStatus.ACTIVE, FactStatus.PENDING_CONFIRMATION]
            }
        )
```

---

## 六、MEME 评测集成方案

### 6.1 复用 MAGMA 评测基础设施

| MAGMA 已有 | SCS-MAGMA 复用 |
|-----------|---------------|
| `test_fixed_memory.py` | 修改注入逻辑，用 SCS-MAGMA 替换原有记忆构建 |
| `longmemeval_evaluator.py` | 复用评估指标计算 |
| `llm_judge.py` | 复用 LLM 评判 |
| `load_dataset.py` | 复用数据集加载 |

### 6.2 MEME 适配层

```python
# 文件: eval/meme_adapter.py

class MEMEAdapter:
    """
    将 MEME 数据集 episode 转换为 SCS-MAGMA 的 FactProposal。
    """
    
    def adapt_episode(self, episode: MEMEEpisode) -> List[FactProposal]:
        """
        MEME episode 包含多个事实陈述。
        提取为结构化提案，注入 SCS-MAGMA。
        """
        proposals = []
        
        for fact_data in episode.facts:
            # MEME 数据集已标注实体和属性
            proposal = FactProposal(
                subject_id=fact_data.entity_id,
                subject_type=fact_data.entity_type,
                predicate=fact_data.predicate,
                object=TypedValue(
                    type=fact_data.value_type,
                    value=fact_data.value
                ),
                confidence=1.0,  # MEME 数据集视为 ground truth
                source=SourceRef(
                    memory_id=episode.id,
                    session_id=episode.session_id,
                    timestamp=episode.timestamp
                ),
                intent="FACT"
            )
            proposals.append(proposal)
        
        return proposals
    
    def evaluate_cascade(self, 
                        episode_id: str,
                        expected_answer: str) -> bool:
        """
        评测 Cascade 任务。
        注入 episode 后，查询受影响属性，对比预期答案。
        """
        # 1. 注入 episode
        proposals = self.adapt_episode(episode)
        for p in proposals:
            self.adapter.ingest(p)
        
        # 2. 等待级联传播完成（或查询时触发）
        # ...
        
        # 3. 查询目标属性
        result = self.adapter.query(
            subject_id=episode.target_entity,
            predicates=[episode.target_predicate],
            query_time=episode.query_time
        )
        
        # 4. 对比答案
        return self._match_answer(
            result.facts[episode.target_predicate].value,
            expected_answer
        )
```

---

## 七、开发路线图

### Phase 0: 基线复现 (1-2 周)

| 任务 | 输出 | 验证标准 |
|------|------|---------|
| 跑通原生 MAGMA 在 MEME 上的评测 | 复现 29% Cascade | 与论文一致 |
| 分析 MAGMA 在 Cascade 上的失败 case | 失败模式报告 | 定位具体 episode |
| 审计 MAGMA 因果图构建逻辑 | `memory_builder.py` 分析 | 确认 LLM 提取的噪声来源 |

### Phase 1: 核心改造 (2-3 周)

| 任务 | 改造点 | 预期效果 |
|------|--------|---------|
| 实现 SchemaDrivenCausalGraph | `memory/schema_causal_graph.py` | 因果边来源从 LLM → Schema |
| 实现 VersionedFactStore | `memory/versioned_fact_store.py` | 覆盖式 → Append-Only |
| 实现 LazyCascadeEngine | `memory/lazy_cascade_engine.py` | 查询时遍历 → 事件驱动预计算 |
| 集成上游 Adapter | `adapters/upstream_adapter.py` | 接收外部 FactProposal |

### Phase 2: 评测验证 (1-2 周)

| 任务 | 输出 | 目标 |
|------|------|------|
| SCS-MAGMA 跑 MEME 评测 | Cascade 准确率 | **45-55%** |
| 对比原生 MAGMA | 提升报告 | +15-25% |
| 分析剩余失败 case | 短板报告 | 定位 Schema 覆盖不足 |

### Phase 3: 生产化 (持续)

| 任务 | 说明 |
|------|------|
| Schema 配置工具 | YAML 编辑器 + 规则验证 |
| 外部知识库对接 | 城市社保政策 API |
| 监控与审计 | 推导链可视化、置信度告警 |
| 性能优化 | 物化缓存持久化、分布式部署 |

---

## 八、预期效果与竞争力

### 8.1 MEME 预期表现

| 任务 | MAGMA 基线 | SCS-MAGMA 预期 | 提升来源 |
|------|-----------|---------------|---------|
| Exact Recall | ~90% | ~90% | 无变化 |
| Aggregation | ~75% | ~75% | 无变化 |
| Tracking | ~65% | ~80% | 版本化时序索引 |
| Deletion | ~47% | ~60% | 显式失效 + 级联重推导 |
| **Cascade** | **~29%** | **~45-55%** | **Schema 驱动传播 + 惰性物化** |
| Absence | - | ~15-25% | Schema 不擅长，提升有限 |

### 8.2 与开源方案竞争力对比

| 方案 | MEME Cascade | 成本 | 可解释性 | 企业定制 | 推荐场景 |
|------|-------------|------|---------|---------|---------|
| FluxMem | 41% | 高 | 低 | 难 | 研究刷分 |
| H-MEM | 35% | 中 | 中 | 中 | 等开源后评估 |
| MAGMA | 29% | 中 | 中 | 中 | 基线复现 |
| **SCS-MAGMA** | **45-55%** | **中** | **高** | **高** | **企业级级联基础设施** |
| Mem0 | 3% | 低 | 低 | 低 | 快速集成 |

---

## 九、风险与限制

### 9.1 已知短板

| 短板 | 原因 | 缓解方案 |
|------|------|---------|
| **Absence（否定推理）** | Schema 驱动不擅长反事实 | 限制在数值/枚举属性，复杂反事实需人工规则 |
| **Schema 覆盖不全** | 人工配置有遗漏 | 统计学习辅助发现候选规则，人工审核后入库 |
| **冷启动自动化** | 新领域需新建 Schema | 提供通用 Schema 模板（人/地点/组织/订单） |
| **开放域泛化** | 对新实体类型无规则 | 降级为纯 MAGMA 模式（LLM 提取 + 图遍历） |

### 9.2 不适用场景

- ❌ 全自动发现科学定律（需要因果发现算法，非 Schema 驱动）
- ❌ 处理高度不确定的模糊关系（如"可能相关"）
- ❌ 实时情感/意图理解（这是上游工程层的事）

---

## 十、附录

### A. 文件结构

```
06_SCS-MAGMA/
├── memory/                          # 核心记忆模块（基于 MAGMA 扩展）
│   ├── graph_db.py                  # ✅ MAGMA 原有（复用）
│   ├── vector_db.py                 # ✅ MAGMA 原有（降级为辅助）
│   ├── query_engine.py              # ✅ MAGMA 原有（复用）
│   ├── memory_builder.py            # ✅ MAGMA 原有（改造为接收外部提案）
│   ├── schema_causal_graph.py       # 🆕 新增: Schema 驱动因果图
│   ├── versioned_fact_store.py      # 🆕 新增: 版本化事实存储
│   ├── lazy_cascade_engine.py       # 🆕 新增: 惰性级联传播引擎
│   ├── temporal_query_resolver.py   # 🆕 新增: 时序查询裁决器
│   └── __init__.py
│
├── adapters/                        # 适配层
│   ├── upstream_adapter.py          # 🆕 上游工程层适配
│   └── meme_adapter.py              # 🆕 MEME 评测适配
│
├── schema/                            # Schema 配置
│   ├── person_location.yaml         # 人-地点级联规则
│   ├── customer_order.yaml          # 客户-订单级联规则
│   └── _registry.py                 # Schema 注册表加载
│
├── eval/                              # 评测
│   ├── meme_evaluator.py            # 🆕 MEME 评测集成
│   └── compare_with_magma.py        # 🆕 与原生 MAGMA 对比
│
├── utils/                             # 工具（MAGMA 原有）
│   ├── memory_layer.py
│   └── load_dataset.py
│
├── tests/                             # 测试
│   ├── test_schema_cascade.py       # 🆕 Schema 级联测试
│   ├── test_versioned_store.py      # 🆕 版本化存储测试
│   └── test_lazy_propagation.py     # 🆕 惰性传播测试
│
├── main.py                            # ✅ MAGMA 原有（扩展入口）
├── requirements.txt                 # ✅ MAGMA 原有
├── setup.sh                           # ✅ MAGMA 原有
└── README_SCS.md                      # 🆕 SCS-MAGMA 说明文档
```

### B. 依赖关系

| 依赖 | 版本 | 来源 | 用途 |
|------|------|------|------|
| networkx | >=3.0 | MAGMA 原有 | 图存储与遍历 |
| numpy | >=1.24.0 | MAGMA 原有 | 数值计算 |
| scipy | >=1.10.0 | MAGMA 原有 | 稀疏矩阵 |
| scikit-learn | >=1.3.0 | MAGMA 原有 | 统计工具 |
| faiss-cpu | >=1.7.4 | MAGMA 原有 | 向量检索（降级为辅助） |
| sentence-transformers | >=2.2.0 | MAGMA 原有 | 文本编码（上游可选） |
| openai | >=1.0.0 | MAGMA 原有 | LLM 调用（上游可选） |
| pyyaml | >=6.0 | 🆕 新增 | Schema 配置解析 |
| pydantic | >=2.0 | 🆕 新增 | 数据结构验证 |

### C. 参考文献

1. Jiang et al. (2026). MAGMA: A Multi-Graph based Agentic Memory Architecture. ACL 2026 Main. arXiv:2601.03236
2. Jung et al. (2026). MEME: Multi-entity & Evolving Memory Evaluation. arXiv:2605.12477
3. SCS v4 设计文档. `04_对比分析/基于开源扩展_SCS_v4_方案.md`

---

*本文档为 v0.1.0-draft，随开发进展持续更新。*
