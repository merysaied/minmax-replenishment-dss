import html

import pandas as pd
import streamlit as st

from db import rows, execute, get_conn, giris_gerekli

st.set_page_config(page_title="Parametre ve Kod Eşleme | Martaş İkmal KDS",
                   page_icon="⚙️", layout="wide")
giris_gerekli(("Yonetici",))

st.title("Parametre ve Kod Eşleme")
# Dosya yükleme kutusundaki İngilizce yazılar (Veri Yükleme sayfasıyla aynı)
st.markdown("""<style>
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p { font-size: 0; }
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after {
    content: "Dosya seç"; font-size: 0.95rem; }
[data-testid="stFileUploaderDropzoneInstructions"] span { font-size: 0; }
[data-testid="stFileUploaderDropzoneInstructions"] span::after {
    content: "En fazla 50 MB • XLSX, CSV"; font-size: 0.875rem; }
</style>""", unsafe_allow_html=True)
st.caption("Min-Max eşik değerleri ve dış sistem ürün kodu eşlemeleri buradan yönetilir.")

if "mesaj" in st.session_state:
    st.success(st.session_state.pop("mesaj"))

HATA_BASLIK = {"SatirNo": "Satır No", "KaynakSistem": "Kaynak sistem", "DisUrunKodu": "Dış ürün kodu",
               "UrunKodu": "Ürün kodu", "HataMesaji": "Hata"}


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
                hatalar.append({"SatirNo": i + 1, **r, "HataMesaji": hata})  # veri satırı sırası (Rapor B.7)
    return eklenen, hatalar


urunler = {f"{r['urunkodu']} · {r['urunadi']}": r["urunid"] for r in rows(
    "SELECT UrunID, UrunKodu, UrunAdi FROM Urun WHERE Aktif ORDER BY UrunKodu")}

sol, sag = st.columns(2, gap="large")

with sol:
    st.subheader("Genel varsayılan (tüm ürünler)", anchor=False)
    g = rows("SELECT MinGun, HedefGun, DonemGunSayisi FROM Parametre WHERE UrunID IS NULL")
    g = g[0] if g else {"mingun": 10, "hedefgun": 30, "donemgunsayisi": 30}
    with st.form("genel_formu", border=False):
        c1, c2, c3 = st.columns(3)
        mn = c1.number_input("Min. gün", min_value=1, value=g["mingun"],
                             help="Minimum stok = günlük satış hızı × bu gün sayısı")
        hd = c2.number_input("Hedef gün", min_value=2, value=g["hedefgun"],
                             help="Hedef stok = günlük satış hızı × bu gün sayısı")
        dn = c3.number_input("Dönem (gün)", min_value=1, value=g["donemgunsayisi"],
                             help="Satış hızının hesaplandığı geçmiş gün sayısı")
        genel = st.form_submit_button("Kaydet", type="primary")
    if genel:
        if hd <= mn:
            st.error("Hedef gün, minimum günden büyük olmalıdır.")
        else:
            kaydet(UPSERT_PARAMETRE, (None, mn, hd, dn),
                   f"Genel varsayılan kaydedildi (Min {mn} · Hedef {hd} · Dönem {dn} gün).")

    st.subheader("Ürüne özel parametre ekle / güncelle", anchor=False)
    secim = st.selectbox("Ürün", list(urunler))
    uid = urunler.get(secim)
    p = rows("SELECT MinGun, HedefGun FROM Parametre WHERE UrunID = %s", (uid,))
    p = p[0] if p else g
    with st.form("ozel_formu", border=False):
        c1, c2 = st.columns(2)
        omn = c1.number_input("Minimum stok günü", min_value=1, value=p["mingun"], key=f"mn_{uid}")
        ohd = c2.number_input("Hedef stok günü", min_value=2, value=p["hedefgun"], key=f"hd_{uid}")
        ozel = st.form_submit_button("Kaydet", type="primary", disabled=uid is None)
    if ozel:
        if ohd <= omn:
            st.error("Hedef gün, minimum günden büyük olmalıdır.")
        else:
            kaydet(UPSERT_PARAMETRE, (uid, omn, ohd, g["donemgunsayisi"]),
                   f"{secim.split(' · ')[0]} için parametre kaydedildi (Min {omn} · Hedef {ohd}).")

