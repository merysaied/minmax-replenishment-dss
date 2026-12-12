
# pages/Ikmal_Onerisi.py
import html

import pandas as pd
import streamlit as st

from db import get_connection, giris_gerekli, tablo
from email_notifications import alarm_bildir

st.set_page_config(page_title="İkmal Önerileri | Martaş İkmal KDS", page_icon="📋", layout="wide")

kullanici = giris_gerekli(("Yonetici",))  # yan menüyü de gösterir

PAGE = 6
BORDO = "#7A1531"

st.markdown(
    f"""
    <style>
    .stApp {{ background: #FFFFFF; }}
    header[data-testid="stHeader"] {{ background: transparent; }}
    .block-container {{ max-width: 1100px; padding: 2rem 2rem 3rem; }}
    [data-testid="stSidebarNav"] {{ display: none; }}
    .sayfa-baslik {{ font-size: 1.8rem; font-weight: 700; color: #1F1418; margin: 0 0 2px; }}
    .sayfa-alt {{ font-size: 13px; color: #6B5A5F; margin: 0 0 1rem; }}
    .stButton > button {{
        border-radius: 8px; min-height: 40px; font-weight: 600;
        border: 1px solid {BORDO}; color: {BORDO}; background: #fff; }}
    .stButton > button[kind="primary"] {{ background: {BORDO}; color: #fff; }}
    .stButton > button[kind="primary"]:hover {{ background: #5E102A; color: #fff; }}
    .stButton > button:disabled {{ opacity: .45; }}
    .th {{ font-size: 12px; font-weight: 600; color: #4A3B40; padding: 6px 0; }}
    .td {{ font-size: 14px; color: #2B1A1F; padding: 6px 0; }}
    .sag {{ text-align: right; }}
    .pill {{ display: inline-block; font-size: 11px; font-weight: 600; padding: 3px 10px; border-radius: 999px; }}
    .pill.Bekliyor {{ background: #FBEBC5; color: #8A5A00; }}
    .pill.Onaylandi {{ background: #D6E6FA; color: #1F4E8C; }}
    .pill.Reddedildi {{ background: #F7C9C9; color: #A32D2D; }}
    .pill.Tamamlandi {{ background: #D5EBD9; color: #1F7A3A; }}
    .kismi {{ display: inline-block; font-size: 11px; background: #E6E6E6; color: #555;
              padding: 2px 8px; border-radius: 999px; margin-left: 6px; }}
    .not {{ font-size: 12px; color: #6B5A5F; }}
    </style>
    """,
    unsafe_allow_html=True
)

SORGU = """
    SELECT
        e.EmirID, u.UrunKodu, u.UrunAdi, e.Durum, e.IhtiyacMiktari,
        e.OnerilenMiktar, e.MezaninStok, e.B2BStok, e.SatisHizi,
        e.OlusturmaTarihi, e.OnayTarihi, k.AdSoyad AS Onaylayan
    FROM IkmalEmri e
    JOIN Urun u ON u.UrunID = e.UrunID
    LEFT JOIN Kullanici k ON k.KullaniciID = e.OnaylayanID
    ORDER BY e.OlusturmaTarihi DESC, e.EmirID DESC
"""

KOLONLAR = {
    "emirid": "EmirID", "urunkodu": "UrunKodu", "urunadi": "Ürün Adı",
    "durum": "Durum", "ihtiyacmiktari": "İhtiyaç", "onerilenmiktar": "Önerilen",
    "mezaninstok": "Mezanin", "b2bstok": "B2B", "satishizi": "Günlük hız",
    "olusturmatarihi": "Oluşturma", "onaytarihi": "Karar Tarihi",
    "onaylayan": "Karar Veren",
}

DURUM_ADI = {
    "Bekliyor": "Bekliyor", "Onaylandi": "Onaylandı",
    "Reddedildi": "Reddedildi", "Tamamlandi": "Tamamlandı",
}


def veri_getir() -> pd.DataFrame:
    df = tablo(SORGU).rename(columns=KOLONLAR)
    if not df.empty:
        for c in ("Günlük hız", "İhtiyaç", "Önerilen"):
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
    return df


