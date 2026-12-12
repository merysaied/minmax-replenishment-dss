import io
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from db import get_conn, rows, ids_for_import, giris_gerekli
from email_notifications import importbatch_hata_bildir


# --------------------------------------------------
# Page setup
# --------------------------------------------------

st.set_page_config(
    page_title="Veri Yükleme | Martaş İkmal KDS",
    page_icon="📥",
    layout="wide"
)

st.markdown("""
<style>
.stApp {
    background: #f7f8fa;
    color: #242424;
}

section[data-testid="stSidebar"] {
    background: #eef0f4;
}

h1, h2, h3 {
    color: #252525;
}

/* Buttons (primary = dark red) */
div.stButton > button,
div.stDownloadButton > button {
    border-radius: 8px;
    font-weight: 600;
    padding: 0.55rem 1.2rem;
}

div.stButton > button[kind="primary"] {
    background: #8d2037;
    color: white;
    border: 0;
}

div.stButton > button[kind="primary"]:hover {
    background: #70182b;
    color: white;
}

div.stButton > button[kind="primary"]:disabled {
    background: #c9a3ad;
    color: white;
}

div.stDownloadButton > button {
    background: white;
    color: #8d2037;
    border: 1.5px solid #8d2037;
}

div.stDownloadButton > button:hover {
    background: #fbeef1;
    color: #70182b;
    border-color: #70182b;
}

/* File uploader: dashed box */
div[data-testid="stFileUploaderDropzone"] {
    background: white;
    border: 1.5px dashed #c8c8c8;
    border-radius: 10px;
}

/* Success banner */
.ok-banner {
    background: #e6f4ea;
    color: #1e6b34;
    border-radius: 8px;
    padding: 12px 16px;
    margin: 14px 0 16px 0;
    font-size: 0.95rem;
}

/* Metric cards */
.kpi {
    background: white;
    border: 1px solid #e3e3e3;
    border-radius: 10px;
    padding: 12px 18px;
}

.kpi .lbl {
    font-size: 0.85rem;
    color: #555;
}

.kpi .val {
    font-size: 1.9rem;
    font-weight: 700;
    line-height: 1.2;
    color: #242424;
}

.kpi .val.green { color: #1e7a3a; }
.kpi .val.red   { color: #c0392b; }

.tbl-caption {
    color: #777;
    font-size: 0.85rem;
    margin-top: 4px;
}
/* Dosya yükleme kutusundaki İngilizce yazılar */
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p { font-size: 0; }
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after {
    content: "Dosya seç"; font-size: 0.95rem; }
[data-testid="stFileUploaderDropzoneInstructions"] span { font-size: 0; }
[data-testid="stFileUploaderDropzoneInstructions"] span::after {
    content: "En fazla 50 MB • XLSX, XLS, CSV"; font-size: 0.875rem; }
</style>
""", unsafe_allow_html=True)


# --------------------------------------------------
# Login and permissions
# --------------------------------------------------

kullanici = giris_gerekli(("Yonetici",))  # yan menüyü de gösterir


def user_display_name(user):
    """Try common key names for the user's full name."""
    for key in ("ad_soyad", "AdSoyad", "adsoyad", "ad", "isim", "kullanici_adi", "username"):
        if user.get(key):
            return str(user[key])
    return "-"


# --------------------------------------------------
# Page title
# --------------------------------------------------

st.title("Veri Yükleme")

st.caption(
    "Yüklenen dosya önce kontrol edilir; yalnızca hatasız satırlar sisteme aktarılır, "
    "hatalı satırlar nedenleriyle birlikte listelenir."
)


# --------------------------------------------------
# Select data source / type / file + upload button
# --------------------------------------------------

c1, c2, c3, c4 = st.columns([1.2, 1.2, 2.6, 1.3], vertical_alignment="bottom")

with c1:
    source = st.selectbox(
        "Kaynak sistem",
        ["ERP", "SLIMSTOCK", "DEPO_STOK"]
    )

