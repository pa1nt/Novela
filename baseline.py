"""The novel bible — the book's fixed facts, entered as JSON, sent every turn.

``prepare`` in ``graph.py`` only forwards the last ``settings.history_window``
messages, so anything established early in a long conversation eventually falls
out of context. The system message does not: it is rebuilt from ``ChatState``
every turn. Facts that must survive the whole novel go here.

``parse`` validates what the writer typed, ``render`` turns it into the block
that rides in the system prompt, ``summary`` is the one-line confirmation shown
in the sidebar. The schema is deliberately lenient — every key is optional and
unknown keys are rendered too, so fields can be invented without touching this
file.
"""

from __future__ import annotations

import json
from typing import Any

HEADER = (
    "STORY BIBLE — established facts for this novel. Treat as canon: do not "
    "contradict it, and do not restate it back to the reader."
)

# Rendered in this order. Anything else the writer adds follows, in their order.
KNOWN_KEYS = (
    "title",
    "premise",
    "setting",
    "voice",
    "characters",
    "notes",
    "current_event",   # last on purpose — it is what the next scene starts from
)

# Labels for the fields inside a character. Anything else uses the key itself.
CHARACTER_LABELS = {
    "appearance": "Looks",
    "want": "Wants",
    "need": "Needs",
    "flaw": "Flaw",
    "voice": "Speaks",
    "relationships": "With",
}

TEMPLATE = """{
  "title": "Ashfall",
  "premise": "A courier who memorises letters she cannot read carries one that names her own village as the next to burn.",
  "setting": "The Vane valley, sixty years after the collapse — nine towns strung along a dead river, ash on everything. Reading is a Registry privilege; being caught with a book costs a hand.",
  "voice": "Third limited, Mara only, past tense. Spare and physical, dry humour under pressure.",
  "characters": [
    {
      "name": "Mara Vesk",
      "role": "protagonist",
      "appearance": "Late twenties, ash-blonde hair cut short with a knife, a courier's burn scar across the left wrist. Walks like she is still carrying the satchel.",
      "want": "To finish the run and be paid",
      "flaw": "Cannot leave a thing unremembered",
      "voice": "Short sentences. Answers questions with questions."
    },
    {
      "name": "Iyen Solt",
      "role": "antagonist",
      "appearance": "Sixty, heavy through the shoulders, Registry grey worn soft at the elbows. Ink under every fingernail.",
      "want": "To keep the Registry's monopoly on reading intact",
      "flaw": "Believes he is protecting her",
      "voice": "Courteous, unhurried, uses her full name"
    }
  ],
  "notes": [
    "No flashback scenes — the past arrives only in dialogue or object",
    "Nobody explains the collapse; the characters have no word for it",
    "It has not rained in the valley since spring"
  ],
  "current_event": "Dawn at the mill. Mara has the letter open in her lap and the fire is still hot enough to take it."
}"""


# ---------------------------------------------------------------- validation
def parse(text: str) -> tuple[dict | None, str]:
    """``(data, error)``. Empty input is not an error — it just has no bible."""
    if not text.strip():
        return None, ""

    try:
        data = json.loads(text)
    except json.JSONDecodeError as err:
        return None, f"Invalid JSON: {err.msg} (line {err.lineno}, column {err.colno})."

    if not isinstance(data, dict):
        # Name the JSON type, not the Python one — this is JSON the writer is editing.
        names = {list: "an array", str: "a string", bool: "a boolean",
                 int: "a number", float: "a number", type(None): "null"}
        found = names.get(type(data), f"a {type(data).__name__}")
        return None, f"The bible must be a JSON object — {{ … }} — not {found}."

    return data, ""


def parse_reply(text: str) -> tuple[dict | None, str]:
    """``parse`` for a model's answer: tolerates code fences and prose around it."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None, "The model did not return a JSON object."
    return parse(text[start : end + 1])


def merge_kept(old: dict, new: dict) -> dict:
    """``new``, plus any top-level key of ``old`` the model dropped.

    The prompt says to keep every key; this makes sure a forgotten one is not
    silently lost when the update is applied.
    """
    merged = dict(new)
    for key, value in old.items():
        if key not in merged:
            merged[key] = value

    # Same for characters: the prompt says never delete one, so any the model left
    # out go back on the end of the cast.
    if isinstance(merged.get("characters"), list) and isinstance(old.get("characters"), list):
        kept = set(_names(merged))
        merged["characters"] = merged["characters"] + [
            c for c in old["characters"] if _name(c) and _name(c) not in kept
        ]

    # And notes: existing canon stays unless the writer cuts it.
    if isinstance(merged.get("notes"), list) and isinstance(old.get("notes"), list):
        merged["notes"] = [n for n in old["notes"] if n not in merged["notes"]] + merged["notes"]

    if "current_event" in merged:                      # keep "Now" last
        merged["current_event"] = merged.pop("current_event")
    return merged


def _name(entry: Any) -> str:
    """A cast entry's name; a bare string is its own name."""
    value = entry.get("name") if isinstance(entry, dict) else entry
    return str(value or "").strip()


