# pages/StokDurumu.py - Ekran 3: Mevcut stok durumu (yalnizca Yonetici)
import html
from io import BytesIO

import pandas as pd
import streamlit as st

from db import giris_gerekli, tablo

st.set_page_config(page_title="Martaş İkmal KDS", page_icon="📦", layout="wide")
giris_gerekli(("Yonetici",))

st.markdown(
    """
    <style>
    .block-container { max-width: 1200px; padding: 3rem 1.5rem 2rem; }
    .alt { font-size: 14px; color: #7C7E87; margin: 0 0 6px; }
    .kpi { border: 1px solid #E2E3E8; border-radius: 10px; padding: 8px 14px; }
    .kpi small { font-size: 13px; color: #62646C; }
    .kpi b { display: block; font-size: 26px; line-height: 1.2; color: #1F2024; }
    .kpi b.kirmizi { color: #B3261E; }
    div[data-baseweb="input"] {
        background: #FFFFFF !important; border: 1px solid #CFD1D8 !important;
        border-radius: 8px !important; }
    div[data-baseweb="input"] > div { background: transparent !important; }
    [data-testid="stCheckbox"] label:has(input:checked) > div:first-child { background: #7A1E2C; }
    .tablo-kutu { max-height: 440px; overflow: auto; border: 1px solid #E2E3E8; border-radius: 8px; }
    .tablo { width: 100%; border-collapse: collapse; font-size: 13px; color: #1F2024; margin: 0; }
    .tablo th, .tablo td {
        border: none !important; border-bottom: 1px solid #E8E9ED !important;
        padding: 6px 10px; text-align: right; white-space: nowrap; }
    .tablo th { position: sticky; top: 0; background: #F6F6F8; font-weight: 700; }
    .tablo .sol { text-align: left; }
    .pill { display: inline-block; padding: 1px 10px; border-radius: 999px; font-weight: 700; font-size: 12px; }
    .pill.evet { background: #FBE3E3; color: #9B1C1C; }
    .pill.hayir { background: #E5F4E9; color: #17602F; }
    </style>
    """,
    unsafe_allow_html=True,
)

SORGU = """
    SELECT UrunKodu, UrunAdi, MezaninStok, B2BStok, GunlukSatisHizi,
           AylikSatisHizi, MinimumStok, HedefStok, IkmalGerekliMi
    FROM vw_StokDurumu
    ORDER BY UrunKodu
"""
KOLONLAR = ["Ürün Kodu", "Ürün Adı", "Mezanin", "B2B", "Günlük hız",
            "Aylık hız", "Min. stok", "Hedef stok", "İkmal?"]


def veri_getir() -> pd.DataFrame:
    df = tablo(SORGU)
    df.columns = KOLONLAR
    # Aylık hız görünümden gelir; yuvarlanmış günlük hız × 30 kullanılmaz
    df[["Günlük hız", "Aylık hız"]] = df[["Günlük hız", "Aylık hız"]].astype(float)
    return df


def ondalik(sayi: float) -> str:
    return f"{sayi:.2f}".replace(".", ",")


try:
    genel = tablo("SELECT MinGun, HedefGun, DonemGunSayisi FROM Parametre WHERE UrunID IS NULL")
    min_gun, hedef_gun, donem = (int(x) for x in genel.iloc[0])
except Exception:
    min_gun, hedef_gun, donem = 10, 30, 30

st.title("Stok Durumu")
st.markdown(
    f'<p class="alt">Satış hızı, bugün hariç son {donem} günün satışlarından hesaplanır. '
    "Mezanin stoğu minimum stoğun altına düşen ürünler için ikmal gerekir.</p>",
    unsafe_allow_html=True,
)

try:
    df = veri_getir()
except Exception as hata:
    print("Stok durumu okunamadı:", hata)
    st.error("Stok bilgileri okunamadı. Veritabanı bağlantısını kontrol edin.")
    st.stop()
if df.empty:
    st.info("Henüz stok verisi yok. Önce veri yükleyin.")
    st.stop()

# ---------- Ozet kartlari ----------
gerekli = df["İkmal?"] == "Evet"
kartlar = [
    ("Aktif ürün", len(df), ""),
    ("İkmal gereken", int(gerekli.sum()), "kirmizi"),
    ("B2B stoğu 0 olan (ikmal gereken)", int((gerekli & (df["B2B"] == 0)).sum()), "kirmizi"),
]
for kolon, (baslik, deger, sinif) in zip(st.columns(3), kartlar):
    kolon.markdown(f'<div class="kpi"><small>{baslik}</small><b class="{sinif}">{deger}</b></div>',
                   unsafe_allow_html=True)

# ---------- Arama, filtre, disa aktarma ----------
k1, k2, k3 = st.columns([3.4, 1.8, 1], vertical_alignment="bottom")
arama = k1.text_input("Ara (ürün kodu veya adı)", placeholder="ör. BOS-0986 veya balata").strip()
yalniz_gerekli = k2.toggle("Yalnızca ikmal gerekenler")

liste = df[gerekli] if yalniz_gerekli else df
if arama:
    liste = liste[liste["Ürün Kodu"].str.contains(arama, case=False, regex=False, na=False)
                  | liste["Ürün Adı"].str.contains(arama, case=False, regex=False, na=False)]
# ikmal gerekenler once
liste = liste.sort_values(["İkmal?", "Ürün Kodu"], key=lambda s: s.replace({"Evet": "0", "Hayır": "1"}))

dosya = BytesIO()
liste.to_excel(dosya, index=False, sheet_name="Stok Durumu")
k3.download_button("⬇ Excel'e aktar", dosya.getvalue(), file_name="stok_durumu.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                   use_container_width=True)

# ---------- Tablo ----------
if liste.empty:
    st.info("Filtrelere uyan ürün bulunamadı.")
    st.stop()

basliklar = "".join(
    f'<th class="{"sol" if ad in ("Ürün Kodu", "Ürün Adı") else ""}">{ad}</th>' for ad in df.columns
)
satirlar = ""
for kod, ad, mezanin, b2b, gunluk, aylik, minimum, hedef, ikmal in liste.itertuples(index=False, name=None):
    sinif = "evet" if ikmal == "Evet" else "hayir"
    satirlar += (
        f'<tr><td class="sol">{html.escape(str(kod))}</td><td class="sol">{html.escape(str(ad))}</td>'
        f"<td>{mezanin}</td><td>{b2b}</td><td>{ondalik(gunluk)}</td><td>{ondalik(aylik)}</td>"
        f'<td>{minimum}</td><td>{hedef}</td><td><span class="pill {sinif}">{ikmal}</span></td></tr>'
    )
st.markdown(
    f'<div class="tablo-kutu"><table class="tablo"><thead><tr>{basliklar}</tr></thead>'
    f"<tbody>{satirlar}</tbody></table></div>",
    unsafe_allow_html=True,
)
st.markdown(
    '<p class="alt">İkmal gerekenler üstte listelenir. Ürüne özel parametre yoksa genel varsayılan '
    f"(minimum {min_gun} gün, hedef {hedef_gun} gün) kullanılır.</p>",
    unsafe_allow_html=True,
)