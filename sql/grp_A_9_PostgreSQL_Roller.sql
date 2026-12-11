/* =====================================================================
   Martaş Otomotiv – Depo İçi Dinamik Min-Max İkmal Karar Destek Sistemi
   EK-C: Veritabanı Rolleri ve Yetkilendirme (IKM-FOG-4.1)
   VTYS A Grubu – Grup 9
   Platform: PostgreSQL 15+

   Çalıştırma sırası (önemli):
     1) grp_A_9_PostgreSQL_Tasarim.sql
     2) grp_A_9_PostgreSQL_Roller.sql (bu dosya)
     3) Ikmalonerisiekle.sql (sp_IkmalOnerisiUret ve yetkisi)
     4) grp_A_9_PostgreSQL_Roller_Test.sql (isteğe bağlı)

   Not:
     Tasarim.sql prosedürleri silip yeniden oluşturduğu için
     yetkiler kaybolur. Tasarim.sql her çalıştırıldığında bu dosya
     ve Ikmalonerisiekle.sql de yeniden çalıştırılmalıdır.

   Bu dosya tekrar çalıştırılabilir.
   ===================================================================== */


/* ================================================================
   1. ROLLERİN OLUŞTURULMASI
   ================================================================ */

DO $$
BEGIN
    -- Yönetici rolü
    IF NOT EXISTS (
        SELECT 1 FROM pg_roles
        WHERE rolname = 'rol_yonetici'
    ) THEN
        CREATE ROLE rol_yonetici
            LOGIN
            PASSWORD 'Yonetici123';
    END IF;

    -- Depo personeli rolü
    IF NOT EXISTS (
        SELECT 1 FROM pg_roles
        WHERE rolname = 'rol_depo_personeli'
    ) THEN
        CREATE ROLE rol_depo_personeli
            LOGIN
            PASSWORD 'Personel123';
    END IF;

    -- Yalnızca kullanıcı doğrulama işlemleri için kullanılacak hesap
    IF NOT EXISTS (
        SELECT 1 FROM pg_roles
        WHERE rolname = 'ikmal_auth'
    ) THEN
        CREATE ROLE ikmal_auth
            LOGIN
            PASSWORD 'Auth123_Degistir';
    END IF;
END $$;


-- Gerçek kullanımda tüm örnek şifreler değiştirilmelidir.
-- ALTER ROLE rol_yonetici PASSWORD 'Yeni_Yonetici_Sifresi';
-- ALTER ROLE rol_depo_personeli PASSWORD 'Yeni_Personel_Sifresi';
-- ALTER ROLE ikmal_auth PASSWORD 'Yeni_Auth_Sifresi';


/* ================================================================
   2. VARSAYILAN YETKİLERİN KALDIRILMASI
   En az yetki ilkesi (Principle of Least Privilege)
   ================================================================ */

REVOKE ALL ON ALL TABLES
IN SCHEMA public
FROM PUBLIC;

REVOKE ALL ON ALL ROUTINES
IN SCHEMA public
FROM PUBLIC;

REVOKE ALL ON ALL SEQUENCES
IN SCHEMA public
FROM PUBLIC;


-- Şema erişimi
GRANT USAGE ON SCHEMA public
TO rol_yonetici, rol_depo_personeli, ikmal_auth;


/* ================================================================
   3. AUTHENTICATION HESABI (ikmal_auth)
   Yalnızca giriş ve kullanıcı doğrulama işlemleri
   ================================================================ */

-- Önceden verilmiş tablo düzeyindeki yetkileri kaldır.
REVOKE ALL ON TABLE Kullanici
FROM ikmal_auth;

-- Giriş işlemi için gerekli sütunları okuyabilir.
GRANT SELECT (
    KullaniciID,
    AdSoyad,
    Email,
    Rol,
    SifreHash,
    Aktif
)
ON Kullanici
TO ikmal_auth;

-- Eski SHA-256 parolalarını PBKDF2'ye dönüştürmek için
-- yalnızca SifreHash sütununu güncelleyebilir.
GRANT UPDATE (SifreHash)
ON Kullanici
TO ikmal_auth;


/* ================================================================
   4. YÖNETİCİ ROLÜ (rol_yonetici)
   ================================================================ */

