# db.py - PostgreSQL bağlantısı, giriş ve rol bazlı yetkilendirme

import os
import hashlib
import secrets
import hmac

import pandas as pd
import psycopg
import streamlit as st

from psycopg.rows import dict_row
from ui import sidebar_goster


# =====================================================
# 1. VERİTABANI AYARLARI
# =====================================================

def ayar_al(ad, varsayilan=None):
    """Ayarları önce ortam değişkeninden, sonra Streamlit secrets'tan alır."""

    deger = os.getenv(ad)

    if deger is not None:
        return deger

    try:
        return st.secrets.get(ad, varsayilan)
    except Exception:
        return varsayilan


def ortak_baglanti_ayarlari():
    """Tüm PostgreSQL bağlantılarında kullanılacak ortak ayarlar."""

    try:
        port = int(ayar_al("DB_PORT", "5432"))
    except (TypeError, ValueError):
        raise RuntimeError("DB_PORT geçerli bir sayı olmalıdır.")

    return {
        "host": ayar_al("DB_HOST", "localhost"),
        "port": port,
        "dbname": ayar_al("DB_NAME", "martas_ikmal"),
        "connect_timeout": 10,
        "row_factory": dict_row
    }


def kimlik_bilgisi_al(user_key, password_key):
    """Belirtilen veritabanı hesabının kullanıcı adı ve şifresini alır."""

    user = ayar_al(user_key)
    password = ayar_al(password_key)

    if not user or not str(user).strip():
        raise RuntimeError(
            f"{user_key} ayarı bulunamadı. "
            "Ortam değişkenlerini veya Streamlit secrets dosyasını kontrol edin."
        )

    if not password:
        raise RuntimeError(
            f"{password_key} ayarı bulunamadı. "
            "Ortam değişkenlerini veya Streamlit secrets dosyasını kontrol edin."
        )

    user = str(user).strip()

    if user.lower() == "postgres":
        raise RuntimeError(
            "Güvenlik nedeniyle uygulama postgres hesabını kullanamaz."
        )

    return user, password


# =====================================================
# 2. AUTHENTICATION BAĞLANTISI
# =====================================================

def auth_connection():
    """
    Yalnızca kullanıcı doğrulama ve hesap kontrolü için kullanılır.
    Bu hesap yönetici veya depo personeli hesabı değildir.
    """

    user, password = kimlik_bilgisi_al(
        "DB_AUTH_USER",
        "DB_AUTH_PASSWORD"
    )

    ayarlar = ortak_baglanti_ayarlari()

    ayarlar.update({
        "user": user,
        "password": password
    })

    return psycopg.connect(**ayarlar)


def auth_rows(sql, params=None):
    """Authentication hesabıyla salt okunur sorgu çalıştırır."""

    with auth_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()


# =====================================================
# 3. UYGULAMA ROLLERİNE GÖRE BAĞLANTI
# =====================================================

ROL_BAGLANTILARI = {
    "Yonetici": {
        "user_key": "DB_YONETICI_USER",
        "password_key": "DB_YONETICI_PASSWORD",
        "expected_user": "rol_yonetici"
    },

    "DepoPersoneli": {
        "user_key": "DB_DEPO_PERSONELI_USER",
        "password_key": "DB_DEPO_PERSONELI_PASSWORD",
        "expected_user": "rol_depo_personeli"
    }
}


def aktif_kullanici_rolunu_dogrula():
    """
    Oturumdaki kullanıcının rolünü veritabanından tekrar kontrol eder.
    Session bilgisine tek başına güvenmez.
    """

    kullanici = st.session_state.get("kullanici")

    if not kullanici or not kullanici.get("id"):
        raise PermissionError(
            "Veritabanı bağlantısı için önce giriş yapmalısınız."
        )

    sonuc = auth_rows(
        """
        SELECT
            KullaniciID,
            Rol,
            Aktif
        FROM Kullanici
        WHERE KullaniciID = %s
        """,
        (kullanici["id"],)
    )

    if not sonuc:
        raise PermissionError(
            "Kullanıcı veritabanında bulunamadı."
        )

    kayit = sonuc[0]

    if not kayit["aktif"]:
        st.session_state.pop("kullanici", None)

        raise PermissionError(
            "Kullanıcı hesabı devre dışı bırakılmış."
        )

    rol = kayit["rol"]

    if rol not in ROL_BAGLANTILARI:
        raise PermissionError(
            f"Tanımlanmamış kullanıcı rolü: {rol}"
        )

    # Session içindeki rol ile veritabanındaki rolü karşılaştır.
    if kullanici.get("rol") != rol:
        st.session_state.pop("kullanici", None)

        raise PermissionError(
            "Oturum rolü ile veritabanındaki kullanıcı rolü eşleşmiyor. "
            "Lütfen tekrar giriş yapın."
        )

    return rol


