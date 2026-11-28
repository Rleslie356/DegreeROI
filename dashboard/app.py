import os
import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine, text

# 1. PAGE CONFIG & HEADER
st.set_page_config(page_title="DegreeROI", layout="wide")

st.title("DegreeROI 🎓")
st.subheader(
    "An interactive decision-support tool built to quantify the 10-year financial return of college degrees by weighing net tuition investment against long-term earnings. "
    "Filter by any combination of major, GPA, region, or college tier to benchmark outcomes and reveal top-performing pathways across any unselected criteria."
)
st.divider()

# 2. DATABASE CONNECTION & NORMALIZED JOIN QUERY
@st.cache_resource
def get_engine():
    db_url = (
        f"postgresql+psycopg2://{os.getenv('DB_USER', 'postgres')}:{os.getenv('DB_PASS', 'postgres')}"
        f"@{os.getenv('DB_HOST', 'postgres')}:{os.getenv('DB_PORT', '5432')}/{os.getenv('DB_NAME', 'degreeroi')}"
    )
    return create_engine(db_url)

@st.cache_data(ttl=600)
def load_data():
    engine = get_engine()
    
    # Primary query joining your 4 normalized tables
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
    
    # Fallback query if 02-normalize.sql has not been run on this volume yet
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
        if not df.empty:
            return df
    except Exception:
        pass
    
    return pd.read_sql(staging_query, engine)

try:
    df = load_data()
except Exception as e:
    st.error(f"Could not load data from PostgreSQL: {e}")
    st.stop()

# Clean human-readable labels for binary columns
df["internship_status"] = df["had_internship"].map({1: "Yes", 0: "No"}).fillna("Unknown")
df["on_time_status"] = df["completed_on_time"].map({1: "Yes", 0: "No"}).fillna("Unknown")

# 3. SIDEBAR HYBRID FILTERS
st.sidebar.header("Explore & Filter")
st.sidebar.caption("Leave any filter empty or at full range to see top recommendations for that category.")

selected_categories = st.sidebar.multiselect(
    "Major Category",
    options=sorted(df["major_category"].dropna().unique())
)

# Dynamically narrow major options if a category is chosen
available_majors = (
    df[df["major_category"].isin(selected_categories)]["major"].dropna().unique()
    if selected_categories
    else df["major"].dropna().unique()
)
selected_majors = st.sidebar.multiselect(
    "Desired Major(s)",
    options=sorted(available_majors)
)

selected_locations = st.sidebar.multiselect(
    "Region / Location",
    options=sorted(df["location"].dropna().unique())
)

selected_tiers = st.sidebar.multiselect(
    "College Tier",
    options=sorted(df["college_tier"].dropna().unique())
)

selected_internship = st.sidebar.selectbox(
    "Completed Internship?",
    options=["All", "Yes", "No"]
)

min_gpa, max_gpa = float(df["gpa"].min()), float(df["gpa"].max())
selected_gpa = st.sidebar.slider(
    "GPA Range",
    min_value=round(min_gpa, 2),
    max_value=round(max_gpa, 2),
    value=(round(min_gpa, 2), round(max_gpa, 2)),
    step=0.05
)

