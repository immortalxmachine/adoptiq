"""AdoptIQ CSM dashboard (Streamlit). Reads the mart_* tables written by the pipeline.

    python -m adoptiq.pipeline                 # build the data first
    streamlit run app/dashboard.py --server.port 8560

Views: Portfolio overview | Account drill-down | Renewal risk | Tickets & SLA.
A view can be opened directly with ?view=overview|account|renewal|sla (&account=ACC-001).
"""
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # make `adoptiq` importable
from adoptiq.config import health_rules, settings, sla_rules  # noqa: E402
from adoptiq.db import get_engine, read_sql  # noqa: E402
from adoptiq.health import next_actions  # noqa: E402

st.set_page_config(page_title="AdoptIQ - CSM dashboard (SYNTHETIC data)", layout="wide")
BAND_COLORS = alt.Scale(domain=["Green", "Amber", "Red"], range=["#2e7d32", "#f9a825", "#c62828"])
VIEWS = {"overview": "Portfolio overview", "account": "Account drill-down", "renewal": "Renewal risk",
         "sla": "Tickets & SLA"}


@st.cache_data
def load() -> dict[str, pd.DataFrame]:
    """Read every mart table once (cached)."""
    engine = get_engine()
    names = ["mart_account_health", "mart_weekly_usage", "mart_feature_adoption", "mart_issue_log"]
    data = {n: read_sql(f"SELECT * FROM {n}", engine) for n in names}
    # SQLite has no boolean type (returns 0/1), so turn flag columns back into real booleans
    for df in data.values():
        for col in ["renewal_in_window", "renewal_at_risk", "is_open", "sla_breached", "escalated", "adopted"]:
            if col in df:
                df[col] = df[col].astype(bool)
    return data


def band_style(df: pd.DataFrame, col: str = "health_band"):
    """Colour the band column in tables."""
    colors = {"Green": "background-color:#c6efce", "Amber": "background-color:#ffeb9c",
              "Red": "background-color:#ffc7ce"}
    return df.style.map(lambda v: colors.get(v, ""), subset=[col])


def account_columns(df: pd.DataFrame) -> pd.DataFrame:
    cols = ["account_id", "account_name", "industry", "plan", "licensed_seats", "renewal_date", "days_to_renewal",
            "health_score", "health_band", "seat_utilisation", "usage_trend", "feature_breadth",
            "open_high_priority_tickets"]
    out = df[cols].copy()
    for c in ["seat_utilisation", "usage_trend", "feature_breadth"]:
        out[c] = (out[c] * 100).round(0)
    return out.rename(columns={"seat_utilisation": "seat_util_%", "usage_trend": "trend_4w_%",
                               "feature_breadth": "feature_breadth_%", "open_high_priority_tickets": "open_P1_P2"})


def overview(h: pd.DataFrame, t: pd.DataFrame) -> None:
    st.subheader("Portfolio overview")
    c = st.columns(6)
    c[0].metric("Accounts", len(h))
    for i, b in enumerate(["Green", "Amber", "Red"], start=1):
        c[i].metric(b, int((h.health_band == b).sum()))
    c[4].metric("Median seat utilisation", f"{h.seat_utilisation.median():.0%}")
    c[5].metric("Renewals at risk (90d)", int(h.renewal_at_risk.sum()))

    left, right = st.columns(2)
    with left:
        st.markdown("**Accounts by health band and industry**")
        chart = alt.Chart(h).mark_bar().encode(
            x=alt.X("industry:N", title=None), y=alt.Y("count():Q", title="Accounts"),
            color=alt.Color("health_band:N", scale=BAND_COLORS, title="Band"))
        st.altair_chart(chart, width="stretch")
    with right:
        st.markdown("**Seat utilisation vs health score**")
        chart = alt.Chart(h).mark_circle(size=90).encode(
            x=alt.X("seat_utilisation:Q", axis=alt.Axis(format="%"), title="Seat utilisation (MAU / seats)"),
            y=alt.Y("health_score:Q", title="Health score", scale=alt.Scale(domain=[0, 100])),
            color=alt.Color("health_band:N", scale=BAND_COLORS, title="Band"),
            tooltip=["account_id", "account_name", "health_score", "health_band"])
        st.altair_chart(chart, width="stretch")

    st.markdown("**All accounts (lowest health first)**")
    st.dataframe(band_style(account_columns(h.sort_values("health_score"))), hide_index=True,
                 width="stretch", height=330)