with c2:
    kind_label = st.selectbox(
        "Veri türü",
        ["Ürün", "Stok", "Satış"]
    )

with c3:
    uploaded = st.file_uploader(
        "Dosya (Excel/CSV)",
        type=["xlsx", "xls", "csv"]
    )

with c4:
    run_clicked = st.button(
        "Yükle ve Doğrula",
        type="primary",
        disabled=uploaded is None,
        use_container_width=True
    )

kind = {
    "Ürün": "URUN",
    "Stok": "STOK",
    "Satış": "SATIS"
}[kind_label]


# --------------------------------------------------
# Helper functions
# --------------------------------------------------

def clean(value):
    """
    Boş değerleri None yapar.
    Diğer değerleri metne dönüştürür.

    Ham veriler Staging tablolarına TEXT olarak aktarılır.
    Veri tipi ve içerik kontrollerini PostgreSQL prosedürü yapar.
    """

    if value is None:
        return None

    if pd.isna(value):
        return None

    value = str(value).strip()

    if not value or value.lower() == "nan":
        return None

    return value


def load_df(file):
    """Read an Excel or CSV file."""

    if file.name.lower().endswith(".csv"):
        df = pd.read_csv(file, dtype=object)
    else:
        df = pd.read_excel(file, dtype=object)

    df.columns = [str(column).strip() for column in df.columns]

    if df.empty:
        raise ValueError("Dosyada yüklenecek veri bulunmamaktadır.")

    return df


# --------------------------------------------------
# Data upload and stored procedure validation
# --------------------------------------------------

def validate_and_import(df, filename, source_code, data_kind):

    expected = {
        "URUN": ["UrunKodu", "UrunAdi", "Birim"],
        "STOK": ["UrunKodu", "MezaninStok", "B2BStok"],
        "SATIS": ["UrunKodu", "SatisTarihi", "Miktar"]
    }[data_kind]

    missing = [c for c in expected if c not in df.columns]

    if missing:
        raise ValueError("Eksik sütun(lar): " + ", ".join(missing))

    depo_id, user_id, source_id = ids_for_import(source_code)

    # ---------- Prepare raw rows ----------
    staged = []

    for idx, (_, row) in enumerate(df.iterrows(), start=1):  # SatirNo = başlıktan sonraki veri satırı sırası (Rapor B.7)

        code = clean(row.get("UrunKodu"))

        if data_kind == "URUN":
            staged.append((
                idx,
                code,
                clean(row.get("DisUrunKodu")),
                clean(row.get("UrunAdi")),
                clean(row.get("Birim")),
                None,
                None
            ))

        elif data_kind == "STOK":
            staged.append((
                idx,
                code,
                clean(row.get("MezaninStok")),
                clean(row.get("B2BStok")),
                None,
                None
            ))

        else:
            staged.append((
                idx,
                code,
                clean(row.get("SatisTarihi")),
                clean(row.get("Miktar")),
                None,
                None
            ))

    # ---------- Insert + validate ----------
    with get_conn() as conn:

        with conn.cursor() as cur:

            cur.execute("""
                INSERT INTO ImportBatch
                (
                    KaynakSistemID,
                    DepoID,
                    VeriTuru,
                    DosyaAdi,
                    ToplamSatir,
                    GecerliSatir,
                    HataliSatir,
                    YukleyenID
                )
                VALUES (%s, %s, %s, %s, %s, 0, 0, %s)
                RETURNING BatchID AS batch_id
            """, (
                source_id,
                depo_id,
                data_kind,
                filename,
                len(staged),
                user_id
            ))

            batch_id = cur.fetchone()["batch_id"]

            if data_kind == "URUN":
                sql = """
                    INSERT INTO Stg_Urun
                    (BatchID, SatirNo, UrunKodu, DisUrunKodu, UrunAdi,
                     Birim, Gecerli, HataMesaji)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """

            elif data_kind == "STOK":
                sql = """
                    INSERT INTO Stg_Stok
                    (BatchID, SatirNo, UrunKodu, MezaninStok, B2BStok,
                     Gecerli, HataMesaji)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """

            else:
                sql = """
                    INSERT INTO Stg_Satis
                    (BatchID, SatirNo, UrunKodu, SatisTarihi, Miktar,
                     Gecerli, HataMesaji)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """

            for item in staged:
                cur.execute(sql, (batch_id, *item))

            cur.execute("CALL sp_ExcelVeriDogrula(%s)", (batch_id,))

            cur.execute("""
                SELECT
                    ToplamSatir AS total,
                    GecerliSatir AS valid,
                    HataliSatir AS invalid
                FROM ImportBatch
                WHERE BatchID = %s
            """, (batch_id,))

            result = cur.fetchone()

            total = result["total"]
            valid = result["valid"]
            invalid = result["invalid"]

    return batch_id, total, valid, invalid