with sag:
    st.subheader("Ürüne özel parametreler", anchor=False)
    ozeller = rows("""
        SELECT p.UrunID, u.UrunKodu, p.MinGun, p.HedefGun
        FROM Parametre p JOIN Urun u ON u.UrunID = p.UrunID
        ORDER BY u.UrunKodu
    """)
    if not ozeller:
        st.info("Ürüne özel parametre yok.")
    for r in ozeller:
        c1, c2 = st.columns([3, 1], vertical_alignment="center")
        c1.markdown(f"**{html.escape(r['urunkodu'])}** · Min {r['mingun']} · Hedef {r['hedefgun']}")
        if st.session_state.get("silinecek") == r["urunid"]:
            # Silme onayı: yanlışlıkla tıklamaya karşı
            st.warning(f"{r['urunkodu']} için ürüne özel parametre silinsin mi? "
                       "Silinince genel varsayılan geçerli olur.")
            e1, e2 = st.columns(2)
            if e1.button("Evet, sil", key=f"evet_{r['urunid']}", type="primary", use_container_width=True):
                st.session_state.pop("silinecek", None)
                kaydet("DELETE FROM Parametre WHERE UrunID = %s", (r["urunid"],),
                       f"{r['urunkodu']} için ürüne özel parametre silindi; genel varsayılan geçerli.")
            if e2.button("Vazgeç", key=f"vazgec_{r['urunid']}", use_container_width=True):
                st.session_state.pop("silinecek", None)
                st.rerun()
        elif c2.button("Sil", key=f"sil_{r['urunid']}", use_container_width=True):
            st.session_state["silinecek"] = r["urunid"]
            st.rerun()

    st.subheader("Ürün kodu eşlemeleri", anchor=False)
    eslemeler = rows("""
        SELECT k.SistemKodu AS "Kaynak sistem", e.DisUrunKodu AS "Dış ürün kodu",
               u.UrunKodu AS "Ürün kodu"
        FROM UrunKodEsleme e
        JOIN KaynakSistem k ON k.KaynakSistemID = e.KaynakSistemID
        JOIN Urun u ON u.UrunID = e.UrunID
        ORDER BY k.SistemKodu, e.DisUrunKodu
    """)
    if eslemeler:
        st.caption(f"{len(eslemeler)} eşleme tanımlı.")
        st.dataframe(pd.DataFrame(eslemeler), hide_index=True, use_container_width=True, height=220)
    else:
        st.info("Henüz ürün kodu eşlemesi yok.")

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
                """, (kaynaklar[kaynak], dis, urunler[ic]),
                    f"Eşleme kaydedildi: {kaynak} {dis} → {ic.split(' · ')[0]}.")

    dosya = st.file_uploader("Excel'den toplu yükle (sütunlar: KaynakSistem, DisUrunKodu, UrunKodu)",
                             type=["xlsx", "csv"])
    if st.button("Excel'den toplu yükle", type="primary", disabled=dosya is None):
        try:
            eklenen, hatalar = toplu_yukle(dosya)
        except Exception as hata:
            st.error("Yükleme başarısız: " + str(hata).splitlines()[0])
        else:
            # Sonuç saklanıp sayfa yenilenir; böylece eşleme listesi hemen güncellenir
            st.cache_data.clear()
            st.session_state["toplu_sonuc"] = (eklenen, hatalar)
            st.rerun()

    if "toplu_sonuc" in st.session_state:
        eklenen, hatalar = st.session_state.pop("toplu_sonuc")
        if hatalar:
            st.warning(f"{eklenen} eşleme eklendi · {len(hatalar)} satır hatalı olduğu için eklenmedi.")
            tablo = pd.DataFrame(hatalar).rename(columns=HATA_BASLIK)
            st.dataframe(tablo.replace("", "—"), hide_index=True, use_container_width=True,
                         column_config={"Satır No": st.column_config.NumberColumn(width="small"),
                                        "Hata": st.column_config.TextColumn(width="large")})
        else:
            st.success(f"{eklenen} eşleme eklendi · hatalı satır yok.")
