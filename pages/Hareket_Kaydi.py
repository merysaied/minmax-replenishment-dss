
# pages/8_Hareket_Kaydi.py - Ekran 8: Hareket ve Denetim (yalnizca Yonetici, salt-okunur)
import io

import pandas as pd
import streamlit as st

from db import get_connection, giris_gerekli

st.set_page_config(page_title="Hareket ve Denetim | Martaş Otomotiv", page_icon="🧾", layout="wide")

kullanici = giris_gerekli(("Yonetici",))

st.markdown(
    """
<style>
.stApp { background: #FFFFFF; }
header[data-testid="stHeader"] { background: transparent; }
.block-container { max-width: 1200px; padding: 1.5rem 1.25rem 3rem; }
.sayfa-baslik { font-size: clamp(1.5rem, 3vw, 2rem); font-weight: 700; color: #2B1A1F; margin: 0 0 2px; }
.sayfa-alt { font-size: 14px; color: #6B5A5F; margin: 0 0 1rem; }
.rozet { float: right; font-size: 12px; color: #6B5A5F; background: #F1EEEA; border-radius: 8px; padding: 4px 10px; }
.bolum { font-size: 18px; font-weight: 700; color: #2B1A1F; margin: 1.2rem 0 .4rem; }
.stDownloadButton > button { border-radius: 10px; min-height: 42px; font-weight: 600;
                             border: 1.5px solid #7A1531; color: #7A1531; background: #fff; }
.stDownloadButton > button:hover { background: #7A1531; color: #F8E4EA; }
@media (max-width: 768px) { .block-container { padding: 0.75rem 0.6rem 2rem; } }
</style>
""",
    unsafe_allow_html=True,
)

# Sorgular PostgreSQL fiziksel tasarımındaki gerçek kolon adlarıyla eşleştirildi.
# AS kullanılarak Python tarafındaki mevcut kolon isimleri korundu.

SORGU_HAREKET = """
    SELECT
        h.HareketTarihi AS Tarih,
        u.UrunKodu,
        h.HareketTipi,
        h.KaynakAlan AS Kaynak,
        h.HedefAlan AS Hedef,
        h.Miktar,
        h.ReferansEmirID AS EmirID,
        COALESCE(k.AdSoyad, '—') AS Kullanici
    FROM StokHareketi h
    JOIN Urun u ON u.UrunID = h.UrunID
    LEFT JOIN Kullanici k ON k.KullaniciID = h.KullaniciID
    ORDER BY h.HareketTarihi DESC, h.HareketID DESC
    LIMIT 5000
"""

SORGU_DENETIM = """
    SELECT
        d.Tarih,
        d.TabloAdi,
        d.IslemTipi AS Islem,
        d.KayitID,
        d.EskiDeger::text AS EskiDeger,
        d.YeniDeger::text AS YeniDeger
    FROM DenetimLog d
    ORDER BY d.Tarih DESC, d.LogID DESC
    LIMIT 5000
"""


@st.cache_data(ttl=15)
def getir(sorgu: str) -> pd.DataFrame:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sorgu)
            satirlar = cur.fetchall()
            adlar = [d.name.lower() for d in cur.description]
    return pd.DataFrame(satirlar, columns=adlar)


# ---------- Başlık ----------
st.markdown(
    '<span class="rozet">🔒 Salt-okunur</span><p class="sayfa-baslik">Hareket ve Denetim</p>'
    '<p class="sayfa-alt">Kayıtlar salt-okunurdur; düzenleme veya silme yapılamaz.</p>',
    unsafe_allow_html=True,
)

try:
    har = getir(SORGU_HAREKET)
    den = getir(SORGU_DENETIM)
except Exception as hata:
    st.error("Kayıtlar okunamadı. Tablo veya kolon adlarını kontrol edin.")
    st.caption(str(hata).splitlines()[0])
    st.stop()

har["tarih"] = pd.to_datetime(har["tarih"])
den["tarih"] = pd.to_datetime(den["tarih"])

# ---------- Filtreler ----------
tum_tarihler = pd.concat([har["tarih"], den["tarih"]])

if tum_tarihler.empty:
    st.info("Henüz kayıt yok.")
    st.stop()

varsayilan = (tum_tarihler.min().date(), tum_tarihler.max().date())

f1, f2, f3, f4 = st.columns([2, 2, 2, 1.2], vertical_alignment="bottom")

with f1:
    aralik = st.date_input("Tarih aralığı", value=varsayilan, format="DD.MM.YYYY")

with f2:
    urun = st.selectbox(
        "Ürün",
        ["Tümü"] + sorted(har["urunkodu"].dropna().unique().tolist())
    )

with f3:
    tip = st.selectbox(
        "Hareket tipi",
        ["Tümü"] + sorted(har["harekettipi"].dropna().unique().tolist())
    )

bas, bit = (
    (aralik[0], aralik[-1])
    if isinstance(aralik, (tuple, list)) and len(aralik)
    else varsayilan
)

har_f = har[
    (har["tarih"].dt.date >= bas) &
    (har["tarih"].dt.date <= bit)
]

den_f = den[
    (den["tarih"].dt.date >= bas) &
    (den["tarih"].dt.date <= bit)
]

if urun != "Tümü":
    har_f = har_f[har_f["urunkodu"] == urun]

if tip != "Tümü":
    har_f = har_f[har_f["harekettipi"] == tip]


# ---------- Tablolar için hazırlık ----------
har_g = pd.DataFrame({
    "Tarih": har_f["tarih"].dt.strftime("%d.%m.%Y %H:%M"),
    "UrunKodu": har_f["urunkodu"],
    "HareketTipi": har_f["harekettipi"],
    "Kaynak → Hedef": har_f["kaynak"].astype(str) + " → " + har_f["hedef"].astype(str),
    "Miktar": har_f["miktar"],
    "EmirID": har_f["emirid"].map(
        lambda x: f"#{int(x)}" if pd.notna(x) else "—"
    ),
    "Kullanıcı": har_f["kullanici"],
})

den_g = pd.DataFrame({
    "Tarih": den_f["tarih"].dt.strftime("%d.%m.%Y %H:%M"),
    "Tablo": den_f["tabloadi"],
    "İşlem": den_f["islem"],
    "KayitID": den_f["kayitid"],
    "EskiDeger": den_f["eskideger"],
    "YeniDeger": den_f["yenideger"],
})

with f4:
    cikti = io.BytesIO()

    with pd.ExcelWriter(cikti) as yazar:  # openpyxl gerekir
        har_g.to_excel(yazar, index=False, sheet_name="Stok Hareketleri")
        den_g.to_excel(yazar, index=False, sheet_name="Denetim Gunlugu")

    st.download_button(
        "⬇ Excel'e aktar",
        data=cikti.getvalue(),
        file_name="hareket_ve_denetim.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )


# ---------- Stok hareketleri ----------
st.markdown(
    '<p class="bolum">Stok hareketleri</p>',
    unsafe_allow_html=True,
)

if har_g.empty:
    st.info("Seçilen filtreye uyan hareket yok.")
else:
    st.dataframe(
        har_g,
        use_container_width=True,
        hide_index=True,
        height=300,
    )


# ---------- Denetim günlüğü ----------
st.markdown(
    '<p class="bolum">Denetim günlüğü (trigger kayıtları)</p>',
    unsafe_allow_html=True,
)

if den_g.empty:
    st.info("Seçilen tarih aralığında denetim kaydı yok.")
else:
    st.dataframe(
        den_g,
        use_container_width=True,
        hide_index=True,
        height=300,
    )
