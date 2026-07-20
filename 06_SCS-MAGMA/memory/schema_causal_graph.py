"""
SCS-MAGMA Schema-Driven Causal Graph

Extends MAGMA's graph infrastructure with Schema-driven cascade rule injection.
Instead of extracting causal edges from text via LLM, this module:
1. Loads cascade rules from SchemaRegistry
2. Instantiates causal edges when facts change
3. Reuses MAGMA's graph traversal for propagation
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime
import uuid

# Import MAGMA base classes
from memory.graph_db import (
    NetworkXGraphDB, Link, LinkType, LinkSubType, 
    LinkStatus, EventNode, NodeType
)

from schema import SchemaRegistry, CascadeRule, CascadeMechanism
from memory.versioned_fact_store import (
    VersionedFactStore, FactRecord, FactStatus, ProvenanceType
)


@dataclass
class InstantiatedCausalEdge:
    """
    A Schema rule instantiated for a specific subject and fact change.
    
    This is a runtime object that bridges Schema rules and MAGMA graph edges.
    """
    edge_id: str
    rule_id: str
    subject_id: str
    source_predicate: str
    target_predicate: str
    mechanism: CascadeMechanism
    confidence_transfer: float
    requires_confirmation: bool
    
    # Runtime state
    trigger_fact_id: str
    instantiated_at: datetime = field(default_factory=datetime.now)
    status: str = "active"  # active | applied | failed
    
    def to_magma_link(self, source_node_id: str, target_node_id: str) -> Link:
        """Convert to a MAGMA Link object for graph storage."""
        return Link(
            link_id=self.edge_id,
            source_node_id=source_node_id,
            target_node_id=target_node_id,
            link_type=LinkType.CAUSAL,
            properties={
                "sub_type": LinkSubType.LEADS_TO.value,
                "confidence_score": self.confidence_transfer,
                "is_schema_rule": True,
                "rule_id": self.rule_id,
                "mechanism": self.mechanism.value,
                "requires_confirmation": self.requires_confirmation,
                "trigger_fact_id": self.trigger_fact_id,
                "subject_id": self.subject_id,
                "source_predicate": self.source_predicate,
                "target_predicate": self.target_predicate
            },
            metadata={
                "created_at": self.instantiated_at,
                "status": LinkStatus.ACTIVE
            }
        )


class SchemaDrivenCausalGraph(NetworkXGraphDB):
    """
    Extends MAGMA NetworkXGraphDB with Schema-driven causal edge management.
    
    Key differences from base MAGMA:
    - Causal edges come from SchemaRegistry, not LLM extraction
    - Edges are instantiated per-subject at fact-change time
    - Maintains a rule index for fast lookup
    """
    
    def __init__(self, schema_registry: SchemaRegistry):
        super().__init__()
        self.schema = schema_registry
        
        # Index: (entity_type, predicate) -> List[CascadeRule]
        self._rule_index: Dict[Tuple[str, str], List[CascadeRule]] = {}
        
        # Index: subject_id -> {predicate: List[InstantiatedCausalEdge]}
        self._instantiated_edges: Dict[str, Dict[str, List[InstantiatedCausalEdge]]] = {}
        
        # Build rule index from schema
        self._build_rule_index()
    
    def _build_rule_index(self):
        """Pre-build index of all cascade rules from schema registry."""
        for entity_type in self.schema.list_entity_types():
            et_schema = self.schema.get_entity_type(entity_type)
            for pred_name, pred_schema in et_schema.predicates.items():
                key = (entity_type, pred_name)
                self._rule_index[key] = pred_schema.cascade_affects
    
    def get_cascade_rules(self, entity_type: str, predicate: str) -> List[CascadeRule]:
        """Get cascade rules for an entity type and predicate."""
        return self._rule_index.get((entity_type, predicate), [])
    
    def has_cascade_rules(self, entity_type: str, predicate: str) -> bool:
        """Check if a predicate has cascade rules."""
        return len(self.get_cascade_rules(entity_type, predicate)) > 0
    
    def instantiate_cascade(self, 
                           subject_id: str,
                           entity_type: str,
                           changed_predicate: str,
                           trigger_fact_id: str) -> List[InstantiatedCausalEdge]:
        """
        Instantiate cascade edges for a fact change.
        
        Called when a fact changes. Creates runtime causal edges
        that can be traversed or used for direct propagation.
        
        Returns list of instantiated edges (may be empty if no rules match).
        """
        rules = self.get_cascade_rules(entity_type, changed_predicate)
        if not rules:
            return []
        
        instantiated = []
        
        for rule in rules:
            edge_id = f"cascade_{subject_id}_{changed_predicate}_{rule.target_predicate}_{uuid.uuid4().hex[:8]}"
            
            edge = InstantiatedCausalEdge(
                edge_id=edge_id,
                rule_id=rule.rule_id,
                subject_id=subject_id,
                source_predicate=changed_predicate,
                target_predicate=rule.target_predicate,
                mechanism=rule.mechanism,
                confidence_transfer=rule.confidence_transfer,
                requires_confirmation=rule.requires_confirmation,
                trigger_fact_id=trigger_fact_id
            )
            
            # Store in subject index
            if subject_id not in self._instantiated_edges:
                self._instantiated_edges[subject_id] = {}
            if changed_predicate not in self._instantiated_edges[subject_id]:
                self._instantiated_edges[subject_id][changed_predicate] = []
            
            self._instantiated_edges[subject_id][changed_predicate].append(edge)
            instantiated.append(edge)
            
            # Also add to MAGMA graph for traversal compatibility
            # Create virtual nodes for predicate-level traversal
            source_node_id = f"{subject_id}:{changed_predicate}"
            target_node_id = f"{subject_id}:{rule.target_predicate}"
            
            # Ensure nodes exist in graph
            if source_node_id not in self.nodes:
                self.add_node(EventNode(
                    node_id=source_node_id,
                    node_type=NodeType.ENTITY,
                    content_narrative=f"{subject_id}.{changed_predicate}",
                    attributes={"subject_id": subject_id, "predicate": changed_predicate}
                ))
            
            if target_node_id not in self.nodes:
                self.add_node(EventNode(
                    node_id=target_node_id,
                    node_type=NodeType.ENTITY,
                    content_narrative=f"{subject_id}.{rule.target_predicate}",
                    attributes={"subject_id": subject_id, "predicate": rule.target_predicate}
                ))
            
            # Add MAGMA link
            magma_link = edge.to_magma_link(source_node_id, target_node_id)
            self.add_link(magma_link)
        
        return instantiated
    
    def get_instantiated_edges(self, 
                              subject_id: str, 
                              source_predicate: Optional[str] = None) -> List[InstantiatedCausalEdge]:
        """Get instantiated edges for a subject."""
        subject_edges = self._instantiated_edges.get(subject_id, {})
        
        if source_predicate:
            return subject_edges.get(source_predicate, [])
        
        # Return all edges for subject
        all_edges = []
        for edges in subject_edges.values():
            all_edges.extend(edges)
        return all_edges
    
    def get_downstream_predicates(self, 
                                 subject_id: str, 
                                 source_predicate: str) -> List[str]:
        """
        Get all predicates that are downstream of a source predicate.
        
        Useful for quick cascade impact assessment.
        """
        edges = self.get_instantiated_edges(subject_id, source_predicate)
        return list(set(e.target_predicate for e in edges))
    
    def find_cascade_path(self,
                         subject_id: str,
                         source_predicate: str,
                         target_predicate: str,
                         max_depth: int = 3) -> Optional[List[InstantiatedCausalEdge]]:
        """
        Find a cascade path from source to target predicate.
        
        Uses BFS on instantiated edges (not MAGMA graph traversal,
        for efficiency in the single-subject case).
        """
        from collections import deque
        
        queue = deque([(source_predicate, [])])
        visited = {source_predicate}
        
        while queue:
            current_pred, path = queue.popleft()
            
            if current_pred == target_predicate and path:
                return path
            
            if len(path) >= max_depth:
                continue
            
            edges = self.get_instantiated_edges(subject_id, current_pred)
            for edge in edges:
                if edge.target_predicate not in visited:
                    visited.add(edge.target_predicate)
                    queue.append((
                        edge.target_predicate,
                        path + [edge]
                    ))
        
        return None
    
    def get_cascade_subgraph(self, subject_id: str) -> Dict[str, Any]:
        """
        Get the cascade subgraph for a subject.
        
        Returns nodes and edges relevant to cascade propagation.
        """
        edges = self.get_instantiated_edges(subject_id)
        
        node_ids = set()
        for edge in edges:
            node_ids.add(f"{subject_id}:{edge.source_predicate}")
            node_ids.add(f"{subject_id}:{edge.target_predicate}")
        
        return self.get_subgraph(list(node_ids))
    
    def clear_subject_edges(self, subject_id: str):
        """Clear all instantiated edges for a subject (useful for testing)."""
        if subject_id in self._instantiated_edges:
            # Remove from MAGMA graph
            for edges in self._instantiated_edges[subject_id].values():
                for edge in edges:
                    if edge.edge_id in self.links:
                        self.delete_link(edge.edge_id)
            
            del self._instantiated_edges[subject_id]
    
    def __repr__(self):
        total_rules = sum(len(rules) for rules in self._rule_index.values())
        total_instantiated = sum(
            len(edges)
            for subject in self._instantiated_edges.values()
            for edges in subject.values()
        )
        return (f"SchemaDrivenCausalGraph(rules={total_rules}, "
                f"instantiated={total_instantiated}, nodes={len(self.nodes)}, links={len(self.links)})")
