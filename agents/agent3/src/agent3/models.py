from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional


FieldStatus = Literal["match", "mismatch", "missing_in_doc", "unverifiable"]
DecisionStatus = Literal["heuristic_resolved", "fallback_to_rag"]


@dataclass
class FieldComparison:
    """
    Field-level comparison result between I-129 form and supplementary docs.
    """
    field_path: str
    i129_value: Optional[str]
    per_doc_values: Dict[str, Optional[str]]  # doc_type -> value
    status: FieldStatus
    reasons: List[str] = field(default_factory=list)


@dataclass
class Agent3Decision:
    """
    Final decision returned by Agent 3.
    """
    case_id: str
    status: DecisionStatus
    reasons: List[str]
    field_comparisons: List[FieldComparison]