def account_view(h: pd.DataFrame, w: pd.DataFrame, f: pd.DataFrame, t: pd.DataFrame, default: str) -> None:
    st.subheader("Account drill-down")
    ids = h.sort_values("health_score").account_id.tolist()
    labels = {r.account_id: f"{r.account_id} - {r.account_name} ({r.health_band})" for r in h.itertuples()}
    acc_id = st.selectbox("Account", ids, index=ids.index(default) if default in ids else 0,
                          format_func=lambda a: labels[a])
    a = h[h.account_id == acc_id].iloc[0]
    st.markdown(f"**{a.industry} | {a.region} | {a.plan} plan | {a.licensed_seats} seats | renewal "
                f"{a.renewal_date} ({a.days_to_renewal} days)**")

    c = st.columns(7)
    c[0].metric("Health score", f"{a.health_score:.0f}", a.health_band, delta_color="off")
    c[1].metric("Seat utilisation", f"{a.seat_utilisation:.0%}")
    c[2].metric("DAU (avg)", f"{a.dau:.1f}")
    c[3].metric("WAU", int(a.wau))
    c[4].metric("MAU", int(a.mau))
    c[5].metric("Stickiness DAU/MAU", f"{a.stickiness:.0%}")
    c[6].metric("Usage trend 4w", "n/a" if pd.isna(a.usage_trend) else f"{a.usage_trend:+.0%}")

    left, mid, right = st.columns(3)
    with left:
        st.markdown("**Weekly active users (26 weeks)**")
        aw = w[w.account_id == acc_id]
        st.altair_chart(alt.Chart(aw).mark_line(point=True).encode(
            x=alt.X("week_start:T", title="Week starting"), y=alt.Y("wau:Q", title="Weekly active users")),
            width="stretch")
    with mid:
        st.markdown("**Feature adoption (% of eligible users, 28d)**")
        af = f[f.account_id == acc_id]
        st.altair_chart(alt.Chart(af).mark_bar().encode(
            x=alt.X("adoption_pct:Q", axis=alt.Axis(format="%"), title=None, scale=alt.Scale(domain=[0, 1])),
            y=alt.Y("feature:N", title=None), color=alt.condition("datum.adopted", alt.value("#1565c0"),
                                                                    alt.value("#b0bec5"))),
            width="stretch")
    with right:
        st.markdown("**Health score components (0-100 points)**")
        comps = pd.DataFrame({
            "component": list(health_rules()["components"]),
            "points": [a[f"{k}_pts"] for k in health_rules()["components"]],
            "weight": [v["weight"] for v in health_rules()["components"].values()]})
        st.altair_chart(alt.Chart(comps).mark_bar().encode(
            x=alt.X("points:Q", scale=alt.Scale(domain=[0, 100])), y=alt.Y("component:N", title=None),
            tooltip=["component", "points", "weight"]), width="stretch")

    at = t[(t.account_id == acc_id) & t.is_open]
    st.markdown("**Open tickets**")
    if at.empty:
        st.write("No open tickets.")
    else:
        st.dataframe(at[["ticket_id", "priority", "category", "subject", "opened_ts", "hours_open",
                         "sla_target_hours", "sla_breached", "escalation_reason"]], hide_index=True,
                     width="stretch")
    st.markdown("**Next actions**")
    for i, act in enumerate(next_actions(a, int(at.escalated.sum())), start=1):
        st.write(f"{i}. {act}")


