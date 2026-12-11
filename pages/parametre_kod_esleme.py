import html

import pandas as pd
import streamlit as st

from db import rows, execute, get_conn, giris_gerekli

st.set_page_config(page_title="Parametre ve Kod Eşleme | Martaş İkmal KDS",
                   page_icon="⚙️", layout="wide")
giris_gerekli(("Yonetici",))

st.title("Parametre ve Kod Eşleme")
st.caption("Eşik değerleri kod değişikliği yapmadan veritabanından yönetilir.")

if "mesaj" in st.session_state:
    st.success(st.session_state.pop("mesaj"))


def kaydet(sql, params, mesaj="Kayıt başarıyla kaydedildi."):
    try:
        execute(sql, params)
    except Exception as hata:
        st.error("İşlem yapılamadı: " + str(hata).splitlines()[0])
        return
    st.cache_data.clear()
    st.session_state["mesaj"] = mesaj
    st.rerun()


UPSERT_PARAMETRE = """
    INSERT INTO Parametre (UrunID, MinGun, HedefGun, DonemGunSayisi)
    VALUES (%s, %s, %s, %s)
    ON CONFLICT (UrunID) DO UPDATE SET
        MinGun = EXCLUDED.MinGun,
        HedefGun = EXCLUDED.HedefGun,
        DonemGunSayisi = EXCLUDED.DonemGunSayisi
"""


def toplu_yukle(dosya):
    """IKM-İG-2.15: KaynakSistem, DisUrunKodu, UrunKodu sütunlu dosyadan eşleme."""
    if dosya.name.lower().endswith(".csv"):
        df = pd.read_csv(dosya, dtype=str)
    else:
        df = pd.read_excel(dosya, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]
    eksik = [c for c in ("KaynakSistem", "DisUrunKodu", "UrunKodu") if c not in df.columns]
    if eksik:
        raise ValueError("Eksik sütun(lar): " + ", ".join(eksik))
    df = df.fillna("").apply(lambda s: s.str.strip())

    sistemler = {r["sistemkodu"]: r["kaynaksistemid"] for r in rows(
        "SELECT KaynakSistemID, SistemKodu FROM KaynakSistem WHERE Aktif")}
    kodlar = {r["urunkodu"]: r["urunid"] for r in rows("SELECT UrunID, UrunKodu FROM Urun")}
    mukerrer = df.duplicated(["KaynakSistem", "DisUrunKodu"], keep=False)

    eklenen, hatalar = 0, []
    with get_conn() as conn, conn.cursor() as cur:
        for i, r in enumerate(df.to_dict("records")):
            hata = None
            if not (r["KaynakSistem"] and r["DisUrunKodu"] and r["UrunKodu"]):
                hata = "Zorunlu alan boş bırakılamaz"
            elif r["KaynakSistem"] not in sistemler:
                hata = "Tanımsız kaynak sistem"
            elif r["UrunKodu"] not in kodlar:
                hata = "Tanımsız ürün kodu"
            elif len(r["DisUrunKodu"]) > 50:
                hata = "Alan uzunluğu sınırı aşıldı"
            elif mukerrer.iloc[i]:
                hata = "Dosya içinde mükerrer dış kod"
            else:
                cur.execute("""
                    INSERT INTO UrunKodEsleme (KaynakSistemID, DisUrunKodu, UrunID)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (KaynakSistemID, DisUrunKodu) DO NOTHING
                """, (sistemler[r["KaynakSistem"]], r["DisUrunKodu"], kodlar[r["UrunKodu"]]))
                if cur.rowcount:
                    eklenen += 1
                else:
                    hata = "Bu dış kod zaten tanımlı"
            if hata:
                hatalar.append({"SatirNo": i + 2, **r, "HataMesaji": hata})
    return eklenen, hatalar


urunler = {f"{r['urunkodu']} · {r['urunadi']}": r["urunid"] for r in rows(
    "SELECT UrunID, UrunKodu, UrunAdi FROM Urun WHERE Aktif ORDER BY UrunKodu")}

sol, sag = st.columns(2, gap="large")

