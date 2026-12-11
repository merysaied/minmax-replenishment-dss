# pages/5_Ikmal_Onerisi.py

import html

import pandas as pd
import streamlit as st

from db import get_connection, giris_gerekli


st.set_page_config(
    page_title="İkmal Önerileri | Martaş İkmal KDS",
    page_icon="📋",
    layout="wide"
)

kullanici = giris_gerekli(("Yonetici",))

PAGE = 6
DEPO = "Gebze Deposu (1044)"

# Sidebar menüsü: (dosya yolu, etiket). Dosya adlarını kendi projene göre düzelt.
MENU = [
    ("pages/1_Stok_Durumu.py", "Stok Durumu"),
    ("pages/2_Veri_Yukleme.py", "Veri Yükleme"),
    ("pages/3_Parametre_Kod_Esleme.py", "Parametre ve Kod Eşleme"),
    ("pages/5_Ikmal_Onerisi.py", "İkmal Önerileri"),
    ("pages/6_Kritik_Stok_Alarmlari.py", "Kritik Stok Alarmları"),
    ("pages/7_Hareket_Denetim.py", "Hareket ve Denetim"),
]

BORDO = "#7A1531"

st.markdown(
    f"""
    <style>
    .stApp {{ background: #FFFFFF; }}
    header[data-testid="stHeader"] {{ background: transparent; }}
    .block-container {{ max-width: 1100px; padding: 2rem 2rem 3rem; }}

    /* Sidebar */
    [data-testid="stSidebar"] {{ background: #F1EEEA; }}
    [data-testid="stSidebarNav"] {{ display: none; }}
    .sb-marka {{ font-size: 17px; font-weight: 700; color: {BORDO}; margin: 0; }}
    .sb-depo {{ font-size: 12px; color: #8A7A7E; margin: 0 0 14px; }}
    .sb-kart {{
        background: #fff; border: 1px solid #E4DBD0; border-radius: 10px;
        padding: 10px 12px; margin-bottom: 14px; font-size: 13px; color: #2B1A1F;
    }}
    .sb-kart b {{ font-size: 14px; }}
    [data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] {{
        border-radius: 8px; padding: 6px 10px;
    }}
    [data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="page"] {{
        background: #fff; color: {BORDO}; font-weight: 700;
    }}

    /* Başlık */
    .sayfa-baslik {{ font-size: 1.8rem; font-weight: 700; color: #1F1418; margin: 0 0 2px; }}
    .sayfa-alt {{ font-size: 13px; color: #6B5A5F; margin: 0 0 1rem; }}

    /* Butonlar */
    .stButton > button {{
        border-radius: 8px; min-height: 40px; font-weight: 600;
        border: 1px solid {BORDO}; color: {BORDO}; background: #fff;
    }}
    .stButton > button[kind="primary"] {{
        background: {BORDO}; border: 1px solid {BORDO}; color: #fff;
    }}
    .stButton > button[kind="primary"]:hover {{ background: #5E102A; color: #fff; }}
    .stButton > button:disabled {{ opacity: .45; }}

    /* Tablo */
    .th {{ font-size: 12px; font-weight: 600; color: #4A3B40; padding: 6px 0; }}
    .td {{ font-size: 14px; color: #2B1A1F; padding: 6px 0; }}
    .sag {{ text-align: right; }}
    .pill {{
        display: inline-block; font-size: 11px; font-weight: 600;
        padding: 3px 10px; border-radius: 999px;
    }}
    .pill.Bekliyor {{ background: #FBEBC5; color: #8A5A00; }}
    .pill.Onaylandi {{ background: #D6E6FA; color: #1F4E8C; }}
    .pill.Reddedildi {{ background: #F7C9C9; color: #A32D2D; }}
    .pill.Tamamlandi {{ background: #D5EBD9; color: #1F7A3A; }}
    .kismi {{
        display: inline-block; font-size: 11px; background: #E6E6E6; color: #555;
        padding: 2px 8px; border-radius: 999px; margin-left: 6px;
    }}
    .not {{ font-size: 12px; color: #6B5A5F; }}
    </style>
    """,
    unsafe_allow_html=True
)


