
import streamlit as st
import pandas as pd
import plotly.express as px

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError


# ==========================================
# 1. PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="Earthquake Monitoring",
    page_icon="🌍",
    layout="wide"
)

st.title("🌍 Global Earthquake Monitoring Dashboard")

st.caption(
    "Pipeline: USGS API → PySpark (Google Colab) "
    "→ Supabase PostgreSQL → Streamlit Cloud"
)


# ==========================================
# 2. DATABASE CONNECTION
# ==========================================

@st.cache_resource
def get_engine():

    cfg = st.secrets["database"]

    url = URL.create(
        drivername="postgresql+psycopg2",
        username=cfg["postgres.gsfkhquthzprnjwfxevc"],
        password=cfg["Restu2005Lkl"],
        host=cfg["aws-1-ap-southeast-1.pooler.supabase.com"],
        port=int(cfg.get("port", 5432)),
        database=cfg["postgres"],
        query={
            "sslmode": "require"
        }
    )

    engine = create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args={
            "connect_timeout": 15
        }
    )

    return engine


# ==========================================
# 3. LOAD DATA FROM SUPABASE
# ==========================================

@st.cache_data(ttl=60)
def load_data():

    engine = get_engine()

    with engine.connect() as conn:

        df_clean = pd.read_sql(
            text("""
                SELECT *
                FROM public.earthquakes_clean
                ORDER BY event_time DESC
            """),
            conn
        )

        df_summary = pd.read_sql(
            text("""
                SELECT *
                FROM public.earthquakes_summary
                ORDER BY total_events DESC
            """),
            conn
        )

    return df_clean, df_summary


# ==========================================
# 4. REFRESH DATA
# ==========================================

if st.button("🔄 Refresh Data from Supabase"):

    load_data.clear()
    st.rerun()


# ==========================================
# 5. DATABASE ERROR HANDLING
# ==========================================

try:

    df_clean, df_summary = load_data()

except KeyError as e:

    st.error(
        "Database configuration tidak ditemukan di Streamlit Secrets."
    )

    st.code(str(e))
    st.stop()

except SQLAlchemyError as e:

    st.error(
        "Gagal menghubungkan aplikasi ke Supabase PostgreSQL."
    )

    st.warning(
        "Periksa DATABASE credentials, host, port, "
        "password, dan status database Supabase."
    )

    st.code(
        f"{type(e).__name__}: {str(e).splitlines()[0]}"
    )

    st.stop()

except Exception as e:

    st.error("Terjadi kesalahan ketika mengambil data.")

    st.code(
        f"{type(e).__name__}: {str(e).splitlines()[0]}"
    )

    st.stop()


# ==========================================
# 6. DATA VALIDATION
# ==========================================

if df_clean.empty:

    st.warning("Belum ada data earthquake di database.")
    st.stop()

required_columns = [
    "magnitude",
    "place",
    "latitude",
    "longitude",
    "tsunami"
]

missing_columns = [
    col for col in required_columns
    if col not in df_clean.columns
]

if missing_columns:

    st.error(
        f"Kolom berikut tidak ditemukan: {missing_columns}"
    )

    st.stop()

df_clean["magnitude"] = pd.to_numeric(
    df_clean["magnitude"],
    errors="coerce"
)

df_clean["latitude"] = pd.to_numeric(
    df_clean["latitude"],
    errors="coerce"
)

df_clean["longitude"] = pd.to_numeric(
    df_clean["longitude"],
    errors="coerce"
)

df_clean["tsunami"] = pd.to_numeric(
    df_clean["tsunami"],
    errors="coerce"
)


# ==========================================
# 7. SIDEBAR FILTER
# ==========================================

st.sidebar.header("🔍 Filter Data")

min_mag = st.sidebar.slider(
    "Minimum Magnitude",
    min_value=0.0,
    max_value=8.0,
    value=2.0,
    step=0.5
)

search_place = st.sidebar.text_input(
    "Search Location",
    placeholder="e.g., Alaska, Japan"
)

filtered = df_clean[
    df_clean["magnitude"] >= min_mag
].copy()

if search_place:

    filtered = filtered[
        filtered["place"].astype(str).str.contains(
            search_place,
            case=False,
            na=False,
            regex=False
        )
    ]


# ==========================================
# 8. KPI METRICS
# ==========================================

st.subheader("📊 Earthquake Statistics")

c1, c2, c3, c4 = st.columns(4)

c1.metric(
    "Total Events",
    f"{len(filtered):,}"
)

avg_mag = filtered["magnitude"].mean()

c2.metric(
    "Average Magnitude",
    f"{avg_mag:.2f}" if pd.notna(avg_mag) else "0.00"
)

max_mag = filtered["magnitude"].max()

c3.metric(
    "Max Magnitude",
    f"{max_mag:.2f}" if pd.notna(max_mag) else "0.00"
)

c4.metric(
    "Tsunami Alerts",
    int(filtered["tsunami"].fillna(0).sum())
)


# ==========================================
# 9. CHART AND MAP
# ==========================================

col_left, col_right = st.columns([1, 1.3])


# Magnitude Category Chart

with col_left:

    st.subheader("📈 Events by Magnitude Category")

    if not df_summary.empty:

        required_summary = [
            "magnitude_category",
            "total_events"
        ]

        if all(
            col in df_summary.columns
            for col in required_summary
        ):

            fig_bar = px.bar(
                df_summary,
                x="magnitude_category",
                y="total_events",
                color="magnitude_category",
                text="total_events",
                title="Earthquake Distribution"
            )

            fig_bar.update_layout(
                xaxis_title="Magnitude Category",
                yaxis_title="Total Events",
                showlegend=False
            )

            st.plotly_chart(
                fig_bar,
                use_container_width=True
            )

        else:

            st.warning(
                "Kolom magnitude_category atau total_events "
                "tidak ditemukan."
            )

    else:

        st.info("Summary data belum tersedia.")


# Earthquake Map

with col_right:

    st.subheader("🌍 Earthquake Epicenter Map")

    map_data = filtered.dropna(
        subset=["latitude", "longitude"]
    ).copy()

    if not map_data.empty:

        st.map(
            map_data.rename(
                columns={
                    "latitude": "lat",
                    "longitude": "lon"
                }
            ),
            latitude="lat",
            longitude="lon"
        )

    else:

        st.info(
            "Tidak ada koordinat earthquake yang tersedia "
            "untuk filter ini."
        )


# ==========================================
# 10. CLEANED EARTHQUAKE RECORDS
# ==========================================

st.subheader("📋 Cleaned Earthquake Records")

st.write(
    f"Showing {len(filtered):,} earthquake records."
)

st.dataframe(
    filtered,
    use_container_width=True,
    hide_index=True
)


# ==========================================
# 11. FOOTER
# ==========================================

st.divider()

st.caption(
    "Earthquake Monitoring Dashboard | "
    "Data Source: USGS | Database: Supabase PostgreSQL"
)
