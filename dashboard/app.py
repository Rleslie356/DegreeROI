import os
import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine

# 1. PAGE CONFIG & HEADER
st.set_page_config(page_title="DegreeROI", layout="wide")

st.title("🎓 DegreeROI 📈")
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
        mj.major_category,
        g.region AS location,
        a.gpa,
        a.institution_tier AS college_tier,
        a.had_internship,
        a.completed_on_time,
        m.net_cost_usd AS investment,
        m.debt_usd,
        m.earnings_10yr_usd,
        m.hs_baseline_10yr_usd,
        m.added_earnings_10yr_usd,
        r.net_roi_usd AS roi_10yr,
        r.roi_pct,
        r.positive_roi,
        r.high_roi
    FROM graduate g
    JOIN major mj ON g.major = mj.major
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
        hs_baseline_10yr_usd,
        added_earnings_10yr_usd,
        net_roi_usd AS roi_10yr,
        roi_pct,
        positive_roi,
        high_roi
    FROM graduate_staging;
    """
    try:
        df = pd.read_sql(normalized_query, engine)
        if df.empty:
            df = pd.read_sql(staging_query, engine)
    except Exception:
        df = pd.read_sql(staging_query, engine)

    for col in ["major", "major_category", "location", "college_tier"]:
        df[col] = clean_label(df[col])

    df["internship_status"] = df["had_internship"].map({1: "Yes", 0: "No"}).fillna("Unknown")
    df["on_time_status"] = df["completed_on_time"].map({1: "On-Time (4 Yr)", 0: "Delayed (>4 Yr)"}).fillna("Unknown")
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
    st.session_state["filter_internship"] = "Any"
    st.session_state["filter_gpa"] = (min_gpa, max_gpa)
    st.session_state["filter_roi"] = (min_roi, max_roi)

st.sidebar.header("🔍 Explore & Filter")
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
    options=["Any", "Yes", "No"],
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
if selected_internship != "Any":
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

# 7. ORGANIZED TABS
tab_rec, tab_tradeoff, tab_risk, tab_data, tab_h2h = st.tabs([
    "Top Recommendations",
    "Cost vs. Earnings Trade-off",
    "Risk & Reality Check",
    "Internship Impact & Raw Data",
    "Head-to-Head Compare"
])

# --- TAB 1: TOP RECOMMENDATIONS ---
with tab_rec:
    st.subheader("🏆 Top Recommendations")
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

# --- TAB 2: COST VS. EARNINGS TRADE-OFF ---
with tab_tradeoff:
    st.subheader("⚖️ Cost vs. Earnings Trade-off")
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


# --- TAB 3: RISK & GRADUATION REALITY CHECK (SUGGESTION 3) ---
with tab_risk:
    st.subheader("🚩 Risk & Graduation Reality Check")
    st.caption(
        "A high average ROI can mask financial risk. These metrics show how reliably graduates in your "
        "current sidebar selection outperform a high school baseline and finish on time."
    )

    pos_roi_rate = filtered_df["positive_roi"].mean() * 100
    high_roi_rate = filtered_df["high_roi"].mean() * 100
    avg_debt = filtered_df["debt_usd"].mean()
    on_time_rate = filtered_df["completed_on_time"].mean() * 100

    r1, r2, r3, r4 = st.columns(4)
    r1.metric(
        "Positive ROI Rate",
        f"{pos_roi_rate:.1f}%",
        help="Percentage of graduates whose 10-year earnings exceeded both tuition cost and the high school baseline."
    )
    r2.metric(
        "High ROI Achievers",
        f"{high_roi_rate:.1f}%",
        help="Percentage of graduates reaching top-tier 10-year financial return benchmarks."
    )
    r3.metric(
        "Avg Student Debt",
        f"${avg_debt:,.0f}",
        delta=f"${avg_debt - df['debt_usd'].mean():,.0f} vs. all",
        delta_color="inverse"
    )
    r4.metric(
        "4-Year On-Time Grad Rate",
        f"{on_time_rate:.1f}%",
        delta=f"{on_time_rate - (df['completed_on_time'].mean() * 100):+.1f}% vs. all"
    )

    st.divider()

    risk_col1, risk_col2 = st.columns(2)

    with risk_col1:
        ontime_summary = (
            filtered_df.groupby("on_time_status", as_index=False)
            .agg(
                avg_roi=("roi_10yr", "mean"),
                avg_debt=("debt_usd", "mean"),
                graduates=("grad_id", "count")
            )
        )
        fig_ontime = px.bar(
            ontime_summary,
            x="on_time_status",
            y="avg_roi",
            color="on_time_status",
            text_auto="$.3s",
            hover_data={"avg_debt": ":$,.0f", "graduates": ":,"},
            title="Cost of Delay: 10-Year Net ROI by Graduation Timing",
            labels={"on_time_status": "Graduation Timeline", "avg_roi": "Avg 10-Year Net ROI ($)"}
        )
        fig_ontime.update_layout(height=410, showlegend=False)
        st.plotly_chart(fig_ontime, use_container_width=True)

    with risk_col2:
        tier_risk = (
            filtered_df.groupby("college_tier", as_index=False)
            .agg(
                avg_debt=("debt_usd", "mean"),
                avg_roi=("roi_10yr", "mean"),
                pos_rate=("positive_roi", lambda s: s.mean() * 100),
                graduates=("grad_id", "count")
            )
            .sort_values("avg_roi", ascending=False)
        )
        fig_debt = px.bar(
            tier_risk,
            x="college_tier",
            y=["avg_roi", "avg_debt"],
            barmode="group",
            text_auto="$.3s",
            title="Avg 10-Year Net ROI vs. Student Debt by College Tier",
            labels={
                "college_tier": "College Tier",
                "value": "Amount ($)",
                "variable": "Metric"
            }
        )
        fig_debt.for_each_trace(lambda t: t.update(name="Avg 10-Yr Net ROI" if t.name == "avg_roi" else "Avg Student Debt"))
        fig_debt.update_layout(height=410)
        st.plotly_chart(fig_debt, use_container_width=True)

# --- TAB 4: INTERNSHIP IMPACT & RAW DATA ---
with tab_data:
    st.subheader("💼 Internship Impact & Raw Data")
    st.caption("Internship experience is a key differentiator in long-term financial outcomes. The chart below shows how ROI varies by internship completion status, and the table lists the top 100 matching graduate records for your current filter selection.")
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
            "gpa", "internship_status", "on_time_status", "investment", "debt_usd", "roi_10yr", "roi_pct"
        ]
        renamed_df = filtered_df[display_cols].sort_values("roi_10yr", ascending=False).head(100).rename(columns={
            "major": "Major",
            "major_category": "Category",
            "college_tier": "College Tier",
            "location": "Region",
            "gpa": "GPA",
            "internship_status": "Internship",
            "on_time_status": "Graduation",
            "investment": "Net Cost ($)",
            "debt_usd": "Debt ($)",
            "roi_10yr": "10-Yr Net ROI ($)",
            "roi_pct": "ROI %"
        })
        st.dataframe(renamed_df, use_container_width=True, height=415)

# --- TAB 5: HEAD-TO-HEAD PATH COMPARATOR ---
with tab_h2h:
    st.subheader("⚔️ Head-to-Head Comparison")
    st.caption(
        "Build up to three specific degree scenarios below to compare their financial returns, debt load, "
        "and graduation outcomes side by side (uses the full 30,000-graduate dataset)."
    )

    all_categories = ["All Categories"] + sorted(df["major_category"].unique())
    all_tiers = ["Any Tier"] + sorted(df["college_tier"].unique())
    all_regions = ["Any Region"] + sorted(df["location"].unique())

    default_majors = ["Industrial Engineering", "Computer Science", "Finance"]

    path_cols = st.columns(3)
    path_configs = []

    for i, col in enumerate(path_cols):
        label = f"Option {chr(65 + i)}"
        with col:
            st.markdown(f"**{label}**")
            p_cat = st.selectbox(
                f"Major Category ({label})",
                all_categories,
                key=f"h2h_c_{i}"
            )

            # Filter available majors based on the chosen category
            cat_majors = sorted(
                df[df["major_category"] == p_cat]["major"].unique()
                if p_cat != "All Categories"
                else df["major"].unique()
            )

            # Preserve the nice default majors when "All Categories" is selected
            default_idx = (
                cat_majors.index(default_majors[i])
                if default_majors[i] in cat_majors
                else 0
            )

            p_major = st.selectbox(
                f"Major ({label})",
                cat_majors,
                index=default_idx,
                key=f"h2h_m_{i}"
            )
            p_tier = st.selectbox(f"College Tier ({label})", all_tiers, key=f"h2h_t_{i}")
            p_region = st.selectbox(f"Region ({label})", all_regions, key=f"h2h_r_{i}")
            path_configs.append((label, p_major, p_tier, p_region))

    comparison_rows = []
    for label, p_major, p_tier, p_region in path_configs:
        sub = df[df["major"] == p_major]
        if p_tier != "Any Tier":
            sub = sub[sub["college_tier"] == p_tier]
        if p_region != "Any Region":
            sub = sub[sub["location"] == p_region]

        title_tag = f"{label}: {p_major}"
        if sub.empty:
            comparison_rows.append({
                "Scenario": title_tag,
                "Tier / Region": f"{p_tier} | {p_region}",
                "Sample Size": 0,
                "Avg Net Cost ($)": 0,
                "Avg Debt ($)": 0,
                "10-Yr Earnings ($)": 0,
                "10-Yr Net ROI ($)": 0,
                "On-Time Grad %": 0.0
            })
        else:
            comparison_rows.append({
                "Scenario": title_tag,
                "Tier / Region": f"{p_tier} | {p_region}",
                "Sample Size": len(sub),
                "Avg Net Cost ($)": round(sub["investment"].mean(), 0),
                "Avg Debt ($)": round(sub["debt_usd"].mean(), 0),
                "10-Yr Earnings ($)": round(sub["earnings_10yr_usd"].mean(), 0),
                "10-Yr Net ROI ($)": round(sub["roi_10yr"].mean(), 0),
                "On-Time Grad %": round(sub["completed_on_time"].mean() * 100, 1)
            })

    comp_df = pd.DataFrame(comparison_rows)

    st.divider()
    st.dataframe(
        comp_df.style.format({
            "Sample Size": "{:,}",
            "Avg Net Cost ($)": "${:,.0f}",
            "Avg Debt ($)": "${:,.0f}",
            "10-Yr Earnings ($)": "${:,.0f}",
            "10-Yr Net ROI ($)": "${:,.0f}",
            "On-Time Grad %": "{:.1f}%"
        }),
        use_container_width=True,
        hide_index=True
    )

    valid_comp = comp_df[comp_df["Sample Size"] > 0]
    if not valid_comp.empty:
        melted_comp = valid_comp.melt(
            id_vars=["Scenario"],
            value_vars=["Avg Net Cost ($)", "Avg Debt ($)", "10-Yr Earnings ($)", "10-Yr Net ROI ($)"],
            var_name="Financial Metric",
            value_name="Amount ($)"
        )
        fig_h2h = px.bar(
            melted_comp,
            x="Financial Metric",
            y="Amount ($)",
            color="Scenario",
            barmode="group",
            text_auto="$.3s",
            title="Head-to-Head Financial Comparison"
        )
        fig_h2h.update_layout(height=420)
        st.plotly_chart(fig_h2h, use_container_width=True)
    else:
        st.warning("No matching graduates found for those exact Tier/Region combinations. Try setting one dropdown to 'Any'.")