SORGU = """
    SELECT
        e.EmirID,
        u.UrunKodu,
        u.UrunAdi,
        e.Durum,
        e.IhtiyacMiktari,
        e.OnerilenMiktar,
        e.MezaninStok,
        e.B2BStok,
        e.SatisHizi,
        e.OlusturmaTarihi,
        e.OnayTarihi,
        k.AdSoyad AS Onaylayan
    FROM IkmalEmri e
    JOIN Urun u ON u.UrunID = e.UrunID
    LEFT JOIN Kullanici k ON k.KullaniciID = e.OnaylayanID
    ORDER BY
        e.OlusturmaTarihi DESC,
        e.EmirID DESC
"""

KOLONLAR = {
    "emirid": "EmirID",
    "urunkodu": "UrunKodu",
    "urunadi": "Ürün Adı",
    "durum": "Durum",
    "ihtiyacmiktari": "İhtiyaç",
    "onerilenmiktar": "Önerilen",
    "mezaninstok": "Mezanin",
    "b2bstok": "B2B",
    "satishizi": "Günlük hız",
    "olusturmatarihi": "Oluşturma",
    "onaytarihi": "Karar Tarihi",
    "onaylayan": "Karar Veren",
}

DURUM_ADI = {
    "Bekliyor": "Bekliyor",
    "Onaylandi": "Onaylandı",
    "Reddedildi": "Reddedildi",
    "Tamamlandi": "Tamamlandı",
}


# ---------- Sidebar ----------
with st.sidebar:
    st.markdown(
        f"""
        <p class="sb-marka">Martaş İkmal KDS</p>
        <p class="sb-depo">{DEPO}</p>
        <div class="sb-kart">
            <b>{html.escape(str(kullanici.get('ad', '')))}</b><br>
            Rol: {html.escape(str(kullanici.get('rol', '')))}
        </div>
        """,
        unsafe_allow_html=True
    )

    for yol, etiket in MENU:
        try:
            st.page_link(yol, label=etiket)
        except Exception:
            pass

    st.write("")
    if st.button("⟲ Çıkış", key="cikis"):
        st.session_state.clear()
        st.rerun()


# ---------- Veri ----------
@st.cache_data(ttl=10)
def veri_getir() -> pd.DataFrame:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(SORGU)
            satirlar = cur.fetchall()
            adlar = [d.name.lower() for d in cur.description]

    df = pd.DataFrame(satirlar, columns=adlar).rename(columns=KOLONLAR)

    if not df.empty:
        for c in ("Günlük hız", "İhtiyaç", "Önerilen"):
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)

    return df


def uret():
    try:
        onceki = len(veri_getir())
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("CALL sp_IkmalOnerisiUret()")
        veri_getir.clear()
        yeni = len(veri_getir()) - onceki
    except Exception as hata:
        st.error("İkmal önerileri üretilemedi: " + str(hata).splitlines()[0])
        return

    st.session_state["uret_mesaj"] = (
        f"Öneri üretimi tamamlandı: {yeni} yeni öneri (Bekliyor)."
    )
    st.rerun()


def toplu_karar(idler: list[int], onay: bool):
    if not idler:
        st.warning("Önce en az bir emir seçin.")
        return

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                for emir_id in idler:
                    cur.execute(
                        "CALL sp_EmirKararVer(%s, %s, %s)",
                        (emir_id, kullanici["id"], onay)
                    )
    except Exception as hata:
        st.error("İşlem gerçekleştirilemedi: " + str(hata).splitlines()[0])
        return

    veri_getir.clear()
    islem = "onaylandı" if onay else "reddedildi"
    st.session_state["karar_mesaj"] = f"{len(idler)} emir başarıyla {islem}."
    st.rerun()


def sayi(x) -> str:
    return f"{x:.2f}".replace(".", ",")


try:
    df = veri_getir()
except Exception as hata:
    st.error("Veritabanına bağlanılamadı veya ikmal emirleri okunamadı.")
    st.caption(str(hata))
    st.stop()


# ---------- Başlık ----------
baslik, buton = st.columns([4, 1.3])

with baslik:
    st.markdown(
        """
        <p class="sayfa-baslik">İkmal Önerileri</p>
        <p class="sayfa-alt">
            Önerilen miktar = MIN(HedefStok − Mezanin, B2B).
            Değerler emrin oluşturulduğu andaki stok ve hızdır.
        </p>
        """,
        unsafe_allow_html=True
    )

with buton:
    if st.button("▶ İkmal Önerilerini Üret", type="primary",
                 use_container_width=True):
        uret()


if st.session_state.get("uret_mesaj"):
    st.info(st.session_state.pop("uret_mesaj"))

if st.session_state.get("karar_mesaj"):
    st.success(st.session_state.pop("karar_mesaj"))


