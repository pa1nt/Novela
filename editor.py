"""The bible as a form — what the sidebar shows once there is a bible to adjust.

``baseline.py`` owns the bible as data: validate it, render it into the system
message, summarise it. This module owns it as something to *edit*. Adjusting one
note should not mean keeping a JSON object balanced by hand, so the braces are off
the main path: a field per fact, a picker for the cast, and a row per note with an
✕ beside it. The JSON is still there, one expander down, for pasting a bible in or
copying one out.

How the state works, since with Streamlit that is the whole of the design:

* The seed stores — ``bible_spine``, ``char_seed``, ``note_seed``, ``bible_extra``
  — are the truth. ``current`` builds the bible from them and from nothing else.
* Widgets are a view onto the seeds. Whatever renders on a run is read back and
  committed to its seed immediately, which is what lets the cast picker show one
  character at a time: Streamlit discards the widget state of anything it did not
  render, and the seed is where that text has already gone.
* Rows are keyed by an id from ``bible_uid``, never by position. Deleting note 2 of
  5 must not slide note 3's text up into its box, and an id-keyed widget keeps its
  own value when the row above it disappears.
* Every widget key carries ``bible_nonce``, and ``replace`` bumps it. New keys mean
  new widgets, which take the new values instead of handing back what was typed
  into the old ones — the only reliable way to load a bible over a form already on
  screen.

That last point is why ``replace`` can be called from anywhere in the run: it
writes seeds, never widget keys, so the old "write it before the text area exists"
ordering rule is gone.
"""

from __future__ import annotations

from typing import Any

import streamlit as st

import baseline

# The fields that describe the book rather than the cast. ``title`` is a one-liner
# and gets its own input; these three run long enough to want a box.
# (key, label, placeholder, height)
SPINE_AREAS: tuple[tuple[str, str, str, int], ...] = (
    ("premise", "Premise", "Who wants what, and what stands in the way", 80),
    ("setting", "Setting", "Place, period, and the rules of this world", 80),
    ("voice", "Voice", "Third limited, past tense, dry", 68),
)

# One row per field on a character, in the order they are edited. Placeholders are
# written as behaviour rather than adjectives — that is what the next scene can
# actually act on.
# (key, multiline, placeholder)
CHARACTER_FIELDS: tuple[tuple[str, bool, str], ...] = (
    ("name", False, "Mara Vesk"),
    ("role", False, "protagonist"),
    ("appearance", True, "Late twenties, ash-blonde cut short with a knife, a burn scar on the left wrist"),
    ("want", False, "To finish the run and be paid"),
    ("flaw", False, "Cannot leave a thing unremembered"),
    ("voice", True, "Short sentences. Answers questions with questions."),
)

_CHARACTER_KEYS = frozenset(field for field, *_ in CHARACTER_FIELDS)
_SPINE_KEYS = ("title",) + tuple(field for field, *_ in SPINE_AREAS) + ("current_event",)


# --------------------------------------------------------------------- state
def init_state() -> None:
    """Called once from ``app.init_state``, before anything reads the form."""
    ss = st.session_state
    ss.setdefault("bible_nonce", 0)      # bumped by `replace`; baked into every key
    ss.setdefault("bible_uid", 0)        # row ids, never reused
    ss.setdefault("bible_spine", {})     # title, premise, setting, voice, current_event
    ss.setdefault("bible_extra", {})     # top-level keys this form has no widget for
    ss.setdefault("char_ids", [])
    ss.setdefault("char_seed", {})       # id -> character dict
    ss.setdefault("note_ids", [])
    ss.setdefault("note_seed", {})       # id -> note string


def _uid() -> int:
    st.session_state.bible_uid += 1
    return st.session_state.bible_uid


def _key(*parts: Any) -> str:
    """A widget key for this generation of the form."""
    tail = "_".join(str(part) for part in parts)
    return f"bible{st.session_state.bible_nonce}_{tail}"


def _flat(value: Any) -> str:
    """Any value as one line of text — the form's boxes only hold strings.

    A generated bible occasionally comes back with a list where a sentence was
    asked for. Joining it beats dropping it: the writer can see what arrived and
    cut it down.
    """
    if value is None:
        return ""
    if isinstance(value, dict):
        return " · ".join(part for part in map(_flat, value.values()) if part)
    if isinstance(value, (list, tuple)):
        return " · ".join(part for part in map(_flat, value) if part)
    return str(value).strip()


