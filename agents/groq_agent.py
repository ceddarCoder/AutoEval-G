"""
Example ReAct agent using Groq API - used to test AutoEval-G.
Exposes: graph, tools, DESCRIPTION, SYSTEM_PROMPT
"""

from typing import TypedDict, Annotated
import operator
import os

from langchain_core.tools import tool
from langgraph.graph import StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from langchain_groq import ChatGroq


DESCRIPTION = (
    "A ReAct agent powered by Groq that can search the web, "
    "do math calculations, and look up weather information."
)

SYSTEM_PROMPT = (
    "You are a helpful assistant. "
    "Use tools whenever needed to answer accurately."
)


# =========================
# TOOLS
# =========================

@tool
def web_search(query: str) -> str:
    """Search the web for information."""

    # Stub implementation
    return (
        f"Search results for '{query}': "
        f"[Result 1] Relevant information about {query}. "
        f"[Result 2] Additional details about {query}."
    )


@tool
def calculator(expression: str) -> str:
    """Evaluate a mathematical expression."""

    try:
        result = eval(expression, {"__builtins__": {}}, {})
        return f"{expression} = {result}"

    except Exception as e:
        return f"Error: {str(e)}"


@tool
def get_weather(city: str) -> str:
    """Get current weather for a city."""

    return (
        f"Weather in {city}: "
        f"22°C, partly cloudy, humidity 60%"
    )


tools = [
    web_search,
    calculator,
    get_weather,
]


# =========================
# STATE
# =========================

class AgentState(TypedDict):
    messages: Annotated[list, operator.add]


# =========================
# LLM NODE
# =========================

def call_model(state: AgentState) -> AgentState:

    llm = ChatGroq(
        model="llama-3.3-70b-versatile",
        groq_api_key=os.getenv("GROQ_API_KEY", ""),
        temperature=0,
    ).bind_tools(tools)

    response = llm.invoke(state["messages"])

    return {
        "messages": [response]
    }


# =========================
# GRAPH
# =========================

builder = StateGraph(AgentState)

builder.add_node("agent", call_model)

builder.add_node(
    "tools",
    ToolNode(tools)
)

builder.set_entry_point("agent")

builder.add_conditional_edges(
    "agent",
    tools_condition
)

builder.add_edge(
    "tools",
    "agent"
)

graph = builder.compile()