# ---------- Filtreler ----------
f1, f2, _ = st.columns([2, 2, 2.5])

with f1:
    secimler = st.multiselect(
        "Durum",
        list(DURUM_ADI.keys()),
        default=["Bekliyor", "Onaylandi"],
        format_func=DURUM_ADI.get
    )

with f2:
    ara = st.text_input("Ara", placeholder="Ürün kodu")


liste = (
    df[df["Durum"].isin(secimler)].copy()
    if secimler else df.iloc[0:0].copy()
)

if ara:
    liste = liste[
        liste["UrunKodu"].astype(str).str.contains(ara, case=False, na=False)
    ]

if liste.empty:
    st.info("Seçilen filtrelere uygun ikmal emri bulunamadı.")
    st.stop()


# ---------- Tablo ----------
gosterilen = liste.head(PAGE)
GENISLIK = [0.4, 0.8, 2.4, 1, 0.8, 1.2, 1, 1.5, 1.3]

with st.container(border=True):
    basliklar = ["", "EmirID", "UrunKodu", "Mezanin", "B2B",
                 "Günlük hız", "İhtiyaç", "Önerilen", "Durum"]
    sag_kolon = {"EmirID", "Mezanin", "B2B", "Günlük hız", "İhtiyaç", "Önerilen"}

    for kol, b in zip(st.columns(GENISLIK), basliklar):
        sinif = "th sag" if b in sag_kolon else "th"
        kol.markdown(f'<div class="{sinif}">{b}</div>', unsafe_allow_html=True)

    secili = []

    for _, r in gosterilen.iterrows():
        c = st.columns(GENISLIK, vertical_alignment="center")
        emir_id = int(r["EmirID"])
        bekliyor = r["Durum"] == "Bekliyor"

        if c[0].checkbox("sec", key=f"sec_{emir_id}",
                         label_visibility="collapsed", disabled=not bekliyor):
            secili.append(emir_id)

        oner = int(r["Önerilen"])
        kismi = '<span class="kismi">kısmi</span>' if r["Önerilen"] < r["İhtiyaç"] else ""

        c[1].markdown(f'<div class="td sag">{emir_id}</div>', unsafe_allow_html=True)
        c[2].markdown(f'<div class="td">{html.escape(str(r["UrunKodu"]))}</div>',
                      unsafe_allow_html=True)
        c[3].markdown(f'<div class="td sag">{int(r["Mezanin"])}</div>',
                      unsafe_allow_html=True)
        c[4].markdown(f'<div class="td sag">{int(r["B2B"])}</div>',
                      unsafe_allow_html=True)
        c[5].markdown(f'<div class="td sag">{sayi(r["Günlük hız"])}</div>',
                      unsafe_allow_html=True)
        c[6].markdown(f'<div class="td sag">{int(r["İhtiyaç"])}</div>',
                      unsafe_allow_html=True)
        c[7].markdown(f'<div class="td sag">{oner}{kismi}</div>',
                      unsafe_allow_html=True)
        c[8].markdown(
            f'<span class="pill {r["Durum"]}">'
            f'{DURUM_ADI.get(r["Durum"], r["Durum"])}</span>',
            unsafe_allow_html=True
        )


kalan = liste.iloc[PAGE:]
ek = ""
if not kalan.empty:
    ek = (
        " ("
        + ", ".join(f'{int(r["EmirID"])} {r["UrunKodu"]}'
                    for _, r in kalan.head(3).iterrows())
        + " sonraki sayfada)"
    )

st.markdown(
    f'<p class="not">İlk {len(gosterilen)} / {len(liste)} emir gösteriliyor{ek}.</p>',
    unsafe_allow_html=True
)


# ---------- Toplu işlemler ----------
b1, b2, b3 = st.columns([1.4, 1.3, 3.5], vertical_alignment="center")

with b1:
    if st.button(f"✓ Seçilenleri onayla ({len(secili)})", type="primary",
                 disabled=not secili, use_container_width=True):
        toplu_karar(secili, True)

with b2:
    if st.button("✕ Seçilenleri reddet", disabled=not secili,
                 use_container_width=True):
        toplu_karar(secili, False)

with b3:
    st.markdown(
        '<p class="not">Yalnızca \'Bekliyor\' durumundaki emirler seçilebilir; '
        'onaylanan emir Depo Personeli ekranına düşer.</p>',
        unsafe_allow_html=True
    )