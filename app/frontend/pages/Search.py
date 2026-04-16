import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

import streamlit as st
from app.services.search_agent import SearchAgent

# ── Page config ─────────────────────────────────────────────────────────────────
st.set_page_config(page_title="Search | DATA2DASH", page_icon="🔍", layout="wide")

# ── Custom CSS ──────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

html, body, [data-testid="stAppViewContainer"] {
    background: #0d1117;
    color: #e6edf3;
    font-family: 'Inter', sans-serif;
}
[data-testid="stSidebar"] { background: #161b22; }

/* ── Hero header ────────────────────────────────────────────────────────── */
.search-hero {
    text-align: center;
    padding: 2.2rem 0 1.2rem;
}
.search-hero h1 {
    font-size: 2.8rem;
    font-weight: 800;
    background: linear-gradient(135deg, #58a6ff 0%, #bc8cff 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    margin-bottom: 0.3rem;
    line-height: 1.2;
}
.search-hero p { color: #8b949e; font-size: 1rem; }

/* ── Chips / badges ─────────────────────────────────────────────────────── */
.chip {
    display: inline-block;
    border-radius: 20px;
    padding: 3px 11px;
    font-size: 0.76rem;
    margin: 2px 3px;
    font-weight: 500;
}
.chip-blue   { background: #0d1d33; border: 1px solid #1f6feb; color: #58a6ff; }
.chip-purple { background: #1a0e33; border: 1px solid #6e40c9; color: #bc8cff; }
.chip-green  { background: #0d2d1a; border: 1px solid #238636; color: #3fb950; }
.chip-orange { background: #2d1800; border: 1px solid #9e6a03; color: #f0883e; }

/* ── Metric summary strip ───────────────────────────────────────────────── */
.metric-strip { display: flex; gap: 10px; flex-wrap: wrap; margin: 0.8rem 0 1rem; }
.metric-pill {
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 24px;
    padding: 6px 14px;
    font-size: 0.8rem;
    color: #c9d1d9;
    display: flex;
    align-items: center;
    gap: 6px;
}
.metric-pill .mpv { font-weight: 700; color: #58a6ff; }

/* ── Paper cards ────────────────────────────────────────────────────────── */
.paper-card {
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 14px;
    padding: 20px 24px;
    margin-bottom: 14px;
    transition: border-color .2s, box-shadow .2s, transform .15s;
}
.paper-card:hover {
    border-color: #58a6ff44;
    box-shadow: 0 4px 24px #1f6feb22;
    transform: translateY(-1px);
}
.paper-title {
    font-size: 1.05rem;
    font-weight: 700;
    line-height: 1.45;
    margin-bottom: 6px;
}
.paper-title a { color: #58a6ff; text-decoration: none; }
.paper-title a:hover { text-decoration: underline; }
.paper-meta {
    font-size: 0.78rem;
    color: #8b949e;
    margin: 3px 0;
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
}
.sep { color: #30363d; }
.paper-abstract {
    font-size: 0.85rem;
    color: #c9d1d9;
    margin-top: 10px;
    line-height: 1.65;
    border-left: 3px solid #21262d;
    padding-left: 12px;
}

/* ── Relevance bar ──────────────────────────────────────────────────────── */
.rel-wrap { margin-top: 12px; }
.rel-label { font-size: 0.72rem; color: #8b949e; margin-bottom: 3px; display: flex; justify-content: space-between; }
.rel-bg { background: #21262d; border-radius: 4px; height: 6px; overflow: hidden; }
.rel-fill { height: 6px; border-radius: 4px; }

/* ── Source badges ──────────────────────────────────────────────────────── */
.src-badge {
    display: inline-block;
    padding: 2px 9px;
    border-radius: 12px;
    font-size: 0.71rem;
    font-weight: 600;
}
.src-arxiv    { background:#0d2d1a; color:#3fb950; border:1px solid #238636; }
.src-openalex { background:#1a1233; color:#bc8cff; border:1px solid #6e40c9; }
.src-semantic_scholar { background:#0d1d33; color:#58a6ff; border:1px solid #1f6feb; }

/* ── Empty state ────────────────────────────────────────────────────────── */
.empty-state {
    text-align:center; padding:5rem 0; color:#8b949e;
}
.empty-state .big-icon { font-size:3.5rem; margin-bottom:1rem; }
.empty-state h3 { color:#c9d1d9; font-size:1.3rem; margin-bottom:0.5rem; }
</style>
""", unsafe_allow_html=True)

# ── Hero ─────────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="search-hero">
  <h1>🔍 Hybrid Paper Search</h1>
  <p>AI-powered query expansion · ArXiv &amp; OpenAlex · Multi-tier semantic ranking</p>
</div>
""", unsafe_allow_html=True)

# ── Controls ──────────────────────────────────────────────────────────────────────
col_q, col_pp, col_pg = st.columns([5, 1, 1])
with col_q:
    query = st.text_input(
        "Research topic",
        placeholder='e.g.  "RAG"  ·  "Transformers"  ·  "diffusion models"  ·  "GNN"',
        label_visibility="collapsed",
    )
with col_pp:
    per_page = st.selectbox("Results / page", [5, 10, 20], index=1,
                            label_visibility="collapsed")
with col_pg:
    page = st.number_input("Page", min_value=1, value=1, step=1,
                           label_visibility="collapsed")

search_clicked = st.button("🚀  Search Papers", use_container_width=True, type="primary")

# ── Session state ─────────────────────────────────────────────────────────────────
if "search_results" not in st.session_state:
    st.session_state.search_results = None

# ── Run search ────────────────────────────────────────────────────────────────────
if search_clicked:
    if not query.strip():
        st.warning("Please enter a search query.")
    else:
        with st.spinner("🤖 Expanding query · searching ArXiv & OpenAlex · ranking results…"):
            try:
                agent   = SearchAgent()
                results = agent.search(query=query.strip(), page=page, per_page=per_page)
                st.session_state.search_results = results
            except Exception as e:
                st.error(f"Search failed: {e}")
                st.stop()

# ── Display ───────────────────────────────────────────────────────────────────────
results = st.session_state.search_results

if results:
    # ── AI Query Expansion row ─────────────────────────────────────────────────
    exp_chips = " ".join(
        f'<span class="chip chip-blue">🔎 {q}</span>'
        for q in results.get("expanded_queries", [])
    )
    kw_chips = " ".join(
        f'<span class="chip chip-purple">{kw}</span>'
        for kw in results.get("semantic_keywords", [])
    )
    st.markdown(f"""
    <div style="background:#161b22;border:1px solid #30363d;border-radius:12px;
                padding:14px 18px;margin-bottom:1rem">
      <div style="font-size:.72rem;font-weight:700;color:#58a6ff;
                  letter-spacing:.06em;text-transform:uppercase;margin-bottom:6px">
        🧠 AI Query Expansion
      </div>
      <div style="margin-bottom:6px">
        <span style="font-size:.72rem;color:#8b949e;font-weight:600">SEARCH VARIANTS &nbsp;</span>
        {exp_chips}
      </div>
      <div>
        <span style="font-size:.72rem;color:#8b949e;font-weight:600">SEMANTIC KEYWORDS &nbsp;</span>
        {kw_chips}
      </div>
    </div>
    """, unsafe_allow_html=True)

    # ── Metric strip ───────────────────────────────────────────────────────────
    total  = results.get("total_found", 0)
    papers = results["papers"]
    srcs   = results.get("source_counts", {})
    n_vars = len(results.get("expanded_queries", []))

    st.markdown(f"""
    <div class="metric-strip">
      <div class="metric-pill">📄 <span class="mpv">{total}</span> unique papers</div>
      <div class="metric-pill">arXiv <span class="mpv">{srcs.get('arxiv', 0)}</span></div>
      <div class="metric-pill">OpenAlex <span class="mpv">{srcs.get('openalex', 0)}</span></div>
      <div class="metric-pill">🧠 <span class="mpv">{n_vars}</span> query variants</div>
      <div class="metric-pill">📄 page <span class="mpv">{page}</span></div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown(
        f'<p style="color:#8b949e;font-size:.82rem;margin-bottom:.8rem">'
        f'Showing <b style="color:#c9d1d9">{len(papers)}</b> of '
        f'<b style="color:#c9d1d9">{total}</b> results</p>',
        unsafe_allow_html=True,
    )

    # ── Paper cards ────────────────────────────────────────────────────────────
    for paper in papers:
        sem      = getattr(paper, "semantic_score", 0.0)
        pct      = int(sem * 100)
        src_cls  = f"src-{paper.source}"
        src_label = {
            "arxiv":            "arXiv",
            "semantic_scholar": "Semantic Scholar",
            "openalex":         "OpenAlex",
        }.get(paper.source, paper.source)

        # Authors
        authors_str = ", ".join(paper.authors[:3])
        if len(paper.authors) > 3:
            authors_str += f" +{len(paper.authors)-3} more"

        # Abstract snippet
        snippet = (paper.abstract[:450] + "…") if len(paper.abstract) > 450 else paper.abstract

        # Topic tags
        tags_html = " ".join(
            f'<span class="chip chip-green">{t}</span>'
            for t in (paper.topic_tags or [])[:5]
        )

        # Relevance bar color
        if pct >= 70:
            bar_color = "linear-gradient(90deg,#238636,#3fb950)"
        elif pct >= 40:
            bar_color = "linear-gradient(90deg,#1f6feb,#58a6ff)"
        else:
            bar_color = "linear-gradient(90deg,#6e40c9,#bc8cff)"

        # Citation display
        cite_str  = f"{paper.citations:,}" if paper.citations else "—"
        year_str  = paper.published_date[:4] if paper.published_date else "N/A"
        date_full = paper.published_date or "N/A"

        st.markdown(f"""
        <div class="paper-card">
          <div class="paper-title">
            <a href="{paper.url}" target="_blank">{paper.title}</a>
          </div>
          <div class="paper-meta">
            <span>👤 {authors_str or 'Unknown'}</span>
            <span class="sep">|</span>
            <span>📅 {date_full}</span>
            <span class="sep">|</span>
            <span>📚 {cite_str} citations</span>
            <span class="sep">|</span>
            <span class="src-badge {src_cls}">{src_label}</span>
          </div>
          {('<div style="margin-top:7px">' + tags_html + '</div>') if tags_html else ''}
          <div class="paper-abstract">{snippet or '<i>No abstract available.</i>'}</div>
          <div class="rel-wrap">
            <div class="rel-label">
              <span>Semantic Relevance</span>
              <span style="color:#c9d1d9;font-weight:600">{pct}%</span>
            </div>
            <div class="rel-bg">
              <div class="rel-fill" style="width:{pct}%;background:{bar_color}"></div>
            </div>
          </div>
        </div>
        """, unsafe_allow_html=True)

    # ── Pagination hint ────────────────────────────────────────────────────────
    if total > per_page:
        max_page = (total + per_page - 1) // per_page
        st.info(
            f"📄 Page {page} of {max_page}. "
            f"Adjust the **Page** number above to load more results.",
            icon="📄",
        )

    st.markdown(
        '<p style="font-size:.75rem;color:#444d56;text-align:center;margin-top:1rem">'
        'Sources: ArXiv · OpenAlex &nbsp;·&nbsp; Powered by Groq LLM</p>',
        unsafe_allow_html=True,
    )

elif not search_clicked:
    # ── Landing / empty state ──────────────────────────────────────────────────
    st.markdown("""
    <div class="empty-state">
      <div class="big-icon">🔬</div>
      <h3>Discover Academic Papers with Hybrid AI Search</h3>
      <p>
        Type any concept or acronym — the AI maps it to the right papers even when the
        exact term is not in the title.<br>
        <br>
        <span class="chip chip-blue">RAG</span>
        <span class="chip chip-blue">Transformers</span>
        <span class="chip chip-blue">GAN</span>
        <span class="chip chip-blue">BERT</span>
        <span class="chip chip-blue">diffusion models</span>
        <span class="chip chip-blue">GNN</span>
        <span class="chip chip-blue">RLHF</span>
        <span class="chip chip-blue">federated learning</span>
      </p>
    </div>
    """, unsafe_allow_html=True)