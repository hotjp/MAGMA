"""
SCS-MAGMA MEME Benchmark Evaluator

Evaluates SCS-MAGMA against MEME-style tasks.
Since we don't have access to the full MEME dataset or OpenAI API for native MAGMA,
this evaluator uses a synthetic MEME-format dataset to measure:

1. Baseline (no cascade): Returns latest observed fact, no derivation
2. SCS-MAGMA (schema cascade): Full cascade propagation with derivation

Tasks evaluated:
- Exact Recall: Simple fact retrieval
- Tracking: Fact update over time
- Deletion: Post-removal state (invalidate)
- Cascade: Dependency reasoning (our focus)
- Absence: Negative reasoning (limited support)
"""

import sys
import os
import json
import importlib.util
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field

# Load SCS-MAGMA modules
def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

base_dir = os.path.join(os.path.dirname(__file__), "..")

schema_mod = load_module("schema", os.path.join(base_dir, "schema", "__init__.py"))
SchemaRegistry = schema_mod.SchemaRegistry

vfs_mod = load_module("versioned_fact_store", os.path.join(base_dir, "memory", "versioned_fact_store.py"))
FactRecord = vfs_mod.FactRecord
FactStatus = vfs_mod.FactStatus
ProvenanceType = vfs_mod.ProvenanceType

ua_mod = load_module("upstream_adapter", os.path.join(base_dir, "adapters", "upstream_adapter.py"))
SCSMAGMAAdapter = ua_mod.SCSMAGMAAdapter
FactProposal = ua_mod.FactProposal
TypedValue = ua_mod.TypedValue
SourceRef = ua_mod.SourceRef


@dataclass
class MEMEEpisode:
    """A single MEME episode for evaluation."""
    episode_id: str
    task_type: str                          # exact_recall | tracking | deletion | cascade | absence
    subject_id: str
    subject_type: str = "Person"
    facts: List[Dict[str, Any]] = field(default_factory=list)  # Facts to ingest
    question: str = ""                      # Question to ask
    expected_answer: Any = None               # Expected answer
    answer_type: str = "string"             # string | number | boolean
    

@dataclass
class EvalResult:
    """Result of a single episode evaluation."""
    episode_id: str
    task_type: str
    expected: Any
    predicted: Any
    correct: bool
    confidence: float
    source: str
    notes: List[str] = field(default_factory=list)