# --------------------------------------------------
# Run upload
# --------------------------------------------------

if run_clicked and uploaded:

    try:
        df = load_df(uploaded)

        batch_id, total, valid, invalid = validate_and_import(
            df,
            uploaded.name,
            source,
            kind
        )

        st.session_state["last_batch"] = batch_id
        st.session_state["last_batch_kind"] = kind
        st.session_state["last_batch_source"] = source
        st.session_state["last_batch_user"] = user_display_name(kullanici)
        st.session_state["last_batch_time"] = datetime.now(
            ZoneInfo("Europe/Istanbul")
        ).strftime("%d.%m.%Y %H:%M")
        st.session_state["last_counts"] = (total, valid, invalid)

        # Hatalı satır varsa yöneticilere e-posta (Rapor 12.2); gönderilemezse yükleme etkilenmez
        st.session_state["last_mail"] = None
        if invalid > 0:
            try:
                with get_conn() as conn:
                    st.session_state["last_mail"] = importbatch_hata_bildir(conn, batch_id, invalid)
            except Exception as hata:
                print("E-posta bildirimi hatası:", hata)
                st.session_state["last_mail"] = "E-posta gönderilemedi."

    except Exception as e:
        # Başarısız yüklemede önceki yüklemenin sonuçları ekranda kalmasın
        for anahtar in ("last_batch", "last_counts", "last_mail"):
            st.session_state.pop(anahtar, None)
        mesaj = str(e).splitlines()[0]
        if mesaj.startswith("Eksik sütun"):
            st.error(f"Dosya seçilen veri türüne ({kind_label}) uymuyor; "
                     f"{mesaj.replace('Eksik sütun(lar)', 'eksik sütunlar')}. "
                     "Veri türü ve kaynak sistem seçimini kontrol edin.")
        else:
            print("Veri yükleme hatası:", e)
            st.error(f"Yükleme başarısız: {mesaj}")


# --------------------------------------------------
# Results
# --------------------------------------------------

