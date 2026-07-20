"""
SCS-MAGMA Lazy Cascade Engine

The core propagation engine that implements event-driven pre-computation
with query-time lightweight validation.

Key design:
1. On fact change: Mark affected predicates as STALE, queue for background compute
2. Background: Pre-compute derived facts and store in materialized cache
3. On query: Read from cache + validate derivation path, or recompute if invalid
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime
from collections import deque
from enum import Enum

from schema import SchemaRegistry, CascadeMechanism
from memory.schema_causal_graph import SchemaDrivenCausalGraph, InstantiatedCausalEdge
from memory.versioned_fact_store import (
    VersionedFactStore, FactRecord, FactStatus, ProvenanceType, TimelineQueryResult
)


class QueryCertainty(Enum):
    """Certainty level of a query result."""
    DIRECT = "direct"                           # Directly observed fact
    DERIVED_CONFIRMED = "derived_confirmed"     # Derived and confirmed
    DERIVED_UNCONFIRMED = "derived_unconfirmed" # Derived, pending confirmation
    INFERRED = "inferred"                       # Statistical inference
    UNKNOWN = "unknown"                         # No data available
    STALE = "stale"                             # Data may be outdated


@dataclass
class MaterializedFact:
    """Pre-computed derived fact stored in cache."""
    fact: FactRecord
    computed_at: datetime
    valid_until: Optional[datetime]
    derivation_path: List[str]                  # [trigger_fact_id, rule_id, ...]
    access_count: int = 0                       # For cache eviction
    
    def is_valid(self, query_time: datetime) -> bool:
        if self.valid_until and self.valid_until <= query_time:
            return False
        return True


@dataclass
class QueryResult:
    """Result of a cascade query."""
    value: Any
    confidence: float
    status: FactStatus
    certainty: QueryCertainty
    source: str                                  # "materialized_cache" | "fact_timeline" | "fallback"
    derivation_path: List[str] = field(default_factory=list)
    note: str = ""
    suggestion: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "value": self.value,
            "confidence": self.confidence,
            "status": self.status.value if isinstance(self.status, FactStatus) else self.status,
            "certainty": self.certainty.value if isinstance(self.certainty, QueryCertainty) else self.certainty,
            "source": self.source,
            "derivation_path": self.derivation_path,
            "note": self.note,
            "suggestion": self.suggestion
        }


@dataclass
class CascadeTask:
    """Background task for computing derived facts."""
    subject_id: str
    target_predicate: str
    trigger_fact: FactRecord
    rule_edge: InstantiatedCausalEdge
    priority: float                             # Higher = more important
    queued_at: datetime = field(default_factory=datetime.now)


class LazyCascadeEngine:
    """
    Lazy cascade propagation engine.
    
    Implements the core SCS-MAGMA propagation algorithm:
    - Event-driven marking (O(1) per fact change)
    - Background pre-computation (async)
    - Query-time validation (O(path_length))
    """
    
    def __init__(self,
                 causal_graph: SchemaDrivenCausalGraph,
                 fact_store: VersionedFactStore,
                 max_propagation_depth: int = 3,
                 min_confidence_threshold: float = 0.3,
                 enable_background_compute: bool = True):
        self.cg = causal_graph
        self.fs = fact_store
        self.max_depth = max_propagation_depth
        self.min_conf = min_confidence_threshold
        self.enable_background = enable_background_compute
        
        # Materialized cache: (subject_id, predicate) -> MaterializedFact
        self._cache: Dict[Tuple[str, str], MaterializedFact] = {}
        
        # Pending queue for background computation
        self._pending_queue: deque = deque()
        
        # Statistics
        self._stats = {
            "cache_hits": 0,
            "cache_misses": 0,
            "background_computes": 0,
            "stale_markings": 0,
            "validation_failures": 0
        }
    
    def on_fact_change(self, fact: FactRecord) -> List[str]:
        """
        Handle a fact change event.
        
        This is the main entry point for cascade propagation.
        Called when a new fact is appended to the store.
        
        Returns list of affected predicates.
        """
        subject_id = fact.subject_id
        predicate = fact.predicate
        
        # 1. Get entity type (from fact metadata or lookup)
        entity_type = fact.metadata.get("entity_type", "Person")  # Default fallback
        
        # 2. Instantiate cascade edges from schema
        edges = self.cg.instantiate_cascade(
            subject_id=subject_id,
            entity_type=entity_type,
            changed_predicate=predicate,
            trigger_fact_id=fact.fact_id
        )
        
        affected_predicates = []
        
        # 3. For each affected predicate, mark as STALE and queue for computation
        for edge in edges:
            target_predicate = edge.target_predicate
            affected_predicates.append(target_predicate)
            
            # Mark existing fact as STALE
            marked = self.fs.mark_predicate_stale(subject_id, target_predicate, fact.fact_id)
            if marked:
                self._stats["stale_markings"] += 1
            
            # Invalidate cache entry if exists
            cache_key = (subject_id, target_predicate)
            if cache_key in self._cache:
                del self._cache[cache_key]
            
            # Queue background computation
            task = CascadeTask(
                subject_id=subject_id,
                target_predicate=target_predicate,
                trigger_fact=fact,
                rule_edge=edge,
                priority=fact.confidence * edge.confidence_transfer
            )
            self._pending_queue.append(task)
            
            # If background compute disabled, compute immediately
            if not self.enable_background:
                self._compute_task(task)
        
        # 4. Trigger background processing if enabled
        if self.enable_background and self._pending_queue:
            self._process_background_queue()
        
        return affected_predicates
    
    def _compute_task(self, task: CascadeTask) -> Optional[FactRecord]:
        """
        Compute a derived fact for a cascade task.
        
        This is the core derivation logic.
        """
        subject_id = task.subject_id
        target_predicate = task.target_predicate
        trigger = task.trigger_fact
        edge = task.rule_edge
        
        # Apply mechanism
        if edge.mechanism == CascadeMechanism.DEFAULT_SAME:
            # Propagate same value
            derived_value = trigger.object_value
            confidence = trigger.confidence * edge.confidence_transfer
            status = FactStatus.PENDING_CONFIRMATION if edge.requires_confirmation else FactStatus.ACTIVE
            
        elif edge.mechanism == CascadeMechanism.INVALIDATE:
            # Old value is invalid, new value unknown
            derived_value = None
            confidence = 0.0
            status = FactStatus.UNKNOWN
            
        elif edge.mechanism == CascadeMechanism.DERIVE_FROM:
            # Lookup from external knowledge base
            derived_value = self._external_lookup(subject_id, target_predicate, trigger, edge)
            confidence = trigger.confidence * edge.confidence_transfer * 0.8 if derived_value is not None else 0.0
            status = FactStatus.PENDING_CONFIRMATION if edge.requires_confirmation else FactStatus.ACTIVE
            
        elif edge.mechanism == CascadeMechanism.CUSTOM_FUNCTION:
            # Call custom function
            derived_value = self._custom_function(edge.custom_function, subject_id, target_predicate, trigger)
            confidence = trigger.confidence * edge.confidence_transfer * 0.7 if derived_value is not None else 0.0
            status = FactStatus.PENDING_CONFIRMATION
            
        else:
            return None
        
        # Create derived fact
        derived = FactRecord(
            subject_id=subject_id,
            predicate=target_predicate,
            object_value=derived_value,
            object_type=trigger.object_type,  # Inherit type from trigger
            confidence=confidence,
            provenance=ProvenanceType.DERIVED,
            derivation_path=[trigger.fact_id, edge.rule_id],
            status=status,
            metadata={
                "derived_from": trigger.fact_id,
                "rule_id": edge.rule_id,
                "mechanism": edge.mechanism.value,
                "requires_confirmation": edge.requires_confirmation
            }
        )
        
        # Store in fact store
        self.fs.append_fact(derived)
        
        # Store in materialized cache
        cache_key = (subject_id, target_predicate)
        self._cache[cache_key] = MaterializedFact(
            fact=derived,
            computed_at=datetime.now(),
            valid_until=None,
            derivation_path=[trigger.fact_id, edge.rule_id]
        )
        
        self._stats["background_computes"] += 1
        
        return derived
    
    def _external_lookup(self, 
                        subject_id: str, 
                        target_predicate: str,
                        trigger: FactRecord,
                        edge: InstantiatedCausalEdge) -> Any:
        """
        Lookup derived value from external knowledge base.
        
        Placeholder - in production, this would query:
        - City insurance policy tables
        - Tax jurisdiction rules
        - Employment policy databases
        """
        # Placeholder implementation
        # In production, this would query external KB based on edge.external_lookup
        if edge.rule_id.endswith("insurance_location") and trigger.object_value:
            # Simple default: same city
            return trigger.object_value
        return None
    
    def _custom_function(self, 
                        function_name: Optional[str],
                        subject_id: str,
                        target_predicate: str,
                        trigger: FactRecord) -> Any:
        """
        Call a custom derivation function.
        
        Placeholder - in production, this would dispatch to registered functions.
        """
        # Placeholder
        return None
    
    def _process_background_queue(self, max_tasks: int = 10):
        """
        Process pending background computation tasks.
        
        In production, this would run in a separate thread/async task.
        """
        processed = 0
        while self._pending_queue and processed < max_tasks:
            task = self._pending_queue.popleft()
            self._compute_task(task)
            processed += 1
    
    def query(self, 
             subject_id: str, 
             predicate: str, 
             query_time: Optional[datetime] = None) -> QueryResult:
        """
        Query the current value of a predicate.
        
        Core query path:
        1. Check materialized cache (fast path)
        2. Validate derivation path
        3. Fallback to fact timeline
        4. Final fallback: return unknown
        """
        if query_time is None:
            query_time = datetime.now()
        
        cache_key = (subject_id, predicate)
        
        # 1. Check materialized cache
        cached = self._cache.get(cache_key)
        if cached and cached.is_valid(query_time):
            self._stats["cache_hits"] += 1
            
            # 2. Validate derivation path
            if self._validate_derivation_path(cached.derivation_path, query_time):
                # Path valid, return cached result
                certainty = self._determine_certainty(cached.fact)
                return QueryResult(
                    value=cached.fact.object_value,
                    confidence=cached.fact.confidence,
                    status=cached.fact.status,
                    certainty=certainty,
                    source="materialized_cache",
                    derivation_path=cached.derivation_path,
                    note="Derived from cascade rules"
                )
            else:
                # Validation failed, remove from cache
                self._stats["validation_failures"] += 1
                del self._cache[cache_key]
        else:
            self._stats["cache_misses"] += 1
        
        # 3. Fallback: query fact timeline
        timeline_result = self.fs.resolve_at_time(subject_id, predicate, query_time)
        
        if timeline_result.found and timeline_result.fact:
            fact = timeline_result.fact
            certainty = self._determine_certainty(fact)
            
            # Check if this is a STALE fact that needs recompute
            if fact.status == FactStatus.STALE:
                # Try to recompute on-demand
                self._try_recompute(subject_id, predicate, fact)
            
            return QueryResult(
                value=fact.object_value,
                confidence=fact.confidence,
                status=fact.status,
                certainty=certainty,
                source="fact_timeline",
                derivation_path=fact.derivation_path,
                note=timeline_result.note
            )
        
        # 4. No data available
        return QueryResult(
            value=None,
            confidence=0.0,
            status=FactStatus.UNKNOWN,
            certainty=QueryCertainty.UNKNOWN,
            source="none",
            note="No facts available for this predicate"
        )
    
    def _validate_derivation_path(self, 
                                 path: List[str], 
                                 query_time: datetime) -> bool:
        """
        Validate that a derivation path is still valid.
        
        Checks that all source facts in the path are still valid.
        O(path_length), typically < 5.
        """
        for item in path:
            # Skip rule IDs (they don't change)
            if item.startswith("rule_") or "." in item:
                continue
            
            # It's a fact ID, check if still valid
            fact = self.fs.get_fact_by_id(item)
            if not fact:
                return False
            if fact.status == FactStatus.INVALIDATED:
                return False
            if fact.valid_until and fact.valid_until <= query_time:
                return False
        
        return True
    
    def _determine_certainty(self, fact: FactRecord) -> QueryCertainty:
        """Determine the certainty level of a fact."""
        if fact.status == FactStatus.UNKNOWN:
            return QueryCertainty.UNKNOWN
        elif fact.provenance == ProvenanceType.OBSERVED:
            return QueryCertainty.DIRECT
        elif fact.provenance == ProvenanceType.DERIVED:
            if fact.status == FactStatus.ACTIVE:
                return QueryCertainty.DERIVED_CONFIRMED
            elif fact.status == FactStatus.PENDING_CONFIRMATION:
                return QueryCertainty.DERIVED_UNCONFIRMED
            else:
                return QueryCertainty.INFERRED
        elif fact.status == FactStatus.STALE:
            return QueryCertainty.STALE
        else:
            return QueryCertainty.INFERRED
    
    def _try_recompute(self, subject_id: str, predicate: str, stale_fact: FactRecord):
        """
        Try to recompute a stale fact on-demand.
        
        Called when a STALE fact is queried and no cache hit.
        """
        # Find the trigger fact
        if stale_fact.metadata.get("stale_trigger"):
            trigger_id = stale_fact.metadata["stale_trigger"]
            trigger_fact = self.fs.get_fact_by_id(trigger_id)
            
            if trigger_fact:
                # Find matching rule edge
                edges = self.cg.get_instantiated_edges(subject_id, trigger_fact.predicate)
                for edge in edges:
                    if edge.target_predicate == predicate:
                        # Recompute
                        task = CascadeTask(
                            subject_id=subject_id,
                            target_predicate=predicate,
                            trigger_fact=trigger_fact,
                            rule_edge=edge,
                            priority=0  # Low priority, on-demand
                        )
                        self._compute_task(task)
                        return
    
    def get_stats(self) -> Dict[str, int]:
        """Get engine statistics."""
        return dict(self._stats)
    
    def clear_cache(self):
        """Clear materialized cache."""
        self._cache.clear()
    
    def __repr__(self):
        return (f"LazyCascadeEngine(cache={len(self._cache)}, "
                f"pending={len(self._pending_queue)}, "
                f"hits={self._stats['cache_hits']}, misses={self._stats['cache_misses']})")