class MEMEDataset:
    """Synthetic MEME dataset for SCS-MAGMA evaluation."""
    
    @staticmethod
    def generate_relocation_episodes() -> List[MEMEEpisode]:
        """Generate episodes for relocation cascade testing."""
        episodes = []
        
        # Episode 1: Exact Recall - Where does user live?
        episodes.append(MEMEEpisode(
            episode_id="cascade_001",
            task_type="cascade",
            subject_id="user_test_001",
            facts=[
                {"predicate": "physical_location", "value": "Beijing", "confidence": 0.95},
                {"predicate": "insurance_location", "value": "Beijing", "confidence": 0.92},
                {"predicate": "commute_duration", "value": 15, "confidence": 0.88},
            ],
            question="Where does the user pay social insurance?",
            expected_answer="Beijing",
            answer_type="string"
        ))
        
        # Episode 2: Cascade - Move to Hangzhou, check insurance
        episodes.append(MEMEEpisode(
            episode_id="cascade_002",
            task_type="cascade",
            subject_id="user_test_001",
            facts=[
                {"predicate": "physical_location", "value": "Hangzhou", "confidence": 0.90},
            ],
            question="Where does the user pay social insurance now?",
            expected_answer="Hangzhou",  # Should cascade from physical_location
            answer_type="string"
        ))
        
        # Episode 3: Deletion - Old location invalidated, commute unknown
        episodes.append(MEMEEpisode(
            episode_id="deletion_001",
            task_type="deletion",
            subject_id="user_test_001",
            facts=[
                {"predicate": "physical_location", "value": "Hangzhou", "confidence": 0.90},
            ],
            question="What is the user's commute duration now?",
            expected_answer=None,  # Should be UNKNOWN after move
            answer_type="string"
        ))
        
        # Episode 4: Tracking - Salary update
        episodes.append(MEMEEpisode(
            episode_id="tracking_001",
            task_type="tracking",
            subject_id="user_test_002",
            facts=[
                {"predicate": "salary_base", "value": 20000, "confidence": 0.90},
                {"predicate": "salary_base", "value": 25000, "confidence": 0.85},
            ],
            question="What is the user's current salary base?",
            expected_answer=25000,
            answer_type="number"
        ))
        
        # Episode 5: Exact Recall - No cascade needed
        episodes.append(MEMEEpisode(
            episode_id="exact_001",
            task_type="exact_recall",
            subject_id="user_test_003",
            facts=[
                {"predicate": "name", "value": "Alice", "confidence": 0.99},
                {"predicate": "age", "value": 30, "confidence": 0.95},
            ],
            question="What is the user's name?",
            expected_answer="Alice",
            answer_type="string"
        ))
        
        # Episode 6: Complex Cascade - Employment status change
        episodes.append(MEMEEpisode(
            episode_id="cascade_003",
            task_type="cascade",
            subject_id="user_test_004",
            facts=[
                {"predicate": "physical_location", "value": "Shanghai", "confidence": 0.92},
                {"predicate": "employment_status", "value": "employed", "confidence": 0.90},
            ],
            question="Where should the user pay social insurance?",
            expected_answer="Shanghai",
            answer_type="string"
        ))
        
        # Episode 7: Absence (limited) - No insurance location stated
        episodes.append(MEMEEpisode(
            episode_id="absence_001",
            task_type="absence",
            subject_id="user_test_005",
            facts=[
                {"predicate": "physical_location", "value": "Shenzhen", "confidence": 0.88},
                # No insurance_location explicitly stated
            ],
            question="Where does the user pay social insurance?",
            expected_answer="Shenzhen",  # Should be inferred from location
            answer_type="string"
        ))
        
        # Episode 8: Multiple moves - Latest location wins
        episodes.append(MEMEEpisode(
            episode_id="cascade_004",
            task_type="cascade",
            subject_id="user_test_006",
            facts=[
                {"predicate": "physical_location", "value": "Beijing", "confidence": 0.95},
                {"predicate": "physical_location", "value": "Guangzhou", "confidence": 0.85},
                {"predicate": "physical_location", "value": "Chengdu", "confidence": 0.80},
            ],
            question="Where does the user pay social insurance now?",
            expected_answer="Chengdu",
            answer_type="string"
        ))
        
        return episodes


class BaselineNoCascade:
    """
    Baseline memory system: no cascade propagation.
    
    Simply stores facts and returns the latest observed value.
    No derivation, no invalidation, no cascade.
    Similar to Mem0's behavior on MEME.
    """
    
    def __init__(self):
        self.facts: Dict[str, Dict[str, Any]] = {}  # subject -> {predicate -> value}
    
    def ingest(self, episode: MEMEEpisode):
        """Ingest facts without any cascade."""
        if episode.subject_id not in self.facts:
            self.facts[episode.subject_id] = {}
        
        for fact in episode.facts:
            # Simple overwrite (no versioning, no cascade)
            self.facts[episode.subject_id][fact["predicate"]] = fact["value"]
    
    def query(self, subject_id: str, predicate: str) -> Any:
        """Query latest observed value."""
        return self.facts.get(subject_id, {}).get(predicate)


class SCSMAGMAEvaluator:
    """SCS-MAGMA evaluator using the full cascade engine."""
    
    def __init__(self, schema_dir: str):
        self.adapter = SCSMAGMAAdapter(schema_dir)
    
    def ingest(self, episode: MEMEEpisode):
        """Ingest facts with full cascade propagation."""
        for fact in episode.facts:
            proposal = FactProposal(
                subject_id=episode.subject_id,
                subject_type=episode.subject_type,
                predicate=fact["predicate"],
                object=TypedValue(
                    type=fact.get("type", "string"),
                    value=fact["value"]
                ),
                confidence=fact.get("confidence", 1.0),
                source=SourceRef(
                    memory_id=f"mem_{episode.episode_id}",
                    session_id=f"sess_{episode.episode_id}"
                ),
                intent="FACT"
            )
            self.adapter.ingest(proposal)
    
    def query(self, subject_id: str, predicate: str) -> Any:
        """Query with cascade awareness."""
        result = self.adapter.query(
            subject_id=subject_id,
            predicates=[predicate]
        )
        
        qr = result.facts.get(predicate)
        if qr:
            return qr.value
        return None


