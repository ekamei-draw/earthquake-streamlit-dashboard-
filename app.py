
import streamlit as st
import pandas as pd
import plotly.express as px

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


# ==================================================
# 1. KONFIGURASI HALAMAN
# ==================================================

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


# ==================================================
# 2. KONEKSI DATABASE SUPABASE
# ==================================================

@st.cache_resource
def get_engine():

    cfg = st.secrets["database"]

    database_url = URL.create(
        drivername="postgresql+psycopg2",
        username=cfg["user"],
        password=cfg["password"],
        host=cfg["host"],
        port=int(cfg["port"]),
        database=cfg["dbname"],
        query={
            "sslmode": "require",
            "options": "-c search_path=public"
        }
    )

    engine = create_engine(
        database_url,
        pool_pre_ping=True
    )

    return engine


# ==================================================
# 3. MENGAMBIL DATA DARI SUPABASE
# ==================================================

@st.cache_data(ttl=60)
def load_data():

    engine = get_engine()

    with engine.connect() as conn:

        # Mengambil data gempa
        df_clean = pd.read_sql(
            text("""
                SELECT *
                FROM public.earthquakes_clean
                ORDER BY event_time DESC
            """),
            conn
        )

        # Mengambil data ringkasan gempa
        df_summary = pd.read_sql(
            text("""
                SELECT *
                FROM public.earthquakes_summary
                ORDER BY total_events DESC
            """),
            conn
        )

    return df_clean, df_summary


# ==================================================
# 4. REFRESH DATA
# ==================================================

if st.button("🔄 Refresh Data from Supabase"):

    st.cache_data.clear()
    st.rerun()


# Mengambil data dari database
try:

    df_clean, df_summary = load_data()

except Exception as e:

    st.error(
        f"Gagal mengambil data dari Supabase: {e}"
    )

    st.stop()


# ==================================================
# 5. VALIDASI DATA
# ==================================================

required_columns = [
    "magnitude",
    "place",
    "latitude",
    "longitude",
    "tsunami",
    "event_time"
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


# ==================================================
# 6. FILTER DATA PADA SIDEBAR
# ==================================================

st.sidebar.header("Filter Data")

min_mag = st.sidebar.slider(
    "Minimum Magnitude",
    min_value=0.0,
    max_value=8.0,
    value=2.0,
    step=0.5
)

search_place = st.sidebar.text_input(
    "Search Location (e.g., Alaska, Japan)"
)


# Filter berdasarkan magnitudo
filtered = df_clean[
    pd.to_numeric(
        df_clean["magnitude"],
        errors="coerce"
    ) >= min_mag
].copy()


# Filter berdasarkan lokasi
if search_place:

    filtered = filtered[
        filtered["place"].astype(str).str.contains(
            search_place,
            case=False,
            na=False
        )
    ]


# ==================================================
# 7. METRIK KPI
# ==================================================

st.subheader("Earthquake Statistics")

c1, c2, c3, c4 = st.columns(4)


# Total kejadian gempa
c1.metric(
    "Total Events",
    f"{len(filtered):,}"
)


# Rata-rata magnitudo
average_magnitude = (
    pd.to_numeric(
        filtered["magnitude"],
        errors="coerce"
    ).mean()
    if not filtered.empty else 0
)

c2.metric(
    "Average Magnitude",
    f"{average_magnitude:.2f}"
)


# Magnitudo terbesar
max_magnitude = (
    pd.to_numeric(
        filtered["magnitude"],
        errors="coerce"
    ).max()
    if not filtered.empty else 0
)

c3.metric(
    "Max Magnitude",
    f"{max_magnitude:.2f}"
)


# Jumlah peringatan tsunami
tsunami_total = (
    pd.to_numeric(
        filtered["tsunami"],
        errors="coerce"
    ).fillna(0).sum()
    if not filtered.empty else 0
)

c4.metric(
    "Tsunami Alerts",
    int(tsunami_total)
)


# ==================================================
# 8. GRAFIK DAN PETA GEMPA
# ==================================================

st.subheader("Earthquake Visualization")

col_left, col_right = st.columns([1, 1.3])


# --------------------------------------------------
# 8A. GRAFIK KATEGORI MAGNITUDO
# --------------------------------------------------

with col_left:

    st.subheader("Events by Magnitude Category")

    if not df_summary.empty:

        fig_bar = px.bar(
            df_summary,
            x="magnitude_category",
            y="total_events",
            color="magnitude_category",
            text="total_events",
            title="Earthquake by Magnitude Category"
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

        st.info(
            "No summary data available."
        )


# --------------------------------------------------
# 8B. PETA EPISENTRUM GEMPA
# --------------------------------------------------

with col_right:

    st.subheader("Earthquake Epicenter Map")

    if not filtered.empty:

        map_data = filtered.copy()

        map_data["latitude"] = pd.to_numeric(
            map_data["latitude"],
            errors="coerce"
        )

        map_data["longitude"] = pd.to_numeric(
            map_data["longitude"],
            errors="coerce"
        )

        map_data = map_data.dropna(
            subset=["latitude", "longitude"]
        )

        if not map_data.empty:

            map_data = map_data.rename(
                columns={
                    "latitude": "lat",
                    "longitude": "lon"
                }
            )

            st.map(
                map_data,
                latitude="lat",
                longitude="lon"
            )

        else:

            st.info(
                "No valid earthquake coordinates available."
            )

    else:

        st.info(
            "No earthquake locations found."
        )


# ==================================================
# 9. TABEL DATA GEMPA
# ==================================================

st.subheader("Cleaned Earthquake Records")

st.dataframe(
    filtered,
    use_container_width=True,
    hide_index=True
)


# ==================================================
# 10. FOOTER
# ==================================================

st.divider()

st.caption(
    "Earthquake Monitoring Dashboard | "
    "Data Source: Supabase PostgreSQL"
)