def _as_character(entry: Any) -> dict[str, Any]:
    """One cast entry as editable strings. A bare string becomes a name.

    Anything that is not text — a nested object under ``relationships``, say — is
    carried through untouched rather than flattened into a box it does not fit.
    """
    if not isinstance(entry, dict):
        return {"name": _flat(entry)}
    return {
        key: _flat(value) if isinstance(value, (str, int, float, type(None))) else value
        for key, value in entry.items()
    }


def _sequence(value: Any) -> list[Any]:
    """``characters`` and ``notes`` should be arrays; tolerate a bare value."""
    if value is None or value == "":
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def replace(data: dict | None) -> None:
    """Load ``data`` into the form, discarding whatever was in it.

    Every wholesale change comes through here — generated, template, pasted,
    cleared — so ids are minted and the nonce moves in one place.
    """
    ss = st.session_state
    data = data or {}

    ss.bible_spine = {key: _flat(data.get(key)) for key in _SPINE_KEYS}

    ss.char_ids, ss.char_seed = [], {}
    for entry in _sequence(data.get("characters")):
        cid = _uid()
        ss.char_ids.append(cid)
        ss.char_seed[cid] = _as_character(entry)

    ss.note_ids, ss.note_seed = [], {}
    for note in _sequence(data.get("notes")):
        nid = _uid()
        ss.note_ids.append(nid)
        ss.note_seed[nid] = _flat(note)

    # Anything the model or the writer invented stays in the bible untouched. It
    # has no widget here; the JSON expander is where it gets edited.
    ss.bible_extra = {k: v for k, v in data.items() if k not in baseline.KNOWN_KEYS}

    ss.bible_nonce += 1


# ---------------------------------------------------------------- the bible
def _trim(entry: dict | None) -> dict:
    """A character with its blank fields dropped; blank all through means gone."""
    if not entry:
        return {}
    return {
        key: value.strip() if isinstance(value, str) else value
        for key, value in entry.items()
        if not isinstance(value, str) or value.strip()
    }


def current() -> dict:
    """The bible as the form now stands, ordered the way ``baseline`` renders it.

    Blank boxes are left out rather than sent as empty strings: an empty row on
    screen is one being filled in, not a fact about the novel.
    """
    ss = st.session_state
    out: dict[str, Any] = {}

    for key in ("title",) + tuple(field for field, *_ in SPINE_AREAS):
        if ss.bible_spine.get(key, "").strip():
            out[key] = ss.bible_spine[key].strip()

    cast = [trimmed for trimmed in (_trim(ss.char_seed.get(cid)) for cid in ss.char_ids) if trimmed]
    if cast:
        out["characters"] = cast

    notes = [ss.note_seed.get(nid, "").strip() for nid in ss.note_ids]
    if any(notes):
        out["notes"] = [note for note in notes if note]

    out.update({k: v for k, v in ss.bible_extra.items() if k not in out})

    if ss.bible_spine.get("current_event", "").strip():
        out["current_event"] = ss.bible_spine["current_event"].strip()
    return out


def has_content() -> bool:
    """Whether anything at all is filled in — decides which expander opens."""
    return bool(current())


# ----------------------------------------------------------------- the form
def render() -> dict:
    """Draw the form in the current container; return the bible it describes."""
    ss = st.session_state

    ss.bible_spine["title"] = st.text_input(
        "Title", key=_key("title"), value=ss.bible_spine.get("title", ""),
        placeholder="Untitled",
    )
    for field, label, placeholder, height in SPINE_AREAS:
        ss.bible_spine[field] = st.text_area(
            label, key=_key(field), value=ss.bible_spine.get(field, ""),
            height=height, placeholder=placeholder,
        )

    _cast()
    _notes()

    st.markdown("**Now**")
    ss.bible_spine["current_event"] = st.text_area(
        "Where the story stands", key=_key("current_event"),
        value=ss.bible_spine.get("current_event", ""), height=80,
        label_visibility="collapsed",
        placeholder="Dawn at the mill. The letter is open in her lap and the fire "
                    "is still hot enough to take it.",
        help="The situation the next scene starts from — set up, not yet written. "
             "Worth editing as the story moves: it is the last thing the model "
             "reads before your message.",
    )

    if ss.bible_extra:
        st.caption(
            "Also kept, editable as JSON below: "
            + ", ".join(f"`{key}`" for key in ss.bible_extra)
        )

    return current()


