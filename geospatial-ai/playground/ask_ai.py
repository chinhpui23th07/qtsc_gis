"""Try the same text assistant as the map panel without running a web server."""

import asyncio
from pathlib import Path

from geospatial_ai.agents.assistant import AssistantError
from geospatial_ai.orchestration.assistant import suggest
from geospatial_ai.schemas.assistant import ChatRequest, Turn

ROOT = Path(__file__).resolve().parents[1]


async def chat() -> None:
    print("Spatial Insights | Ask AI · OpenRouter Free")
    print("Ask in English. Daily electricity and grid CO₂ lookups run locally.")
    print("Other requests may send your text and up to three prior exchanges to OpenRouter.")
    print("Leave out private details and coordinates. Map actions are suggestions only.")
    print("Type /clear for a new chat or /quit to exit.")
    history: list[Turn] = []
    while True:
        try:
            question = input("\nYou > ").strip()
        except EOFError:
            return
        if question == "/quit":
            return
        if question == "/clear":
            history.clear()
            print("Chat cleared.")
            continue
        if not question:
            continue
        if len(question) > 500:
            print("Keep the question within 500 characters.")
            continue
        request = ChatRequest(request_id="terminal", question=question, history=history)
        try:
            answer = await suggest(request, ROOT)
        except AssistantError as error:
            print(f"Assistant unavailable ({error}).")
            continue
        print("Route >", " / ".join(x for x in (answer.category, answer.task, answer.status) if x))
        print(f"AI ({answer.model}) >", "".join(c for c in answer.message if c.isprintable() or c == "\n"))
        if answer.action != "none":
            print("Suggested map action:", answer.action)
        if answer.tree_count:
            print("New trees:", answer.tree_count)
        history = [*history, Turn(question=question, message=answer.message)][-3:]


if __name__ == "__main__":
    try:
        asyncio.run(chat())
    except KeyboardInterrupt:
        print()
