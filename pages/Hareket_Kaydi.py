# pages/Hareket_Kaydi.py - Ekran 8: Hareket ve Denetim (yalnizca Yonetici, salt-okunur)
import io
import json
import re

import pandas as pd
import streamlit as st

from db import giris_gerekli, tablo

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

SORGU_HAREKET = """
    SELECT
        h.HareketTarihi AS Tarih, u.UrunKodu, h.HareketTipi,
        h.KaynakAlan AS Kaynak, h.HedefAlan AS Hedef, h.Miktar,
        h.ReferansEmirID AS EmirID, COALESCE(k.AdSoyad, '—') AS Kullanici
    FROM StokHareketi h
    JOIN Urun u ON u.UrunID = h.UrunID
    LEFT JOIN Kullanici k ON k.KullaniciID = h.KullaniciID
    ORDER BY h.HareketTarihi DESC, h.HareketID DESC
    LIMIT 5000
"""

SORGU_DENETIM = """
    SELECT
        d.Tarih, d.TabloAdi, d.IslemTipi AS Islem, d.KayitID,
        d.EskiDeger::text AS EskiDeger, d.YeniDeger::text AS YeniDeger, d.Kullanici
    FROM DenetimLog d
    ORDER BY d.Tarih DESC, d.LogID DESC
    LIMIT 5000
"""


def json_nesnesi(metin):
    """JSONB'den gelen metni gerçek JSON nesnesine çevirir (boşsa None)."""
    if metin is None or pd.isna(metin):
        return None
    try:
        return json.loads(metin)
    except (TypeError, ValueError):
        return metin


# ---------- Görüntüleme yardımcıları (veritabanına dokunmaz) ----------
TIP_ADI = {"ACILIS_GUNCELLEME": "Stok güncelleme", "IC_IKMAL_TRANSFER": "İç ikmal transferi",
           "MANUEL_DUZELTME": "Manuel düzeltme"}
ALAN_ADI = {"DIS_KAYNAK": "Dış kaynak", "MEZANIN": "Mezanin", "B2B": "B2B"}
TABLO_ADI = {"IkmalEmri": "İkmal emri", "Stok": "Stok"}
ISLEM_ADI = {"INSERT": "Oluşturma", "UPDATE": "Güncelleme", "DELETE": "Silme"}
ALAN_ETIKET = {"Durum": "Durum", "OnerilenMiktar": "Önerilen", "MezaninStok": "Mezanin", "B2BStok": "B2B"}
DURUM_ADI = {"Bekliyor": "Bekliyor", "Onaylandi": "Onaylandı", "Reddedildi": "Reddedildi",
             "Tamamlandi": "Tamamlandı"}


def kullanici_adi(deger, adlar):
    """'KullaniciID=2' → kişinin adı; uygulama kullanıcısı yoksa sistem işlemi (ör. öneri üretimi)."""
    if deger is None or pd.isna(deger):
        return "—"
    eslesme = re.fullmatch(r"KullaniciID=(\d+)", str(deger))
    return adlar.get(int(eslesme.group(1)), str(deger)) if eslesme else "Sistem"


def kayit_adi(tablo_adi, kayit, kodlar):
    if kayit is None or pd.isna(kayit):
        return "—"
    if tablo_adi == "IkmalEmri":
        return f"Emir #{kayit}"
    eslesme = re.search(r"UrunID=(\d+)", str(kayit))
    return kodlar.get(int(eslesme.group(1)), str(kayit)) if eslesme else str(kayit)


def deger_metni(metin):
    """{"Durum": "Bekliyor", "OnerilenMiktar": 25} → Durum: Bekliyor · Önerilen: 25"""
    nesne = json_nesnesi(metin)
    if nesne is None:
        return "—"
    if not isinstance(nesne, dict):
        return str(nesne)
    return " · ".join(f"{ALAN_ETIKET.get(k, k)}: {DURUM_ADI.get(v, v) if k == 'Durum' else v}"
                      for k, v in nesne.items())


def denetim_json(df):
    """Denetim kayıtlarını eski/yeni değerleri iç içe JSON olacak şekilde hazırlar."""
    kayitlar = []

    for r in df.itertuples(index=False):
        kayitlar.append({
            "tarih": r.tarih.strftime("%Y-%m-%d %H:%M:%S"),
            "tablo": r.tabloadi,
            "islem": r.islem,
            "kayit_id": None if pd.isna(r.kayitid) else str(r.kayitid),
            "kullanici": r.kullanici_adi,
            "eski_deger": json_nesnesi(r.eskideger),
            "yeni_deger": json_nesnesi(r.yenideger),
        })

    return json.dumps(kayitlar, ensure_ascii=False, indent=2)


# ---------- Başlık ----------
st.markdown('<span class="rozet">🔒 Salt-okunur</span>', unsafe_allow_html=True)
st.title("Hareket ve Denetim", anchor=False)
st.markdown('<p class="sayfa-alt">Kayıtlar salt-okunurdur; düzenleme veya silme yapılamaz.</p>',
            unsafe_allow_html=True)

