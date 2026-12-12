# pages/Alarmlar.py - Ekran 7: Kritik Stok Alarmlari (yalnizca Yonetici)
import io
import re

import pandas as pd
import streamlit as st

from db import get_connection, giris_gerekli, tablo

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
KOLONLAR = {"alarmid": "Alarm No", "urunkodu": "Ürün Kodu", "mesaj": "Mesaj",
            "alarmtarihi": "Tarih", "kapandi": "Kapandi"}


def kisa_mesaj(mesaj: str, kod: str) -> str:
    """Ürün adı ve kodu ayrı sütunda olduğu için mesajdan çıkarılır (ekranda kesilmesin)."""
    kisa = re.sub(rf"^(\w+): .*?\({re.escape(kod)}\) ürünü için ", r"\1: ", str(mesaj))
    kisa = re.sub(r"B2B stoğu yetersizdir\. İhtiyaç: (\d+), mevcut B2B: (\d+), önerilen ikmal: (\d+)\.",
                  r"B2B yetersiz · İhtiyaç \1 · Mevcut B2B \2 · Önerilen \3", kisa)
    kisa = re.sub(r"B2B stoğu sıfırdır\. İhtiyaç miktarı: (\d+)\.", r"B2B stoğu yok · İhtiyaç \1", kisa)
    return kisa


def alarmlari_kapat(idler: list[int]):
    """Alarm silinmez; kapalı olarak işaretlenir, kayıt geçmişte kalır."""
    try:
        with get_connection() as conn:
            conn.execute("UPDATE StokAlarm SET Kapandi = TRUE WHERE AlarmID = ANY(%s)", (idler,))
    except Exception as hata:
        print("Alarm kapatma hatası:", hata)
        st.error("Alarmlar kapatılamadı. Lütfen tekrar deneyin.")
        return
    tablo.clear()
    st.session_state["alarm_mesaj"] = f"{len(idler)} alarm kapatıldı."
    st.rerun()


# ---------- Başlık ----------
st.title("Kritik Stok Alarmları", anchor=False)
st.markdown('<p class="sayfa-alt">Mezanin stoğu minimumun altında olduğu hâlde B2B yedek stoğu yetersiz kalan '
            'ürünler. Aynı ürün için ikinci açık alarm oluşturulmaz.</p>', unsafe_allow_html=True)

if st.session_state.get("alarm_mesaj"):
    st.success(st.session_state.pop("alarm_mesaj"))

try:
    df = tablo(SORGU).rename(columns=KOLONLAR)
except Exception as hata:
    print("Alarmlar okunamadı:", hata)
    st.error("Alarmlar okunamadı. Veritabanı bağlantısını kontrol edin.")
    st.stop()

df["Tarih"] = pd.to_datetime(df["Tarih"]).dt.strftime("%d.%m.%Y %H:%M")
df["Durum"] = df["Kapandi"].map(lambda k: "Kapandı" if k else "Açık")

# ---------- Üst çubuk: toggle + Excel ----------
sol, sag = st.columns([4, 1], vertical_alignment="center")
with sol:
    kapalilar = st.toggle("Kapatılmış alarmları da göster", value=False)

acik = df[~df["Kapandi"].astype(bool)].copy()
kapali = df[df["Kapandi"].astype(bool)].copy()
liste = df if kapalilar else acik

with sag:
    cikti = io.BytesIO()
    liste.drop(columns=["Kapandi"]).to_excel(cikti, index=False, sheet_name="Alarmlar")
    st.download_button("⬇ Excel'e aktar", data=cikti.getvalue(), file_name="kritik_stok_alarmlari.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       use_container_width=True)

SUTUNLAR = {"Alarm No": st.column_config.NumberColumn(width="small"),
            "Ürün Kodu": st.column_config.TextColumn(width="medium"),
            "Mesaj": st.column_config.TextColumn(width="large"),
            "Tarih": st.column_config.TextColumn(width="small")}

# ---------- Açık alarmlar (yalnızca bunlar seçilebilir) ----------
if acik.empty:
    st.success("Şu an açık alarm yok.")
    secili = []
else:
    gorunum = acik[["Alarm No", "Ürün Kodu", "Mesaj", "Tarih"]].copy()
    gorunum["Mesaj"] = [kisa_mesaj(m, k) for m, k in zip(gorunum["Mesaj"], gorunum["Ürün Kodu"])]
    gorunum.insert(0, "Seç", False)

    duzenlenen = st.data_editor(
        gorunum, hide_index=True, use_container_width=True, key="alarm_tablo",
        disabled=[c for c in gorunum.columns if c != "Seç"],
        column_config={"Seç": st.column_config.CheckboxColumn("", width="small"), **SUTUNLAR},
    )
    secili = duzenlenen[duzenlenen["Seç"]]["Alarm No"].astype(int).tolist()

    # ---------- Kapat ----------
    b1, b2 = st.columns([1.4, 4], vertical_alignment="center")
    with b1:
        if st.button(f"Seçili alarmları kapat ({len(secili)})", type="primary",
                     disabled=not secili, use_container_width=True):
            st.session_state["kapatilacak"] = secili
    with b2:
        st.markdown('<p class="not" style="padding-top:0">Kapatılan alarm silinmez; '
                    '"Kapatılmış alarmları da göster" ile geçmişte görülebilir.</p>', unsafe_allow_html=True)

    # Onay adımı: yanlışlıkla kapatmaya karşı
    kapatilacak = st.session_state.get("kapatilacak")
    if kapatilacak:
        st.warning(f"{len(kapatilacak)} alarm kapatılsın mı? Ürünün stoğu hâlâ kritikse "
                   "bir sonraki öneri üretiminde yeniden alarm açılır.")
        e1, e2, _ = st.columns([1.2, 1.2, 3.6])
        if e1.button("Evet, kapat", type="primary", use_container_width=True):
            st.session_state.pop("kapatilacak", None)
            st.session_state.pop("alarm_tablo", None)
            alarmlari_kapat(kapatilacak)
        if e2.button("Vazgeç", use_container_width=True):
            st.session_state.pop("kapatilacak", None)
            st.rerun()

# ---------- Kapatılmış alarmlar (salt okunur) ----------
if kapalilar:
    st.subheader("Kapatılmış alarmlar", anchor=False)
    if kapali.empty:
        st.info("Kapatılmış alarm yok.")
    else:
        gecmis = kapali[["Alarm No", "Ürün Kodu", "Mesaj", "Tarih"]].copy()
        gecmis["Mesaj"] = [kisa_mesaj(m, k) for m, k in zip(gecmis["Mesaj"], gecmis["Ürün Kodu"])]
        st.dataframe(gecmis, hide_index=True, use_container_width=True, column_config=SUTUNLAR)
