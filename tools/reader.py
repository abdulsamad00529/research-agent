"""URL content reader tool for the research agent."""

import requests
from bs4 import BeautifulSoup
from langchain.tools import Tool


def read_url(url: str) -> str:
    """Fetch and extract readable text content from a webpage.

    Args:
        url: The URL of the webpage to read.

    Returns:
        Cleaned plain-text content from the page (first 3000 characters),
        or a descriptive error message if the page cannot be read.
    """
    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        }
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()

        soup = BeautifulSoup(response.content, "html.parser")

        # Remove script, style, nav, footer, and ad elements
        for tag in soup(["script", "style", "nav", "footer", "header",
                          "aside", "advertisement", "noscript"]):
            tag.decompose()

        # Extract main content — prefer article/main tags, fall back to body
        main_content = (
            soup.find("article")
            or soup.find("main")
            or soup.find("div", class_=lambda c: c and "content" in c.lower())
            or soup.find("body")
        )

        if main_content:
            text = main_content.get_text(separator=" ", strip=True)
        else:
            text = soup.get_text(separator=" ", strip=True)

        # Collapse excessive whitespace
        cleaned = " ".join(text.split())

        if not cleaned:
            return "No readable content found on this page."

        if len(cleaned) > 1500:
            return cleaned[:1500] + "... [content truncated]"

        return cleaned

    except requests.exceptions.Timeout:
        return f"Error: Request timed out when trying to access {url}."
    except requests.exceptions.ConnectionError:
        return f"Error: Could not connect to {url}. The site may be unavailable."
    except requests.exceptions.HTTPError as e:
        code = e.response.status_code if e.response else "unknown"
        return f"Error: HTTP {code} when accessing {url}."
    except Exception as e:
        return f"Error reading {url}: {str(e)}"


def get_reader_tool() -> Tool:
    """Create and return a LangChain Tool wrapping the read_url function.

    Returns:
        A configured LangChain Tool for reading webpage content.
    """
    return Tool(
        name="read_webpage",
        func=read_url,
        description=(
            "Read and extract text content from a specific URL. "
            "Use this to get detailed information from a webpage after finding it via web_search. "
            "Input must be a valid full URL (starting with http:// or https://)."
        ),
    )
