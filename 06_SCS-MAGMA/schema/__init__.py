"""
SCS-MAGMA Schema Registry

Schema-driven cascade rule management.
Defines entity types, predicates, and cascade rules for the memory system.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum
from pathlib import Path
import yaml


class CascadeMechanism(Enum):
    """Mechanisms for propagating fact changes to dependent predicates."""
    DEFAULT_SAME = "default_same"           # Propagate same value (e.g., location -> insurance_location)
    INVALIDATE = "invalidate"               # Mark old value stale, new value unknown
    DERIVE_FROM = "derive_from"             # Derive from external knowledge base
    CUSTOM_FUNCTION = "custom_function"     # Custom derivation function


@dataclass
class CascadeRule:
    """A single cascade rule: when predicate A changes, what happens to predicate B."""
    rule_id: str
    target_predicate: str
    mechanism: CascadeMechanism
    confidence_transfer: float = 1.0        # Multiplier for confidence propagation
    requires_confirmation: bool = False     # Whether user confirmation is needed
    description: str = ""
    external_lookup: Optional[str] = None   # External KB table name (for DERIVE_FROM)
    custom_function: Optional[str] = None   # Function name (for CUSTOM_FUNCTION)


@dataclass
class PredicateSchema:
    """Schema for a single predicate (attribute) of an entity type."""
    name: str
    domain: str                             # Entity type this predicate belongs to
    value_type: str = "string"              # Type of value: string, number, GeoEntity, etc.
    cascade_affects: List[CascadeRule] = field(default_factory=list)


@dataclass
class EntityTypeSchema:
    """Schema for an entity type (e.g., Person, Order, Customer)."""
    name: str
    predicates: Dict[str, PredicateSchema] = field(default_factory=dict)


class SchemaRegistry:
    """
    Central registry for all entity type schemas and cascade rules.
    
    Loaded from YAML configuration files.
    Provides O(1) lookup for cascade rules given (entity_type, predicate).
    """
    
    def __init__(self, schema_dir: Optional[str] = None):
        self._entity_types: Dict[str, EntityTypeSchema] = {}
        self._cascade_index: Dict[tuple, List[CascadeRule]] = {}  # (entity_type, predicate) -> rules
        
        if schema_dir:
            self.load_from_directory(schema_dir)
    
    def load_from_directory(self, schema_dir: str):
        """Load all YAML schema files from a directory."""
        schema_path = Path(schema_dir)
        if not schema_path.exists():
            raise ValueError(f"Schema directory not found: {schema_dir}")
        
        for yaml_file in sorted(schema_path.glob("*.yaml")):
            self._load_yaml_file(str(yaml_file))
    
    def _load_yaml_file(self, filepath: str):
        """Parse a single YAML schema file."""
        with open(filepath, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)
        
        if not data or 'EntityType' not in data:
            return
        
        entity_type_name = data['EntityType']
        predicates_data = data.get('Predicates', {})
        
        entity_schema = EntityTypeSchema(name=entity_type_name)
        
        for pred_name, pred_data in predicates_data.items():
            predicate = PredicateSchema(
                name=pred_name,
                domain=entity_type_name,
                value_type=pred_data.get('type', 'string')
            )
            
            # Parse cascade rules
            for i, rule_data in enumerate(pred_data.get('cascade_affects', [])):
                rule = CascadeRule(
                    rule_id=f"{entity_type_name}.{pred_name}.{rule_data['predicate']}.{i}",
                    target_predicate=rule_data['predicate'],
                    mechanism=CascadeMechanism(rule_data['mechanism']),
                    confidence_transfer=rule_data.get('confidence_transfer', 1.0),
                    requires_confirmation=rule_data.get('requires_confirmation', False),
                    description=rule_data.get('description', ''),
                    external_lookup=rule_data.get('external_lookup'),
                    custom_function=rule_data.get('custom_function')
                )
                predicate.cascade_affects.append(rule)
            
            entity_schema.predicates[pred_name] = predicate
        
        self._entity_types[entity_type_name] = entity_schema
        
        # Build cascade index
        for pred_name, predicate in entity_schema.predicates.items():
            key = (entity_type_name, pred_name)
            self._cascade_index[key] = predicate.cascade_affects
    
    def get_entity_type(self, name: str) -> Optional[EntityTypeSchema]:
        """Get schema for an entity type."""
        return self._entity_types.get(name)
    
    def get_predicate(self, entity_type: str, predicate: str) -> Optional[PredicateSchema]:
        """Get schema for a specific predicate."""
        et = self._entity_types.get(entity_type)
        return et.predicates.get(predicate) if et else None
    
    def get_cascade_rules(self, entity_type: str, predicate: str) -> List[CascadeRule]:
        """
        Get all cascade rules for a given entity type and predicate.
        O(1) lookup via pre-built index.
        """
        return self._cascade_index.get((entity_type, predicate), [])
    
    def has_cascade_rules(self, entity_type: str, predicate: str) -> bool:
        """Check if a predicate has any cascade rules."""
        return len(self.get_cascade_rules(entity_type, predicate)) > 0
    
    def list_entity_types(self) -> List[str]:
        """List all registered entity types."""
        return list(self._entity_types.keys())
    
    def __repr__(self):
        return f"SchemaRegistry(types={len(self._entity_types)}, rules={len(self._cascade_index)})"
