# backend/app/agent/context.py
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class AgentContext:
    """
    What the nodes need to do their work but that isn't part of the run's state.

    Passed once when the graph is started:

        graph.ainvoke(state, context=AgentContext(db=db))

    Nodes receive it through LangGraph's runtime, as `runtime.context`.
    """
    db: AsyncSession
