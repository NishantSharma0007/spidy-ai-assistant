"""Local, durable memory for Spidy.

The public API and JSON shape remain compatible with older Spidy versions.
Memory is stored locally in ``spidy_memory.json`` and is never sent anywhere
except when the caller supplies it to the local Ollama model.
"""

from __future__ import annotations

import json
import re
import threading
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any


MEMORY_FILE = Path(__file__).resolve().parent / "spidy_memory.json"
_LOCK = threading.RLock()


def _fresh_memory() -> dict[str, Any]:
    return {
        "user_name": "Nishant",
        "preferences": {},
        "facts": {},
        "updated_at": None,
    }


def _normalise_memory(data: Any) -> dict[str, Any]:
    defaults = _fresh_memory()
    if not isinstance(data, dict):
        data = {}

    result = {**defaults, **data}
    for collection in ("preferences", "facts"):
        if not isinstance(result.get(collection), dict):
            result[collection] = {}
    return result


def load_memory() -> dict[str, Any]:
    """Load saved memory, creating the default file when it is missing."""
    with _LOCK:
        if not MEMORY_FILE.exists():
            data = _fresh_memory()
            save_memory(data)
            return data

        try:
            with MEMORY_FILE.open("r", encoding="utf-8") as file:
                return _normalise_memory(json.load(file))
        except (json.JSONDecodeError, OSError) as error:
            print(f"[MEMORY LOAD ERROR] {error}")
            return _fresh_memory()


def save_memory(data: dict[str, Any] | None = None) -> bool:
    """Write memory atomically so an interrupted save cannot truncate it."""
    with _LOCK:
        if data is None:
            data = load_memory()
        if not isinstance(data, dict):
            raise TypeError("Memory data must be a dictionary.")

        saved = _normalise_memory(deepcopy(data))
        saved["updated_at"] = datetime.now().astimezone().isoformat(
            timespec="seconds"
        )
        temp_file = MEMORY_FILE.with_suffix(MEMORY_FILE.suffix + ".tmp")

        try:
            MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
            with temp_file.open("w", encoding="utf-8", newline="\n") as file:
                json.dump(saved, file, indent=2, ensure_ascii=False)
                file.write("\n")
            temp_file.replace(MEMORY_FILE)
            return True
        except OSError as error:
            print(f"[MEMORY SAVE ERROR] {error}")
            try:
                temp_file.unlink(missing_ok=True)
            except OSError:
                pass
            return False


def _next_key(collection: dict[str, Any], prefix: str) -> str:
    index = 1
    while f"{prefix}_{index}" in collection:
        index += 1
    return f"{prefix}_{index}"


def _split_statement(statement: str) -> tuple[str, str] | None:
    """Recognise an explicit ``key: value`` or ``key = value`` statement."""
    match = re.match(r"^\s*([^:=]{1,80}?)\s*[:=]\s*(.+?)\s*$", statement)
    if not match:
        return None
    key, value = match.groups()
    if not key.strip() or not value.strip():
        return None
    return key.strip(), value.strip()


def _remember(collection_name: str, prefix: str, key: Any, value: Any = None) -> str:
    data = load_memory()
    collection: dict[str, Any] = data[collection_name]

    if value is None:
        statement = str(key).strip()
        if not statement:
            return "Nothing to remember."
        pair = _split_statement(statement)
        if pair:
            key, value = pair
        else:
            if any(str(item).casefold() == statement.casefold() for item in collection.values()):
                return "Already saved."
            key = _next_key(collection, prefix)
            value = statement

    normalised_key = str(key).strip()
    if not normalised_key:
        return "Memory key cannot be empty."

    # Update a key case-insensitively instead of creating duplicate entries.
    existing_key = next(
        (item for item in collection if item.casefold() == normalised_key.casefold()),
        normalised_key,
    )
    unchanged = (
        existing_key in collection
        and str(collection[existing_key]).casefold() == str(value).casefold()
    )
    collection[existing_key] = value

    if not save_memory(data):
        return "Could not save the memory."
    return "Already saved." if unchanged else "Memory saved."


def remember_fact(key: Any, value: Any = None) -> str:
    """Save a fact as a statement or as a key/value pair."""
    return _remember("facts", "fact", key, value)


def remember_preference(key: Any, value: Any = None) -> str:
    """Save a preference as a statement or as a key/value pair."""
    return _remember("preferences", "preference", key, value)


def get_memory() -> dict[str, Any]:
    """Return the full, backwards-compatible memory structure."""
    return load_memory()


def search_memory(query: str) -> list[dict[str, str]]:
    """Return saved facts and preferences matching a case-insensitive query."""
    needle = str(query).strip().casefold()
    if not needle:
        return []

    data = load_memory()
    matches: list[dict[str, str]] = []
    for collection_name in ("facts", "preferences"):
        for key, value in data[collection_name].items():
            if needle in str(key).casefold() or needle in str(value).casefold():
                matches.append({
                    "category": collection_name[:-1],
                    "key": str(key),
                    "value": str(value),
                })
    return matches


def format_memory() -> str:
    """Format memory for the user without exposing internal JSON details."""
    data = load_memory()
    lines: list[str] = []

    user_name = str(data.get("user_name") or "").strip()
    if user_name:
        lines.append(f"Name: {user_name}")

    for heading, collection_name in (("Preferences", "preferences"), ("Facts", "facts")):
        values = data.get(collection_name, {})
        if values:
            lines.append(f"{heading}:")
            lines.extend(f"- {key}: {value}" for key, value in values.items())

    if not lines:
        return "Abhi koi saved preference ya fact nahi hai."
    return "\n".join(lines)


def forget_memory(key: Any = None) -> str:
    """Forget one matching key/value, or clear saved facts and preferences."""
    data = load_memory()

    if key is None or not str(key).strip():
        data["facts"] = {}
        data["preferences"] = {}
        return "Memory cleared." if save_memory(data) else "Could not clear memory."

    needle = str(key).strip().casefold()
    removed = False
    for collection_name in ("facts", "preferences"):
        collection = data[collection_name]
        for stored_key, stored_value in list(collection.items()):
            if (
                stored_key.casefold() == needle
                or str(stored_value).casefold() == needle
            ):
                del collection[stored_key]
                removed = True

    if not removed:
        return f"No saved memory found for: {key}"
    return "Memory forgotten." if save_memory(data) else "Could not update memory."


if __name__ == "__main__":
    print(format_memory())
