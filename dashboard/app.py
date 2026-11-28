import os
import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine

# 1. PAGE CONFIG & HEADER
st.set_page_config(page_title="DegreeROI", layout="wide")

st.title("DegreeROI🎓")
st.markdown(
    "An interactive decision-support tool built to quantify the 10-year financial return of college degrees "
    "by weighing net tuition investment against long-term earnings. Filter by any combination of major, GPA, "
    "region, or college tier to benchmark outcomes and reveal top-performing pathways across any unselected criteria."
)
st.divider()

# 2. DATABASE CONNECTION & DATA CLEANING
@st.cache_resource
def get_engine():
    db_url = (
        f"postgresql+psycopg2://{os.getenv('DB_USER', 'postgres')}:{os.getenv('DB_PASS', 'postgres')}"
        f"@{os.getenv('DB_HOST', 'postgres')}:{os.getenv('DB_PORT', '5432')}/{os.getenv('DB_NAME', 'degreeroi')}"
    )
    return create_engine(db_url)

def clean_label(series: pd.Series) -> pd.Series:
    """Converts raw snake_case database values (e.g., 'ivy_plus') into readable Title Case ('Ivy Plus')."""
    return (
        series.astype(str)
        .str.replace("_", " ", regex=False)
        .str.title()
        .replace({"Nan": "Unknown", "None": "Unknown"})
    )

@st.cache_data(ttl=600)
def load_data():
    engine = get_engine()

    normalized_query = """
    SELECT 
        g.grad_id,
        g.major,
        g.major_category,
        g.region AS location,
        a.gpa,
        a.institution_tier AS college_tier,
        a.had_internship,
        a.completed_on_time,
        m.net_cost_usd AS investment,
        m.debt_usd,
        m.earnings_10yr_usd,
        r.net_roi_usd AS roi_10yr,
        r.roi_pct
    FROM graduate g
    JOIN academics a ON g.grad_id = a.grad_id
    JOIN money m ON g.grad_id = m.grad_id
    JOIN roi_targets r ON g.grad_id = r.grad_id;
    """

    staging_query = """
    SELECT 
        grad_id,
        major,
        major_category,
        region AS location,
        gpa,
        institution_tier AS college_tier,
        had_internship,
        completed_on_time,
        net_cost_usd AS investment,
        debt_usd,
        earnings_10yr_usd,
        net_roi_usd AS roi_10yr,
        roi_pct
    FROM graduate_staging;
    """
    try:
        df = pd.read_sql(normalized_query, engine)
        if df.empty:
            df = pd.read_sql(staging_query, engine)
    except Exception:
        df = pd.read_sql(staging_query, engine)

    # Humanize categorical labels and binary flags
    for col in ["major", "major_category", "location", "college_tier"]:
        df[col] = clean_label(df[col])

    df["internship_status"] = df["had_internship"].map({1: "Yes", 0: "No"}).fillna("Unknown")
    df["on_time_status"] = df["completed_on_time"].map({1: "Yes", 0: "No"}).fillna("Unknown")
    return df

try:
    df = load_data()
except Exception as e:
    st.error(f"Could not load data from PostgreSQL: {e}")
    st.stop()

# 3. SIDEBAR HYBRID FILTERS WITH ONE-CLICK RESET
min_gpa, max_gpa = round(float(df["gpa"].min()), 2), round(float(df["gpa"].max()), 2)
min_roi, max_roi = float(df["roi_10yr"].min()), float(df["roi_10yr"].max())

def reset_filters():
    st.session_state["filter_categories"] = []
    st.session_state["filter_majors"] = []
    st.session_state["filter_locations"] = []
    st.session_state["filter_tiers"] = []
    st.session_state["filter_internship"] = "All"
    st.session_state["filter_gpa"] = (min_gpa, max_gpa)
    st.session_state["filter_roi"] = (min_roi, max_roi)

st.sidebar.header("Explore & Filter")
st.sidebar.caption("Leave any filter empty or at full range to see top recommendations for that category.")
st.sidebar.button("Reset All Filters", on_click=reset_filters, use_container_width=True)
st.sidebar.divider()

selected_categories = st.sidebar.multiselect(
    "Major Category",
    options=sorted(df["major_category"].unique()),
    key="filter_categories"
)

available_majors = (
    df[df["major_category"].isin(selected_categories)]["major"].unique()
    if selected_categories
    else df["major"].unique()
)
selected_majors = st.sidebar.multiselect(
    "Desired Major(s)",
    options=sorted(available_majors),
    key="filter_majors"
)

selected_locations = st.sidebar.multiselect(
    "Region / Location",
    options=sorted(df["location"].unique()),
    key="filter_locations"
)

selected_tiers = st.sidebar.multiselect(
    "College Tier",
    options=sorted(df["college_tier"].unique()),
    key="filter_tiers"
)

selected_internship = st.sidebar.selectbox(
    "Completed Internship?",
    options=["All", "Yes", "No"],
    key="filter_internship"
)

