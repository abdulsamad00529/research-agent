"""Tavily web search tool for the research agent."""

import os
from langchain_community.tools.tavily_search import TavilySearchResults
from langchain.tools import Tool


def web_search(query: str) -> str:
    """Search the web for information on a given query using Tavily.

    Args:
        query: The search query string.

    Returns:
        A formatted string with top 5 search results including title, URL, and content snippet.
    """
    try:
        tavily_tool = TavilySearchResults(max_results=3)
        results = tavily_tool.invoke(query)

        if not results:
            return "No search results found for the given query."

        formatted = []
        for i, result in enumerate(results, 1):
            title = result.get("title", "No title")
            url = result.get("url", "No URL")
            content = result.get("content", "No content available")
            snippet = content[:200].strip()
            if len(content) > 200:
                snippet += "..."
            formatted.append(
                f"{i}. **{title}**\n"
                f"   URL: {url}\n"
                f"   {snippet}\n"
            )

        return "\n".join(formatted)

    except Exception as e:
        return f"Search error: {str(e)}. Please check your Tavily API key and try again."


def get_search_tool() -> Tool:
    """Create and return a LangChain Tool wrapping the web_search function.

    Returns:
        A configured LangChain Tool for web searching.
    """
    return Tool(
        name="web_search",
        func=web_search,
        description=(
            "Search the web for current information on any topic. "
            "Use this to find recent facts, news, and data. "
            "Input should be a specific search query string."
        ),
    )