try:
    har = tablo(SORGU_HAREKET)
    den = tablo(SORGU_DENETIM)
except Exception as hata:
    print("Hareket/denetim kayıtları okunamadı:", hata)
    st.error("Kayıtlar okunamadı. Veritabanı bağlantısını kontrol edin.")
    st.stop()

# Kullanıcı adları ve ürün kodları (denetim kayıtlarını okunur göstermek için)
try:
    adlar = {int(r["kullaniciid"]): r["adsoyad"]
             for r in tablo("SELECT KullaniciID, AdSoyad FROM Kullanici").to_dict("records")}
    kodlar = {int(r["urunid"]): r["urunkodu"]
              for r in tablo("SELECT UrunID, UrunKodu FROM Urun").to_dict("records")}
except Exception as hata:
    print("Ad/kod eşlemesi okunamadı:", hata)
    adlar, kodlar = {}, {}

den["kullanici_adi"] = den["kullanici"].map(lambda d: kullanici_adi(d, adlar))

har["tarih"] = pd.to_datetime(har["tarih"])
den["tarih"] = pd.to_datetime(den["tarih"])

# ---------- Filtreler ----------
tum_tarihler = pd.concat([har["tarih"], den["tarih"]])

if tum_tarihler.empty:
    st.info("Henüz kayıt yok.")
    st.stop()

varsayilan = (tum_tarihler.min().date(), tum_tarihler.max().date())

f1, f2, f3, f4, f5 = st.columns([2, 2, 2, 1.2, 1.2], vertical_alignment="bottom")

with f1:
    aralik = st.date_input("Tarih aralığı", value=varsayilan, format="DD.MM.YYYY")

with f2:
    urun = st.selectbox("Ürün", ["Tümü"] + sorted(har["urunkodu"].dropna().unique().tolist()))

with f3:
    tip = st.selectbox("Hareket tipi", ["Tümü"] + sorted(har["harekettipi"].dropna().unique().tolist()),
                       format_func=lambda t: TIP_ADI.get(t, t))

bas, bit = (
    (aralik[0], aralik[-1])
    if isinstance(aralik, (tuple, list)) and len(aralik)
    else varsayilan
)

har_f = har[(har["tarih"].dt.date >= bas) & (har["tarih"].dt.date <= bit)]
den_f = den[(den["tarih"].dt.date >= bas) & (den["tarih"].dt.date <= bit)]

if urun != "Tümü":
    har_f = har_f[har_f["urunkodu"] == urun]

if tip != "Tümü":
    har_f = har_f[har_f["harekettipi"] == tip]

# ---------- Tablolar için hazırlık ----------
har_g = pd.DataFrame({
    "Tarih": har_f["tarih"].dt.strftime("%d.%m.%Y %H:%M"),
    "Ürün Kodu": har_f["urunkodu"],
    "Hareket Tipi": har_f["harekettipi"].map(lambda t: TIP_ADI.get(t, t)),
    "Kaynak → Hedef": har_f["kaynak"].map(lambda a: ALAN_ADI.get(a, a)) + " → "
                      + har_f["hedef"].map(lambda a: ALAN_ADI.get(a, a)),
    "Miktar": har_f["miktar"],
    "Emir No": har_f["emirid"].map(lambda x: f"#{int(x)}" if pd.notna(x) else "—"),
    "Kullanıcı": har_f["kullanici"],
})

den_g = pd.DataFrame({
    "Tarih": den_f["tarih"].dt.strftime("%d.%m.%Y %H:%M"),
    "Tablo": den_f["tabloadi"].map(lambda t: TABLO_ADI.get(t, t)),
    "İşlem": den_f["islem"].map(lambda i: ISLEM_ADI.get(i, i)),
    "Kayıt": [kayit_adi(t, k, kodlar) for t, k in zip(den_f["tabloadi"], den_f["kayitid"])],
    "Eski Değer": den_f["eskideger"].map(deger_metni),
    "Yeni Değer": den_f["yenideger"].map(deger_metni),
    "Kullanıcı": den_f["kullanici_adi"],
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

with f5:
    st.download_button(
        "⬇ JSON'a aktar",
        data=denetim_json(den_f).encode("utf-8"),
        file_name="denetim_gunlugu.json",
        mime="application/json",
        use_container_width=True,
    )

# ---------- Stok hareketleri ----------
st.markdown('<p class="bolum">Stok hareketleri</p>', unsafe_allow_html=True)

if har_g.empty:
    st.info("Seçilen filtreye uyan hareket yok.")
else:
    st.dataframe(har_g, use_container_width=True, hide_index=True, height=300)

# ---------- Denetim günlüğü ----------
st.markdown('<p class="bolum">Denetim günlüğü</p>', unsafe_allow_html=True)

if den_g.empty:
    st.info("Seçilen tarih aralığında denetim kaydı yok.")
else:
    st.dataframe(den_g, use_container_width=True, hide_index=True, height=300)