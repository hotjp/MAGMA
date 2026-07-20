"""
SCS-MAGMA Temporal Query Resolver

Handles complex query scenarios including:
- Current state queries (default)
- Historical queries (time travel)
- Counterfactual queries (what-if)
- Multi-predicate assembly
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from datetime import datetime
from enum import Enum

from memory.versioned_fact_store import (
    VersionedFactStore, FactRecord, FactStatus, ProvenanceType, TimelineQueryResult
)
from memory.lazy_cascade_engine import LazyCascadeEngine, QueryResult, QueryCertainty


class QueryType(Enum):
    """Types of temporal queries."""
    CURRENT = "current"                     # Current state (default)
    HISTORICAL = "historical"               # State at a past time
    COUNTERFACTUAL = "counterfactual"       # What-if scenario
    TEMPORAL_RANGE = "temporal_range"       # State across a time range
    DIFF = "diff"                           # Changes between two times


@dataclass
class TemporalQuery:
    """A structured temporal query."""
    subject_id: str
    predicates: List[str]
    query_type: QueryType = QueryType.CURRENT
    query_time: Optional[datetime] = None
    counterfactual_time: Optional[datetime] = None  # For counterfactual
    compare_time: Optional[datetime] = None          # For diff queries
    include_metadata: bool = False


@dataclass
class TemporalQueryResult:
    """Result of a temporal query."""
    subject_id: str
    query_time: datetime
    query_type: QueryType
    facts: Dict[str, QueryResult] = field(default_factory=dict)
    active_facts: Dict[str, QueryResult] = field(default_factory=dict)
    changes: List[Dict[str, Any]] = field(default_factory=list)  # For diff queries
    notes: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "subject_id": self.subject_id,
            "query_time": self.query_time.isoformat() if self.query_time else None,
            "query_type": self.query_type.value,
            "facts": {k: v.to_dict() for k, v in self.facts.items()},
            "active_facts": {k: v.to_dict() for k, v in self.active_facts.items()},
            "changes": self.changes,
            "notes": self.notes
        }


class TemporalQueryResolver:
    """
    Resolves temporal queries against the versioned fact store.
    
    Provides:
    - Current state resolution (with cascade awareness)
    - Historical time travel
    - Counterfactual simulation (limited)
    - Change detection between time points
    """
    
    def __init__(self, 
                 fact_store: VersionedFactStore,
                 cascade_engine: LazyCascadeEngine):
        self.fs = fact_store
        self.ce = cascade_engine
    
    def resolve(self, query: TemporalQuery) -> TemporalQueryResult:
        """
        Main entry point for temporal queries.
        
        Dispatches to appropriate handler based on query type.
        """
        if query.query_time is None:
            query.query_time = datetime.now()
        
        if query.query_type == QueryType.CURRENT:
            return self._resolve_current(query)
        elif query.query_type == QueryType.HISTORICAL:
            return self._resolve_historical(query)
        elif query.query_type == QueryType.COUNTERFACTUAL:
            return self._resolve_counterfactual(query)
        elif query.query_type == QueryType.TEMPORAL_RANGE:
            return self._resolve_temporal_range(query)
        elif query.query_type == QueryType.DIFF:
            return self._resolve_diff(query)
        else:
            raise ValueError(f"Unknown query type: {query.query_type}")
    
    def _resolve_current(self, query: TemporalQuery) -> TemporalQueryResult:
        """
        Resolve current state query.
        
        Uses cascade engine for derived facts, with uncertainty handling.
        """
        result = TemporalQueryResult(
            subject_id=query.subject_id,
            query_time=query.query_time,
            query_type=QueryType.CURRENT
        )
        
        for predicate in query.predicates:
            # Use cascade engine (checks cache, validates, falls back to timeline)
            qr = self.ce.query(query.subject_id, predicate, query.query_time)
            result.facts[predicate] = qr
            
            # Determine if this is an "active" fact (usable for computation)
            if qr.certainty in [QueryCertainty.DIRECT, QueryCertainty.DERIVED_CONFIRMED]:
                result.active_facts[predicate] = qr
            elif qr.certainty == QueryCertainty.DERIVED_UNCONFIRMED and qr.confidence > 0.5:
                # Include high-confidence derived facts as active with warning
                result.active_facts[predicate] = qr
                result.notes.append(
                    f"{predicate}: Derived value (confidence={qr.confidence:.2f}) "
                    f"pending user confirmation"
                )
            elif qr.certainty == QueryCertainty.STALE:
                result.notes.append(
                    f"{predicate}: Value may be outdated due to recent changes"
                )
            elif qr.certainty == QueryCertainty.UNKNOWN:
                result.notes.append(
                    f"{predicate}: No current value available"
                )
        
        return result
    
    def _resolve_historical(self, query: TemporalQuery) -> TemporalQueryResult:
        """
        Resolve historical state at a specific time.
        
        Time travel: returns facts as they were at query_time.
        """
        result = TemporalQueryResult(
            subject_id=query.subject_id,
            query_time=query.query_time,
            query_type=QueryType.HISTORICAL
        )
        
        for predicate in query.predicates:
            # Direct timeline lookup (no cascade engine, no cache)
            timeline_result = self.fs.resolve_at_time(
                query.subject_id, predicate, query.query_time
            )
            
            if timeline_result.found and timeline_result.fact:
                fact = timeline_result.fact
                
                # Determine certainty for historical fact
                if fact.provenance == ProvenanceType.OBSERVED:
                    certainty = QueryCertainty.DIRECT
                elif fact.provenance == ProvenanceType.DERIVED:
                    certainty = QueryCertainty.DERIVED_CONFIRMED if fact.status == FactStatus.ACTIVE else QueryCertainty.INFERRED
                else:
                    certainty = QueryCertainty.INFERRED
                
                qr = QueryResult(
                    value=fact.object_value,
                    confidence=fact.confidence,
                    status=fact.status,
                    certainty=certainty,
                    source="historical_timeline",
                    derivation_path=fact.derivation_path,
                    note=f"Historical state at {query.query_time}"
                )
                
                result.facts[predicate] = qr
                result.active_facts[predicate] = qr
            else:
                result.facts[predicate] = QueryResult(
                    value=None,
                    confidence=0.0,
                    status=FactStatus.UNKNOWN,
                    certainty=QueryCertainty.UNKNOWN,
                    source="none",
                    note=f"No data available at {query.query_time}"
                )
                result.notes.append(
                    f"{predicate}: No historical data at requested time"
                )
        
        return result
    
    def _resolve_counterfactual(self, query: TemporalQuery) -> TemporalQueryResult:
        """
        Resolve counterfactual query (what-if scenario).
        
        Limited implementation: simulates "what if the latest change didn't happen?"
        Full counterfactual requires CounterfactualWorld snapshot (see SCS v2 design).
        """
        result = TemporalQueryResult(
            subject_id=query.subject_id,
            query_time=query.query_time,
            query_type=QueryType.COUNTERFACTUAL
        )
        
        result.notes.append(
            "Counterfactual query: Limited support. "
            "Returns state before latest change for each predicate."
        )
        
        for predicate in query.predicates:
            # Get current fact
            current = self.fs.get_latest_fact(query.subject_id, predicate)
            
            if current and current.previous_fact_id:
                # Get previous version (before latest change)
                previous = self.fs.get_fact_by_id(current.previous_fact_id)
                
                if previous:
                    qr = QueryResult(
                        value=previous.object_value,
                        confidence=previous.confidence * 0.6,  # Reduced confidence for counterfactual
                        status=previous.status,
                        certainty=QueryCertainty.INFERRED,
                        source="counterfactual_simulation",
                        derivation_path=[previous.fact_id],
                        note=f"Simulated state before {current.fact_id[:8]}",
                        suggestion="This is a hypothetical scenario, not actual state"
                    )
                    result.facts[predicate] = qr
                else:
                    result.facts[predicate] = QueryResult(
                        value=None,
                        confidence=0.0,
                        status=FactStatus.UNKNOWN,
                        certainty=QueryCertainty.UNKNOWN,
                        source="none",
                        note="Previous version not found"
                    )
            else:
                result.facts[predicate] = QueryResult(
                    value=current.object_value if current else None,
                    confidence=current.confidence if current else 0.0,
                    status=current.status if current else FactStatus.UNKNOWN,
                    certainty=QueryCertainty.DIRECT if current else QueryCertainty.UNKNOWN,
                    source="current_state",
                    note="No changes to simulate counterfactual"
                )
        
        return result
    
    def _resolve_temporal_range(self, query: TemporalQuery) -> TemporalQueryResult:
        """
        Resolve state across a temporal range.
        
        Returns all versions of each predicate in the range.
        """
        result = TemporalQueryResult(
            subject_id=query.subject_id,
            query_time=query.query_time,
            query_type=QueryType.TEMPORAL_RANGE
        )
        
        # This would require range query support in FactTimeline
        # For now, return current state with note
        result.notes.append(
            "Temporal range queries require full timeline scanning. "
            "Returning current state as placeholder."
        )
        
        return self._resolve_current(query)
    
    def _resolve_diff(self, query: TemporalQuery) -> TemporalQueryResult:
        """
        Resolve diff between two time points.
        
        Shows what changed between query_time and compare_time.
        """
        if query.compare_time is None:
            raise ValueError("Diff query requires compare_time")
        
        result = TemporalQueryResult(
            subject_id=query.subject_id,
            query_time=query.query_time,
            query_type=QueryType.DIFF
        )
        
        # Get state at both times
        current_query = TemporalQuery(
            subject_id=query.subject_id,
            predicates=query.predicates,
            query_type=QueryType.HISTORICAL,
            query_time=query.query_time
        )
        compare_query = TemporalQuery(
            subject_id=query.subject_id,
            predicates=query.predicates,
            query_type=QueryType.HISTORICAL,
            query_time=query.compare_time
        )
        
        current_state = self._resolve_historical(current_query)
        compare_state = self._resolve_historical(compare_query)
        
        # Detect changes
        for predicate in query.predicates:
            current_val = current_state.facts.get(predicate)
            compare_val = compare_state.facts.get(predicate)
            
            if current_val and compare_val:
                if current_val.value != compare_val.value:
                    result.changes.append({
                        "predicate": predicate,
                        "from": compare_val.value,
                        "to": current_val.value,
                        "from_confidence": compare_val.confidence,
                        "to_confidence": current_val.confidence,
                        "change_type": "modified"
                    })
                else:
                    result.changes.append({
                        "predicate": predicate,
                        "value": current_val.value,
                        "change_type": "unchanged"
                    })
            elif current_val and not compare_val:
                result.changes.append({
                    "predicate": predicate,
                    "from": None,
                    "to": current_val.value,
                    "change_type": "added"
                })
            elif not current_val and compare_val:
                result.changes.append({
                    "predicate": predicate,
                    "from": compare_val.value,
                    "to": None,
                    "change_type": "removed"
                })
        
        # Include current facts for reference
        result.facts = current_state.facts
        
        return result
    
    def get_fact_history(self, 
                        subject_id: str, 
                        predicate: str,
                        limit: int = 100) -> List[Dict[str, Any]]:
        """
        Get full history of a predicate for a subject.
        
        Useful for auditing and debugging.
        """
        timeline = self.fs.get_timeline(subject_id, predicate)
        if not timeline:
            return []
        
        facts = timeline.get_all_versions()
        return [
            {
                "fact_id": f.fact_id,
                "value": f.object_value,
                "confidence": f.confidence,
                "status": f.status.value,
                "provenance": f.provenance.value,
                "timestamp": f.timestamp.isoformat(),
                "valid_from": f.valid_from.isoformat(),
                "valid_until": f.valid_until.isoformat() if f.valid_until else None,
                "replaced_by": f.replaced_by,
                "derivation_path": f.derivation_path
            }
            for f in facts[-limit:]
        ]
    
    def explain_fact(self, 
                    subject_id: str, 
                    predicate: str,
                    query_time: Optional[datetime] = None) -> Dict[str, Any]:
        """
        Generate human-readable explanation of how a fact was derived.
        
        Core of SCS-MAGMA's explainability feature.
        """
        if query_time is None:
            query_time = datetime.now()
        
        result = self.ce.query(subject_id, predicate, query_time)
        
        explanation = {
            "subject_id": subject_id,
            "predicate": predicate,
            "query_time": query_time.isoformat(),
            "current_value": result.value,
            "confidence": result.confidence,
            "certainty": result.certainty.value,
            "source": result.source,
            "explanation_steps": []
        }
        
        if result.source == "materialized_cache":
            explanation["explanation_steps"].append(
                f"This value was derived from cascade rules."
            )
            
            # Trace derivation path
            for item in result.derivation_path:
                if item.startswith("rule_"):
                    explanation["explanation_steps"].append(
                        f"Applied rule: {item}"
                    )
                else:
                    fact = self.fs.get_fact_by_id(item)
                    if fact:
                        explanation["explanation_steps"].append(
                            f"Based on fact: {fact.predicate} = {fact.object_value} "
                            f"(confidence: {fact.confidence:.2f})"
                        )
            
            if result.certainty == QueryCertainty.DERIVED_UNCONFIRMED:
                explanation["explanation_steps"].append(
                    "⚠️ This is a system inference. Please confirm if accurate."
                )
        
        elif result.source == "fact_timeline":
            fact = self.fs.get_latest_fact(subject_id, predicate)
            if fact:
                if fact.provenance == ProvenanceType.OBSERVED:
                    explanation["explanation_steps"].append(
                        f"Directly stated by user at {fact.timestamp}"
                    )
                elif fact.provenance == ProvenanceType.DERIVED:
                    explanation["explanation_steps"].append(
                        f"Derived by system at {fact.timestamp}"
                    )
                elif fact.provenance == ProvenanceType.IMPORTED:
                    explanation["explanation_steps"].append(
                        f"Imported from external system at {fact.timestamp}"
                    )
        
        elif result.certainty == QueryCertainty.UNKNOWN:
            explanation["explanation_steps"].append(
                "No information available for this predicate."
            )
        
        return explanation
    
    def __repr__(self):
        return f"TemporalQueryResolver(store={self.fs}, engine={self.ce})"
