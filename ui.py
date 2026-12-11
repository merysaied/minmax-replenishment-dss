
# ui.py - ortak yan menu (sidebar) ve ortak sayfa stili

import html
import streamlit as st


# (dosya yolu, etiket, izinli roller)
MENU = [
    ("pages/StokDurumu.py", "Stok Durumu", ("Yonetici",)),
    ("pages/veri_yukleme.py", "Veri Yükleme", ("Yonetici",)),
    ("pages/parametre_kod_esleme.py", "Parametre ve Kod Eşleme", ("Yonetici",)),
    ("pages/Ikmal_Onerisi.py", "İkmal Önerileri", ("Yonetici",)),
    ("pages/Alarmlar.py", "Kritik Stok Alarmları", ("Yonetici",)),
    ("pages/Hareket_Kaydi.py", "Hareket ve Denetim", ("Yonetici",)),
    ("pages/Transfer.py", "Transfer Görevlerim", ("DepoPersoneli",)),
]

ROL_ADI = {
    "Yonetici": "Yönetici",
    "DepoPersoneli": "Depo Personeli"
}

DEPO_ADI = "Gebze Deposu (1044)"


STIL = """
<style>

/* ---------- Genel sayfa ---------- */
.stApp {
    background: #FFFFFF;
    color: #1F2024;
}

[data-testid="stMain"] h1 {
    font-size: 28px;
    color: #1F2024;
}

[data-testid="stMain"] h2,
[data-testid="stMain"] h3 {
    font-size: 19px;
    color: #1F2024;
}

[data-testid="stMain"] button[kind="primary"] {
    background: #7A1E2C;
    border: 1px solid #7A1E2C;
    color: #FFFFFF;
    border-radius: 8px;
}

[data-testid="stMain"] [data-testid="stDownloadButton"] button {
    background: #FFFFFF;
    border: 1px solid #7A1E2C;
    color: #7A1E2C;
    border-radius: 8px;
}

[data-testid="stMetric"] {
    border: 1px solid #E2E3E8;
    border-radius: 10px;
    padding: 8px 14px;
}


/* ---------- Yan menu ---------- */
[data-testid="stSidebarNav"] {
    display: none;
}

section[data-testid="stSidebar"] {
    background: #F1F2F6;
}

.sb-marka {
    font-size: 18px;
    font-weight: 700;
    color: #7A1E2C;
    margin: 0;
}

.sb-depo {
    font-size: 13px;
    color: #7C7E87;
    margin: 0 0 12px;
}

.sb-kullanici {
    background: #FFFFFF;
    border: 1px solid #D9DBE1;
    border-radius: 8px;
    padding: 8px 12px;
    margin-bottom: 10px;
    font-size: 14px;
    color: #1F2024;
}

section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 10px;
    border-radius: 8px;
    background: transparent;
}

section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]::before {
    content: "";
    width: 13px;
    height: 13px;
    flex: none;
    box-sizing: border-box;
    border: 1px solid #8A8C94;
    border-radius: 50%;
}

section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] p {
    font-size: 14px;
    color: #1F2024;
    white-space: normal;
}

section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover {
    background: #FFFFFF;
}

section[data-testid="stSidebar"] .st-key-nav_aktif a {
    background: #FFFFFF;
}

section[data-testid="stSidebar"] .st-key-nav_aktif a::before {
    width: 17px;
    height: 17px;
    border: 3px solid #7A1E2C;
}

section[data-testid="stSidebar"] .st-key-nav_aktif a p {
    color: #7A1E2C;
    font-weight: 700;
}

section[data-testid="stSidebar"] .st-key-cikis_dugmesi button {
    width: auto;
    min-height: 0;
    background: transparent;
    border: none;
    padding: 8px 10px;
    color: #7A1E2C;
}

section[data-testid="stSidebar"] .st-key-cikis_dugmesi button p {
    font-weight: 400;
}

section[data-testid="stSidebar"] .st-key-cikis_dugmesi button:hover {
    background: #FFFFFF;
    color: #7A1E2C;
}

</style>
"""


def _aktif_mi(yol: str) -> bool:
    """Adres cubugundaki sayfa bu menu ogesi mi?"""

    adres = getattr(
        getattr(st, "context", None),
        "url",
        None
    ) or ""

    sayfa = yol.split("/")[-1].removesuffix(".py")

    return adres.split("?")[0].rstrip("/").endswith("/" + sayfa)


def sidebar_goster(kullanici: dict):
    """Yan menuyu cizer: depo, kullanici, rolune uygun ekranlar ve cikis."""

    st.markdown(STIL, unsafe_allow_html=True)

    rol = ROL_ADI.get(
        kullanici["rol"],
        kullanici["rol"]
    )

    with st.sidebar:

        # Logo ve kullanici bilgileri
        st.markdown(
            f'<p class="sb-marka">Martaş İkmal KDS</p>'
            f'<p class="sb-depo">{DEPO_ADI}</p>'
            f'<div class="sb-kullanici">'
            f'<b>{html.escape(kullanici["ad"])}</b><br>'
            f'Rol: {html.escape(rol)}'
            f'</div>',
            unsafe_allow_html=True,
        )

        # Kullanici rolune uygun sayfalar
        for sira, (yol, etiket, roller) in enumerate(MENU):

            if kullanici["rol"] not in roller:
                continue

            anahtar = (
                "nav_aktif"
                if _aktif_mi(yol)
                else f"nav_{sira}"
            )

            with st.container(key=anahtar):

                try:
                    st.page_link(
                        yol,
                        label=etiket,
                        use_container_width=True
                    )

                except Exception:
                    st.caption(f"{etiket} (yakında)")

        # Cikis dugmesi
        if st.button("⎋ Çıkış", key="cikis_dugmesi"):

            st.session_state.pop("kullanici", None)

            st.switch_page("app.py")
