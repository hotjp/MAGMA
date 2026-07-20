"""
SCS-MAGMA Upstream Adapter

Bridges upstream engineering layer (entity recognition, intent classification,
vector encoding) with the SCS-MAGMA cascade engine.

Accepts structured fact proposals from upstream and manages the full
ingest-query lifecycle.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from datetime import datetime

from schema import SchemaRegistry
from memory.versioned_fact_store import (
    VersionedFactStore, FactRecord, FactStatus, ProvenanceType
)
from memory.schema_causal_graph import SchemaDrivenCausalGraph
from memory.lazy_cascade_engine import LazyCascadeEngine, QueryResult, QueryCertainty
from memory.temporal_query_resolver import TemporalQueryResolver, TemporalQuery, QueryType


@dataclass
class TypedValue:
    """A typed value object."""
    type: str
    value: Any


@dataclass
class SourceRef:
    """Reference to the source memory/session."""
    memory_id: str
    session_id: str = ""
    timestamp: Optional[datetime] = None


@dataclass
class FactProposal:
    """
    Structured fact proposal from upstream.
    
    This is the contract between upstream engineering and SCS-MAGMA.
    Upstream is responsible for entity recognition, disambiguation,
    and intent classification before creating a FactProposal.
    """
    subject_id: str
    subject_type: str
    predicate: str
    object: TypedValue
    confidence: float
    source: SourceRef
    intent: str = "FACT"  # FACT | QUESTION | COMMAND | AMBIGUOUS
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class IngestResult:
    """Result of fact ingestion."""
    fact_id: str
    subject_id: str
    predicate: str
    cascaded_predicates: List[str] = field(default_factory=list)
    derived_facts: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class QueryResultSet:
    """Complete query result for a subject."""
    subject_id: str
    query_time: datetime
    facts: Dict[str, QueryResult]
    active_facts: Dict[str, QueryResult]
    notes: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "subject_id": self.subject_id,
            "query_time": self.query_time.isoformat(),
            "facts": {k: v.to_dict() for k, v in self.facts.items()},
            "active_facts": {k: v.to_dict() for k, v in self.active_facts.items()},
            "notes": self.notes
        }


class SCSMAGMAAdapter:
    """
    Main adapter for SCS-MAGMA.
    
    Provides:
    - ingest(): Accept fact proposals from upstream
    - query(): Query current state with cascade awareness
    - query_historical(): Time travel queries
    - explain(): Human-readable derivation explanations
    """
    
    def __init__(self, schema_dir: Optional[str] = None):
        # Initialize schema registry
        self.schema = SchemaRegistry(schema_dir)
        
        # Initialize core components
        self.fact_store = VersionedFactStore()
        self.causal_graph = SchemaDrivenCausalGraph(self.schema)
        self.cascade_engine = LazyCascadeEngine(
            self.causal_graph,
            self.fact_store,
            enable_background_compute=False  # Synchronous for simplicity
        )
        self.query_resolver = TemporalQueryResolver(
            self.fact_store,
            self.cascade_engine
        )
    
    def ingest(self, proposal: FactProposal) -> IngestResult:
        """
        Ingest a fact proposal from upstream.
        
        Full pipeline:
        1. Create FactRecord from proposal
        2. Append to versioned store
        3. Trigger cascade propagation
        4. Return result with cascaded predicates
        """
        # Validate proposal
        if proposal.intent != "FACT":
            return IngestResult(
                fact_id="",
                subject_id=proposal.subject_id,
                predicate=proposal.predicate,
                warnings=[f"Intent '{proposal.intent}' is not FACT, skipping ingestion"]
            )
        
        # Create FactRecord
        fact = FactRecord(
            subject_id=proposal.subject_id,
            predicate=proposal.predicate,
            object_value=proposal.object.value,
            object_type=proposal.object.type,
            confidence=proposal.confidence,
            source_memory_id=proposal.source.memory_id,
            provenance=ProvenanceType.OBSERVED,
            metadata={
                "entity_type": proposal.subject_type,
                "session_id": proposal.source.session_id,
                **proposal.metadata
            }
        )
        
        # Append to store
        self.fact_store.append_fact(fact)
        
        # Trigger cascade
        cascaded = self.cascade_engine.on_fact_change(fact)
        
        # Collect derived fact IDs
        derived = []
        for pred in cascaded:
            latest = self.fact_store.get_latest_fact(proposal.subject_id, pred)
            if latest:
                derived.append(latest.fact_id)
        
        return IngestResult(
            fact_id=fact.fact_id,
            subject_id=proposal.subject_id,
            predicate=proposal.predicate,
            cascaded_predicates=cascaded,
            derived_facts=derived
        )
    
    def ingest_batch(self, proposals: List[FactProposal]) -> List[IngestResult]:
        """Ingest multiple fact proposals."""
        return [self.ingest(p) for p in proposals]
    
    def query(self, 
             subject_id: str,
             predicates: List[str],
             query_time: Optional[datetime] = None) -> QueryResultSet:
        """
        Query current state of a subject.
        
        Returns facts with cascade awareness and uncertainty handling.
        """
        if query_time is None:
            query_time = datetime.now()
        
        tq = TemporalQuery(
            subject_id=subject_id,
            predicates=predicates,
            query_type=QueryType.CURRENT,
            query_time=query_time
        )
        
        result = self.query_resolver.resolve(tq)
        
        return QueryResultSet(
            subject_id=subject_id,
            query_time=query_time,
            facts=result.facts,
            active_facts=result.active_facts,
            notes=result.notes
        )
    
    def query_historical(self,
                        subject_id: str,
                        predicates: List[str],
                        query_time: datetime) -> QueryResultSet:
        """
        Query historical state at a specific time.
        
        Time travel: returns facts as they were at query_time.
        """
        tq = TemporalQuery(
            subject_id=subject_id,
            predicates=predicates,
            query_type=QueryType.HISTORICAL,
            query_time=query_time
        )
        
        result = self.query_resolver.resolve(tq)
        
        return QueryResultSet(
            subject_id=subject_id,
            query_time=query_time,
            facts=result.facts,
            active_facts=result.active_facts,
            notes=result.notes
        )
    
    def explain(self,
               subject_id: str,
               predicate: str,
               query_time: Optional[datetime] = None) -> Dict[str, Any]:
        """
        Generate human-readable explanation of a fact.
        
        Core of SCS-MAGMA's explainability.
        """
        return self.query_resolver.explain_fact(subject_id, predicate, query_time)
    
    def get_history(self,
                   subject_id: str,
                   predicate: str,
                   limit: int = 100) -> List[Dict[str, Any]]:
        """Get full history of a predicate."""
        return self.query_resolver.get_fact_history(subject_id, predicate, limit)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get system statistics."""
        return {
            "schema": {
                "entity_types": len(self.schema.list_entity_types()),
                "types": self.schema.list_entity_types()
            },
            "fact_store": {
                "subjects": len(self.fact_store.get_subjects()),
                "total_facts": sum(
                    len(timeline)
                    for subject in self.fact_store._timelines.values()
                    for timeline in subject.values()
                )
            },
            "cascade_engine": self.cascade_engine.get_stats(),
            "causal_graph": {
                "nodes": len(self.causal_graph.nodes),
                "links": len(self.causal_graph.links)
            }
        }
    
    def __repr__(self):
        return f"SCSMAGMAAdapter(schema={self.schema}, store={self.fact_store})"
