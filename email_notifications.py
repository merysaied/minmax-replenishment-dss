
import os
import smtplib
import streamlit as st

from email.message import EmailMessage


# =========================================================
# E-posta ayarları
# =========================================================

def ayar_al(ad, varsayilan=None):
    deger = os.getenv(ad)

    if deger is not None:
        return deger

    try:
        return st.secrets.get(ad, varsayilan)
    except Exception:
        return varsayilan


# =========================================================
# Yönetici e-posta adresleri
# =========================================================

def yonetici_eposta_adresleri(conn):
    kayitlar = conn.execute("""
        SELECT Email AS email
        FROM Kullanici
        WHERE Rol = 'Yonetici'
          AND Aktif = TRUE
          AND Email IS NOT NULL
          AND TRIM(Email) <> ''
    """).fetchall()

    return [kayit["email"] for kayit in kayitlar]


# =========================================================
# Genel e-posta gönderme fonksiyonu
# =========================================================

def eposta_gonder(alicilar, konu, mesaj):
    if not alicilar:
        return False, "Aktif yönetici e-posta adresi bulunamadı."

    smtp_host = ayar_al("SMTP_HOST")
    smtp_port = int(ayar_al("SMTP_PORT", "587"))
    smtp_user = ayar_al("SMTP_USER")
    smtp_password = ayar_al("SMTP_PASSWORD")

    if not all([smtp_host, smtp_user, smtp_password]):
        return False, "E-posta ayarları eksik olduğu için bildirim gönderilmedi."

    mail = EmailMessage()
    mail["Subject"] = konu
    mail["From"] = smtp_user
    mail["To"] = ", ".join(alicilar)
    mail.set_content(mesaj)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(mail)

        return True, "E-posta başarıyla gönderildi."

    except smtplib.SMTPAuthenticationError as hata:
        print("SMTP giriş hatası:", hata)
        return False, "E-posta gönderilemedi: mail hesabının giriş bilgileri kabul edilmedi."
    except smtplib.SMTPServerDisconnected as hata:
        print("SMTP bağlantı hatası:", hata)
        return False, "E-posta gönderilemedi: mail sunucusu bağlantıyı kapattı (uygulama şifresini kontrol edin)."
    except Exception as hata:
        print("SMTP hatası:", hata)
        return False, "E-posta gönderilemedi: mail sunucusuna bağlanılamadı."


# =========================================================
# Stok alarmı e-posta bildirimi
# =========================================================

def alarm_bildir(conn, son_id):
    """son_id'den sonra oluşan açık alarmları yöneticilere gönderir."""

    alarmlar = conn.execute("""
        SELECT Mesaj AS mesaj
        FROM StokAlarm
        WHERE AlarmID > %s
          AND Kapandi = FALSE
        ORDER BY AlarmID
    """, (son_id,)).fetchall()

    if not alarmlar:
        return "Yeni alarm yok."

    _, sonuc = eposta_gonder(
        yonetici_eposta_adresleri(conn),
        f"Martaş İkmal KDS: {len(alarmlar)} yeni stok alarmı",
        "\n".join(a["mesaj"] for a in alarmlar),
    )

    return sonuc


# =========================================================
# ImportBatch hata e-posta bildirimi
# =========================================================

def importbatch_hata_bildir(
    conn,
    batch_id,
    hatali_satir_sayisi,
    hata_detaylari=None
):
    """ImportBatch işleminde hatalı satırlar varsa yöneticilere e-posta gönderir."""

    if hatali_satir_sayisi <= 0:
        return "Hatalı satır bulunmadığı için e-posta gönderilmedi."

    mesaj = (
        "Martaş İkmal KDS - Veri Yükleme Hata Bildirimi\n"
        "---------------------------------------------\n"
        f"ImportBatch ID: {batch_id}\n"
        f"Hatalı satır sayısı: {hatali_satir_sayisi}\n"
        "\n"
        "Veri yükleme işlemi hatalı satırlar içermektedir.\n"
    )

    if hata_detaylari:
        if isinstance(hata_detaylari, (list, tuple)):
            detaylar = "\n".join(
                str(detay) for detay in hata_detaylari
            )
        else:
            detaylar = str(hata_detaylari)

        mesaj += "\nHata detayları:\n" + detaylar

    _, sonuc = eposta_gonder(
        yonetici_eposta_adresleri(conn),
        f"Martaş İkmal KDS: ImportBatch #{batch_id} veri yükleme hatası",
        mesaj,
    )

    return sonuc
