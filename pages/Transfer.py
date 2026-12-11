
# pages/Transfer.py - Ekran 6: Yalnızca DepoPersoneli transfer işlemi yapabilir
import html

import pandas as pd
import streamlit as st

from db import get_connection, giris_gerekli

st.set_page_config(page_title="Transfer Görevlerim | Martaş Otomotiv", page_icon="🚚", layout="wide")

# Yalnızca DepoPersoneli bu sayfaya erişebilir.
kullanici = giris_gerekli(("DepoPersoneli",))

st.markdown(
    """
<style>
.stApp { background: #FFFFFF; }
header[data-testid="stHeader"] { background: transparent; }
.block-container { max-width: 1000px; padding: 1.5rem 1.25rem 3rem; }
div[data-testid="stVerticalBlockBorderWrapper"] { background: #FFFFFF; border: 1px solid #E4DBD0 !important;
    border-radius: 16px; padding: 6px 10px; }
.sayfa-baslik { font-size: clamp(1.5rem, 3vw, 2rem); font-weight: 700; color: #2B1A1F; margin: 0 0 2px; }
.sayfa-alt { font-size: 14px; color: #6B5A5F; margin: 0 0 1rem; }
.gorev-baslik { font-size: 16px; font-weight: 700; color: #2B1A1F; margin: 0; }
.gorev-alt { font-size: 13px; color: #6B5A5F; margin: 2px 0 0; }
.miktar { text-align: center; }
.miktar b { display: block; font-size: 22px; font-weight: 700; color: #7A1531; line-height: 1.2; }
.miktar small { font-size: 12px; color: #8A7A7E; }
.not { font-size: 12px; color: #6B5A5F; margin-top: 10px; }
.stButton > button { border-radius: 10px; min-height: 44px; font-weight: 600; }
.stButton > button[kind="primary"] { background: #7A1531; border: none; color: #F8E4EA; }
.stButton > button[kind="primary"]:hover { background: #5E102A; color: #fff; }
@media (max-width: 768px) { .block-container { padding: 0.75rem 0.6rem 2rem; } }
</style>
""",
    unsafe_allow_html=True,
)

SORGU = """
    SELECT e.EmirID, u.UrunKodu, u.UrunAdi, e.OnerilenMiktar, e.OnayTarihi,
           k.AdSoyad AS Onaylayan
    FROM IkmalEmri e
    JOIN Urun u ON u.UrunID = e.UrunID
    LEFT JOIN Kullanici k ON k.KullaniciID = e.OnaylayanID
    WHERE e.Durum = 'Onaylandi'
    ORDER BY e.OnayTarihi, e.EmirID
"""

KOLONLAR = {
    "emirid": "Emir No",
    "urunkodu": "Ürün Kodu",
    "urunadi": "Ürün Adı",
    "onerilenmiktar": "Miktar",
    "onaytarihi": "Onay Tarihi",
    "onaylayan": "Onaylayan"
}


@st.cache_data(ttl=10)
def veri_getir() -> pd.DataFrame:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(SORGU)
            satirlar = cur.fetchall()
            adlar = [d.name.lower() for d in cur.description]

    return pd.DataFrame(satirlar, columns=adlar).rename(columns=KOLONLAR)


def mesaj_ekle(tur: str, metin: str):
    st.session_state.setdefault("tr_mesajlar", []).append((tur, metin))


def transferi_tamamla(emir_id: int, urun_kodu: str, miktar: int):
    """sp_TransferYap(EmirID, PersonelID): tek transaction; hata olursa ROLLBACK, emir 'Onaylandi' kalir."""
    try:
        with get_connection() as conn:
            conn.execute("CALL sp_TransferYap(%s, %s)", (emir_id, kullanici["id"]))

    except Exception as hata:
        ilk = str(hata).splitlines()[0]
        mesaj_ekle(
            "hata",
            f"Emir #{emir_id} geri alındı (ROLLBACK): {ilk}. "
            f"Stokta değişiklik yapılmadı; emir 'Onaylandi' olarak kalır."
        )

    else:
        mesaj_ekle(
            "ok",
            f"Emir #{emir_id} tamamlandı: {miktar} adet {urun_kodu} B2B → Mezanin aktarıldı. "
            f"Stok ve hareket kaydı güncellendi."
        )

    veri_getir.clear()
    st.rerun()


# ---------- Başlık ----------
st.markdown(
    '<p class="sayfa-baslik">Transfer Görevlerim</p>'
    '<p class="sayfa-alt">Yalnızca Yönetici tarafından onaylanmış (Onaylandi) görevler listelenir. '
    'Ürünü B2B alanından alıp Mezanine yerleştirdikten sonra işlemi tamamlayın.</p>',
    unsafe_allow_html=True
)


# ---------- Mesajlar (bir kez gösterilir) ----------
for tur, metin in st.session_state.pop("tr_mesajlar", []):
    (st.success if tur == "ok" else st.error)(metin)


# ---------- Veri ----------
try:
    df = veri_getir()

except Exception as hata:
    st.error("Veritabanına bağlanılamadı veya IkmalEmri okunamadı.")
    st.caption(str(hata))
    st.stop()


if df.empty:
    st.info("Bekleyen transfer görevi yok.")

else:
    for _, r in df.iterrows():

        tarih = (
            f'{r["Onay Tarihi"]:%d.%m.%Y %H:%M}'
            if pd.notna(r["Onay Tarihi"])
            else "-"
        )

        onaylayan = (
            html.escape(str(r["Onaylayan"]))
            if pd.notna(r["Onaylayan"])
            else "-"
        )

        with st.container(border=True):

            sol, orta, sag = st.columns(
                [4, 1.3, 1.7],
                vertical_alignment="center"
            )

            with sol:
                st.markdown(
                    f'<p class="gorev-baslik">#{r["Emir No"]} · '
                    f'{html.escape(r["Ürün Kodu"])}</p>'
                    f'<p class="gorev-alt">{html.escape(r["Ürün Adı"])} · '
                    f'Onaylayan: {onaylayan} · {tarih}</p>',
                    unsafe_allow_html=True
                )

            with orta:
                st.markdown(
                    f'<div class="miktar"><b>{r["Miktar"]} adet</b>'
                    f'<small>B2B → Mezanin</small></div>',
                    unsafe_allow_html=True
                )

            with sag:
                if st.button(
                    "Transferi Tamamla",
                    key=f"tr_{r['Emir No']}",
                    type="primary",
                    use_container_width=True
                ):
                    transferi_tamamla(
                        int(r["Emir No"]),
                        str(r["Ürün Kodu"]),
                        int(r["Miktar"])
                    )


st.markdown(
    '<p class="not">"Transferi Tamamla", tek bir transaction içinde '
    'CALL sp_TransferYap(EmirID, PersonelID) çalıştırır; hata olursa tüm adımlar geri alınır.</p>',
    unsafe_allow_html=True
)