def uret():
    try:
        onceki = len(veri_getir())
        with get_connection() as conn:
            son_id = conn.execute(
                "SELECT COALESCE(MAX(AlarmID), 0) AS son FROM StokAlarm"
            ).fetchone()["son"]
            conn.execute("CALL sp_IkmalOnerisiUret()")
            yeni_alarm = conn.execute(
                "SELECT COUNT(*) AS adet FROM StokAlarm WHERE AlarmID > %s", (son_id,)
            ).fetchone()["adet"]
        tablo.clear()
        yeni = len(veri_getir()) - onceki
    except Exception as hata:
        print("Öneri üretim hatası:", hata)
        st.error("İkmal önerileri üretilemedi. Lütfen tekrar deneyin.")
        return

    mesaj = f"Öneri üretimi tamamlandı: {yeni} yeni öneri · {yeni_alarm} yeni alarm."
    if yeni_alarm:
        try:
            with get_connection() as conn:
                eposta = alarm_bildir(conn, son_id)
        except Exception as hata:
            print("Alarm e-postası hatası:", hata)
            eposta = "E-posta gönderilemedi."
        mesaj += f" {eposta}"

    st.session_state["uret_mesaj"] = mesaj
    st.rerun()


def toplu_karar(idler: list[int], onay: bool):
    try:
        with get_connection() as conn:
            for emir_id in idler:
                conn.execute("CALL sp_EmirKararVer(%s, %s, %s)", (emir_id, kullanici["id"], onay))
    except Exception as hata:
        st.error("İşlem gerçekleştirilemedi: " + str(hata).splitlines()[0])
        return
    tablo.clear()
    for emir_id in idler:
        st.session_state.pop(f"sec_{emir_id}", None)
    islem = "onaylandı" if onay else "reddedildi"
    st.session_state["karar_mesaj"] = f"{len(idler)} emir başarıyla {islem}."
    st.rerun()


def sayi(x) -> str:
    return f"{x:.2f}".replace(".", ",")


def sayfa_degistir(adim):
    st.session_state["sayfa"] += adim


try:
    df = veri_getir()
except Exception as hata:
    print("İkmal emirleri okunamadı:", hata)
    st.error("İkmal önerileri okunamadı. Veritabanı bağlantısını kontrol edin.")
    st.stop()

# ---------- Başlık ----------
baslik, buton = st.columns([4, 1.3])

with baslik:
    st.title("İkmal Önerileri", anchor=False)
    st.markdown(
        '<p class="sayfa-alt">Önerilen miktar, hedef stoğa ulaşmak için gereken miktardır; '
        'B2B stoğu yetmezse mevcut B2B kadar önerilir ("kısmi"). '
        'Değerler, emrin oluşturulduğu andaki stok ve hızdır.</p>',
        unsafe_allow_html=True
    )

with buton:
    if st.button("▶ İkmal Önerilerini Üret", type="primary", use_container_width=True):
        uret()

if st.session_state.get("uret_mesaj"):
    st.info(st.session_state.pop("uret_mesaj"))

if st.session_state.get("karar_mesaj"):
    st.success(st.session_state.pop("karar_mesaj"))

# ---------- Filtreler ----------
f1, f2, _ = st.columns([2, 2, 2.5])

with f1:
    secimler = st.multiselect("Durum", list(DURUM_ADI), default=["Bekliyor", "Onaylandi"],
                              format_func=DURUM_ADI.get)

with f2:
    ara = st.text_input("Ara", placeholder="Ürün kodu")

liste = df[df["Durum"].isin(secimler)].copy() if secimler else df.iloc[0:0].copy()

if ara:
    liste = liste[liste["UrunKodu"].astype(str).str.contains(ara, case=False, regex=False, na=False)]

if df.empty:
    st.info("Henüz ikmal önerisi yok. Sağ üstteki 'İkmal Önerilerini Üret' ile oluşturun.")
    st.stop()

if liste.empty:
    st.info("Seçilen filtrelere uygun ikmal emri bulunamadı.")
    st.stop()

