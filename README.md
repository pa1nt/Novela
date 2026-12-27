# Novela

An interactive AI chat over [OpenRouter](https://openrouter.ai), running on a
**LangGraph** state graph, pinned to one model — **`x-ai/grok-4.6`** — and one
system prompt. Neither is chosen at runtime.

| File | Role |
|---|---|
| `app.py` | The Streamlit app — `streamlit run app.py` |
| `.env` | **Credentials only.** Git-ignored. Copy from `.env.example`. |
| `config.py` | `MODEL_ID`, the price constant, and `ModelParams` |
| `prompts.py` | **Every prompt used in a session** — `SYSTEM_PROMPT`, the Continue button, language and length directives, the image prompt |
| `baseline.py` | The **novel bible** — the book's facts as data: validated, rendered into the system message |
| `editor.py` | The bible as a **form** — the sidebar's fields, cast picker, and note rows |
| `graph.py` | The LangGraph: state, nodes, checkpointer, streaming helpers |

## Architecture

```mermaid
flowchart TB
    ENV[".env<br/>OPENROUTER_API_KEY"] --> CFG["config.py<br/>MODEL_ID · ModelParams"]
    PRM["prompts.py<br/>SYSTEM_PROMPT · language · length"] --> FRONT
    BSL["baseline.py<br/>novel bible JSON"] --> FRONT
    EDT["editor.py<br/>the bible as a form"] --> FRONT

    FRONT["app.py — Streamlit"]

    subgraph G["graph.py — StateGraph"]
        direction LR
        S((START)) --> PREP["prepare<br/>system prompt +<br/>history window"]
        PREP --> CALL["call_model<br/>ChatOpenAI"]
        CALL --> E((END))
    end

    CP[("checkpointer<br/>thread_id → ChatState")]

    CFG -->|"params + key"| CALL
    FRONT -->|"user text + system + thread_id"| S
    CALL <-->|"SSE"| OR{{"OpenRouter<br/>x-ai/grok-4.6"}}
    CALL -->|"token stream"| FRONT
    CP <-.->|"state loaded before,<br/>saved after every node"| G
    CP -.->|"get_history&#40;&#41; renders from here"| FRONT
```

The front-end holds **no conversation history**. It passes a `thread_id`; the
checkpointer holds `ChatState` and the graph reloads it each turn. That is why
changing a parameter rebuilds the graph without losing the chat.

`ChatState` has three fields: `messages` (accumulates via the `add_messages`
reducer), `system` (the prompt text, overwritten per turn), and `model_input`
(what `prepare` hands to `call_model`).

## The model

Fixed at `MODEL_ID` in `config.py`. 500k context, $2/M input, $6/M output
(both double above 200k prompt tokens). Text + image + file in, text out.

### What is fixed

This is a drafting tool, not a model playground. Everything a sidebar might
otherwise offer is a constant in code:

| What | Where | Value |
|---|---|---|
| model | `MODEL_ID` in `config.py` | `x-ai/grok-4.6` |
| system prompt | `SYSTEM_PROMPT` in `prompts.py` | one prompt, no picker |
| temperature | `TEMPERATURE` in `app.py` | `0.7` — loose enough to surprise, tight enough to hold a voice |
| streaming | `app.py` | always on; prose is worth watching arrive |

Change them in the file. The sidebar holds the bible, the language, and the
response length — nothing else worth fiddling with mid-scene.

No guardrail preamble either. `x-ai/grok-4.6` reports `is_moderated: false`:
OpenRouter applies no moderation layer and xAI exposes no safety parameter, so
such a preamble was only ever an in-context request, and one that argued with the
prose. Fiction gets to be dark.

### The parameter surface

`ModelParams` carries only what the app actually sends — `temperature`, `top_p`,
and the OpenRouter `usage` flag. It is frozen so it can key Streamlit's
`cache_resource`: change a field and the graph is rebuilt, conversation intact.

Anything else this model accepts — `seed`, `max_tokens`, reasoning effort,
response format, logprobs, provider routing, ZDR, middle-out — is a field on
`ModelParams` plus a line in `build_llm` away. **Deliberately impossible:**
`frequency_penalty`, `presence_penalty`, `top_k`, `min_p`, `repetition_penalty`,
`stop` — this model does not support them and the endpoint ignores or rejects
them. Check a model's `supported_parameters` before adding a knob.

## Setup

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

copy .env.example .env      # then paste your key into .env
```

Get a key at [openrouter.ai/keys](https://openrouter.ai/keys).

## Run

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app.py
```

`python app.py` (or VS Code's ▶ button) also works — the script detects it has no
Streamlit runtime and relaunches itself through one. Without that guard you get a
wall of `missing ScriptRunContext!` warnings and a blank terminal.

Opens at http://localhost:8501. **New chat** starts a fresh thread.

## Changing prompts

All prompt text lives in `prompts.py` — nothing is hard-coded in the UI.

`SYSTEM_PROMPT` is the system message. There is one, it is a plain string, and
editing it is the whole mechanism — Streamlit reloads on save. To keep alternates
around, hold them as variables in the file and point `SYSTEM_PROMPT` at the one
you are using.

`QUICK_PROMPTS` are the one-click buttons in the composer, beside the input. Only
**Continue** ships. A template ending in a blank line becomes a *prefix* instead:
click it, then type what it applies to. Add a `Prompt(name, text)` and a column
appears; nothing in `app.py` needs touching.

`LANGUAGES` maps the sidebar's language buttons to a directive joined into the
system message. The Thai one is written in Thai on purpose — an instruction in
the target language holds better than the same instruction in English, and it
tells the model to write natural Thai rather than translated-sounding Thai. Add a
language by adding a key.

`LENGTHS` maps the sidebar's **Response length** slider to a directive, joined
into the system message right after the language. Five steps, shortest first:
**Beat** (one paragraph), **Short**, **Scene** (the default), **Long**, and
**Chapter**. Each is written as a paragraph budget plus a scope for the scene — a
bare word count gets ignored or padded out to, while "one beat, then stop" is
something a model can hold to. It is a directive and not `max_tokens` on purpose:
a hard cap truncates mid-sentence and costs the whole turn. The slider takes its
order straight from the dict, so reordering or adding a step needs no change in
`app.py`.

`LENGTH_EXAMPLES` carries one worked example per step, appended to the directive by
`compose_length` — the same situation written five ways, so what the model sees
between them is only how much room each beat gets. A paragraph budget on its own
gets approximated; an example of the right size gets matched, and it also settles
how dialogue sits on the page and how much of the room gets described around it.
Only the selected step is ever sent, so the floor is unchanged, but **Chapter**
costs ≈880 tokens a turn against **Beat**'s ≈205 — the sidebar's token line shows
it. The examples are English whatever the language directive says, and each one is
prefaced as shape-only so its baker and his shop stay out of your novel.

## The novel bible

`prepare` sends only the last `history_window` messages, so on a long book the
setup you typed in message three is gone by message thirty. The **system** message
is not trimmed — it is rebuilt from `ChatState["system"]` every turn. Facts that
must survive the whole novel go there.

The sidebar holds it in two panes. **Novel bible** is a field per fact, so
adjusting the premise or cutting a note never means balancing a brace:

* **Cast** shows one character at a time from a dropdown labelled *name — role*.
  **＋** adds one and jumps to it; **✕** removes the one on screen. Text typed into
  a character you then switch away from is kept.
* **Notes** is a row each with an ✕ beside it, and **Add note** at the foot.
  Deleting the second of five leaves the other four holding their own text.
* **Now** is `current_event` — the situation the next scene starts from, and worth
  editing as the story moves.

Blank boxes are left out rather than sent as empty strings, so a half-filled form
sends nothing dead and a row you are still typing into is not yet a fact about the
novel.

**Bible as JSON** is the second pane and the escape hatch: **Load template** for a
filled-in example, the current bible as JSON to copy out, and a box to paste one
back in. Pasting replaces the form wholesale; JSON that does not parse is reported
there and changes nothing. Nothing is auto-written — the bible changes only when
you change it — and it survives **New chat**, since the novel outlasts the
conversation. It lives in session state, so it is gone when the server restarts;
copy the JSON out if you want to keep it.

Seven keys, all flat, all optional:

| Key | Holds |
|---|---|
| `title` | the book |
| `premise` | a sentence or two: who wants what, and what is in the way |
| `setting` | place, period, and the rules of the world, in prose |
| `voice` | POV, tense, tone — "third limited, past, spare" |
| `characters` | list of `{name, role, appearance, want, flaw, voice}` — one panel each in the form |
| `notes` | anything else that must stay true: constraints, canon, open threads |
| `current_event` | where the story stands; what the next scene starts from |

`appearance` is what a character physically looks like — the one thing a model
will otherwise reinvent every scene.

Unknown keys are rendered too, in the order you wrote them, so you can invent
fields (`magic_system`, `timeline`, `epigraph`) without touching the code. Older
bibles with `logline`, `events` or `canon` still render — they just sort after the
seven known keys. The form has no row for them and says so, listing what it is
holding; they are edited in the JSON pane and are never dropped. Invented *fields
on a character* do get a row, so a cast member with `need` or `secret` is editable
where they stand.

`baseline.render()` turns all of it into a labelled outline rather than pasting the
JSON back in. Raw JSON in a system message nudges the model into answering in the
same list-shaped register, and the outline is cheaper per turn. Empty fields drop
out, so a half-filled template sends nothing dead. Broken JSON can only come from
the paste box now — the form cannot produce it — and it is reported there without
touching what is already loaded.

The sidebar's **System prompt preview** shows the finished message: the prompt,
then language, then length, then bible. Under it, a running `≈N tokens in context` estimate — four
characters to a token, close enough to watch the context grow. The exact count
comes back from OpenRouter with each response.

### Updating the bible after a session

**Update bible from session** (sidebar) sends the current bible and the *whole*
chat — not just the history window — in one call (`BIBLE_UPDATE_PROMPT` in
`prompts.py`, temperature 0.2). The model returns a revised bible: new characters
added, changed ones updated, new canon as notes, a `story_so_far` summary, and a
fresh `current_event`. A review panel above the composer lists what changed;
**Apply** loads it into the form, **Apply & new chat** also starts a clean thread
that picks up at "Now", **Discard** drops it. Characters, notes and top-level keys
the model leaves out are put back (`baseline.merge_kept`), so an update can add
but never silently delete.

## The composer

The input, the quick-prompt buttons, and **Image prompt** sit in a pinned bottom bar
(`st.bottom`), not in the page flow. At **Chapter** length a reply runs several
screens; anything laid out above the input would have scrolled off the top by the
time it finished arriving. In the bar it stays exactly where it was left, so
**Continue** after a long scene is one click in the same place as the last one.

### Dialogue

The speech-bubble icon (left of the image icon) pulls the latest scene down to
pure spoken lines, one per turn, ready for a voice tool:

```
[1.00,Brennen] Man, this beach is perfect today.
[0.95,RossSmarty] Yeah, and that soft breeze feels amazing.
```

The number is speaking speed (0.70 slow – 1.00 normal – 1.30 fast), picked per
line from how it is said; the name is the bible's spelling with spaces removed.
Written in the sidebar's language. `DIALOGUE_PROMPT` in `prompts.py`; anything
that isn't a `[speed,Name]` line is dropped before display.

### Image prompt

**Image prompt** turns where the story stands right now into one prompt to paste
into an image generator. It reads the bible (for each character's `appearance`)
and the latest exchange — your last message plus the tail of the last reply,
`IMAGE_EXCERPT_CHARS` in `app.py` — and describes the single frame at the end of
that passage: who is present, what they look like and are doing, the setting,
light, and framing. It is visual only: no names, no plot, no
relationships, no feelings — just what a camera would see. Before the first reply, the bible's `current_event` is the
moment it pictures.

- It is a separate call through `generate_text`, outside the graph: nothing goes
  into the chat or its history.
- The prompt is always English, whatever the drafting language. The text lives in
  `IMAGE_PROMPT` in `prompts.py`.
- Temperature is `IMAGE_TEMPERATURE` in `app.py`, cooler than drafting, since
  every invented detail is one the picture gets wrong.
- The result appears above the composer with a copy button, and is cleared by
  **Dismiss**, the next turn, or **New chat**.

## Changing the model

Set `MODEL_ID` in `config.py` — then **re-check what travels with it**.
`PRICE_PROMPT`, the 500k context, `is_moderated: false`, and the parameters
`build_llm` sends are facts about `x-ai/grok-4.6` specifically. A different model
prices differently and supports a different set; read its entry before switching.

```powershell
curl https://openrouter.ai/api/v1/models | python -c "import json,sys; m=[x for x in json.load(sys.stdin)['data'] if x['id']=='VENDOR/MODEL'][0]; print(json.dumps(m, indent=2))"
```

## Extending the graph

Growth is additive — a node plus an edge, the app untouched:

- **Tools** — add a `ToolNode`, bind tools to the model, make `call_model`'s
  outgoing edge conditional: back to tools when the reply has `tool_calls`, to
  `END` otherwise. (`tools` and `tool_choice` are supported by this model.)
- **Retrieval** — a `retrieve` node before `prepare` that puts context into state.
- **Routing** — `add_conditional_edges` off `prepare` for different request types.

`stream_turn` already filters on `meta["langgraph_node"] == "call_model"`, so
adding nodes will not leak their output into the chat stream.

## Notes

- The key is read from `.env` only. It never enters the browser, source, or git.
- Memory is `InMemorySaver` — it dies with the process. For chats that survive a
  restart, swap `new_saver()` in `graph.py` for `SqliteSaver`
  (`pip install langgraph-checkpoint-sqlite`); nothing else changes.
- `history_window` in `config.py` caps how many past messages `prepare` sends per
  turn. The full transcript stays in state for display — only the request is
  trimmed, which is what keeps a long conversation from getting expensive.
- Errors from OpenRouter surface in the UI with the provider's own message. On
  failure `rollback_last_user()` removes the unanswered turn so the thread does
  not accumulate dangling messages.
