# Martaş İkmal KDS — Kurulum ve Çalıştırma (Windows)

VTYS A Şubesi · Grup 9 · Depo İçi Dinamik Min-Max İkmal Karar Destek Sistemi

## 1. Gereksinimler
- PostgreSQL 16 (servis çalışır durumda)
- Python 3.11 veya üstü

## 2. Python paketleri
`ikmal_app` klasöründe PowerShell açın:
```
python -m pip install -r requirements.txt
```

## 3. Ayar dosyası
`.streamlit\secrets.example.toml` dosyasını aynı klasöre `secrets.toml` adıyla kopyalayın.
Veritabanı rol şifreleri `sql\grp_A_9_PostgreSQL_Roller.sql` ile aynıdır; değiştirmeniz gerekmez.

## 4. Veritabanı
PowerShell'de sırayla (PostgreSQL farklı bir klasördeyse yolu ona göre düzeltin):
```
$env:Path += ";C:\Program Files\PostgreSQL\16\bin"
$env:PGCLIENTENCODING = "UTF8"
createdb -U postgres -E UTF8 -T template0 martas_ikmal
```
SQL dosyalarını **bu sırayla** çalıştırın:

| Sıra | Komut |
|---|---|
| 1 | `psql -U postgres -d martas_ikmal -P pager=off -f sql\grp_A_9_PostgreSQL_Tasarim.sql` |
| 2 | `psql -U postgres -d martas_ikmal -P pager=off -f sql\grp_A_9_PostgreSQL_Roller.sql` |
| 3 | `psql -U postgres -d martas_ikmal -P pager=off -f sql\Ikmalonerisiekle.sql` |
| 4 | `psql -U postgres -d martas_ikmal -P pager=off -f sql\Grp_A_9_PostgreSQL_Dogrulama.sql` |
| 5 | `psql -U postgres -d martas_ikmal -P pager=off -f sql\grp_A_9_PostgreSQL_Analitik.sql` |
| 6 | `psql -U postgres -d martas_ikmal -P pager=off -f sql\kullanici_ekle.sql` |

"NOTICE: ... does not exist, skipping" satırları normaldir.

## 5. Çalıştırma
```
python -m streamlit run app.py
```
Tarayıcıda `http://localhost:8501` açılır.

| Rol | E-posta | Şifre |
|---|---|---|
| Yönetici | admin@martas.com.tr | Admin123! |
| Depo Personeli | depo@martas.com.tr | Depo123! |

Sayfalar arasında soldaki menüyle gezin; tarayıcıyı yenilemek (F5) oturumu kapatır.

## 6. Demo verisi (`veri` klasörü)
**Önce satış tarihlerini kaydırın.** Satış hızı "bugün hariç son 30 gün" üzerinden hesaplanır;
dosyalardaki satışlar 15.10–13.11.2026 arasındadır. `veri` klasöründe:
```
python tarih_kaydir.py
```
Kaydırılmış 03 ve 13 dosyaları `demo_<tarih>` klasörüne yazılır; satış yüklemesinde bunları kullanın.

Yükleme sırası (Yönetici):

| Sıra | Ekran | Dosya | Kaynak / Tür |
|---|---|---|---|
| 1 | Veri Yükleme | 01_ERP_Urun.xlsx | ERP / Ürün |
| 2 | Veri Yükleme | 02_DEPO_STOK_Stok.xlsx | DEPO_STOK / Stok |
| 3 | Veri Yükleme | demo_<tarih>\03_ERP_Satis.xlsx | ERP / Satış |
| 4 | Parametre ve Kod Eşleme | 05_SLIMSTOCK_UrunKodEsleme.xlsx | Excel'den toplu yükle |
| 5 | Veri Yükleme | 04_SLIMSTOCK_Stok.xlsx | SLIMSTOCK / Stok |

Ardından İkmal Önerileri → "İkmal Önerilerini Üret" → onay → Depo Personeli ile transfer.
Kirli dosyalar (11–14) ayrı, boş bir veritabanında test edilmelidir (ayrıntı: `veri\README_ADIM3_FINAL.txt`).

## 7. Otomatik testler
`sql\grp_A_9_PostgreSQL_Test.sql` yalnızca **ayrı, boş** bir veritabanında, 4. adımdaki 6 dosyadan sonra çalıştırılır
(39 test). Aynı veritabanında ikinci kez çalıştırılırsa açılış hareketleri çoğalır ve T38 başarısız görünür.

## 8. Kullanıcı ekleme / şifre değiştirme
`make_user.py` içindeki listeyi düzenleyip `python make_user.py` çalıştırın; oluşan `kullanici_ekle.sql`'i veritabanına uygulayın.