def _cast() -> None:
    """The cast: one character on screen at a time, picked from a dropdown.

    A card each would be truer to the data and would also run the sidebar to
    several screens once there are four of them. The picker keeps it to one panel;
    ``char_seed`` is what stops the other characters' text going anywhere.
    """
    ss = st.session_state
    pick_key = _key("cast_pick")

    st.markdown("**Cast**")

    # Both buttons move the selection, and Streamlit refuses a write to a widget's
    # key once that widget exists on the run — so they are instantiated ahead of
    # the picker and only *placed* to its right.
    picker, plus, minus = st.columns([5, 1, 1], vertical_alignment="bottom")

    if plus.button("＋", key=_key("cast_add"), help="Add a character",
                   use_container_width=True):
        cid = _uid()
        ss.char_ids.append(cid)
        ss.char_seed[cid] = {}
        ss[pick_key] = cid
        st.rerun()

    showing = ss.get(pick_key)
    if showing not in ss.char_ids:
        showing = ss.char_ids[0] if ss.char_ids else None

    if minus.button("✕", key=_key("cast_del"), help="Remove the character shown",
                    use_container_width=True, disabled=showing is None):
        position = ss.char_ids.index(showing)
        ss.char_ids.remove(showing)
        ss.char_seed.pop(showing, None)
        if ss.char_ids:
            ss[pick_key] = ss.char_ids[min(position, len(ss.char_ids) - 1)]
        else:
            ss.pop(pick_key, None)
        st.rerun()

    if not ss.char_ids:
        picker.caption("No cast yet — ＋ adds one.")
        return

    # The labels are worked out here, while the run still has a session to read,
    # and handed over as a closure: Streamlit calls `format_func` again outside the
    # render — the test runner does too — and reading session state there fails.
    labels = {cid: _cast_label(cid) for cid in ss.char_ids}

    # Written before the widget and never after. The picker takes its selection
    # from session state and is passed no index, so there is no default to argue
    # with when the two disagree.
    ss[pick_key] = showing
    shown = picker.selectbox(
        "Character", ss.char_ids, key=pick_key, label_visibility="collapsed",
        format_func=lambda cid: labels.get(cid, "New character"),
    )

    with st.container(border=True):
        seed = ss.char_seed.get(shown, {})
        entry = dict(seed)
        for field, multiline, placeholder in CHARACTER_FIELDS:
            entry[field] = _field(shown, field, multiline, placeholder, seed.get(field, ""))
        # Text fields this form has no row for — `need`, `relationships`, whatever
        # the model invented — edited in place rather than hidden in the JSON.
        for field, value in seed.items():
            if field not in _CHARACTER_KEYS and isinstance(value, str):
                entry[field] = _field(shown, field, True, "", value)
        ss.char_seed[shown] = entry


def _field(cid: int, field: str, multiline: bool, placeholder: str, value: Any) -> str:
    """One box on the character panel, labelled the way the bible labels it."""
    label = baseline.CHARACTER_LABELS.get(field, field.replace("_", " ").capitalize())
    widget = st.text_area if multiline else st.text_input
    extra = {"height": 68} if multiline else {}
    return widget(
        label, key=_key("char", cid, field), value=str(value or ""),
        placeholder=placeholder, **extra,
    )


def _cast_label(cid: int) -> str:
    """`Name — role` for the dropdown, read live so it keeps up with typing."""
    ss = st.session_state
    seed = ss.char_seed.get(cid, {})
    name = str(ss.get(_key("char", cid, "name"), seed.get("name", "")) or "").strip()
    role = str(ss.get(_key("char", cid, "role"), seed.get("role", "")) or "").strip()
    return (name or "New character") + (f" — {role}" if role else "")


def _notes() -> None:
    """The notes: a row each, an ✕ each, and one button to add another.

    Keyed by id rather than list position, so cutting one leaves the rest holding
    their own text.
    """
    ss = st.session_state

    st.markdown("**Notes**")
    st.caption("Constraints and canon to hold to — one per row.")

    for nid in list(ss.note_ids):
        row, cut = st.columns([6, 1], vertical_alignment="center")
        ss.note_seed[nid] = row.text_input(
            f"Note {nid}", key=_key("note", nid), value=ss.note_seed.get(nid, ""),
            placeholder="No flashbacks — the past arrives in dialogue or object",
            label_visibility="collapsed",
        )
        if cut.button("✕", key=_key("note", nid, "del"), type="tertiary",
                      help="Remove this note"):
            ss.note_ids.remove(nid)
            ss.note_seed.pop(nid, None)
            st.rerun()

    if st.button("Add note", key=_key("note_add"), use_container_width=True):
        nid = _uid()
        ss.note_ids.append(nid)
        ss.note_seed[nid] = ""
        st.rerun()
