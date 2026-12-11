import hashlib
import secrets

ITER = 600000


def hashle(sifre):
    salt = secrets.token_hex(16)
    ozet = hashlib.pbkdf2_hmac(
        "sha256", sifre.encode("utf-8"), salt.encode("utf-8"), ITER
    ).hex()
    return f"pbkdf2_sha256${ITER}${salt}${ozet}"


kullanicilar = [
    ("Yonetici Kullanici", "admin@martas.com.tr", "Admin123!", "Yonetici"),
    ("Depo Personeli", "depo@martas.com.tr", "Depo123!", "DepoPersoneli"),
]

satirlar = []
for ad, email, sifre, rol in kullanicilar:
    satirlar.append(
        "INSERT INTO Kullanici (AdSoyad, Email, SifreHash, Rol) "
        f"VALUES ('{ad}', '{email}', '{hashle(sifre)}', '{rol}');"
    )

with open("kullanici_ekle.sql", "w", encoding="utf-8") as f:
    f.write("\n".join(satirlar) + "\n")

print("kullanici_ekle.sql olusturuldu")