def _names(data: dict) -> list[str]:
    cast = data.get("characters")
    if not isinstance(cast, list):
        return []
    return [name for name in map(_name, cast) if name]


def changes(old: dict, new: dict) -> list[str]:
    """What an update would change, one line each, for the review panel."""
    lines: list[str] = []

    old_cast = {
        str(c.get("name", "")).strip(): c
        for c in (old.get("characters") or []) if isinstance(c, dict)
    }
    old_names, new_names = _names(old), _names(new)
    added = [n for n in new_names if n not in old_names]
    edited = [
        n for c in (new.get("characters") or []) if isinstance(c, dict)
        for n in [str(c.get("name", "")).strip()]
        if n in old_cast and c != old_cast[n]
    ]
    if added:
        lines.append("New characters: " + ", ".join(added))
    if edited:
        lines.append("Updated characters: " + ", ".join(edited))

    old_notes = set(map(str, old.get("notes") or []))
    new_notes = [n for n in map(str, new.get("notes") or []) if n not in old_notes]
    if new_notes:
        lines.append(f"{len(new_notes)} new note{'s' * (len(new_notes) != 1)}")

    for key in [k for k in new if k not in ("characters", "notes")]:
        if key not in old:
            lines.append(f"Added `{key}`")
        elif new[key] != old[key]:
            lines.append(f"Changed `{key}`")
    return lines


def summary(data: dict) -> str:
    """The one-line confirmation under the text area."""
    bits = [str(data.get("title") or "Untitled")]

    characters = data.get("characters")
    if isinstance(characters, list) and characters:
        bits.append(f"{len(characters)} character{'s' * (len(characters) != 1)}")

    extra = [k for k in data if k not in KNOWN_KEYS]
    if extra:
        bits.append(f"{len(extra)} custom field{'s' * (len(extra) != 1)}")

    return " · ".join(bits)


# ----------------------------------------------------------------- rendering
def _empty(value: Any) -> bool:
    """Half-filled templates are normal; empty fields should not reach the model."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, dict):
        return not any(not _empty(v) for v in value.values())
    if isinstance(value, list):
        return not any(not _empty(v) for v in value)
    return False


def _label(key: str) -> str:
    return key.replace("_", " ").capitalize()


def _inline(value: Any) -> str:
    """Any value flattened onto one line. Nested shapes join with a middot."""
    if isinstance(value, dict):
        return " · ".join(_inline(v) for v in value.values() if not _empty(v))
    if isinstance(value, list):
        return " · ".join(_inline(v) for v in value if not _empty(v))
    return str(value).strip()


def _character(entry: Any) -> str:
    """One cast entry. Accepts a plain string as well as the full object."""
    if not isinstance(entry, dict):
        return f"  - {_inline(entry)}"

    name = str(entry.get("name") or "Unnamed").strip()
    role = str(entry.get("role") or "").strip()
    head = f"  - {name}" + (f" — {role}" if role else "")

    # Everything else on the character, in whatever order it was written.
    tail = [
        f"{CHARACTER_LABELS.get(k, _label(k))}: {_inline(v)}"
        for k, v in entry.items()
        if k not in ("name", "role") and not _empty(v)
    ]
    return head + "".join(f"\n      {line}" for line in tail)


def _section(key: str, value: Any) -> list[str]:
    """The lines one top-level field contributes."""
    if key == "characters":
        items = value if isinstance(value, list) else [value]
        return ["Characters:"] + [_character(c) for c in items if not _empty(c)]

    if key == "current_event":
        return [f"Now: {_inline(value)}"]

    if isinstance(value, dict):
        return [f"{_label(key)}:"] + [
            f"  - {_label(k)}: {_inline(v)}" for k, v in value.items() if not _empty(v)
        ]

    if isinstance(value, list):
        return [f"{_label(key)}:"] + [
            f"  - {_inline(v)}" for v in value if not _empty(v)
        ]

    return [f"{_label(key)}: {_inline(value)}"]


def render(data: dict | None) -> str:
    """The bible as a labelled outline, ready to append to the system prompt.

    Not raw JSON on purpose: pretty JSON in a system message nudges the model into
    answering in the same list-shaped register, and the outline is cheaper per turn.
    """
    if not data:
        return ""

    # Known keys first, then invented ones, then "Now:" — whatever else the writer
    # added, the scene about to be written stays the last thing the model reads.
    ordered = [k for k in KNOWN_KEYS if k in data and k != "current_event"]
    ordered += [k for k in data if k not in KNOWN_KEYS]
    ordered += ["current_event"] if "current_event" in data else []

    blocks = [_section(k, data[k]) for k in ordered if not _empty(data.get(k))]
    if not blocks:
        return ""

    return HEADER + "\n\n" + "\n\n".join("\n".join(block) for block in blocks)