# ---------- Sayfalama ----------
toplam_sayfa = (len(liste) - 1) // PAGE + 1
sayfa = min(st.session_state.get("sayfa", 0), toplam_sayfa - 1)
st.session_state["sayfa"] = sayfa
gosterilen = liste.iloc[sayfa * PAGE:(sayfa + 1) * PAGE]

# ---------- Tablo ----------
GENISLIK = [0.4, 0.8, 2.4, 1, 0.8, 1.2, 1, 1.5, 1.3]

with st.container(border=True):
    basliklar = ["", "Emir No", "Ürün Kodu", "Mezanin", "B2B",
                 "Günlük hız", "İhtiyaç", "Önerilen", "Durum"]
    sag_kolon = {"Emir No", "Mezanin", "B2B", "Günlük hız", "İhtiyaç", "Önerilen"}

    for kol, b in zip(st.columns(GENISLIK), basliklar):
        sinif = "th sag" if b in sag_kolon else "th"
        kol.markdown(f'<div class="{sinif}">{b}</div>', unsafe_allow_html=True)

    secili = []

    for _, r in gosterilen.iterrows():
        c = st.columns(GENISLIK, vertical_alignment="center")
        emir_id = int(r["EmirID"])
        bekliyor = r["Durum"] == "Bekliyor"

        # Yalnızca bekleyen emirler seçilebilir; diğerlerinde kutucuk gösterilmez
        if bekliyor and c[0].checkbox("sec", key=f"sec_{emir_id}", label_visibility="collapsed"):
            secili.append(emir_id)

        kismi = '<span class="kismi">kısmi</span>' if r["Önerilen"] < r["İhtiyaç"] else ""

        c[1].markdown(f'<div class="td sag">{emir_id}</div>', unsafe_allow_html=True)
        c[2].markdown(f'<div class="td">{html.escape(str(r["UrunKodu"]))}</div>', unsafe_allow_html=True)
        c[3].markdown(f'<div class="td sag">{int(r["Mezanin"])}</div>', unsafe_allow_html=True)
        c[4].markdown(f'<div class="td sag">{int(r["B2B"])}</div>', unsafe_allow_html=True)
        c[5].markdown(f'<div class="td sag">{sayi(r["Günlük hız"])}</div>', unsafe_allow_html=True)
        c[6].markdown(f'<div class="td sag">{int(r["İhtiyaç"])}</div>', unsafe_allow_html=True)
        c[7].markdown(f'<div class="td sag">{int(r["Önerilen"])}{kismi}</div>', unsafe_allow_html=True)
        c[8].markdown(
            f'<span class="pill {r["Durum"]}">{DURUM_ADI.get(r["Durum"], r["Durum"])}</span>',
            unsafe_allow_html=True
        )

# ---------- Sayfa düğmeleri ----------
p1, p2, p3 = st.columns([1, 3, 1], vertical_alignment="center")

with p1:
    if sayfa > 0:
        st.button(
            "◀ Önceki",
            key="onceki_sayfa",
            on_click=sayfa_degistir,
            args=(-1,),
            use_container_width=True
        )

with p2:
    st.markdown(
        f'<p class="not" style="text-align:center">Sayfa {sayfa + 1} / {toplam_sayfa} '
        f'· Toplam {len(liste)} emir</p>',
        unsafe_allow_html=True
    )

with p3:
    if sayfa < toplam_sayfa - 1:
        st.button(
            "Sonraki ▶",
            key="sonraki_sayfa",
            on_click=sayfa_degistir,
            args=(1,),
            use_container_width=True
        )

# ---------- Toplu işlemler ----------
b1, b2, b3 = st.columns([1.4, 1.3, 3.5], vertical_alignment="center")

with b1:
    if st.button(f"✓ Seçilenleri onayla ({len(secili)})", type="primary",
                 disabled=not secili, use_container_width=True):
        toplu_karar(secili, True)

with b2:
    if st.button("✕ Seçilenleri reddet", disabled=not secili, use_container_width=True):
        toplu_karar(secili, False)

with b3:
    st.markdown(
        '<p class="not">Yalnızca \'Bekliyor\' durumundaki emirler seçilebilir; '
        'onaylanan emir Depo Personeli ekranına düşer.</p>',
        unsafe_allow_html=True
    )