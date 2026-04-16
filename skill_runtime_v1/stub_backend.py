from __future__ import annotations

from .types import RetrievalObservation


class EchoBackend:
    async def run(
        self,
        action: str,
        query: str,
        time_window: list[str],
        note: str = "",
    ) -> RetrievalObservation:
        delta = (
            f"[Stub Retrieval]\n"
            f"- action: {action}\n"
            f"- query: {query}\n"
            f"- time_window: {time_window}\n"
            f"- note: {note}\n"
            f"- note: replace EchoBackend with your episodic/visual retrieval backend.\n"
        )
        return RetrievalObservation(
            action=action,
            query=query,
            time_window=time_window,
            blackboard_delta=delta,
            raw_payload={"stub": True},
        )