if "last_batch" in st.session_state and "last_counts" in st.session_state:

    batch = st.session_state["last_batch"]
    last_kind = st.session_state.get("last_batch_kind", kind)
    last_source = st.session_state.get("last_batch_source", source)
    last_user = st.session_state.get("last_batch_user", "-")
    last_time = st.session_state.get("last_batch_time", "")

    total, valid, invalid = st.session_state["last_counts"]

    # ---------- Success banner ----------
    TUR_ADI = {"URUN": "Ürün", "STOK": "Stok", "SATIS": "Satış"}
    st.markdown(
        f"""
        <div class="ok-banner">
            Yükleme #{batch} tamamlandı · {last_source} / {TUR_ADI.get(last_kind, last_kind)}
            · Yükleyen: {last_user} · {last_time}
        </div>
        """,
        unsafe_allow_html=True
    )

    # ---------- KPI cards ----------
    k1, k2, k3 = st.columns(3)

    k1.markdown(
        f'<div class="kpi"><div class="lbl">Toplam satır</div>'
        f'<div class="val">{total}</div></div>',
        unsafe_allow_html=True
    )

    k2.markdown(
        f'<div class="kpi"><div class="lbl">Geçerli (aktarıldı)</div>'
        f'<div class="val green">{valid}</div></div>',
        unsafe_allow_html=True
    )

    k3.markdown(
        f'<div class="kpi"><div class="lbl">Hatalı (aktarılmadı)</div>'
        f'<div class="val red">{invalid}</div></div>',
        unsafe_allow_html=True
    )

    if invalid > 0 and st.session_state.get("last_mail"):
        st.caption("E-posta bildirimi: " + st.session_state["last_mail"])

    st.write("")

    # ---------- Invalid rows ----------
    table, select_cols = {
        "URUN": (
            "Stg_Urun",
            'SatirNo AS "SatirNo", UrunKodu AS "UrunKodu", '
            'DisUrunKodu AS "DisUrunKodu", UrunAdi AS "UrunAdi", '
            'Birim AS "Birim", HataMesaji AS "HataMesaji"'
        ),
        "STOK": (
            "Stg_Stok",
            'SatirNo AS "SatirNo", UrunKodu AS "UrunKodu", '
            'MezaninStok AS "MezaninStok", B2BStok AS "B2BStok", '
            'HataMesaji AS "HataMesaji"'
        ),
        "SATIS": (
            "Stg_Satis",
            'SatirNo AS "SatirNo", UrunKodu AS "UrunKodu", '
            'SatisTarihi AS "SatisTarihi", Miktar AS "Miktar", '
            'HataMesaji AS "HataMesaji"'
        ),
    }[last_kind]

    bad = rows(f"""
        SELECT {select_cols}
        FROM {table}
        WHERE BatchID = %s
          AND Gecerli = FALSE
        ORDER BY SatirNo
    """, (batch,))

    h1, h2 = st.columns([4, 1], vertical_alignment="center")

    with h1:
        st.subheader("Hatalı satırlar", anchor=False)

    if bad:

        BASLIK = {"SatirNo": "Satır No", "UrunKodu": "Ürün Kodu", "DisUrunKodu": "Dış Ürün Kodu",
                  "UrunAdi": "Ürün Adı", "MezaninStok": "Mezanin Stok", "B2BStok": "B2B Stok",
                  "SatisTarihi": "Satış Tarihi", "HataMesaji": "Hata"}
        bad_df = pd.DataFrame(bad).rename(columns=BASLIK)

        # Geçerli tarihler 12.11.2026 biçiminde; geçersizler dosyadaki gibi kalsın
        def tarih_goster(deger):
            if deger is None or pd.isna(deger):
                return deger
            metin = str(deger).strip()
            try:
                return datetime.strptime(metin[:10], "%Y-%m-%d").strftime("%d.%m.%Y") \
                    if len(metin) in (10, 19) and metin[10:] in ("", " 00:00:00") else metin
            except ValueError:
                return metin

        if "Satış Tarihi" in bad_df.columns:
            bad_df["Satış Tarihi"] = bad_df["Satış Tarihi"].map(tarih_goster)

        buff = io.BytesIO()
        bad_df.to_excel(buff, index=False)

        with h2:
            st.download_button(
                "⬇ Excel'e aktar",
                buff.getvalue(),
                file_name=f"yukleme_{batch}_hatalar.xlsx",
                mime=(
                    "application/vnd.openxmlformats-officedocument."
                    "spreadsheetml.sheet"
                ),
                use_container_width=True
            )

        # Boş hücreler ekranda "None" yerine "—" görünsün
        shown = bad_df.head(5).astype(object).where(bad_df.head(5).notna(), "—")

        st.dataframe(
            shown,
            hide_index=True,
            use_container_width=True
        )

        st.markdown(
            f'<div class="tbl-caption">İlk {len(shown)} / {len(bad_df)} '
            f'satır gösteriliyor. Tümü için Excel\'e aktarın.</div>',
            unsafe_allow_html=True
        )

    else:
        st.info("Hatalı satır bulunamadı.")