with sol:
    st.subheader("Genel varsayılan (tüm ürünler)")
    g = rows("SELECT MinGun, HedefGun, DonemGunSayisi FROM Parametre WHERE UrunID IS NULL")
    g = g[0] if g else {"mingun": 10, "hedefgun": 30, "donemgunsayisi": 30}
    with st.form("genel_formu", border=False):
        c1, c2, c3 = st.columns(3)
        mn = c1.number_input("MinGun", min_value=1, value=g["mingun"])
        hd = c2.number_input("HedefGun", min_value=2, value=g["hedefgun"])
        dn = c3.number_input("DonemGunSayisi", min_value=1, value=g["donemgunsayisi"])
        genel = st.form_submit_button("Kaydet", type="primary")
    if genel:
        if hd <= mn:
            st.error("Hedef gün, minimum günden büyük olmalıdır.")
        else:
            kaydet(UPSERT_PARAMETRE, (None, mn, hd, dn))

    st.subheader("Ürüne özel parametre ekle / güncelle")
    secim = st.selectbox("Ürün", list(urunler))
    uid = urunler.get(secim)
    p = rows("SELECT MinGun, HedefGun FROM Parametre WHERE UrunID = %s", (uid,))
    p = p[0] if p else g
    with st.form("ozel_formu", border=False):
        c1, c2 = st.columns(2)
        omn = c1.number_input("MinGun", min_value=1, value=p["mingun"], key=f"mn_{uid}")
        ohd = c2.number_input("HedefGun", min_value=2, value=p["hedefgun"], key=f"hd_{uid}")
        ozel = st.form_submit_button("Kaydet", type="primary", disabled=uid is None)
    if ozel:
        if ohd <= omn:
            st.error("Hedef gün, minimum günden büyük olmalıdır.")
        else:
            kaydet(UPSERT_PARAMETRE, (uid, omn, ohd, g["donemgunsayisi"]))

with sag:
    st.subheader("Ürüne özel parametreler")
    ozeller = rows("""
        SELECT p.UrunID, u.UrunKodu, p.MinGun, p.HedefGun
        FROM Parametre p JOIN Urun u ON u.UrunID = p.UrunID
        ORDER BY u.UrunKodu
    """)
    if not ozeller:
        st.info("Ürüne özel parametre yok.")
    for r in ozeller:
        c1, c2 = st.columns([5, 1], vertical_alignment="center")
        c1.markdown(f"**{html.escape(r['urunkodu'])}** · Min {r['mingun']} · Hedef {r['hedefgun']}")
        if c2.button("Sil", key=f"sil_{r['urunid']}"):
            kaydet("DELETE FROM Parametre WHERE UrunID = %s", (r["urunid"],), "Parametre silindi.")

    st.subheader("Ürün kodu eşlemeleri")
    eslemeler = rows("""
        SELECT k.SistemKodu AS "Kaynak sistem", e.DisUrunKodu AS "DisUrunKodu",
               u.UrunKodu AS "UrunKodu"
        FROM UrunKodEsleme e
        JOIN KaynakSistem k ON k.KaynakSistemID = e.KaynakSistemID
        JOIN Urun u ON u.UrunID = e.UrunID
        ORDER BY k.SistemKodu, e.DisUrunKodu
    """)
    st.dataframe(pd.DataFrame(eslemeler), hide_index=True, use_container_width=True, height=220)

    with st.expander("+ Yeni eşleme"):
        kaynaklar = {r["sistemkodu"]: r["kaynaksistemid"] for r in rows(
            "SELECT KaynakSistemID, SistemKodu FROM KaynakSistem WHERE Aktif ORDER BY SistemKodu")}
        with st.form("esleme_formu", border=False):
            kaynak = st.selectbox("Kaynak sistem", list(kaynaklar))
            dis = st.text_input("Dış ürün kodu", max_chars=50).strip()
            ic = st.selectbox("İç ürün", list(urunler))
            ekle = st.form_submit_button("Eşlemeyi Kaydet", type="primary")
        if ekle:
            if not (kaynak and dis and ic):
                st.error("Tüm alanları doldurun.")
            else:
                kaydet("""
                    INSERT INTO UrunKodEsleme (KaynakSistemID, DisUrunKodu, UrunID)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (KaynakSistemID, DisUrunKodu)
                    DO UPDATE SET UrunID = EXCLUDED.UrunID
                """, (kaynaklar[kaynak], dis, urunler[ic]))

    dosya = st.file_uploader("Excel'den toplu yükle (KaynakSistem, DisUrunKodu, UrunKodu)",
                             type=["xlsx", "csv"])
    if st.button("Excel'den toplu yükle", type="primary", disabled=dosya is None):
        try:
            eklenen, hatalar = toplu_yukle(dosya)
        except Exception as hata:
            st.error("Yükleme başarısız: " + str(hata).splitlines()[0])
        else:
            st.success(f"{eklenen} eşleme eklendi · {len(hatalar)} hatalı satır. "
                       "Liste sayfa yenilenince güncellenir.")
            if hatalar:
                st.dataframe(pd.DataFrame(hatalar), hide_index=True, use_container_width=True)
