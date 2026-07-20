"""
SCS-MAGMA Versioned Fact Store

Append-only fact storage with temporal versioning.
Each entity maintains a timeline of facts per predicate.
Facts are never overwritten; new versions are appended and old versions are marked stale.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Union
from datetime import datetime
from enum import Enum
import uuid
from collections import defaultdict


class ProvenanceType(Enum):
    """Source of a fact."""
    OBSERVED = "observed"           # User directly stated
    DERIVED = "derived"             # System cascade derivation
    IMPORTED = "imported"           # External system import
    CONFIRMED = "confirmed"         # User confirmed a derived fact


class FactStatus(Enum):
    """Lifecycle status of a fact."""
    ACTIVE = "active"                           # Currently valid
    STALE = "stale"                             # Upstream fact changed, needs recompute
    PENDING_CONFIRMATION = "pending"            # Derived, waiting for user confirmation
    INVALIDATED = "invalidated"                 # Explicitly contradicted by user
    EXPIRED = "expired"                         # Passed valid_until time
    UNKNOWN = "unknown"                         # Value is unknown (placeholder)


@dataclass
class FactRecord:
    """
    Immutable record of a single fact.
    
    Once created, a FactRecord is never modified.
    Status changes create new records or update linked metadata.
    """
    fact_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    
    # Identity
    subject_id: str = ""                        # Entity identifier (e.g., user_042)
    predicate: str = ""                       # Attribute name (e.g., physical_location)
    
    # Value
    object_value: Any = None
    object_type: str = "string"                 # Value type hint
    
    # Temporal
    timestamp: datetime = field(default_factory=datetime.now)      # When recorded
    valid_from: datetime = field(default_factory=datetime.now)       # When becomes valid
    valid_until: Optional[datetime] = None      # When becomes invalid (null = still valid)
    
    # Source
    source_memory_id: str = ""                  # Source raw memory ID
    provenance: ProvenanceType = ProvenanceType.OBSERVED
    confidence: float = 1.0                     # [0.0, 1.0]
    
    # Version chain
    previous_fact_id: Optional[str] = None      # Previous version of this predicate
    replaced_by: Optional[str] = None           # Next version that replaced this one
    
    # Derivation (for DERIVED facts)
    derivation_path: List[str] = field(default_factory=list)  # [trigger_fact_id, rule_id, ...]
    
    # Status
    status: FactStatus = FactStatus.ACTIVE
    
    # Metadata for debugging/auditing
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def is_valid_at(self, query_time: datetime) -> bool:
        """Check if this fact is valid at a given time."""
        if self.valid_from > query_time:
            return False
        if self.valid_until is not None and self.valid_until <= query_time:
            return False
        if self.status in [FactStatus.INVALIDATED]:
            return False
        return True
    
    def __repr__(self):
        return (f"Fact({self.fact_id[:8]}, {self.subject_id}.{selfpredicate}="
                f"{self.object_value}, conf={self.confidence:.2f}, status={self.status.value})")


@dataclass
class TimelineQueryResult:
    """Result of a timeline query."""
    fact: Optional[FactRecord]
    found: bool
    note: str = ""


class FactTimeline:
    """
    Append-only timeline of facts for a single (subject, predicate) pair.
    
    Maintains facts in chronological order.
    Supports efficient temporal queries via binary search (facts are sorted by valid_from).
    """
    
    def __init__(self, subject_id: str, predicate: str):
        self.subject_id = subject_id
        self.predicate = predicate
        self._facts: List[FactRecord] = []      # Sorted by valid_from ascending
        self._fact_index: Dict[str, FactRecord] = {}  # fact_id -> FactRecord
    
    def append(self, fact: FactRecord) -> None:
        """
        Append a new fact to the timeline.
        
        If there's an existing active fact, mark it as replaced.
        Maintains chronological order.
        """
        if fact.subject_id != self.subject_id or fact.predicate != self.predicate:
            raise ValueError(f"Fact identity mismatch: expected {self.subject_id}.{self.predicate}")
        
        # Mark previous active fact as replaced
        if self._facts:
            latest = self._facts[-1]
            if latest.status == FactStatus.ACTIVE and latest.replaced_by is None:
                latest.replaced_by = fact.fact_id
                fact.previous_fact_id = latest.fact_id
                # Set valid_until on old fact
                latest.valid_until = fact.valid_from
        
        # Insert maintaining chronological order
        # Most facts arrive in order, so append is O(1) amortized
        if not self._facts or fact.valid_from >= self._facts[-1].valid_from:
            self._facts.append(fact)
        else:
            # Binary search for insertion point (rare case: out-of-order fact)
            idx = self._binary_search_insertion_point(fact.valid_from)
            self._facts.insert(idx, fact)
        
        self._fact_index[fact.fact_id] = fact
    
    def _binary_search_insertion_point(self, valid_from: datetime) -> int:
        """Find insertion point for a fact with given valid_from time."""
        left, right = 0, len(self._facts)
        while left < right:
            mid = (left + right) // 2
            if self._facts[mid].valid_from < valid_from:
                left = mid + 1
            else:
                right = mid
        return left
    
    def get_latest(self, before: Optional[datetime] = None) -> Optional[FactRecord]:
        """
        Get the latest fact valid at or before the given time.
        
        If before is None, returns the absolute latest fact.
        """
        if not self._facts:
            return None
        
        if before is None:
            # Return the last fact that is not fully invalidated
            for fact in reversed(self._facts):
                if fact.status != FactStatus.INVALIDATED:
                    return fact
            return None
        
        # Binary search for latest fact with valid_from <= before
        # and valid_until > before (or valid_until is None)
        candidates = []
        for fact in self._facts:
            if fact.valid_from <= before:
                if fact.valid_until is None or fact.valid_until > before:
                    if fact.status not in [FactStatus.INVALIDATED]:
                        candidates.append(fact)
        
        return candidates[-1] if candidates else None
    
    def get_at_time(self, query_time: datetime) -> TimelineQueryResult:
        """
        Get the fact that was active at a specific point in time.
        
        Returns the most recent fact with valid_from <= query_time < valid_until.
        """
        if not self._facts:
            return TimelineQueryResult(None, False, "No facts in timeline")
        
        # Find all facts valid at query_time
        valid_facts = [
            f for f in self._facts
            if f.valid_from <= query_time
            and (f.valid_until is None or f.valid_until > query_time)
            and f.status not in [FactStatus.INVALIDATED]
        ]
        
        if not valid_facts:
            # Check if there are any facts at all before this time
            older = [f for f in self._facts if f.valid_from <= query_time]
            if older:
                latest = older[-1]
                return TimelineQueryResult(
                    latest, True,
                    f"Fact expired at {latest.valid_until}, no newer fact available"
                )
            return TimelineQueryResult(None, False, "No facts before query time")
        
        # Return the most recent one
        return TimelineQueryResult(valid_facts[-1], True)
    
    def get_all_versions(self) -> List[FactRecord]:
        """Get all versions of this predicate, in chronological order."""
        return list(self._facts)
    
    def get_fact_by_id(self, fact_id: str) -> Optional[FactRecord]:
        """Get a specific fact by ID."""
        return self._fact_index.get(fact_id)
    
    def mark_stale(self, trigger_fact_id: str, stale_time: Optional[datetime] = None) -> bool:
        """
        Mark the latest active fact as STALE.
        
        Called when an upstream fact changes and may affect this predicate.
        Returns True if a fact was marked stale.
        """
        if not self._facts:
            return False
        
        latest = self._facts[-1]
        if latest.status == FactStatus.ACTIVE:
            latest.status = FactStatus.STALE
            latest.metadata["stale_trigger"] = trigger_fact_id
            latest.metadata["stale_time"] = stale_time or datetime.now()
            return True
        return False
    
    def invalidate(self, reason: str, invalidated_by: Optional[str] = None) -> bool:
        """
        Explicitly invalidate the latest fact (user contradiction).
        
        Returns True if a fact was invalidated.
        """
        if not self._facts:
            return False
        
        latest = self._facts[-1]
        if latest.status in [FactStatus.ACTIVE, FactStatus.STALE, FactStatus.PENDING_CONFIRMATION]:
            latest.status = FactStatus.INVALIDATED
            latest.valid_until = datetime.now()
            latest.metadata["invalidation_reason"] = reason
            latest.metadata["invalidated_by"] = invalidated_by
            return True
        return False
    
    def __len__(self):
        return len(self._facts)
    
    def __repr__(self):
        return f"FactTimeline({self.subject_id}.{self.predicate}, {len(self._facts)} facts)"


class VersionedFactStore:
    """
    Central store for all versioned facts.
    
    Organized as: subject_id -> predicate -> FactTimeline
    Provides O(1) access to any entity's fact history.
    """
    
    def __init__(self):
        # subject_id -> {predicate: FactTimeline}
        self._timelines: Dict[str, Dict[str, FactTimeline]] = defaultdict(dict)
        # Global fact index for fast lookup by fact_id
        self._global_index: Dict[str, FactRecord] = {}
    
    def append_fact(self, fact: FactRecord) -> None:
        """
        Append a fact to the store.
        
        Creates timeline if it doesn't exist.
        Updates global index.
        """
        subject = fact.subject_id
        predicate = fact.predicate
        
        # Get or create timeline
        if predicate not in self._timelines[subject]:
            self._timelines[subject][predicate] = FactTimeline(subject, predicate)
        
        timeline = self._timelines[subject][predicate]
        timeline.append(fact)
        
        # Update global index
        self._global_index[fact.fact_id] = fact
    
    def get_timeline(self, subject_id: str, predicate: str) -> Optional[FactTimeline]:
        """Get the timeline for a specific subject and predicate."""
        return self._timelines.get(subject_id, {}).get(predicate)
    
    def resolve_at_time(self, subject_id: str, predicate: str, 
                       query_time: Optional[datetime] = None) -> TimelineQueryResult:
        """
        Resolve the fact value at a specific time.
        
        If query_time is None, returns the latest fact.
        This is the core temporal query operation.
        """
        timeline = self.get_timeline(subject_id, predicate)
        if not timeline:
            return TimelineQueryResult(None, False, "No timeline found")
        
        if query_time is None:
            fact = timeline.get_latest()
        else:
            result = timeline.get_at_time(query_time)
            return result
        
        return TimelineQueryResult(fact, fact is not None)
    
    def get_latest_fact(self, subject_id: str, predicate: str) -> Optional[FactRecord]:
        """Get the latest fact for a subject and predicate (convenience method)."""
        result = self.resolve_at_time(subject_id, predicate)
        return result.fact
    
    def get_fact_by_id(self, fact_id: str) -> Optional[FactRecord]:
        """Get a fact by its global ID."""
        return self._global_index.get(fact_id)
    
    def get_previous_fact(self, fact: FactRecord) -> Optional[FactRecord]:
        """Get the previous version of a fact."""
        if not fact.previous_fact_id:
            return None
        return self._global_index.get(fact.previous_fact_id)
    
    def get_subject_predicates(self, subject_id: str) -> List[str]:
        """List all predicates that have facts for a subject."""
        return list(self._timelines.get(subject_id, {}).keys())
    
    def get_subjects(self) -> List[str]:
        """List all subjects in the store."""
        return list(self._timelines.keys())
    
    def mark_predicate_stale(self, subject_id: str, predicate: str,
                            trigger_fact_id: str) -> bool:
        """Mark a predicate's latest fact as STALE."""
        timeline = self.get_timeline(subject_id, predicate)
        if timeline:
            return timeline.mark_stale(trigger_fact_id)
        return False
    
    def invalidate_fact(self, fact_id: str, reason: str) -> bool:
        """Invalidate a specific fact by ID."""
        fact = self._global_index.get(fact_id)
        if not fact:
            return False
        
        timeline = self.get_timeline(fact.subject_id, fact.predicate)
        if timeline:
            return timeline.invalidate(reason, fact_id)
        return False
    
    def get_active_facts_at(self, subject_id: str, 
                          query_time: Optional[datetime] = None) -> Dict[str, FactRecord]:
        """
        Get all active facts for a subject at a given time.
        
        Returns a dict of {predicate: FactRecord}.
        """
        if query_time is None:
            query_time = datetime.now()
        
        result = {}
        for predicate, timeline in self._timelines.get(subject_id, {}).items():
            query_result = timeline.get_at_time(query_time)
            if query_result.found and query_result.fact:
                result[predicate] = query_result.fact
        
        return result
    
    def __repr__(self):
        total_facts = sum(
            len(timeline)
            for subject in self._timelines.values()
            for timeline in subject.values()
        )
        return f"VersionedFactStore(subjects={len(self._timelines)}, total_facts={total_facts})"
