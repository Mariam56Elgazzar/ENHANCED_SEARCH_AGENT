import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(page_title="Insights | DATA2DASH", page_icon="📊", layout="wide")

# ── Styling ─────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [data-testid="stAppViewContainer"] {
    background: #0d1117;
    color: #e6edf3;
    font-family: 'Inter', sans-serif;
}
[data-testid="stSidebar"] { background: #161b22; }

/* ── section header ─────────────────────────────────────────────────────── */
.section-title {
    font-size: 1.05rem;
    font-weight: 700;
    color: #c9d1d9;
    letter-spacing: .04em;
    text-transform: uppercase;
    margin: 1.6rem 0 0.6rem;
    padding-bottom: 4px;
    border-bottom: 1px solid #21262d;
}

/* ── metric cards ───────────────────────────────────────────────────────── */
.metric-grid { display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 1.2rem; }
.metric-card {
    flex: 1; min-width: 130px;
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 12px;
    padding: 14px 18px;
    text-align: center;
    transition: border-color .2s;
}
.metric-card:hover { border-color: #58a6ff; }
.metric-card .val { font-size: 1.7rem; font-weight: 800; color: #58a6ff; }
.metric-card .lbl { font-size: 0.72rem; color: #8b949e; margin-top: 3px; }
.metric-card .delta { font-size: 0.78rem; margin-top: 4px; }
.trend-rising   { color: #3fb950; }
.trend-declining{ color: #f85149; }
.trend-stable   { color: #8b949e; }

/* ── insight card ───────────────────────────────────────────────────────── */
.insight-card {
    background: linear-gradient(135deg, #0d1d33 0%, #1a0e33 100%);
    border: 1px solid #1f6feb;
    border-radius: 14px;
    padding: 20px 24px;
    margin-bottom: 1.2rem;
    line-height: 1.7;
    color: #c9d1d9;
    font-size: 0.95rem;
}
.insight-card .insight-label {
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: .08em;
    text-transform: uppercase;
    color: #58a6ff;
    margin-bottom: 8px;
}

/* ── cited paper row ────────────────────────────────────────────────────── */
.cited-row {
    display: flex;
    align-items: center;
    gap: 12px;
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 10px;
    padding: 12px 16px;
    margin-bottom: 8px;
    transition: border-color .2s;
}
.cited-row:hover { border-color: #58a6ff; }
.cited-rank {
    font-size: 1.4rem;
    font-weight: 800;
    color: #30363d;
    min-width: 30px;
    text-align: center;
}
.cited-title { font-size: 0.88rem; font-weight: 600; color: #e6edf3; }
.cited-meta  { font-size: 0.76rem; color: #8b949e; margin-top: 3px; }
.cited-badge {
    margin-left: auto;
    background: #0d2d1a;
    border: 1px solid #238636;
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 0.78rem;
    font-weight: 700;
    color: #3fb950;
    white-space: nowrap;
}

/* ── chart containers ───────────────────────────────────────────────────── */
.chart-box {
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 12px;
    padding: 16px 20px;
    margin-bottom: 1rem;
}
</style>
""", unsafe_allow_html=True)

# ── Page header ──────────────────────────────────────────────────────────────────
st.markdown("""
<div style="padding: 1.2rem 0 0.4rem">
  <h1 style="font-size:2.2rem;font-weight:800;
             background:linear-gradient(135deg,#58a6ff,#bc8cff);
             -webkit-background-clip:text;-webkit-text-fill-color:transparent;
             margin-bottom:0.2rem">
    📊 Research Insights
  </h1>
  <p style="color:#8b949e;font-size:0.95rem">
    Deep analytics on your search results — trends, top authors, field distribution, and more.
  </p>
</div>
""", unsafe_allow_html=True)

# ── Guard: need search results ────────────────────────────────────────────────────
results = st.session_state.get("search_results", None)

if not results:
    st.markdown("""
    <div style="text-align:center;padding:5rem 0;color:#8b949e">
      <div style="font-size:3rem">📊</div>
      <h3 style="color:#c9d1d9;margin-top:1rem">No data yet</h3>
      <p>Run a search on the <b>Search</b> page first, then come back here for insights.</p>
    </div>
    """, unsafe_allow_html=True)
    st.stop()

analytics = results["analytics"]
query     = results.get("query", "")

# ───────────────────────────────────────────────────────────────────────────────
# 1. Summary metric cards
# ───────────────────────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">Summary</div>', unsafe_allow_html=True)

trend_raw   = analytics.trend_status  # e.g. "📈 Rising"
trend_class = (
    "trend-rising"    if "Rising"   in trend_raw else
    "trend-declining" if "Declining" in trend_raw else
    "trend-stable"
)

st.markdown(f"""
<div class="metric-grid">
  <div class="metric-card">
    <div class="val">{analytics.total_papers}</div>
    <div class="lbl">Total Papers</div>
  </div>
  <div class="metric-card">
    <div class="val">{analytics.papers_last_30_days}</div>
    <div class="lbl">Published Last 30 Days</div>
  </div>
  <div class="metric-card">
    <div class="val">{analytics.avg_citations:,.1f}</div>
    <div class="lbl">Avg Citations / Paper</div>
  </div>
  <div class="metric-card">
    <div class="val">{analytics.max_citations:,}</div>
    <div class="lbl">Most Cited Paper</div>
  </div>
  <div class="metric-card">
    <div class="val"><span class="{trend_class}">{trend_raw}</span></div>
    <div class="lbl">Publication Trend</div>
  </div>
</div>
""", unsafe_allow_html=True)

# ───────────────────────────────────────────────────────────────────────────────
# 2. LLM Research Insight
# ───────────────────────────────────────────────────────────────────────────────
if analytics.llm_insight:
    st.markdown('<div class="section-title">🤖 AI Research Landscape Summary</div>',
                unsafe_allow_html=True)
    st.markdown(f"""
    <div class="insight-card">
      <div class="insight-label">✨ Generated by AI · for query "{query}"</div>
      {analytics.llm_insight}
    </div>
    """, unsafe_allow_html=True)

# ───────────────────────────────────────────────────────────────────────────────
# 3. Charts — two columns
# ───────────────────────────────────────────────────────────────────────────────
col_left, col_right = st.columns(2, gap="large")

with col_left:
    # ── Monthly publication trend ──────────────────────────────────────────────
    st.markdown('<div class="section-title">📅 Monthly Publication Volume</div>',
                unsafe_allow_html=True)
    if analytics.monthly_counts:
        df_trend = pd.DataFrame(
            list(analytics.monthly_counts.items()),
            columns=["Month", "Papers"]
        )
        fig_trend = px.line(df_trend, x="Month", y="Papers", markers=True)
        fig_trend.update_traces(line_color="#58a6ff", marker_color="#58a6ff")
        fig_trend.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(l=0, r=0, t=10, b=0), xaxis_title=None)
        st.plotly_chart(fig_trend, use_container_width=True)
    else:
        st.info("Not enough date data to show trend.")

    # ── Year distribution ──────────────────────────────────────────────────────
    st.markdown('<div class="section-title">📆 Papers by Publication Year</div>',
                unsafe_allow_html=True)
    if analytics.year_distribution:
        df_years = pd.DataFrame(
            list(analytics.year_distribution.items()),
            columns=["Year", "Papers"]
        )
        fig_years = px.bar(df_years, x="Year", y="Papers")
        fig_years.update_traces(marker_color="#bc8cff")
        fig_years.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(l=0, r=0, t=10, b=0), xaxis_title=None)
        st.plotly_chart(fig_years, use_container_width=True)
    else:
        st.info("No year data available.")

with col_right:
    # ── Field / topic distribution ─────────────────────────────────────────────
    st.markdown('<div class="section-title">🏷️ Research Field Distribution</div>',
                unsafe_allow_html=True)
    if analytics.field_distribution:
        df_fields = (
            pd.DataFrame(
                list(analytics.field_distribution.items()),
                columns=["Field", "Count"]
            )
            .sort_values("Count", ascending=True)
            .tail(10)
        )
        fig_fields = px.bar(df_fields, x="Count", y="Field", orientation='h')
        fig_fields.update_traces(marker_color="#3fb950")
        fig_fields.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(l=0, r=0, t=10, b=0), yaxis_title=None)
        st.plotly_chart(fig_fields, use_container_width=True)
    else:
        st.info("No field/topic data available.")

    # ── Top Authors ────────────────────────────────────────────────────────────
    st.markdown('<div class="section-title">👤 Most Prolific Authors</div>',
                unsafe_allow_html=True)
    if analytics.top_authors:
        df_authors = (
            pd.DataFrame(analytics.top_authors, columns=["Author", "Papers"])
            .sort_values("Papers", ascending=True)
        )
        fig_authors = px.bar(df_authors, x="Papers", y="Author", orientation='h')
        fig_authors.update_traces(marker_color="#f0883e")
        fig_authors.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(l=0, r=0, t=10, b=0), yaxis_title=None)
        st.plotly_chart(fig_authors, use_container_width=True)
    else:
        st.info("No author data available.")

# ───────────────────────────────────────────────────────────────────────────────
# 4. Top Cited Papers
# ───────────────────────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">🏆 Most Cited Papers in Results</div>',
            unsafe_allow_html=True)

if analytics.top_cited_papers:
    medal = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣"]
    for i, p in enumerate(analytics.top_cited_papers):
        authors_str = ", ".join(p["authors"]) + (" et al." if len(p["authors"]) >= 2 else "")
        src_map = {
            "arxiv": "arXiv",
            "semantic_scholar": "Semantic Scholar",
            "openalex": "OpenAlex",
        }
        src_label = src_map.get(p.get("source", ""), p.get("source", ""))
        st.markdown(f"""
        <div class="cited-row">
          <div class="cited-rank">{medal[i] if i < len(medal) else i+1}</div>
          <div style="flex:1;min-width:0">
            <div class="cited-title">
              <a href="{p['url']}" target="_blank"
                 style="color:#e6edf3;text-decoration:none">{p['title']}</a>
            </div>
            <div class="cited-meta">
              {authors_str or 'Unknown'} · {p['year']} · {src_label}
            </div>
          </div>
          <div class="cited-badge">📚 {p['citations']:,} citations</div>
        </div>
        """, unsafe_allow_html=True)
else:
    st.info("No citation data available.")

# ───────────────────────────────────────────────────────────────────────────────
# 5. Top Keywords table
# ───────────────────────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">🔑 Top Research Keywords / Fields</div>',
            unsafe_allow_html=True)
if analytics.top_keywords:
    df_kw = pd.DataFrame(analytics.top_keywords, columns=["Keyword / Field", "# Papers"])
    st.dataframe(
        df_kw,
        use_container_width=True,
        hide_index=True,
        column_config={
            "# Papers": st.column_config.ProgressColumn(
                "# Papers",
                min_value=0,
                max_value=int(df_kw["# Papers"].max()),
                format="%d",
            )
        },
    )
else:
    st.info("No keyword data available.")