selected_gpa = st.sidebar.slider(
    "GPA Range",
    min_value=min_gpa,
    max_value=max_gpa,
    value=(min_gpa, max_gpa),
    step=0.05,
    key="filter_gpa"
)

selected_roi = st.sidebar.slider(
    "10-Year Net ROI ($)",
    min_value=min_roi,
    max_value=max_roi,
    value=(min_roi, max_roi),
    step=5000.0,
    key="filter_roi"
)

# 4. APPLY DYNAMIC FILTERS
filtered_df = df.copy()

if selected_categories:
    filtered_df = filtered_df[filtered_df["major_category"].isin(selected_categories)]
if selected_majors:
    filtered_df = filtered_df[filtered_df["major"].isin(selected_majors)]
if selected_locations:
    filtered_df = filtered_df[filtered_df["location"].isin(selected_locations)]
if selected_tiers:
    filtered_df = filtered_df[filtered_df["college_tier"].isin(selected_tiers)]
if selected_internship != "All":
    filtered_df = filtered_df[filtered_df["internship_status"] == selected_internship]

filtered_df = filtered_df[
    (filtered_df["gpa"].between(selected_gpa[0], selected_gpa[1])) &
    (filtered_df["roi_10yr"].between(selected_roi[0], selected_roi[1]))
]

if filtered_df.empty:
    st.warning("No records match this exact combination of filters. Click **Reset All Filters** in the sidebar or widen a slider.")
    st.stop()

# 5. TOP KPI METRIC CARDS
col1, col2, col3, col4, col5 = st.columns(5)

avg_roi = filtered_df["roi_10yr"].mean()
overall_roi = df["roi_10yr"].mean()
col1.metric("Avg 10-Yr Net ROI", f"${avg_roi:,.0f}", delta=f"${avg_roi - overall_roi:,.0f} vs. all")

avg_roi_pct = filtered_df["roi_pct"].mean()
overall_roi_pct = df["roi_pct"].mean()
col2.metric("Avg ROI %", f"{avg_roi_pct:.1f}%", delta=f"{avg_roi_pct - overall_roi_pct:+.1f}% vs. all")

avg_gpa = filtered_df["gpa"].mean()
overall_gpa = df["gpa"].mean()
col3.metric("Avg GPA", f"{avg_gpa:.2f}", delta=f"{avg_gpa - overall_gpa:+.2f} vs. all")

avg_inv = filtered_df["investment"].mean()
overall_inv = df["investment"].mean()
col4.metric("Avg Net Cost", f"${avg_inv:,.0f}", delta=f"${avg_inv - overall_inv:,.0f} vs. all", delta_color="inverse")

col5.metric("Matching Graduates", f"{len(filtered_df):,}")

# 6. PLAIN-ENGLISH DYNAMIC TAKEAWAY CALLOUT
unfiltered_dimensions = []
if not selected_majors:
    unfiltered_dimensions.append(("major", "Major", "Top Majors by Avg 10-Year Net ROI"))
if not selected_locations:
    unfiltered_dimensions.append(("location", "Region", "Top Regions by Avg 10-Year Net ROI"))
if not selected_tiers:
    unfiltered_dimensions.append(("college_tier", "College Tier", "College Tiers by Avg 10-Year Net ROI"))
if not selected_categories:
    unfiltered_dimensions.append(("major_category", "Major Category", "Major Categories by Avg 10-Year Net ROI"))

if not unfiltered_dimensions:
    unfiltered_dimensions = [
        ("major", "Major", "Selected Majors: Avg 10-Year Net ROI"),
        ("location", "Region", "Selected Regions: Avg 10-Year Net ROI")
    ]

primary_col, primary_label, _ = unfiltered_dimensions[0]
top_row = (
    filtered_df.groupby(primary_col, as_index=False)["roi_10yr"]
    .mean()
    .sort_values("roi_10yr", ascending=False)
    .iloc[0]
)
diff_pct = ((top_row["roi_10yr"] - overall_roi) / abs(overall_roi)) * 100 if overall_roi != 0 else 0

st.info(
    f"**Key Takeaway:** For your current filter selection, **{top_row[primary_col]}** is the top-performing "
    f"**{primary_label.lower()}** with an average 10-year net ROI of **${top_row['roi_10yr']:,.0f}** "
    f"({diff_pct:+.1f}% compared to the overall dataset average)."
)

# 7. ORGANIZED TABS TO DECLUTTER THE INTERFACE
tab_rec, tab_tradeoff, tab_data = st.tabs([
    "Top Recommendations",
    "Cost vs. Earnings Trade-off",
    "Internship Impact & Raw Data"
])

