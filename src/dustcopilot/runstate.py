"""Per-document checkpointing so every stage is resumable.

State is a small JSON file mapping doc_id -> stage flags. Any stage can ask
"is this doc already done?" and skip it, which means a run interrupted at the
80th document resumes at the 80th, not the 1st. Writes are atomic (temp file +
replace) so a crash mid-write cannot corrupt the state.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict


@dataclass
class RunState:
    path: Path
    docs: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> "RunState":
        if path.exists():
            data = json.loads(path.read_text())
            return cls(path=path, docs=data.get("docs", {}))
        return cls(path=path, docs={})

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps({"docs": self.docs}, indent=2, sort_keys=True))
        os.replace(tmp, self.path)  # atomic on POSIX

    def mark(self, doc_id: str, stage: str, value: Any = True) -> None:
        self.docs.setdefault(doc_id, {})[stage] = value

    def get(self, doc_id: str, stage: str, default: Any = None) -> Any:
        return self.docs.get(doc_id, {}).get(stage, default)

    def is_done(self, doc_id: str, stage: str) -> bool:
        return bool(self.get(doc_id, stage, False))
