# pages/7_Alarmlar.py - Ekran 7: Kritik Stok Alarmlari (yalnizca Yonetici)
import io

import pandas as pd
import streamlit as st

from db import get_connection, giris_gerekli

st.set_page_config(page_title="Kritik Stok Alarmları | Martaş Otomotiv", page_icon="⚠️", layout="wide")

kullanici = giris_gerekli(("Yonetici",))

st.markdown(
    """
<style>
.stApp { background: #FFFFFF; }
header[data-testid="stHeader"] { background: transparent; }
.block-container { max-width: 1100px; padding: 1.5rem 1.25rem 3rem; }
.sayfa-baslik { font-size: clamp(1.5rem, 3vw, 2rem); font-weight: 700; color: #2B1A1F; margin: 0 0 2px; }
.sayfa-alt { font-size: 14px; color: #6B5A5F; margin: 0 0 1rem; }
.not { font-size: 12px; color: #6B5A5F; padding-top: 12px; }
.stButton > button, .stDownloadButton > button { border-radius: 10px; min-height: 42px; font-weight: 600; }
.stButton > button[kind="primary"] { background: #7A1531; border: none; color: #F8E4EA; }
.stButton > button[kind="primary"]:hover { background: #5E102A; color: #fff; }
.stDownloadButton > button { border: 1.5px solid #7A1531; color: #7A1531; background: #fff; }
@media (max-width: 768px) { .block-container { padding: 0.75rem 0.6rem 2rem; } }
</style>
""",
    unsafe_allow_html=True,
)

SORGU = """
    SELECT a.AlarmID, u.UrunKodu, a.Mesaj, a.AlarmTarihi, a.Kapandi
    FROM StokAlarm a
    JOIN Urun u ON u.UrunID = a.UrunID
    ORDER BY a.AlarmID
"""
KOLONLAR = {"alarmid": "AlarmID", "urunkodu": "UrunKodu", "mesaj": "Mesaj",
            "alarmtarihi": "AlarmTarihi", "kapandi": "Kapandi"}


@st.cache_data(ttl=10)
def veri_getir() -> pd.DataFrame:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(SORGU)
            satirlar = cur.fetchall()
            adlar = [d.name.lower() for d in cur.description]
    return pd.DataFrame(satirlar, columns=adlar).rename(columns=KOLONLAR)


def alarmlari_kapat(idler: list[int]):
    """Alarm silinmez; Kapandi = TRUE yapilir, kayit gecmiste kalir."""
    try:
        with get_connection() as conn:
            conn.execute("UPDATE StokAlarm SET Kapandi = TRUE WHERE AlarmID = ANY(%s)", (idler,))
    except Exception as hata:
        st.error("İşlem yapılamadı: " + str(hata).splitlines()[0])
        return
    veri_getir.clear()
    st.toast(f"{len(idler)} alarm kapatıldı.")
    st.rerun()


# ---------- Başlık ----------
st.markdown('<p class="sayfa-baslik">Kritik Stok Alarmları</p>'
            '<p class="sayfa-alt">Mezanin stoğu minimumun altında olduğu hâlde B2B yedek stoğu yetersiz kalan '
            'ürünler. Aynı ürün için ikinci açık alarm oluşturulmaz.</p>', unsafe_allow_html=True)

try:
    df = veri_getir()
except Exception as hata:
    st.error("Veritabanına bağlanılamadı veya StokAlarm okunamadı.")
    st.caption(str(hata))
    st.stop()

# ---------- Üst çubuk: toggle + Excel ----------
sol, sag = st.columns([4, 1], vertical_alignment="center")
with sol:
    kapalilar = st.toggle("Kapatılmış alarmları da göster", value=False)

liste = df if kapalilar else df[~df["Kapandi"].astype(bool)]
liste = liste.copy()
liste["Durum"] = liste["Kapandi"].map(lambda k: "Kapandı" if k else "Açık")

with sag:
    cikti = io.BytesIO()
    liste.drop(columns=["Kapandi"]).to_excel(cikti, index=False, sheet_name="Alarmlar")  # openpyxl gerekir
    st.download_button("⬇ Excel'e aktar", data=cikti.getvalue(), file_name="kritik_stok_alarmlari.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       use_container_width=True)

if liste.empty:
    st.success("Şu an açık alarm yok.")
    st.stop()

# ---------- Tablo ----------
tablo = liste[["AlarmID", "UrunKodu", "Mesaj", "AlarmTarihi", "Durum"]].copy()
tablo["AlarmTarihi"] = pd.to_datetime(tablo["AlarmTarihi"]).dt.strftime("%d.%m.%Y %H:%M")
tablo.insert(0, "Seç", False)

duzenlenen = st.data_editor(
    tablo, hide_index=True, use_container_width=True, key="alarm_tablo",
    disabled=[c for c in tablo.columns if c != "Seç"],
    column_config={"Seç": st.column_config.CheckboxColumn("", width="small")},
)

secili = duzenlenen[(duzenlenen["Seç"]) & (duzenlenen["Durum"] == "Açık")]["AlarmID"].astype(int).tolist()

# ---------- Kapat ----------
b1, b2 = st.columns([1.4, 4], vertical_alignment="center")
with b1:
    if st.button(f"Seçili alarmları kapat ({len(secili)})", type="primary",
                 disabled=not secili, use_container_width=True):
        alarmlari_kapat(secili)
with b2:
    st.markdown('<p class="not" style="padding-top:0">Kapatma, alarmı silmez; Kapandı = TRUE yapılır ve '
                'kayıt geçmişte kalır.</p>', unsafe_allow_html=True)