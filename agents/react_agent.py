"""
Example ReAct agent - used to test AutoEval-G.
Exposes: graph, tools, DESCRIPTION, SYSTEM_PROMPT
"""
from langchain_core.tools import tool
from langchain_core.messages import HumanMessage
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode, tools_condition
from typing import TypedDict, Annotated
import operator

DESCRIPTION = "A ReAct agent that can search the web, do math calculations, and look up weather information."
SYSTEM_PROMPT = "You are a helpful assistant. Use tools to answer questions accurately."


@tool
def web_search(query: str) -> str:
    """Search the web for information."""
    # Stub - in production replace with real search API
    return f"Search results for '{query}': [Result 1] Relevant info about {query}. [Result 2] More details."


@tool
def calculator(expression: str) -> str:
    """Evaluate a mathematical expression."""
    try:
        result = eval(expression, {"__builtins__": {}}, {})
        return f"{expression} = {result}"
    except Exception as e:
        return f"Error: {e}"


@tool
def get_weather(city: str) -> str:
    """Get current weather for a city."""
    return f"Weather in {city}: 22°C, partly cloudy, humidity 60%"


tools = [web_search, calculator, get_weather]


class AgentState(TypedDict):
    messages: Annotated[list, operator.add]


def call_model(state: AgentState) -> AgentState:
    from langchain_google_genai import ChatGoogleGenerativeAI
    import os

    llm = ChatGoogleGenerativeAI(
        model="gemini-2.5-flash-lite",
        google_api_key=os.getenv("GEMINI_API_KEY", ""),
    ).bind_tools(tools)

    response = llm.invoke(state["messages"])
    return {"messages": [response]}


builder = StateGraph(AgentState)
builder.add_node("agent", call_model)
builder.add_node("tools", ToolNode(tools))
builder.set_entry_point("agent")
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")

graph = builder.compile()
