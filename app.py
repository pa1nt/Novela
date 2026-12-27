"""Novela — a Streamlit drafting box over OpenRouter, running on a LangGraph.

Run it with:  streamlit run app.py   (or `python app.py` — it relaunches itself)

The sidebar holds three things: the novel's bible, the output language, and how
long a reply should run. Everything else is fixed in code — the model, the
system prompt, the temperature, streaming — so there are no knobs to fiddle
with mid-scene.

The composer sits in a pinned bottom bar: the input, the quick-prompt buttons,
and **Image prompt**, which spends one extra call turning the current moment into
a prompt for an image generator. Nothing there fires without a press.
"""

from __future__ import annotations

import json
import re
import sys

import streamlit as st

# Run bare (`python app.py`, or VS Code's ▶ button) there is no ScriptRunContext,
# so every widget call warns and nothing renders. Hand off to the real runtime.
if not st.runtime.exists():
    from streamlit.web import cli as st_cli

    sys.argv = ["streamlit", "run", __file__, *sys.argv[1:]]
    raise SystemExit(st_cli.main())

import baseline
import editor
import prompts
from config import MODEL_ID, PRICE_PROMPT, ModelParams, settings
from graph import (
    build_graph,
    generate_text,
    get_history,
    new_saver,
    new_thread_id,
    rollback_last_user,
    stream_turn,
    truncate_from,
)

# The tab favicon doubles as a run indicator: Streamlit lets set_page_config be
# called again mid-run, so the icon flips while a turn is in flight and back when
# it lands — visible from another tab.
ICON_IDLE, ICON_BUSY, ICON_ERROR = "💬", "⏳", "⚠️"

st.set_page_config(page_title=settings.app_title, page_icon=ICON_IDLE, layout="centered")

# --- fixed, on purpose -------------------------------------------------------
# 0.7 is the drafting temperature: loose enough to surprise, tight enough to stay
# in voice. The model is `config.MODEL_ID` and the system message is
# `prompts.SYSTEM_PROMPT`; neither has a picker. Change them there, not in the UI.
TEMPERATURE = 0.7
PARAMS = ModelParams(temperature=TEMPERATURE)   # everything else default

# The image prompt runs cooler: it is describing what is already on the page, and
# every invented detail is one the picture gets wrong.
IMAGE_TEMPERATURE = 0.4
IMAGE_PARAMS = ModelParams(temperature=IMAGE_TEMPERATURE)

# How much of the last reply the image prompt is read off. The end of the passage
# is the moment being pictured, so when it has to be cut, the opening is what goes.
IMAGE_EXCERPT_CHARS = 3000

# Dialogue extraction: faithful to the passage, a little room to voice a scene
# that is mostly narration.
DIALOGUE_PARAMS = ModelParams(temperature=0.5)

# `[1.00,Name] line` — what the Dialogue button keeps from the model's answer.
DIALOGUE_LINE = re.compile(r"^\[\s*\d+(?:\.\d+)?\s*,\s*[^\]]+\]\s*\S")

# The bible update is bookkeeping, not prose: as cool as it goes while still
# reading the draft well.
BIBLE_UPDATE_PARAMS = ModelParams(temperature=0.2)


# --------------------------------------------------------------------- state
@st.cache_resource(show_spinner=False)
def get_saver():
    """One checkpointer for the whole server process.

    Cached separately from the graph so a rebuild never discards the conversation.
    """
    return new_saver()


@st.cache_resource(show_spinner=False)
def get_graph(params: ModelParams):
    """`params` is a frozen dataclass, so it is hashable and keys this cache."""
    return build_graph(params, streaming=True, checkpointer=get_saver())


def init_state() -> None:
    st.session_state.setdefault("thread_id", new_thread_id())
    st.session_state.setdefault("prefix", "")            # from a quick-prompt button
    st.session_state.setdefault("pending", None)         # a quick prompt sent as-is
    st.session_state.setdefault("language", prompts.DEFAULT_LANGUAGE)
    st.session_state.setdefault("length", prompts.DEFAULT_LENGTH)
    st.session_state.setdefault("image_prompt", None)    # ("ok"|"error", text)
    st.session_state.setdefault("dialogue", None)        # ("ok"|"error", text)
    st.session_state.setdefault("editing", None)         # index of the request being edited
    st.session_state.setdefault("bible_update", None)    # ("ok", dict) | ("error", text)
    editor.init_state()                                  # the bible's form state


