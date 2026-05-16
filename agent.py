"""LangChain ReAct agent setup for the Autonomous Research Agent."""

import os
import re
from typing import Callable, Optional

from langchain.agents import AgentExecutor, create_react_agent
from langchain_groq import ChatGroq
from langchain.prompts import PromptTemplate

from tools.search import get_search_tool
from tools.reader import get_reader_tool


# ReAct system prompt for the research agent
RESEARCH_SYSTEM_PROMPT = """You are an expert research assistant. Your job is to research topics thoroughly by searching the web and reading sources.

Always search for information before answering. Use multiple searches to get comprehensive information. Read specific URLs when you need more detail. After researching, provide a comprehensive, well-structured answer with specific facts, data, and examples. Always cite your sources.

You have access to the following tools:

{tools}

Use the following format EXACTLY:

Question: the input question you must answer
Thought: you should always think about what to do
Action: the action to take, should be one of [{tool_names}]
Action Input: the input to the action
Observation: the result of the action
... (this Thought/Action/Action Input/Observation can repeat N times)
Thought: I now know the final answer
Final Answer: the final answer to the original input question

Begin!

Question: {input}
Thought:{agent_scratchpad}"""


def build_agent(groq_api_key: str, tavily_api_key: str, max_iterations: int = 8) -> AgentExecutor:
    """Build and return a configured LangChain ReAct AgentExecutor.

    Args:
        groq_api_key: Groq API key for the LLM.
        tavily_api_key: Tavily API key for the search tool.
        max_iterations: Maximum agent iterations before stopping (default 8).

    Returns:
        A configured AgentExecutor ready to run research tasks.
    """
    # Set environment variables so tools can access them
    os.environ["GROQ_API_KEY"] = groq_api_key
    os.environ["TAVILY_API_KEY"] = tavily_api_key

    # Initialise LLM
    llm = ChatGroq(
        model="llama-3.3-70b-versatile",
        groq_api_key=groq_api_key,
        temperature=0.1,
        max_tokens=2048,
    )

    # Collect tools
    tools = [get_search_tool(), get_reader_tool()]

    # Build ReAct prompt
    prompt = PromptTemplate.from_template(RESEARCH_SYSTEM_PROMPT)

    # Create the ReAct agent
    agent = create_react_agent(llm=llm, tools=tools, prompt=prompt)

    # Wrap in executor
    agent_executor = AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=True,
        max_iterations=max_iterations,
        handle_parsing_errors=True,
        return_intermediate_steps=True,
    )

    return agent_executor


def run_research(agent: AgentExecutor, topic: str, callback: Optional[Callable] = None) -> dict:
    """Run the research agent on a given topic and return structured results.

    Args:
        agent: The configured AgentExecutor to run.
        topic: The research topic or question.
        callback: Optional callable invoked with (step_number, thought, action, observation)
                  after each agent step for live UI updates.

    Returns:
        A dict with keys:
            - final_answer (str): The agent's synthesised research answer.
            - steps (list): List of (thought, action, observation) tuples.
            - sources (list): Deduplicated list of URLs referenced during research.
    """
    research_question = (
        f"Research the following topic thoroughly and provide a comprehensive, "
        f"well-structured report with specific facts, data, examples, and source citations:\n\n"
        f"{topic}"
    )

    try:
        result = agent.invoke({"input": research_question})
    except Exception as e:
        return {
            "final_answer": f"Research failed: {str(e)}",
            "steps": [],
            "sources": [],
        }

    # Parse intermediate steps
    steps = []
    sources = []
    url_pattern = re.compile(r"https?://[^\s\)\]\"'>]+")

    raw_steps = result.get("intermediate_steps", [])
    for i, step in enumerate(raw_steps):
        action, observation = step
        thought = getattr(action, "log", "").strip()
        action_name = getattr(action, "tool", "")
        action_input = getattr(action, "tool_input", "")
        observation_str = str(observation)

        # Extract any URLs found in observations
        found_urls = url_pattern.findall(observation_str)
        sources.extend(found_urls)

        # Also capture the URL if the action was read_webpage
        if action_name == "read_webpage" and isinstance(action_input, str):
            if action_input.startswith("http"):
                sources.append(action_input)

        steps.append((thought, f"{action_name}: {action_input}", observation_str))

        if callback:
            try:
                callback(i + 1, thought, f"{action_name}: {action_input}", observation_str)
            except Exception:
                pass

    # Deduplicate sources while preserving order
    seen = set()
    unique_sources = []
    for url in sources:
        url_clean = url.rstrip(".,;)")
        if url_clean not in seen and url_clean.startswith("http"):
            seen.add(url_clean)
            unique_sources.append(url_clean)

    return {
        "final_answer": result.get("output", "No answer generated."),
        "steps": steps,
        "sources": unique_sources,
    }