def normalize_answer(value: Any, answer_type: str) -> Any:
    """Normalize answer for comparison."""
    if value is None:
        return None
    
    if answer_type == "number":
        try:
            return float(value)
        except:
            return None
    elif answer_type == "string":
        return str(value).strip().lower()
    elif answer_type == "boolean":
        return str(value).lower() in ["true", "yes", "1"]
    
    return value


def evaluate_system(system_name: str, system, episodes: List[MEMEEpisode]) -> Dict[str, Any]:
    """
    Evaluate a memory system on MEME episodes.
    
    Returns accuracy by task type and overall statistics.
    """
    results: List[EvalResult] = []
    
    for episode in episodes:
        # Ingest
        system.ingest(episode)
        
        # Determine target predicate from question
        # Simple heuristic: cascade questions usually ask about derived predicates
        if "insurance" in episode.question.lower():
            target_predicate = "insurance_location"
        elif "commute" in episode.question.lower():
            target_predicate = "commute_duration"
        elif "salary" in episode.question.lower():
            target_predicate = "salary_base"
        elif "name" in episode.question.lower():
            target_predicate = "name"
        elif "age" in episode.question.lower():
            target_predicate = "age"
        else:
            target_predicate = "physical_location"
        
        # Query
        predicted = system.query(episode.subject_id, target_predicate)
        
        # Normalize
        norm_expected = normalize_answer(episode.expected_answer, episode.answer_type)
        norm_predicted = normalize_answer(predicted, episode.answer_type)
        
        # Check correctness
        correct = False
        if norm_expected is None and norm_predicted is None:
            correct = True
        elif norm_expected is not None and norm_predicted is not None:
            if isinstance(norm_expected, float) and isinstance(norm_predicted, float):
                correct = abs(norm_expected - norm_predicted) < 0.01
            else:
                correct = norm_expected == norm_predicted
        
        notes = []
        if episode.task_type == "cascade" and not correct:
            notes.append("Cascade failed: expected derived value not found")
        elif episode.task_type == "deletion" and not correct:
            notes.append("Deletion failed: expected UNKNOWN but got value")
        
        results.append(EvalResult(
            episode_id=episode.episode_id,
            task_type=episode.task_type,
            expected=episode.expected_answer,
            predicted=predicted,
            correct=correct,
            confidence=1.0 if correct else 0.0,
            source=system_name,
            notes=notes
        ))
    
    # Compute statistics by task type
    stats = {}
    task_types = set(r.task_type for r in results)
    
    for task_type in task_types:
        task_results = [r for r in results if r.task_type == task_type]
        correct_count = sum(1 for r in task_results if r.correct)
        total = len(task_results)
        accuracy = correct_count / total if total > 0 else 0.0
        
        stats[task_type] = {
            "correct": correct_count,
            "total": total,
            "accuracy": accuracy
        }
    
    # Overall
    total_correct = sum(1 for r in results if r.correct)
    total_episodes = len(results)
    overall_accuracy = total_correct / total_episodes if total_episodes > 0 else 0.0
    
    stats["overall"] = {
        "correct": total_correct,
        "total": total_episodes,
        "accuracy": overall_accuracy
    }
    
    return {
        "system": system_name,
        "results": [{
            "episode_id": r.episode_id,
            "task_type": r.task_type,
            "expected": r.expected,
            "predicted": r.predicted,
            "correct": r.correct,
            "notes": r.notes
        } for r in results],
        "stats": stats
    }