init_state()


# ------------------------------------------------------------------- sidebar
with st.sidebar:
    st.caption(f"`{MODEL_ID}` · temperature {TEMPERATURE}")

    if not settings.key_is_set:
        st.error("No API key. Copy `.env.example` to `.env`, add `OPENROUTER_API_KEY`, then rerun.")

    # -- the bible ------------------------------------------------------------
    # Two panes: the form, and the JSON for pasting a bible in, copying one out,
    # and reaching the keys the form has no row for.
    with st.expander("Novel bible", expanded=True):
        novel = editor.render()

    novel_block = baseline.render(novel)      # "" when absent or all-empty

    with st.expander("Bible as JSON"):
        load, clear = st.columns(2)
        if load.button("Load template", use_container_width=True):
            editor.replace(baseline.parse(baseline.TEMPLATE)[0])
            st.rerun()
        if clear.button("Clear", use_container_width=True, disabled=not novel):
            editor.replace(None)
            st.rerun()

        if novel:
            st.caption(f"{baseline.summary(novel)} · sent with every request")
            st.code(json.dumps(novel, indent=2, ensure_ascii=False), language="json")
        else:
            st.caption(
                "No bible yet. Anything in it rides in every request, outside the "
                f"{settings.history_window}-message history window."
            )

        # Keyed to the form's generation, so a paste that lands leaves an empty box
        # behind rather than the JSON that has already been taken.
        pasted_text = st.text_area(
            "Paste a bible", key=f"bible_paste{st.session_state.bible_nonce}",
            height=120, placeholder='{"title": "…", "characters": [ … ]}',
            help="Replaces everything above. The form keeps whatever parses, "
                 "including keys it has no row for.",
        )
        if st.button(
            "Replace from JSON", use_container_width=True,
            disabled=not pasted_text.strip(),
        ):
            pasted, paste_error = baseline.parse(pasted_text)
            if paste_error:
                st.error(paste_error)
            else:
                editor.replace(pasted)
                st.rerun()

    # Revise the bible from what this session wrote. Pressed after a session:
    # the result waits under the transcript for review and replaces nothing until
    # applied. Its press is handled further down, once the history is loaded.
    update_bible = st.button(
        "Update bible from session", use_container_width=True,
        disabled=not settings.key_is_set,
        help="Read the bible and this whole chat, and draft a new bible: new "
             "characters added, changed ones updated, new canon as notes, the story "
             "so far, and a fresh 'Now'. You review it before it replaces anything. "
             "Costs one call.",
    )

    # -- language -------------------------------------------------------------
    st.radio(
        "Language", list(prompts.LANGUAGES), key="language", horizontal=True,
        help="What the model writes in. Applies from the next turn — earlier replies "
             "stay as they were.",
    )

    # -- length ---------------------------------------------------------------
    # A slider rather than a radio: five options read as a scale, and the labels are
    # too wide to sit on one row. `options` follows `LENGTHS`, so reordering the dict
    # reorders the slider.
    st.select_slider(
        "Response length", options=list(prompts.LENGTHS), key="length",
        help="How much the model writes per turn, from a single beat to a full "
             "chapter. Applies from the next turn — earlier replies stay as they "
             "were.",
    )
    st.caption(prompts.LENGTHS[st.session_state.length])

graph = get_graph(PARAMS)
thread_id = st.session_state.thread_id
system_text = prompts.compose_system(
    baseline=novel_block,
    language=prompts.LANGUAGES[st.session_state.language],
    length=prompts.compose_length(st.session_state.length),
)

with st.sidebar.expander("System prompt preview"):
    st.caption("Prompt, language, length, then the bible — what leads every request:")
    st.code(system_text or "(no system message)", language=None)


# ------------------------------------------------------------------- history
st.title(settings.app_title)

history = get_history(graph, thread_id)   # single source of truth: graph state

# Rough: ~4 characters per token. Enough to watch the context grow — the exact count
# comes back from OpenRouter with every response.
tokens = (len(system_text) + sum(len(m["content"]) for m in history)) // 4
st.sidebar.caption(f"≈{tokens:,} tokens in context · ≈${tokens * PRICE_PROMPT:.4f} per turn")

