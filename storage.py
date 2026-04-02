"""
storage.py - Save and load scraped data in multiple formats.
"""

import csv
import json
import logging
import os
from datetime import datetime
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)


class Storage:
    """
    Persist scraped data to disk in JSON or CSV format.

    Features:
    - Save / load JSON
    - Save / load CSV
    - Append to existing files
    - Auto-timestamped filenames
    - Deduplication support
    """

    def __init__(self, output_dir: str = "output"):
        """
        Args:
            output_dir: Directory to save output files (created if missing)
        """
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def _path(self, filename: str) -> str:
        return os.path.join(self.output_dir, filename)

    def _timestamped(self, prefix: str, ext: str) -> str:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{prefix}_{ts}.{ext}"

    # ── JSON ───────────────────────────────────────────────────────────────────

    def save_json(self, data: Any, filename: Optional[str] = None, indent: int = 2) -> str:
        """
        Save data as a JSON file.

        Args:
            data: Any JSON-serializable data
            filename: Output filename (auto-generated if None)
            indent: JSON indentation level

        Returns:
            Full path to the saved file
        """
        if filename is None:
            filename = self._timestamped("data", "json")
        path = self._path(filename)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=indent, ensure_ascii=False, default=str)
        logger.info(f"Saved JSON → {path} ({len(data) if hasattr(data, '__len__') else 1} records)")
        return path

    def load_json(self, filename: str) -> Any:
        """Load data from a JSON file."""
        path = self._path(filename)
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def append_json(self, new_data: List[Dict], filename: str) -> str:
        """
        Append new records to an existing JSON array file.
        Creates the file if it doesn't exist.
        """
        path = self._path(filename)
        existing = []
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                existing = json.load(f)
        existing.extend(new_data)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(existing, f, indent=2, ensure_ascii=False, default=str)
        logger.info(f"Appended {len(new_data)} records → {path} (total: {len(existing)})")
        return path

    # ── CSV ────────────────────────────────────────────────────────────────────

    def save_csv(self, data: List[Dict], filename: Optional[str] = None, fieldnames: Optional[List[str]] = None) -> str:
        """
        Save a list of dicts as a CSV file.

        Args:
            data: List of row dicts
            filename: Output filename (auto-generated if None)
            fieldnames: Column order (inferred from data if None)

        Returns:
            Full path to the saved file
        """
        if not data:
            logger.warning("No data to save.")
            return ""
        if filename is None:
            filename = self._timestamped("data", "csv")
        path = self._path(filename)

        fields = fieldnames or list(data[0].keys())
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(data)
        logger.info(f"Saved CSV → {path} ({len(data)} rows)")
        return path

    def load_csv(self, filename: str) -> List[Dict[str, str]]:
        """Load a CSV file as a list of dicts."""
        path = self._path(filename)
        with open(path, "r", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def append_csv(self, new_data: List[Dict], filename: str, fieldnames: Optional[List[str]] = None) -> str:
        """Append rows to an existing CSV (writes header only if file is new)."""
        path = self._path(filename)
        fields = fieldnames or list(new_data[0].keys()) if new_data else []
        file_exists = os.path.exists(path)
        with open(path, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            if not file_exists:
                writer.writeheader()
            writer.writerows(new_data)
        logger.info(f"Appended {len(new_data)} rows → {path}")
        return path

    # ── Deduplication ──────────────────────────────────────────────────────────

    def deduplicate(self, data: List[Dict], key: str) -> List[Dict]:
        """
        Remove duplicate records based on a key field.

        Args:
            data: List of row dicts
            key: Field name to deduplicate on

        Returns:
            Deduplicated list (first occurrence kept)
        """
        seen = set()
        result = []
        for row in data:
            val = row.get(key)
            if val not in seen:
                seen.add(val)
                result.append(row)
        removed = len(data) - len(result)
        if removed:
            logger.info(f"Deduplication removed {removed} duplicates on key='{key}'")
        return result

    # ── Utility ────────────────────────────────────────────────────────────────

    def list_files(self) -> List[str]:
        """List all files in the output directory."""
        return os.listdir(self.output_dir)

    def __repr__(self):
        return f"Storage(output_dir='{self.output_dir}', files={len(self.list_files())})"
