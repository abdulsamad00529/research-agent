"""Autonomous Research Agent — Streamlit application entry point."""

import re
import time
from datetime import datetime

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from agent import build_agent, run_research
from report_gen import parse_report_sections, format_report_markdown, generate_pdf_report


# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="AI Research Agent",
    page_icon="🔬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS
# ---------------------------------------------------------------------------

st.markdown(
    """
    <style>
    .main-title {
        font-size: 2.4rem;
        font-weight: 800;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 0.2rem;
    }
    .subtitle {
        color: #6b7280;
        font-size: 1.05rem;
        margin-bottom: 1.5rem;
    }
    .step-card {
        background: #f8fafc;
        border-left: 4px solid #667eea;
        padding: 0.75rem 1rem;
        border-radius: 0 8px 8px 0;
        margin-bottom: 0.6rem;
        font-size: 0.88rem;
    }
    .source-chip {
        display: inline-block;
        background: #ede9fe;
        color: #5b21b6;
        border-radius: 20px;
        padding: 3px 10px;
        font-size: 0.78rem;
        margin: 2px;
        word-break: break-all;
    }
    .metric-box {
        text-align: center;
        padding: 1rem;
        background: #f1f5f9;
        border-radius: 10px;
    }
    .stButton>button {
        font-weight: 600;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

with st.sidebar:
    st.markdown("## 🔬 Autonomous Research Agent")
    st.markdown(
        "Powered by **LangChain + Groq + Tavily**. "
        "Give it any topic and it will autonomously search, read, and synthesise a full research report."
    )
    st.divider()

    st.markdown("### 🔑 API Keys")
    groq_key = st.text_input(
        "Groq API Key",
        type="password",
        placeholder="gsk_...",
        help="Free at console.groq.com",
    )
    tavily_key = st.text_input(
        "Tavily API Key",
        type="password",
        placeholder="tvly-...",
        help="Free tier at tavily.com (1000 searches/month)",
    )

    st.markdown(
        "🔗 [Get free Groq API key](https://console.groq.com)  \n"
        "🔗 [Get free Tavily API key](https://tavily.com)"
    )
    st.divider()

    max_iter = st.slider(
        "Max Agent Iterations",
        min_value=3,
        max_value=8,
        value=5,
        help="More iterations = deeper research, but takes longer.",
    )

    st.divider()
    with st.expander("ℹ️ How it works"):
        st.markdown(
            """
            This agent uses the **ReAct** (Reason + Act) loop:

            1. **Think** — the LLM decides what to search for
            2. **Search** — Tavily queries the live web
            3. **Read** — the agent fetches full page content
            4. **Think** — synthesises findings, decides next step
            5. **Repeat** until it has enough information
            6. **Report** — generates a structured research report

            *Built on LangChain Agents, Groq LLaMA-3, and Tavily Search.*
            """
        )

    st.divider()
    st.markdown(
        "<small>⚠️ Research quality depends on Tavily search results.</small>",
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# Main area
# ---------------------------------------------------------------------------

st.markdown('<div class="main-title">🔬 Autonomous Research Agent</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="subtitle">Enter any topic — the AI agent will search the web, read sources, and write a full report for you.</div>',
    unsafe_allow_html=True,
)

topic = st.text_area(
    "What would you like to research?",
    height=90,
    placeholder=(
        "Examples:\n"
        "• Latest developments in quantum computing 2024\n"
        "• Impact of AI on job market in 2024\n"
        "• Best practices for Python microservices\n"
        "• Breakthroughs in cancer immunotherapy 2024\n"
        "• Climate change mitigation technologies"
    ),
)

keys_ok = bool(groq_key and tavily_key)

if not keys_ok:
    st.info("🔑 Add your **Groq** and **Tavily** API keys in the sidebar to enable research.", icon="ℹ️")

start_btn = st.button(
    "🚀 Start Research",
    disabled=(not keys_ok or not topic.strip()),
    type="primary",
    use_container_width=True,
)

# ---------------------------------------------------------------------------
# Research execution
# ---------------------------------------------------------------------------

if start_btn and topic.strip() and keys_ok:
    start_time = time.time()

    # Session state buckets for live updates
    thoughts_log = []
    sources_log = []

    # Build UI columns
    st.markdown("---")
    col1, col2, col3 = st.columns([2, 1.4, 0.9])

    with col1:
        st.markdown("### 🧠 Agent Thinking")
        thoughts_container = st.container()

    with col2:
        st.markdown("### 🌐 Sources Found")
        sources_container = st.container()

    with col3:
        st.markdown("### 📊 Progress")
        step_text = st.empty()
        progress_bar = st.progress(0)
        elapsed_text = st.empty()

    # --- Callback for live streaming ---
    step_count = [0]

    def on_step(step_num, thought, action, observation):
        """Called after each agent step to update the live UI."""
        step_count[0] = step_num
        elapsed = time.time() - start_time

        # Progress
        progress_bar.progress(min(step_num / max_iter, 1.0))
        step_text.markdown(f"**Step {step_num} of {max_iter}**")
        elapsed_text.markdown(f"⏱ {elapsed:.1f}s elapsed")

        # Thought + action card
        action_label = action.split(":")[0].strip() if ":" in action else action
        action_input = action.split(":", 1)[1].strip() if ":" in action else ""
        icon = "🔍" if "search" in action_label.lower() else "📄" if "read" in action_label.lower() else "💭"

        with thoughts_container:
            with st.chat_message("assistant"):
                if thought:
                    st.markdown(f"**Thought:** {thought[:400]}")
                st.markdown(f"{icon} **{action_label}:** `{action_input[:120]}`")

        # Sources
        url_pattern = re.compile(r"https?://[^\s\)\]\"'>]+")
        urls = url_pattern.findall(observation)
        if action_label == "read_webpage" and action_input.startswith("http"):
            urls.insert(0, action_input)

        for url in urls:
            url_clean = url.rstrip(".,;)")
            if url_clean not in sources_log and url_clean.startswith("http"):
                sources_log.append(url_clean)
                try:
                    from urllib.parse import urlparse
                    domain = urlparse(url_clean).netloc
                except Exception:
                    domain = url_clean
                with sources_container:
                    st.markdown(
                        f'<span class="source-chip">🔗 {domain}</span>',
                        unsafe_allow_html=True,
                    )

    # --- Run agent ---
    with st.spinner("Agent is researching... this may take 30–90 seconds."):
        try:
            agent = build_agent(groq_key, tavily_key, max_iterations=max_iter)
            research_result = run_research(agent, topic.strip(), callback=on_step)
        except Exception as e:
            st.error(f"❌ Agent failed to start: {str(e)}")
            st.stop()

    elapsed_total = time.time() - start_time
    progress_bar.progress(1.0)
    step_text.markdown(f"**✅ Complete — {step_count[0]} steps**")
    elapsed_text.markdown(f"⏱ {elapsed_total:.1f}s total")

    # ---------------------------------------------------------------------------
    # Report rendering
    # ---------------------------------------------------------------------------

    st.markdown("---")
    st.markdown("## 📄 Research Report")

    final_answer = research_result.get("final_answer", "")
    all_sources = research_result.get("sources", [])

    report_dict = parse_report_sections(final_answer, sources=all_sources)
    report_md = format_report_markdown(report_dict)

    st.markdown(report_md, unsafe_allow_html=False)

    # ---------------------------------------------------------------------------
    # Downloads
    # ---------------------------------------------------------------------------

    st.markdown("---")
    st.markdown("### 💾 Export Report")

    dl_col1, dl_col2, dl_col3 = st.columns([1, 1, 2])

    with dl_col1:
        pdf_bytes = generate_pdf_report(report_dict, topic.strip())
        safe_topic = "".join(c if c.isalnum() or c in " _-" else "_" for c in topic[:40]).strip()
        st.download_button(
            label="📥 Download PDF",
            data=pdf_bytes,
            file_name=f"research_{safe_topic}_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

    with dl_col2:
        txt_content = (
            f"RESEARCH REPORT\n"
            f"Topic: {topic}\n"
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
            f"{'=' * 60}\n\n"
            f"{final_answer}\n\n"
            f"{'=' * 60}\n"
            f"SOURCES\n"
            + "\n".join(f"- {s}" for s in all_sources)
        )
        st.download_button(
            label="📄 Download TXT",
            data=txt_content,
            file_name=f"research_{safe_topic}_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
            mime="text/plain",
            use_container_width=True,
        )

    with dl_col3:
        st.markdown(
            f"<div class='metric-box'>"
            f"⏱ <b>{elapsed_total:.1f}s</b> total &nbsp;|&nbsp; "
            f"🔍 <b>{len(all_sources)}</b> sources &nbsp;|&nbsp; "
            f"🔄 <b>{step_count[0]}</b> agent steps"
            f"</div>",
            unsafe_allow_html=True,
        )

    st.markdown("---")
    if st.button("🔄 Research Another Topic", use_container_width=True):
        st.rerun()