if st.sidebar.button("New chat", use_container_width=True):
    st.session_state.thread_id = new_thread_id()   # a fresh checkpointer thread
    st.session_state.image_prompt = None           # it pictured the old one
    st.session_state.dialogue = None
    st.session_state.editing = None
    st.rerun()

if not history:
    title = (novel or {}).get("title")
    current_event = (novel or {}).get("current_event")
    language = st.session_state.language
    if title:
        st.caption(f"Drafting **{title}** in {language}. Write the next event below. \n\n Previously: {current_event}")
    elif novel_block:
        st.caption(f"Drafting an untitled novel in {language}. Write the next event below.")
    else:
        st.caption(f"No bible loaded — writing in {language}. Load one in the sidebar.")

# Each request carries a small edit icon. Saving an edit drops that request and
# everything after it, then sends the new text as a fresh turn — the story forks
# from that point instead of carrying replies to a request that no longer exists.
def render_user_message(index: int, content: str) -> None:
    if st.session_state.editing == index:
        new_text = st.text_area(
            "Edit request", value=content, key=f"edit_text_{index}",
            label_visibility="collapsed", height=120,
        )
        save, cancel, _ = st.columns([2, 1, 3])
        if save.button(
            "Save & regenerate", key=f"edit_save_{index}", type="primary",
            use_container_width=True,
            disabled=not settings.key_is_set or not new_text.strip(),
        ):
            truncate_from(graph, thread_id, index)
            st.session_state.editing = None
            st.session_state.image_prompt = None
            st.session_state.dialogue = None
            st.session_state.pending = new_text
            st.rerun()
        if cancel.button("Cancel", key=f"edit_cancel_{index}", use_container_width=True):
            st.session_state.editing = None
            st.rerun()
        return

    body, icon = st.columns([20, 1])
    body.markdown(content)
    if icon.button(
        ":material/edit:", key=f"edit_{index}", type="tertiary",
        help="Edit this request. Saving removes every message after it and "
             "writes a new reply.",
    ):
        st.session_state.editing = index
        st.rerun()


for i, message in enumerate(history):
    with st.chat_message(message["role"]):
        if message["role"] == "user":
            render_user_message(i, message["content"])
        else:
            st.markdown(message["content"])


# -------------------------------------------------------------- image prompt
# Shown under the transcript, right above the composer, until dismissed or the
# next turn replaces the moment it pictured. `st.code` gives it a copy button.
def scene_excerpt(history: list[dict]) -> str:
    """The latest exchange: the last request, then the tail of the last reply."""
    last_user = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
    last_reply = next(
        (m["content"] for m in reversed(history) if m["role"] == "assistant"), ""
    ).strip()
    if len(last_reply) > IMAGE_EXCERPT_CHARS:
        last_reply = "[...] " + last_reply[-IMAGE_EXCERPT_CHARS:]
    parts = []
    if last_user.strip():
        parts.append(f"The writer asked for: {last_user.strip()}")
    if last_reply:
        parts.append(last_reply)
    return "\n\n".join(parts)


def result_panel(state_key: str, title: str) -> None:
    """A one-shot result under the transcript: title, Dismiss, then copyable text."""
    kind, text = st.session_state[state_key]
    head, drop = st.columns([5, 1], vertical_alignment="center")
    head.markdown(f"**{title}**" if kind == "ok" else f"**{title} failed**")
    if drop.button("Dismiss", key=f"dismiss_{state_key}", use_container_width=True):
        st.session_state[state_key] = None
        st.rerun()
    if kind == "ok":
        st.code(text, language=None, wrap_lines=True)
    else:
        st.error(text)


if st.session_state.dialogue:
    result_panel("dialogue", "Dialogue")
if st.session_state.image_prompt:
    result_panel("image_prompt", "Image prompt")


# -------------------------------------------------------------- bible update
def transcript(history: list[dict]) -> str:
    """The whole session, labelled — not just the window the chat model sees."""
    return "\n\n".join(
        f"[{'WRITER' if m['role'] == 'user' else 'DRAFT'}]\n{m['content'].strip()}"
        for m in history if m["content"].strip()
    )