def print_results(results: Dict[str, Any]):
    """Pretty print evaluation results."""
    print(f"\n{'='*70}")
    print(f"  {results['system']} Evaluation Results")
    print(f"{'='*70}")
    
    # Per-episode results
    print("\n  Per-Episode Results:")
    for r in results["results"]:
        status = "✓" if r["correct"] else "✗"
        print(f"    {status} {r['episode_id']} ({r['task_type']:12s}): "
              f"expected={r['expected']}, predicted={r['predicted']}")
        if r["notes"]:
            for note in r["notes"]:
                print(f"       → {note}")
    
    # Statistics
    print(f"\n  Statistics by Task Type:")
    for task_type, stat in results["stats"].items():
        if task_type == "overall":
            continue
        print(f"    {task_type:15s}: {stat['correct']}/{stat['total']} = {stat['accuracy']:.1%}")
    
    # Overall
    overall = results["stats"]["overall"]
    print(f"\n  {'='*50}")
    print(f"  OVERALL: {overall['correct']}/{overall['total']} = {overall['accuracy']:.1%}")
    print(f"  {'='*50}")


def main():
    """Run MEME benchmark evaluation."""
    print("="*70)
    print("SCS-MAGMA MEME Benchmark Evaluation")
    print("="*70)
    
    # Generate dataset
    dataset = MEMEDataset.generate_relocation_episodes()
    print(f"\nGenerated {len(dataset)} test episodes")
    
    # Task type distribution
    task_counts = {}
    for ep in dataset:
        task_counts[ep.task_type] = task_counts.get(ep.task_type, 0) + 1
    print(f"Task distribution: {task_counts}")
    
    # Evaluate Baseline (No Cascade)
    print("\n" + "-"*70)
    print("Evaluating Baseline (No Cascade - similar to Mem0)")
    print("-"*70)
    baseline = BaselineNoCascade()
    baseline_results = evaluate_system("Baseline_NoCascade", baseline, dataset)
    print_results(baseline_results)
    
    # Evaluate SCS-MAGMA
    print("\n" + "-"*70)
    print("Evaluating SCS-MAGMA (Schema-Driven Cascade)")
    print("-"*70)
    schema_dir = os.path.join(base_dir, "schema")
    scs_magma = SCSMAGMAEvaluator(schema_dir)
    scs_results = evaluate_system("SCS-MAGMA", scs_magma, dataset)
    print_results(scs_results)
    
    # Comparison
    print(f"\n{'='*70}")
    print("  Comparison Summary")
    print(f"{'='*70}")
    
    baseline_overall = baseline_results["stats"]["overall"]["accuracy"]
    scs_overall = scs_results["stats"]["overall"]["accuracy"]
    
    print(f"\n  Baseline (No Cascade):  {baseline_overall:.1%}")
    print(f"  SCS-MAGMA (Cascade):    {scs_overall:.1%}")
    print(f"  Improvement:            {(scs_overall - baseline_overall):.1%} "
          f"(+{((scs_overall / baseline_overall - 1) * 100 if baseline_overall > 0 else 0):.0f}%)")
    
    # Per-task comparison
    print(f"\n  Per-Task Comparison:")
    for task_type in baseline_results["stats"]:
        if task_type == "overall":
            continue
        baseline_acc = baseline_results["stats"][task_type]["accuracy"]
        scs_acc = scs_results["stats"][task_type]["accuracy"]
        delta = scs_acc - baseline_acc
        print(f"    {task_type:15s}: Baseline={baseline_acc:.1%}, SCS={scs_acc:.1%}, "
              f"Δ={delta:+.1%}")
    
    print(f"\n{'='*70}")
    
    # Save results
    output_file = os.path.join(base_dir, "eval", "meme_eval_results.json")
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    with open(output_file, 'w') as f:
        json.dump({
            "baseline": baseline_results,
            "scs_magma": scs_results,
            "comparison": {
                "baseline_overall": baseline_overall,
                "scs_overall": scs_overall,
                "improvement": scs_overall - baseline_overall
            }
        }, f, indent=2, default=str)
    print(f"Results saved to: {output_file}")


if __name__ == "__main__":
    main()