def get_connection():
    """
    Kullanıcının gerçek veritabanı rolüne göre bağlantı açar.

    Yonetici      -> rol_yonetici
    DepoPersoneli -> rol_depo_personeli
    """

    rol = aktif_kullanici_rolunu_dogrula()

    baglanti_bilgisi = ROL_BAGLANTILARI[rol]

    user, password = kimlik_bilgisi_al(
        baglanti_bilgisi["user_key"],
        baglanti_bilgisi["password_key"]
    )

    beklenen_user = baglanti_bilgisi["expected_user"]

    if user != beklenen_user:
        raise RuntimeError(
            f"{rol} için yanlış PostgreSQL kullanıcı adı tanımlanmış. "
            f"Beklenen kullanıcı: {beklenen_user}"
        )

    ayarlar = ortak_baglanti_ayarlari()

    ayarlar.update({
        "user": user,
        "password": password
    })

    return psycopg.connect(**ayarlar)


def get_conn():
    """Ortak bağlantı fonksiyonunun alternatif adıdır."""

    return get_connection()


# =====================================================
# 4. VERİ OKUMA
# =====================================================

def rows(sql, params=None):
    """Kullanıcının PostgreSQL rolüyle sorgu çalıştırır."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()


# =====================================================
# 5. VERİ EKLEME, GÜNCELLEME VE SİLME
# =====================================================

def execute(sql, params=None):
    """Kullanıcının PostgreSQL rolüyle işlem gerçekleştirir."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            return cur.rowcount


# =====================================================
# 6. PAROLA GÜVENLİĞİ
# =====================================================

PAROLA_ITERASYON = 600000


def parola_hashle(sifre):
    """Parolayı rastgele Salt ve PBKDF2 kullanarak özetler."""

    salt = secrets.token_hex(16)

    ozet = hashlib.pbkdf2_hmac(
        "sha256",
        sifre.encode("utf-8"),
        salt.encode("utf-8"),
        PAROLA_ITERASYON
    ).hex()

    return f"pbkdf2_sha256${PAROLA_ITERASYON}${salt}${ozet}"


def parola_dogrula(sifre, kayitli_hash):
    """Yeni ve eski parola özetlerini doğrular."""

    if not kayitli_hash:
        return False, False

    # Yeni parola biçimi: PBKDF2
    if kayitli_hash.startswith("pbkdf2_sha256$"):
        try:
            algoritma, iterasyon, salt, beklenen = kayitli_hash.split("$")

            hesaplanan = hashlib.pbkdf2_hmac(
                "sha256",
                sifre.encode("utf-8"),
                salt.encode("utf-8"),
                int(iterasyon)
            ).hex()

            dogru = hmac.compare_digest(
                hesaplanan,
                beklenen
            )

            return dogru, False

        except (ValueError, TypeError):
            return False, False

    # Eski SHA-256 parola biçimi
    eski_hash = hashlib.sha256(
        sifre.encode("utf-8")
    ).hexdigest()

    dogru = hmac.compare_digest(
        eski_hash,
        str(kayitli_hash)
    )

    return dogru, dogru


# =====================================================
# 7. KULLANICI GİRİŞİ
# =====================================================

def giris_yap(email: str, sifre: str):
    """
    Authentication hesabıyla kullanıcı girişini kontrol eder.

    Başarılı girişte kullanıcı bilgilerini döndürür.
    Başarısız girişte None döndürür.
    """

    if not email or not sifre:
        return None

    email = email.strip().lower()

    sorgu = """
        SELECT
            KullaniciID,
            AdSoyad,
            Email,
            Rol,
            SifreHash
        FROM Kullanici
        WHERE LOWER(Email) = LOWER(%s)
          AND Aktif = TRUE
        LIMIT 1
    """

    with auth_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sorgu, (email,))
            kullanici = cur.fetchone()

            if kullanici is None:
                return None

            dogru, eski_hash = parola_dogrula(
                sifre,
                kullanici["sifrehash"]
            )

            if not dogru:
                return None

            # Eski SHA-256 kaydını yeni PBKDF2 biçimine dönüştür.
            if eski_hash:
                yeni_hash = parola_hashle(sifre)

                cur.execute(
                    """
                    UPDATE Kullanici
                    SET SifreHash = %s
                    WHERE KullaniciID = %s
                    """,
                    (
                        yeni_hash,
                        kullanici["kullaniciid"]
                    )
                )

    # Yalnızca uygulamada tanımlı roller kabul edilir.
    if kullanici["rol"] not in ROL_BAGLANTILARI:
        return None

    return {
        "id": kullanici["kullaniciid"],
        "ad": kullanici["adsoyad"],
        "rol": kullanici["rol"]
    }