def renewal_view(h: pd.DataFrame) -> None:
    window = health_rules()["renewal_risk"]["window_days"]
    st.subheader(f"Renewal risk - renewals in the next {window} days")
    up = h[h.renewal_in_window].sort_values("days_to_renewal")
    c = st.columns(4)
    c[0].metric(f"Renewals in {window} days", len(up))
    c[1].metric("At risk (Amber/Red)", int(up.renewal_at_risk.sum()))
    c[2].metric("Seats at risk", int(up.loc[up.renewal_at_risk, "licensed_seats"].sum()))
    c[3].metric("Seats renewing", int(up.licensed_seats.sum()))
    st.altair_chart(alt.Chart(up).mark_bar().encode(
        x=alt.X("days_to_renewal:Q", title="Days to renewal"),
        y=alt.Y("account_id:N", sort=alt.EncodingSortField("days_to_renewal"), title=None),
        color=alt.Color("health_band:N", scale=BAND_COLORS, title="Band"),
        tooltip=["account_name", "health_score", "renewal_date"]).properties(height=28 * max(len(up), 1)),
        width="stretch")
    st.dataframe(band_style(account_columns(up)), hide_index=True, width="stretch")


def sla_view(t: pd.DataFrame) -> None:
    st.subheader("Tickets & SLA")
    open_t = t[t.is_open]
    c = st.columns(5)
    c[0].metric("Tickets (26 weeks)", len(t))
    c[1].metric("SLA breach rate", f"{t.sla_breached.mean():.0%}")
    c[2].metric("Open tickets", len(open_t))
    c[3].metric("Open past SLA", int(open_t.sla_breached.sum()))
    c[4].metric("Escalated", int(open_t.escalated.sum()))

    left, right = st.columns(2)
    with left:
        st.markdown("**SLA breach rate by priority (all tickets)**")
        by_p = t.groupby("priority").agg(breach_rate=("sla_breached", "mean"), tickets=("ticket_id", "count"))
        st.altair_chart(alt.Chart(by_p.reset_index()).mark_bar(color="#c62828").encode(
            x=alt.X("priority:N", title=None), y=alt.Y("breach_rate:Q", axis=alt.Axis(format="%"), title=None),
            tooltip=["priority", "tickets", alt.Tooltip("breach_rate:Q", format=".0%")]), width="stretch")
    with right:
        st.markdown("**Open tickets by age**")
        order = [b[1] for b in sla_rules()["aging_buckets"]]
        st.altair_chart(alt.Chart(open_t).mark_bar(color="#1565c0").encode(
            x=alt.X("aging_bucket:N", sort=order, title=None), y=alt.Y("count():Q", title="Open tickets")),
            width="stretch")

    st.markdown("**Open tickets (escalated first)**")
    cols = ["ticket_id", "account_id", "priority", "category", "subject", "opened_ts", "hours_open",
            "sla_target_hours", "sla_breached", "aging_bucket", "escalation_reason"]
    st.dataframe(open_t.sort_values(["escalated", "priority"], ascending=[False, True])[cols],
                 hide_index=True, width="stretch")


def main() -> None:
    data = load()
    h, w, f, t = (data["mart_account_health"], data["mart_weekly_usage"], data["mart_feature_adoption"],
                  data["mart_issue_log"])
    st.title("AdoptIQ - Customer Success dashboard")
    st.caption(f"SYNTHETIC data (seeded generator, not real customers) | as of {settings()['as_of_date']} | "
               "retail sales SaaS: FMCG, pharma, agri-inputs")

    qp = st.query_params
    keys = list(VIEWS)
    start = keys.index(qp.get("view", "overview")) if qp.get("view") in keys else 0
    view = st.sidebar.radio("View", keys, index=start, format_func=lambda k: VIEWS[k])
    st.sidebar.markdown("---\nHealth score rules: `config/health_rules.yaml`  \nSLA rules: `config/sla.yaml`")

    if view == "overview":
        overview(h, t)
    elif view == "account":
        account_view(h, w, f, t, qp.get("account", ""))
    elif view == "renewal":
        renewal_view(h)
    else:
        sla_view(t)


main()