with tab_rec:
    st.caption("Charts below automatically rank the top options for the categories you left open in the sidebar.")
    top_charts = unfiltered_dimensions[:2]
    chart_cols = st.columns(len(top_charts))

    for idx, (col_name, clean_name, chart_title) in enumerate(top_charts):
        summary = (
            filtered_df.groupby(col_name, as_index=False)
            .agg(
                avg_roi=("roi_10yr", "mean"),
                avg_roi_pct=("roi_pct", "mean"),
                avg_investment=("investment", "mean"),
                avg_gpa=("gpa", "mean"),
                graduates=("grad_id", "count")
            )
            .sort_values("avg_roi", ascending=False)
            .head(10)
        )
        fig = px.bar(
            summary,
            x="avg_roi",
            y=col_name,
            orientation="h",
            title=chart_title,
            text_auto="$.3s",
            color="avg_roi_pct",
            color_continuous_scale="Blues",
            hover_data={
                "avg_roi": ":$,.0f",
                "avg_roi_pct": ":.1f",
                "avg_investment": ":$,.0f",
                "avg_gpa": ":.2f",
                "graduates": ":,"
            },
            labels={
                "avg_roi": "Avg 10-Year Net ROI ($)",
                "avg_roi_pct": "Avg ROI %",
                col_name: clean_name
            }
        )
        fig.update_layout(yaxis={"categoryorder": "total ascending"}, height=440)
        chart_cols[idx].plotly_chart(fig, use_container_width=True)

    if len(unfiltered_dimensions) >= 3:
        col_name, clean_name, chart_title = unfiltered_dimensions[2]
        summary_3 = (
            filtered_df.groupby(col_name, as_index=False)
            .agg(
                avg_roi=("roi_10yr", "mean"),
                avg_roi_pct=("roi_pct", "mean"),
                avg_investment=("investment", "mean"),
                graduates=("grad_id", "count")
            )
            .sort_values("avg_roi", ascending=False)
            .head(10)
        )
        fig_3 = px.bar(
            summary_3,
            x="avg_roi",
            y=col_name,
            orientation="h",
            title=chart_title,
            text_auto="$.3s",
            color="avg_roi_pct",
            color_continuous_scale="Blues",
            hover_data={"avg_roi": ":$,.0f", "avg_investment": ":$,.0f", "graduates": ":,"},
            labels={"avg_roi": "Avg 10-Year Net ROI ($)", "avg_roi_pct": "Avg ROI %", col_name: clean_name}
        )
        fig_3.update_layout(yaxis={"categoryorder": "total ascending"}, height=380)
        st.plotly_chart(fig_3, use_container_width=True)

with tab_tradeoff:
    st.caption(
        "Each point represents a major's average net cost versus its average 10-year earnings. "
        "Bubble size reflects the number of graduates—bubbles higher and further left deliver the strongest return."
    )
    major_summary = (
        filtered_df.groupby(["major", "major_category"], as_index=False)
        .agg(
            avg_investment=("investment", "mean"),
            avg_earnings=("earnings_10yr_usd", "mean"),
            avg_roi=("roi_10yr", "mean"),
            graduates=("grad_id", "count")
        )
    )
    fig_bubble = px.scatter(
        major_summary,
        x="avg_investment",
        y="avg_earnings",
        size="graduates",
        color="major_category",
        hover_name="major",
        hover_data={
            "avg_investment": ":$,.0f",
            "avg_earnings": ":$,.0f",
            "avg_roi": ":$,.0f",
            "graduates": ":,"
        },
        title="Major Comparison: Average Net Cost vs. 10-Year Earnings",
        labels={
            "avg_investment": "Average Net Cost ($)",
            "avg_earnings": "Average 10-Year Earnings ($)",
            "major_category": "Major Category",
            "graduates": "Graduates"
        }
    )
    fig_bubble.update_layout(height=500)
    st.plotly_chart(fig_bubble, use_container_width=True)

with tab_data:
    col_box, col_tbl = st.columns([1, 2])
    with col_box:
        fig_box = px.box(
            filtered_df,
            x="internship_status",
            y="roi_10yr",
            color="internship_status",
            title="ROI Distribution by Internship Status",
            labels={"internship_status": "Completed Internship", "roi_10yr": "10-Year Net ROI ($)"}
        )
        fig_box.update_layout(height=450, showlegend=False)
        st.plotly_chart(fig_box, use_container_width=True)

    with col_tbl:
        st.markdown("**Top 100 Matching Graduate Records (Sorted by 10-Year Net ROI)**")
        display_cols = [
            "major", "major_category", "college_tier", "location",
            "gpa", "internship_status", "investment", "earnings_10yr_usd", "roi_10yr", "roi_pct"
        ]
        renamed_df = filtered_df[display_cols].sort_values("roi_10yr", ascending=False).head(100).rename(columns={
            "major": "Major",
            "major_category": "Category",
            "college_tier": "College Tier",
            "location": "Region",
            "gpa": "GPA",
            "internship_status": "Internship",
            "investment": "Net Cost ($)",
            "earnings_10yr_usd": "10-Yr Earnings ($)",
            "roi_10yr": "10-Yr Net ROI ($)",
            "roi_pct": "ROI %"
        })
        st.dataframe(renamed_df, use_container_width=True, height=415)