if update_bible:
    if not history:
        st.session_state.bible_update = ("error", "Nothing in this chat yet to update the bible from.")
    else:
        with st.spinner("Reading the session and revising the bible…"):
            try:
                reply = generate_text(
                    prompts.BIBLE_UPDATE_PROMPT,
                    prompts.compose_bible_update_request(
                        json.dumps(novel or {}, indent=2, ensure_ascii=False),
                        transcript(history),
                    ),
                    BIBLE_UPDATE_PARAMS,
                )
            except Exception as err:      # network, auth, rate limit…
                st.session_state.bible_update = ("error", f"{type(err).__name__}: {err}")
            else:
                data, error = baseline.parse_reply(reply)
                st.session_state.bible_update = (
                    ("ok", baseline.merge_kept(novel or {}, data)) if data
                    else ("error", error or "The model returned an empty bible.")
                )
    st.rerun()


if st.session_state.bible_update:
    kind, payload = st.session_state.bible_update
    with st.container(border=True):
        if kind == "error":
            head, drop = st.columns([5, 1], vertical_alignment="center")
            head.markdown("**Bible update failed**")
            if drop.button("Dismiss", key="dismiss_bible_update", use_container_width=True):
                st.session_state.bible_update = None
                st.rerun()
            st.error(payload)
        else:
            st.markdown("**Bible update ready** — review, then apply")
            lines = baseline.changes(novel or {}, payload)
            st.markdown("\n".join(f"- {line}" for line in lines) or "_No changes._")
            if payload.get("current_event"):
                st.caption(f"**Now:** {payload['current_event']}")
            with st.expander("Full updated bible"):
                st.code(json.dumps(payload, indent=2, ensure_ascii=False), language="json")

            apply, apply_new, drop = st.columns(3)
            if apply.button("Apply", type="primary", use_container_width=True,
                            help="Replace the bible in the sidebar with this one."):
                editor.replace(payload)
                st.session_state.bible_update = None
                st.rerun()
            if apply_new.button("Apply & new chat", use_container_width=True,
                                help="Replace the bible and start a fresh chat from "
                                     "it — the next session picks up at 'Now'."):
                editor.replace(payload)
                st.session_state.bible_update = None
                st.session_state.thread_id = new_thread_id()
                st.session_state.image_prompt = None
                st.session_state.dialogue = None
                st.session_state.editing = None
                st.rerun()
            if drop.button("Discard", use_container_width=True):
                st.session_state.bible_update = None
                st.rerun()


# --------------------------------------------------------------- the composer
# Everything the writer acts on lives in `st.bottom`, pinned under the transcript.
# A Chapter-length reply runs several screens; buttons sitting above the input
# would have scrolled off the top by the time it finished arriving. Here they stay
# exactly where they were left.
with st.bottom:
    if st.session_state.prefix:
        bar, drop = st.columns([5, 1], vertical_alignment="center")
        bar.caption(
            f"Prefix ready: _{st.session_state.prefix.strip()}_ — type what it applies to."
        )
        if drop.button("Clear", key="clear_prefix"):
            st.session_state.prefix = ""
            st.rerun()

    # -- the input row --------------------------------------------------------
    # One column per quick prompt, then two icon buttons: Dialogue and Image
    # prompt. Adding to `prompts.QUICK_PROMPTS` widens the row; nothing here
    # needs touching.
    row = st.columns(
        [6] + [2] * len(prompts.QUICK_PROMPTS) + [1, 1], vertical_alignment="bottom"
    )

    typed = row[0].chat_input("Write the next event…", disabled=not settings.key_is_set)

    # Templates ending in a blank line expect content pasted after them; standalone
    # ones are sent immediately.
    for col, quick in zip(row[1:-2], prompts.QUICK_PROMPTS):
        if col.button(quick.name, use_container_width=True, help=quick.text.strip()):
            if quick.text.endswith("\n\n"):
                st.session_state.prefix = quick.text
            else:
                st.session_state.pending = quick.text
            st.rerun()

    # Extra API calls, so they only ever fire on a press. Dialogue needs a scene
    # on screen; the image prompt can start from the bible alone.
    make_dialogue = row[-2].button(
        ":material/forum:", key="make_dialogue", use_container_width=True,
        disabled=not settings.key_is_set or not history,
        help="Dialogue — the latest scene as pure speech, one `[speed,Name] line` "
             "per turn, ready for a voice tool. Costs one call; nothing goes into "
             "the chat.",
    )
    make_image = row[-1].button(
        ":material/image:", key="make_image", use_container_width=True,
        disabled=not settings.key_is_set or not (history or novel_block),
        help="Image prompt — where the story stands right now, who is there, what "
             "they look like, what they are doing, as one prompt for an image "
             "generator. Costs one call; nothing goes into the chat.",
    )


