from __future__ import annotations

import csv
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from state import Candidate, mask_email, mask_phone


class LocalStorage:
    """Very simple JSONL storage for submitted candidates.

    Files are written under `.data/submissions.jsonl`. Each line is a JSON object
    containing the submission data and a timestamp.
    """

    def __init__(self, base_dir: str | os.PathLike[str] | None = None) -> None:
        self.base_dir = Path(base_dir or ".data").resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.file_path = self.base_dir / "submissions.jsonl"

    def save_submission(self, data: Dict[str, Any]) -> None:
        record = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "data": data,
        }
        with self.file_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def save_candidate(candidate: Candidate, path: str = "data.json") -> None:
    """Append an anonymized candidate record to a JSON array file.

    Ensures the target file exists. No raw emails or phones are saved.
    """

    file_path = Path(path)
    _ensure_parent(file_path)

    record: Dict[str, Any] = {
        "name": candidate.name,
        "email_masked": mask_email(candidate.email),
        "phone_masked": mask_phone(candidate.phone),
        "experience_years": candidate.experience_years,
        "desired_positions": list(candidate.desired_positions or []),
        "location": candidate.location,
        "tech_stack": list(candidate.tech_stack or []),
        "questions": list(candidate.questions or []),
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }

    if not file_path.exists() or file_path.stat().st_size == 0:
        data: List[Dict[str, Any]] = [record]
    else:
        try:
            with file_path.open("r", encoding="utf-8") as f:
                content = f.read().strip()
                data = json.loads(content) if content else []
            if not isinstance(data, list):
                data = []
        except Exception:
            data = []
        data.append(record)

    with file_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def export_csv(path: str = "data.csv", source_json: str = "data.json") -> None:
    """Export anonymized records from JSON array file to CSV.

    The CSV will contain only masked contact fields.
    """

    json_path = Path(source_json)
    if not json_path.exists() or json_path.stat().st_size == 0:
        # Create empty CSV with headers
        headers = [
            "name",
            "email_masked",
            "phone_masked",
            "experience_years",
            "desired_positions",
            "location",
            "tech_stack",
            "questions",
            "timestamp",
        ]
        with Path(path).open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
        return

    with json_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
        if not isinstance(data, list):
            data = []

    headers = [
        "name",
        "email_masked",
        "phone_masked",
        "experience_years",
        "desired_positions",
        "location",
        "tech_stack",
        "questions",
        "timestamp",
    ]

    with Path(path).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        for item in data:
            row = dict(item)
            # Flatten list fields
            for key in ["desired_positions", "tech_stack", "questions"]:
                value = row.get(key)
                if isinstance(value, list):
                    row[key] = "; ".join(str(x) for x in value)
            writer.writerow({k: row.get(k) for k in headers})