min_roi, max_roi = float(df["roi_10yr"].min()), float(df["roi_10yr"].max())
selected_roi = st.sidebar.slider(
    "10-Year Net ROI ($)",
    min_value=min_roi,
    max_value=max_roi,
    value=(min_roi, max_roi),
    step=5000.0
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
    st.warning("No records match this exact combination of filters. Try widening your GPA or ROI range.")
    st.stop()

# 5. TOP KPI METRIC CARDS (Filtered Averages vs. Dataset Baseline)
col1, col2, col3, col4, col5 = st.columns(5)

avg_roi = filtered_df["roi_10yr"].mean()
overall_roi = df["roi_10yr"].mean()
col1.metric(
    "Avg 10-Yr Net ROI",
    f"${avg_roi:,.0f}",
    delta=f"${avg_roi - overall_roi:,.0f} vs. all"
)

avg_roi_pct = filtered_df["roi_pct"].mean()
overall_roi_pct = df["roi_pct"].mean()
col2.metric(
    "Avg ROI %",
    f"{avg_roi_pct:.1f}%",
    delta=f"{avg_roi_pct - overall_roi_pct:+.1f}% vs. all"
)

avg_gpa = filtered_df["gpa"].mean()
overall_gpa = df["gpa"].mean()
col3.metric(
    "Avg GPA",
    f"{avg_gpa:.2f}",
    delta=f"{avg_gpa - overall_gpa:+.2f} vs. all"
)

avg_inv = filtered_df["investment"].mean()
overall_inv = df["investment"].mean()
col4.metric(
    "Avg Net Cost",
    f"${avg_inv:,.0f}",
    delta=f"${avg_inv - overall_inv:,.0f} vs. all",
    delta_color="inverse"
)

col5.metric("Matching Graduates", f"{len(filtered_df):,}")

st.divider()

# 6. HYBRID ADAPTIVE COMPARISON CHARTS
# Dynamically displays the top choices for whatever dimensions the user left unfiltered!
st.subheader("Top Choices & Comparisons for Your Selection")

unfiltered_dimensions = []
if not selected_majors:
    unfiltered_dimensions.append(("major", "Top Majors by Avg 10-Year Net ROI"))
if not selected_locations:
    unfiltered_dimensions.append(("location", "Top Regions by Avg 10-Year Net ROI"))
if not selected_tiers:
    unfiltered_dimensions.append(("college_tier", "College Tiers by Avg 10-Year Net ROI"))
if not selected_categories and len(unfiltered_dimensions) < 2:
    unfiltered_dimensions.append(("major_category", "Major Categories by Avg 10-Year Net ROI"))

# Fallback if user explicitly filtered all dimensions
if not unfiltered_dimensions:
    unfiltered_dimensions = [
        ("major", "Selected Majors: Avg 10-Year Net ROI"),
        ("location", "Selected Regions: Avg 10-Year Net ROI")
    ]

chart_cols = st.columns(min(len(unfiltered_dimensions), 2))

for idx, (col_name, chart_title) in enumerate(unfiltered_dimensions[:2]):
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
            col_name: col_name.replace("_", " ").title()
        }
    )
    fig.update_layout(yaxis={"categoryorder": "total ascending"}, height=430)
    chart_cols[idx].plotly_chart(fig, use_container_width=True)

# Secondary Comparison Row: Cost vs. 10-Year Earnings Scatter + 3rd Unfiltered Dimension (if any)
col_left, col_right = st.columns(2)

with col_left:
    sample_df = filtered_df.sample(min(len(filtered_df), 1500), random_state=42)
    scatter_color = "college_tier" if not selected_tiers else ("major_category" if not selected_categories else "location")
    fig_scatter = px.scatter(
        sample_df,
        x="investment",
        y="earnings_10yr_usd",
        color=scatter_color,
        hover_data=["major", "location", "gpa", "roi_10yr"],
        title="Net Cost vs. 10-Year Earnings Trade-off",
        labels={
            "investment": "Net Cost ($)",
            "earnings_10yr_usd": "10-Year Total Earnings ($)",
            scatter_color: scatter_color.replace("_", " ").title()
        },
        opacity=0.65
    )
    fig_scatter.update_layout(height=400)
    st.plotly_chart(fig_scatter, use_container_width=True)

with col_right:
    if len(unfiltered_dimensions) >= 3:
        col_name, chart_title = unfiltered_dimensions[2]
        summary_3 = (
            filtered_df.groupby(col_name, as_index=False)
            .agg(
                avg_roi=("roi_10yr", "mean"),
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
            hover_data=["avg_investment", "graduates"],
            labels={"avg_roi": "Avg 10-Year Net ROI ($)", col_name: col_name.replace("_", " ").title()}
        )
        fig_3.update_layout(yaxis={"categoryorder": "total ascending"}, height=400)
        st.plotly_chart(fig_3, use_container_width=True)
    else:
        fig_box = px.box(
            filtered_df,
            x="internship_status",
            y="roi_10yr",
            color="internship_status",
            title="10-Year Net ROI Distribution: Internship vs. No Internship",
            labels={"internship_status": "Completed Internship", "roi_10yr": "10-Year Net ROI ($)"}
        )
        fig_box.update_layout(height=400, showlegend=False)
        st.plotly_chart(fig_box, use_container_width=True)

# 7. DETAILED DATA EXPLORER
with st.expander("View Top Matching Graduate Records (Top 100 by Net ROI)"):
    display_cols = [
        "major", "major_category", "college_tier", "location",
        "gpa", "internship_status", "investment", "earnings_10yr_usd", "roi_10yr", "roi_pct"
    ]
    st.dataframe(
        filtered_df[display_cols].sort_values("roi_10yr", ascending=False).head(100),
        use_container_width=True
    )