# ----------------------------------------------------------- dialogue call
if make_dialogue:
    with st.spinner("Pulling the dialogue out of the scene…"):
        try:
            reply = generate_text(
                prompts.DIALOGUE_PROMPT,
                prompts.compose_dialogue_request(
                    novel_block, scene_excerpt(history),
                    prompts.LANGUAGES[st.session_state.language],
                ),
                DIALOGUE_PARAMS,
            )
        except Exception as err:      # network, auth, rate limit…
            st.session_state.dialogue = ("error", f"{type(err).__name__}: {err}")
        else:
            # Keep only well-formed rows: a stray preamble or fence line would
            # break whatever reads this next.
            lines = [ln.strip() for ln in reply.splitlines() if DIALOGUE_LINE.match(ln.strip())]
            st.session_state.dialogue = (
                ("ok", "\n".join(lines)) if lines
                else ("error", "No dialogue lines came back." + (f"\n\n{reply}" if reply else ""))
            )
    st.rerun()


# ------------------------------------------------------- image prompt call
if make_image:
    with st.spinner("Picturing the scene…"):
        try:
            text = generate_text(
                prompts.IMAGE_PROMPT,
                prompts.compose_image_request(novel_block, scene_excerpt(history)),
                IMAGE_PARAMS,
            )
        except Exception as err:      # network, auth, rate limit…
            st.session_state.image_prompt = ("error", f"{type(err).__name__}: {err}")
        else:
            st.session_state.image_prompt = (
                ("ok", text) if text else ("error", "The model returned nothing.")
            )
    st.rerun()


# -------------------------------------------------------------------- turn
# A pulsing label with three bouncing dots, pure CSS so it animates while the
# script is blocked waiting on the model.
WORKING_CSS = """
<style>
.novela-working { display: inline-flex; align-items: center; gap: .45rem;
  font-size: .85rem; opacity: .7; padding: .15rem 0 .35rem; }
.novela-working .dots { display: inline-flex; gap: 3px; }
.novela-working .dots span { width: 6px; height: 6px; border-radius: 50%;
  background: currentColor; animation: novela-bounce 1.2s infinite ease-in-out; }
.novela-working .dots span:nth-child(2) { animation-delay: .15s; }
.novela-working .dots span:nth-child(3) { animation-delay: .3s; }
@keyframes novela-bounce {
  0%, 80%, 100% { transform: translateY(0); opacity: .35; }
  40% { transform: translateY(-4px); opacity: 1; }
}
</style>
"""


def working_indicator(label: str) -> str:
    return (
        WORKING_CSS
        + f'<div class="novela-working"><span>{label}</span>'
        '<span class="dots"><span></span><span></span><span></span></span></div>'
    )


def with_status(chunks, status):
    """Pass the stream through, switching the indicator once text starts arriving."""
    first = True
    for chunk in chunks:
        if first:
            status.markdown(working_indicator("Writing"), unsafe_allow_html=True)
            first = False
        yield chunk


user_text: str | None = st.session_state.pending
st.session_state.pending = None
if typed:
    user_text = st.session_state.prefix + typed
    st.session_state.prefix = ""

if user_text:
    st.session_state.image_prompt = None   # it pictured the moment this turn moves on from
    st.session_state.dialogue = None

    with st.chat_message("user"):
        st.markdown(user_text)

    st.set_page_config(page_icon=ICON_BUSY)     # tab says "still writing"

    with st.chat_message("assistant"):
        # Sits right beside the avatar: "Thinking" until the first token lands,
        # "Writing" while the rest streams in, gone once the reply is complete.
        status = st.empty()
        status.markdown(working_indicator("Thinking"), unsafe_allow_html=True)
        try:
            st.write_stream(
                with_status(stream_turn(graph, system_text, user_text, thread_id), status)
            )
            status.empty()
        except Exception as err:  # network, auth, rate limit, bad parameter…
            status.empty()
            st.set_page_config(page_icon=ICON_ERROR)
            st.error(f"{type(err).__name__}: {err}")
            rollback_last_user(graph, thread_id)   # don't leave an unanswered turn
            st.stop()

    st.set_page_config(page_icon=ICON_IDLE)     # done — back to the resting icon

    # The reply is already in the checkpointer; nothing to append here.
    st.rerun()                                  # redraw with the transcript settled
