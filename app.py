# app.py - Ekran 1: Giris ve rol kontrolu (IKM-KA-001)
import streamlit as st
from db import giris_yap
from ui import sidebar_goster

st.set_page_config(
    page_title="Martaş İkmal KDS",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="auto",
)

# ---------- Stil ----------
st.markdown(
    """
    <style>
    .stApp { background: #FFFFFF; color: #1F2024; }
    .block-container { max-width: 1200px; padding: 3rem 1.5rem; }

    /* Giris karti */
    .st-key-giris_karti {
        background: #FFFFFF; border: 1px solid #E2E3E8;
        border-radius: 14px; padding: 24px 26px;
    }
    .marka { font-size: 24px; font-weight: 700; color: #7A1E2C; margin: 0; line-height: 1.3; }
    .marka-alt { font-size: 14px; color: #7C7E87; margin: 0 0 4px; }

    /* Form */
    [data-testid="stWidgetLabel"] p { color: #3A3B40; font-size: 14px; }
    div[data-baseweb="input"] {
        background: #FFFFFF !important; border: 1px solid #CFD1D8 !important;
        border-radius: 8px !important;
    }
    div[data-baseweb="input"] > div { background: transparent !important; }
    div[data-baseweb="input"] input {
        color: #1F2024 !important; -webkit-text-fill-color: #1F2024 !important;
    }
    div[data-baseweb="input"]:focus-within { border-color: #7A1E2C !important; }
    [data-testid="InputInstructions"] { display: none; }
    [data-testid="stFormSubmitButton"] button, .stButton button {
        width: 100%; min-height: 44px; border-radius: 8px;
        background: #7A1E2C; border: 1px solid #7A1E2C; color: #FFFFFF;
    }
    [data-testid="stFormSubmitButton"] button p, .stButton button p { font-weight: 700; }
    [data-testid="stFormSubmitButton"] button:hover, .stButton button:hover {
        background: #5F1722; border-color: #5F1722; color: #FFFFFF;
    }

    /* Mesaj kutusu */
    .hata {
        background: #FCEBEC; color: #7A1E2C; border-radius: 8px;
        padding: 12px 14px; font-size: 14px;
    }

    /* Rol paneli */
    .rol-baslik { font-size: 18px; font-weight: 700; color: #1F2024; margin: 0 0 12px; }
    .roller { display: flex; flex-wrap: wrap; gap: 24px; align-items: stretch; }
    .rol { flex: 1 1 240px; background: #F1F2F6; border-radius: 10px; padding: 14px 16px; }
    .rol b { display: block; font-size: 16px; color: #1F2024; margin-bottom: 8px; }
    .rol div { font-size: 14px; color: #1F2024; line-height: 1.9; }
    .rol small { display: block; font-size: 13px; color: #7C7E87; margin-top: 10px; }
    .not { font-size: 13px; color: #7C7E87; margin-top: 14px; line-height: 1.5; }
    </style>
    """,
    unsafe_allow_html=True,
)

kullanici = st.session_state.get("kullanici")

# ---------- Giris yapilmissa ----------
if kullanici:
    sidebar_goster(kullanici)
    st.title(f"Hoş geldiniz, {kullanici['ad']}")
    st.write(f"Rolünüz: **{kullanici['rol']}**")
    if kullanici["rol"] == "DepoPersoneli":
        st.info("Depo Personeli rolü yalnızca transfer ekranını görür (Ekran 6).")
    else:
        st.info("Soldaki menüden ekranlara geçebilirsiniz.")
    if st.button("Çıkış yap"):
        st.session_state.pop("kullanici", None)
        st.rerun()
    st.stop()

# ---------- Giris ekrani: menu ve ust cubugu gizle ----------
st.markdown(
    """
    <style>
    header[data-testid="stHeader"], [data-testid="stSidebar"],
    [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"] { display: none; }
    </style>
    """,
    unsafe_allow_html=True,
)

sol, sag = st.columns([1, 1.7], gap="large")

with sol:
    with st.container(key="giris_karti"):
        st.markdown(
            '<p class="marka">Martaş İkmal KDS</p>'
            '<p class="marka-alt">Depo İçi Dinamik Min-Max İkmal Karar Destek Sistemi</p>',
            unsafe_allow_html=True,
        )

        with st.form("giris_formu", border=False):
            email = st.text_input("E-posta", placeholder="ornek@martas.com.tr")
            sifre = st.text_input("Şifre", type="password")
            gonder = st.form_submit_button("Giriş Yap", use_container_width=True)

        if gonder:
            hata_mesaji = None
            if not email or not sifre:
                hata_mesaji = "E-posta ve şifre boş bırakılamaz."
            else:
                try:
                    sonuc = giris_yap(email.strip(), sifre)
                except Exception as hata:
                    hata_mesaji = "Veritabanına bağlanılamadı. db.py ayarlarını kontrol edin."
                    st.caption(str(hata))
                else:
                    if sonuc is None:
                        hata_mesaji = "E-posta veya şifre hatalı ya da kullanıcı pasif."
                    else:
                        st.session_state["kullanici"] = sonuc
                        st.rerun()

            if hata_mesaji:
                st.markdown(f'<div class="hata">{hata_mesaji}</div>', unsafe_allow_html=True)

with sag:
    yonetici_ekranlari = [
        "Stok Durumu",
        "Veri Yükleme",
        "Parametre ve Kod Eşleme",
        "İkmal Önerileri",
        "Kritik Stok Alarmları",
        "Hareket ve Denetim",
    ]
    yonetici_listesi = "".join(f"<div>• {ekran}</div>" for ekran in yonetici_ekranlari)

    st.markdown(
        '<p class="rol-baslik">Rol bazlı yönlendirme</p>'
        '<div class="roller">'
        f'<div class="rol"><b>Yönetici</b>{yonetici_listesi}</div>'
        '<div class="rol"><b>Depo Personeli</b><div>• Transfer Görevlerim</div>'
        "<small>Onay/red, veri yükleme ve parametre ekranları bu rolde gösterilmez.</small></div>"
        "</div>"
        '<p class="not">Şifre, Kullanici.SifreHash ile doğrulanır; yalnızca Aktif = TRUE olan '
        "kullanıcılar giriş yapabilir (IKM-İG-1.1). Menü, Kullanici.Rol değerine göre "
        "oluşturulur (IKM-İG-1.2 .. 1.4).</p>",
        unsafe_allow_html=True,
    )