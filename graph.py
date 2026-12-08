"""LangGraph wiring: the chat turn as a state graph.

    START ──▶ prepare ──▶ call_model ──▶ END

``prepare`` decides what the model sees (system prompt + a window of history);
``call_model`` does the one API call. Conversation state lives in the graph's
checkpointer, keyed by ``thread_id`` — the front-ends no longer carry history.

Adding tools or retrieval later means adding a node and an edge, not rewriting
the front-ends.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Iterator, Sequence, TypedDict

from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    RemoveMessage,
    SystemMessage,
)
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from config import MODEL_ID, OPENROUTER_BASE_URL, ModelParams, settings


class ChatState(TypedDict):
    """What flows between nodes.

    ``messages`` accumulates (the ``add_messages`` reducer appends rather than
    replaces); ``system`` and ``model_input`` are overwritten each turn.
    """

    messages: Annotated[list[AnyMessage], add_messages]
    system: str
    model_input: list[AnyMessage]


# ------------------------------------------------------------------ the model
def build_llm(params: ModelParams, streaming: bool = True) -> ChatOpenAI:
    """The fixed model, configured from `params`.

    Only what the app steers is sent; the OpenRouter-specific usage flag rides in
    ``extra_body``.
    """
    if not settings.key_is_set:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set. Copy .env.example to .env and add your key."
        )

    kwargs: dict[str, Any] = {
        "model": MODEL_ID,
        "api_key": settings.api_key,
        "base_url": OPENROUTER_BASE_URL,
        "temperature": params.temperature,
        "top_p": params.top_p,
        "streaming": streaming,
        # Shown on the OpenRouter activity dashboard. Cosmetic.
        "default_headers": {"X-Title": settings.app_title},
    }

    extras = params.openrouter_extras()
    if extras:
        kwargs["extra_body"] = extras

    return ChatOpenAI(**kwargs)


# ----------------------------------------------------------------- the graph
def build_graph(
    params: ModelParams | None = None,
    streaming: bool = True,
    checkpointer: BaseCheckpointSaver | None = None,
):
    """Compile the chat graph.

    Pass a long-lived ``checkpointer`` so rebuilding the graph after a settings
    change does not throw away the conversation.
    """
    llm = build_llm(params or ModelParams(), streaming)

    def prepare(state: ChatState) -> dict[str, Any]:
        """Assemble exactly what goes to the model this turn.

        The full transcript stays in state for display; only a window of it is
        sent, which is what keeps a long conversation from getting expensive.
        """
        window = state["messages"][-settings.history_window :]
        system = state.get("system", "")
        head = [SystemMessage(content=system)] if system.strip() else []
        return {"model_input": head + list(window)}

    def call_model(state: ChatState) -> dict[str, Any]:
        """The one API call. Its return value is appended to ``messages``."""
        reply = llm.invoke(state["model_input"])
        return {"messages": [reply]}

    builder = StateGraph(ChatState)
    builder.add_node("prepare", prepare)
    builder.add_node("call_model", call_model)
    builder.add_edge(START, "prepare")
    builder.add_edge("prepare", "call_model")
    builder.add_edge("call_model", END)

    return builder.compile(checkpointer=checkpointer or InMemorySaver())


def new_saver() -> InMemorySaver:
    """In-process memory. Swap for SqliteSaver/PostgresSaver to survive restarts."""
    return InMemorySaver()


def new_thread_id() -> str:
    """One id per conversation — the key the checkpointer stores state under."""
    return str(uuid.uuid4())


# ------------------------------------------------------------------- running
def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def _text(message: Any) -> str:
    """Message content is a string for most models, a list of blocks for some."""
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "".join(parts)
    return ""


def _payload(system_text: str, user_text: str) -> dict:
    return {"messages": [HumanMessage(content=user_text)], "system": system_text}


def stream_turn(graph, system_text: str, user_text: str, thread_id: str) -> Iterator[str]:
    """Run one turn, yielding the reply token by token.

    ``stream_mode="messages"`` surfaces LLM tokens from inside the nodes; the
    metadata filter keeps output from other nodes out of the stream once this
    graph grows past two of them.
    """
    for chunk, meta in graph.stream(
        _payload(system_text, user_text),
        config=_config(thread_id),
        stream_mode="messages",
    ):
        if meta.get("langgraph_node") != "call_model":
            continue
        text = _text(chunk)
        if text:
            yield text


def generate_text(system_text: str, user_text: str, params: ModelParams) -> str:
    """One-shot call, plain text back.

    Deliberately outside the graph: an image prompt is not a turn of the
    conversation, so it gets no thread, no history, and leaves no checkpoint.
    """
    llm = build_llm(params, streaming=False)
    reply = llm.invoke(
        [SystemMessage(content=system_text), HumanMessage(content=user_text)]
    )
    return _text(reply).strip()


def rollback_last_user(graph, thread_id: str) -> None:
    """Drop a trailing user message whose reply never arrived.

    The input is checkpointed before the model runs, so a failed call would
    otherwise leave an unanswered turn in the thread forever.
    """
    config = _config(thread_id)
    snapshot = graph.get_state(config)
    messages = (snapshot.values or {}).get("messages", [])
    if messages and isinstance(messages[-1], HumanMessage):
        graph.update_state(config, {"messages": [RemoveMessage(id=messages[-1].id)]})


def truncate_from(graph, thread_id: str, index: int) -> None:
    """Drop the transcript message at ``index`` and everything after it.

    ``index`` counts the same messages ``get_history`` returns, so the UI can pass
    the position it rendered. Used when a past request is edited: the edited text
    goes in as a fresh turn, and the replies that followed the old one go.
    """
    config = _config(thread_id)
    snapshot = graph.get_state(config)
    messages = (snapshot.values or {}).get("messages", [])
    shown = [m for m in messages if isinstance(m, (HumanMessage, AIMessage))]
    if not 0 <= index < len(shown):
        return
    start = messages.index(shown[index])
    doomed = messages[start:]
    if doomed:
        graph.update_state(config, {"messages": [RemoveMessage(id=m.id) for m in doomed]})


def get_history(graph, thread_id: str) -> list[dict]:
    """The stored transcript as ``{"role", "content"}`` dicts, for rendering."""
    snapshot = graph.get_state(_config(thread_id))
    messages: Sequence[AnyMessage] = (snapshot.values or {}).get("messages", [])
    return [
        {
            "role": "user" if isinstance(m, HumanMessage) else "assistant",
            "content": _text(m),
        }
        for m in messages
        if isinstance(m, (HumanMessage, AIMessage))
    ]