-- 4.1 Okuma: tablolar ve görünümler

GRANT SELECT ON
    Depo,
    KaynakSistem,
    Urun,
    UrunKodEsleme,
    Parametre,
    Stok,
    ImportBatch,
    Satis,
    IkmalEmri,
    StokHareketi,
    StokAlarm,
    DenetimLog,
    Stg_Urun,
    Stg_Stok,
    Stg_Satis,
    vw_GunlukSatisHizi,
    vw_AylikSatisHizi,
    vw_StokDurumu
TO rol_yonetici;


-- Kullanici tablosunda SifreHash hariç okuma yetkisi

GRANT SELECT (
    KullaniciID,
    AdSoyad,
    Email,
    Rol,
    Aktif
)
ON Kullanici
TO rol_yonetici;


-- 4.2 Yazma: yalnızca görev alanına giren tablolar

GRANT INSERT, UPDATE
ON Parametre, UrunKodEsleme
TO rol_yonetici;

/* Ürüne özel parametreyi silme ("Sil" butonu) */
GRANT DELETE
ON Parametre
TO rol_yonetici;

GRANT INSERT
ON ImportBatch, Stg_Urun, Stg_Stok, Stg_Satis
TO rol_yonetici;

GRANT UPDATE
ON ImportBatch
TO rol_yonetici;


-- 4.3 Emir onay / red işlemi

GRANT EXECUTE
ON PROCEDURE sp_EmirKararVer(INT, INT, BOOLEAN)
TO rol_yonetici;


/* Alarm kapatma: yalnızca Kapandi sütunu güncellenebilir */
GRANT UPDATE (Kapandi)
ON StokAlarm
TO rol_yonetici;


/* ================================================================
   5. DEPO PERSONELİ ROLÜ (rol_depo_personeli)
   ================================================================ */

-- 5.1 Okuma: yalnızca transfer için gerekenler

GRANT SELECT
ON vw_StokDurumu, IkmalEmri, Urun
TO rol_depo_personeli;


-- 5.2 Transfer işlemi

/* Transfer ekranı onaylayan kişinin adını gösterir:
   yalnızca bu iki sütun okunabilir (şifre özeti okunamaz). */
GRANT SELECT (KullaniciID, AdSoyad)
ON Kullanici
TO rol_depo_personeli;

GRANT EXECUTE
ON PROCEDURE sp_TransferYap(INT, INT)
TO rol_depo_personeli;


/* ================================================================
   6. PROSEDÜRLERİN GÜVENLİ ÇALIŞTIRILMASI
   SECURITY DEFINER

   Depo personeli Stok tablosunu doğrudan güncelleyemez.
   Yalnızca kontrollü sp_TransferYap prosedürü üzerinden
   transfer işlemi gerçekleştirebilir.

   Prosedürler rol kontrolünü Kullanici tablosundan yapar.
   search_path sabitlenir.
   ================================================================ */

ALTER PROCEDURE sp_TransferYap(INT, INT)
    SECURITY DEFINER
    SET search_path = public, pg_temp;

ALTER PROCEDURE sp_EmirKararVer(INT, INT, BOOLEAN)
    SECURITY DEFINER
    SET search_path = public, pg_temp;


/* ================================================================
   7. YETKİLENDİRME KONTROLÜ
   ================================================================ */

-- Roller mevcut mu?
SELECT
    rolname,
    rolcanlogin
FROM pg_roles
WHERE rolname IN (
    'rol_yonetici',
    'rol_depo_personeli',
    'ikmal_auth'
)
ORDER BY rolname;


-- ikmal_auth sütun yetkileri
SELECT
    grantee,
    table_name,
    column_name,
    privilege_type
FROM information_schema.column_privileges
WHERE table_schema = 'public'
  AND table_name = 'kullanici'
  AND grantee = 'ikmal_auth'
ORDER BY column_name, privilege_type;


-- Yönetici ve depo personeli rol yetkileri
SELECT
    grantee,
    table_name,
    privilege_type
FROM information_schema.table_privileges
WHERE table_schema = 'public'
  AND grantee IN (
      'rol_yonetici',
      'rol_depo_personeli'
  )
ORDER BY grantee, table_name, privilege_type;


/* =====================================================================
   DOSYA SONU
   ===================================================================== */