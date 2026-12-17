
import streamlit as st
import pandas as pd
import plotly.express as px

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


# ==========================================
# 1. KONFIGURASI HALAMAN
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
# 2. KONEKSI DATABASE SUPABASE
# ==========================================

@st.cache_resource
def get_engine():

    # Membaca konfigurasi Secrets
    cfg = st.secrets["database"]

    # Memeriksa kelengkapan konfigurasi
    required_keys = [
        "host",
        "port",
        "user",
        "password",
        "dbname"
    ]

    missing_keys = [
        key for key in required_keys
        if key not in cfg
    ]

    if missing_keys:
        raise ValueError(
            f"Konfigurasi database belum lengkap: {missing_keys}"
        )

    # Membuat URL koneksi PostgreSQL
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=cfg["user"],
        password=cfg["password"],
        host=cfg["host"],
        port=int(cfg["port"]),
        database=cfg["dbname"],
        query={"sslmode": "require"}
    )

    # Membuat engine database
    engine = create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=300
    )

    return engine


# ==========================================
# 3. MENGAMBIL DATA DARI SUPABASE
# ==========================================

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

        # Mengambil data ringkasan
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
# 4. TOMBOL REFRESH DATA
# ==========================================

if st.button("🔄 Refresh Data from Supabase"):

    load_data.clear()
    st.rerun()


# ==========================================
# 5. MEMUAT DATA DATABASE
# ==========================================

try:

    df_clean, df_summary = load_data()

except Exception as e:

    st.error(
        "Gagal mengambil data dari Supabase. "
        "Periksa konfigurasi Secrets, koneksi database, "
        "dan ketersediaan tabel."
    )

    st.exception(e)
    st.stop()


# ==========================================
# 6. VALIDASI STRUKTUR DATA
# ==========================================

required_clean = [
    "magnitude",
    "place",
    "latitude",
    "longitude",
    "tsunami"
]

required_summary = [
    "magnitude_category",
    "total_events"
]

missing_clean = [
    col for col in required_clean
    if col not in df_clean.columns
]

missing_summary = [
    col for col in required_summary
    if col not in df_summary.columns
]

if missing_clean or missing_summary:

    st.error(
        f"Kolom data tidak ditemukan. "
        f"Clean: {missing_clean}; "
        f"Summary: {missing_summary}"
    )

    st.stop()


# ==========================================
# 7. FILTER DATA PADA SIDEBAR
# ==========================================

st.sidebar.header("🔎 Filter Data")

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


# Mengubah magnitudo menjadi numerik
df_clean["magnitude"] = pd.to_numeric(
    df_clean["magnitude"],
    errors="coerce"
)

# Menerapkan filter magnitudo
filtered = df_clean[
    df_clean["magnitude"] >= min_mag
].copy()

# Menerapkan filter lokasi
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
# 8. MENAMPILKAN METRIK KPI
# ==========================================

st.subheader("📊 Earthquake Statistics")

c1, c2, c3, c4 = st.columns(4)

total_events = len(filtered)

avg_magnitude = (
    filtered["magnitude"].mean()
    if total_events > 0 else 0
)

max_magnitude = (
    filtered["magnitude"].max()
    if total_events > 0 else 0
)

tsunami_alerts = (
    int(
        pd.to_numeric(
            filtered["tsunami"],
            errors="coerce"
        ).fillna(0).sum()
    )
    if total_events > 0 else 0
)

c1.metric(
    "Total Events",
    total_events
)

c2.metric(
    "Average Magnitude",
    f"{avg_magnitude:.2f}"
)

c3.metric(
    "Max Magnitude",
    f"{max_magnitude:.2f}"
)

c4.metric(
    "Tsunami Alerts",
    tsunami_alerts
)


# ==========================================
# 9. GRAFIK DAN PETA GEMPA
# ==========================================

col_left, col_right = st.columns([1, 1.3])


# ------------------------------------------
# A. GRAFIK KATEGORI MAGNITUDO
# ------------------------------------------

with col_left:

    st.subheader("📈 Events by Magnitude Category")

    if not df_summary.empty:

        df_summary["total_events"] = pd.to_numeric(
            df_summary["total_events"],
            errors="coerce"
        )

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

        st.info("No summary data available.")


# ------------------------------------------
# B. PETA LOKASI GEMPA
# ------------------------------------------

with col_right:

    st.subheader("🌍 Earthquake Epicenter Map")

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

        # Menghapus koordinat kosong
        map_data = map_data.dropna(
            subset=["latitude", "longitude"]
        )

        # Memastikan koordinat valid
        map_data = map_data[
            map_data["latitude"].between(-90, 90)
            & map_data["longitude"].between(-180, 180)
        ]

        if not map_data.empty:

            map_display = map_data.rename(
                columns={
                    "latitude": "lat",
                    "longitude": "lon"
                }
            )

            st.map(
                map_display,
                latitude="lat",
                longitude="lon"
            )

        else:

            st.info("No valid coordinates available.")

    else:

        st.info("No earthquake data available.")


# ==========================================
# 10. TABEL DATA GEMPA
# ==========================================

st.subheader("📋 Cleaned Earthquake Records")

if not filtered.empty:

    st.dataframe(
        filtered,
        use_container_width=True,
        hide_index=True
    )

else:

    st.info(
        "No earthquake records match the selected filters."
    )


# ==========================================
# 11. INFORMASI DATA
# ==========================================

st.caption(
    f"Displaying {len(filtered)} of {len(df_clean)} "
    "earthquake records from Supabase."
)