# =====================================================
# 8. OTURUM VE YETKİ KONTROLÜ
# =====================================================

def giris_gerekli(
    izinli_roller=("Yonetici", "DepoPersoneli")
):
    """Kullanıcı oturumunu ve ekran erişim yetkisini kontrol eder."""

    kullanici = st.session_state.get("kullanici")

    if not kullanici or not kullanici.get("id"):
        st.warning("Lütfen önce giriş yapın.")

        st.page_link(
            "app.py",
            label="Giriş sayfasına git"
        )

        st.stop()

    try:
        sonuc = auth_rows(
            """
            SELECT
                KullaniciID,
                AdSoyad,
                Rol,
                Aktif
            FROM Kullanici
            WHERE KullaniciID = %s
            """,
            (kullanici["id"],)
        )

    except Exception as hata:
        st.error(
            f"Kullanıcı bilgileri doğrulanamadı: {hata}"
        )
        st.stop()

    if not sonuc or not sonuc[0]["aktif"]:
        st.session_state.pop("kullanici", None)

        st.error(
            "Hesabınız devre dışı bırakılmış veya bulunamıyor."
        )

        st.stop()

    guncel_kullanici = sonuc[0]

    # Session içindeki kullanıcı bilgilerini güncelle.
    kullanici = {
        "id": guncel_kullanici["kullaniciid"],
        "ad": guncel_kullanici["adsoyad"],
        "rol": guncel_kullanici["rol"]
    }

    st.session_state["kullanici"] = kullanici

    if kullanici["rol"] not in ROL_BAGLANTILARI:
        st.error("Tanımlanmamış kullanıcı rolü.")
        st.stop()

    if kullanici["rol"] not in izinli_roller:
        st.error("Bu ekrana erişim yetkiniz yok.")
        st.stop()

    # Ortak yan menüyü göster.
    sidebar_goster(kullanici)

    return kullanici


# =====================================================
# 9. VERİ YÜKLEME İÇİN ID BİLGİLERİ
# =====================================================

def ids_for_import(source_code, user_id=None):
    """
    Veri yükleme işlemi için depo, kullanıcı ve kaynak ID bilgilerini bulur.

    Bu fonksiyon mevcut depo seçme mantığını korur.
    Depo seçimi ayrı bir geliştirme adımıdır.
    """

    kullanici = st.session_state.get("kullanici") or {}

    if user_id is None:
        user_id = kullanici.get("id")

    if user_id is None:
        raise RuntimeError(
            "Yükleme için oturumdaki kullanıcı ID'si bulunamadı."
        )

    if kullanici.get("rol") != "Yonetici":
        raise PermissionError(
            "Veri yükleme işlemi için yönetici yetkisi gereklidir."
        )

    sonuc = rows(
        """
        SELECT
            (
                SELECT DepoID
                FROM Depo
                ORDER BY DepoID
                LIMIT 1
            ) AS depo_id,

            (
                SELECT KullaniciID
                FROM Kullanici
                WHERE KullaniciID = %s
                  AND Aktif = TRUE
            ) AS user_id,

            (
                SELECT KaynakSistemID
                FROM KaynakSistem
                WHERE SistemKodu = %s
                  AND Aktif = TRUE
            ) AS source_id
        """,
        (user_id, source_code)
    )

    if (
        not sonuc
        or not sonuc[0]["depo_id"]
        or not sonuc[0]["user_id"]
        or not sonuc[0]["source_id"]
    ):
        raise RuntimeError(
            "Depo, oturum kullanıcısı veya seçilen kaynak sistem bulunamadı. "
            "SQL başlangıç verilerini kontrol edin."
        )

    kayit = sonuc[0]

    return (
        kayit["depo_id"],
        kayit["user_id"],
        kayit["source_id"]
    )


# =====================================================
# 10. ORTAK TABLO OKUMA
# =====================================================

@st.cache_data(ttl=10)
def _tablo_onbellekli(sql, rol, kullanici_id):
    """Önbellek anahtarı: sql + rol + kullanıcı. rol ve kullanici_id
    kullanılmaz, yalnızca farklı kullanıcıların önbelleğini ayırır."""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            adlar = [d.name for d in cur.description]
            satirlar = [list(r.values()) for r in cur.fetchall()]

    return pd.DataFrame(satirlar, columns=adlar)


def tablo(sql):
    """Sorgu sonucunu DataFrame olarak döndürür (kullanıcıya özel önbellek)."""

    kullanici = st.session_state.get("kullanici") or {}

    return _tablo_onbellekli(
        sql,
        kullanici.get("rol"),
        kullanici.get("id"),
    )


# Sayfalardaki tablo.clear() çağrıları çalışmaya devam etsin.
tablo.clear = _tablo_onbellekli.clear