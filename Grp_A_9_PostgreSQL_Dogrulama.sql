/* =====================================================================
   Martaş Otomotiv – Depo İçi Dinamik Min-Max İkmal Karar Destek Sistemi
   EK-E: sp_ExcelVeriDogrula – Staging doğrulama ve ana tablolara aktarım
   (IKM-İG-2.3 .. 2.14, IKM-FOG-1.3)
   VTYS A Grubu – Grup 9          Platform: PostgreSQL 15+
   ---------------------------------------------------------------------
   Çalıştırma sırası: Tasarim.sql -> Roller.sql -> bu dosya
   Bu dosya tekrar çalıştırılabilir.
   Kullanım: Arayüz önce ImportBatch kaydı açar ve ham satırları ilgili
   Stg_* tablosuna yazar; sonra  CALL sp_ExcelVeriDogrula(<BatchID>);
   ===================================================================== */

DROP PROCEDURE IF EXISTS sp_ExcelVeriDogrula(INT);
DROP FUNCTION  IF EXISTS fn_GuvenliInt(TEXT), fn_GuvenliTarih(TEXT);

/* ---------------------------------------------------------------------
   Yardımcı: metni güvenle tamsayıya çevirir; sayı değilse NULL döner.
   "12", "-5", "12.0" kabul edilir; "12a", "1,5", boş değer NULL olur.
   --------------------------------------------------------------------- */
CREATE FUNCTION fn_GuvenliInt(p TEXT) RETURNS INT
LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE WHEN btrim(p) ~ '^-?[0-9]{1,9}(\.0+)?$'
                THEN split_part(btrim(p), '.', 1)::INT END
$$;

/* ---------------------------------------------------------------------
   Yardımcı: metni güvenle tarihe çevirir; geçersizse NULL döner.
   Kabul edilen biçimler: 2026-11-20, 2026-11-20 00:00:00, 20.11.2026, 20/11/2026
   --------------------------------------------------------------------- */
CREATE FUNCTION fn_GuvenliTarih(p TEXT) RETURNS DATE
LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE
    t TEXT := btrim(p);
    m TEXT[];
BEGIN
    IF t ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}' THEN
        RETURN make_date(substr(t,1,4)::INT, substr(t,6,2)::INT, substr(t,9,2)::INT);
    END IF;
    m := regexp_match(t, '^([0-9]{1,2})[./]([0-9]{1,2})[./]([0-9]{4})');
    IF m IS NOT NULL THEN
        RETURN make_date(m[3]::INT, m[2]::INT, m[1]::INT);
    END IF;
    RETURN NULL;
EXCEPTION WHEN OTHERS THEN
    RETURN NULL;   -- örn. 2026-02-30
END $$;

/* =====================================================================
   sp_ExcelVeriDogrula
   Tek bir yükleme partisini (BatchID) doğrular, geçerli satırları ana
   tablolara aktarır, hatalı satırları Gecerli = FALSE ve HataMesaji ile
   bırakır, ImportBatch özet sayılarını günceller.
   CALL tek işlemdir: herhangi bir hatada tüm değişiklikler geri alınır.
   ===================================================================== */
CREATE PROCEDURE sp_ExcelVeriDogrula(p_BatchID INT)
LANGUAGE plpgsql
SECURITY DEFINER SET search_path = public, pg_temp
AS $$
DECLARE
    v_b       ImportBatch%ROWTYPE;
    v_toplam  INT;
    v_gecerli INT;
BEGIN
    -- 1) Partiyi kilitle ve yükleyenin aktif Yönetici olduğunu doğrula
    SELECT * INTO v_b FROM ImportBatch WHERE BatchID = p_BatchID FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Yükleme partisi bulunamadı (BatchID = %).', p_BatchID;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM Kullanici
                   WHERE KullaniciID = v_b.YukleyenID AND Aktif AND Rol = 'Yonetici') THEN
        RAISE EXCEPTION 'Veri yükleme yalnızca Yönetici tarafından yapılabilir.'
            USING ERRCODE = 'insufficient_privilege';
    END IF;

    -- Denetim trigger'ları için uygulama kullanıcısı (yalnızca bu işlem süresince)
    PERFORM set_config('app.kullanici', 'KullaniciID=' || v_b.YukleyenID, true);

    /* ================================================================
       URUN
       ================================================================ */
    IF v_b.VeriTuru = 'URUN' THEN
        IF NOT EXISTS (SELECT 1 FROM Stg_Urun WHERE BatchID = p_BatchID) THEN
            RAISE EXCEPTION 'Bu partide staging satırı yok (BatchID = %).', p_BatchID;
        END IF;
        IF EXISTS (SELECT 1 FROM Stg_Urun WHERE BatchID = p_BatchID AND Gecerli IS NOT NULL) THEN
            RAISE EXCEPTION 'Bu yükleme partisi zaten işlendi (BatchID = %).', p_BatchID;
        END IF;

        UPDATE Stg_Urun SET Gecerli = TRUE, HataMesaji = NULL WHERE BatchID = p_BatchID;

        -- İG-2.4 zorunlu alanlar
        UPDATE Stg_Urun SET Gecerli = FALSE, HataMesaji = 'Zorunlu alan boş bırakılamaz'
         WHERE BatchID = p_BatchID AND Gecerli
           AND (NULLIF(btrim(UrunKodu), '') IS NULL OR NULLIF(btrim(UrunAdi), '') IS NULL);

        -- Alan uzunlukları (tablo sütun sınırları)
        UPDATE Stg_Urun SET Gecerli = FALSE, HataMesaji = 'Alan uzunluğu sınırı aşıldı'
         WHERE BatchID = p_BatchID AND Gecerli
           AND (char_length(btrim(UrunKodu)) > 50 OR char_length(btrim(UrunAdi)) > 200
                OR char_length(btrim(COALESCE(Birim, ''))) > 20);

        -- İG-2.10 dosya içi mükerrer ürün kodu: tüm satırlar geçersiz
        UPDATE Stg_Urun SET Gecerli = FALSE, HataMesaji = 'Dosya içinde mükerrer ürün kaydı'
         WHERE BatchID = p_BatchID AND Gecerli
           AND btrim(UrunKodu) IN (SELECT btrim(UrunKodu) FROM Stg_Urun
                                    WHERE BatchID = p_BatchID AND NULLIF(btrim(UrunKodu), '') IS NOT NULL
                                    GROUP BY btrim(UrunKodu) HAVING COUNT(*) > 1);

        -- İG-2.11 yeni ürün ekle / varsa ad ve birimi güncelle
        INSERT INTO Urun (UrunKodu, UrunAdi, Birim)
        SELECT btrim(UrunKodu), btrim(UrunAdi), COALESCE(NULLIF(btrim(Birim), ''), 'Adet')
          FROM Stg_Urun
         WHERE BatchID = p_BatchID AND Gecerli
        ON CONFLICT (UrunKodu) DO UPDATE
            SET UrunAdi = EXCLUDED.UrunAdi, Birim = EXCLUDED.Birim;

        SELECT COUNT(*), COUNT(*) FILTER (WHERE Gecerli)
          INTO v_toplam, v_gecerli FROM Stg_Urun WHERE BatchID = p_BatchID;

    /* ================================================================
       STOK
       ================================================================ */
    ELSIF v_b.VeriTuru = 'STOK' THEN
        IF NOT EXISTS (SELECT 1 FROM Stg_Stok WHERE BatchID = p_BatchID) THEN
            RAISE EXCEPTION 'Bu partide staging satırı yok (BatchID = %).', p_BatchID;
        END IF;
        IF EXISTS (SELECT 1 FROM Stg_Stok WHERE BatchID = p_BatchID AND Gecerli IS NOT NULL) THEN
            RAISE EXCEPTION 'Bu yükleme partisi zaten işlendi (BatchID = %).', p_BatchID;
        END IF;

        UPDATE Stg_Stok SET Gecerli = TRUE, HataMesaji = NULL WHERE BatchID = p_BatchID;

        -- İG-2.4 zorunlu alanlar
        UPDATE Stg_Stok SET Gecerli = FALSE, HataMesaji = 'Zorunlu alan boş bırakılamaz'
         WHERE BatchID = p_BatchID AND Gecerli
           AND (NULLIF(btrim(UrunKodu), '') IS NULL OR NULLIF(btrim(MezaninStok), '') IS NULL
                OR NULLIF(btrim(B2BStok), '') IS NULL);

        -- İG-2.5 sayısal olmayan değer
        UPDATE Stg_Stok SET Gecerli = FALSE, HataMesaji = 'Sayısal olmayan veri tipi'
         WHERE BatchID = p_BatchID AND Gecerli
           AND (fn_GuvenliInt(MezaninStok) IS NULL OR fn_GuvenliInt(B2BStok) IS NULL);

        -- İG-2.6 negatif stok
        UPDATE Stg_Stok SET Gecerli = FALSE, HataMesaji = 'Stok miktarı negatif olamaz'
         WHERE BatchID = p_BatchID AND Gecerli
           AND (fn_GuvenliInt(MezaninStok) < 0 OR fn_GuvenliInt(B2BStok) < 0);

        -- İG-2.9 ürün kodu: önce Urun.UrunKodu, sonra kaynak sistemin UrunKodEsleme kaydı
        UPDATE Stg_Stok SET Gecerli = FALSE, HataMesaji = 'Tanımsız ürün kodu'
         WHERE BatchID = p_BatchID AND Gecerli
           AND COALESCE(
                 (SELECT u.UrunID FROM Urun u WHERE u.UrunKodu = btrim(Stg_Stok.UrunKodu)),
                 (SELECT e.UrunID FROM UrunKodEsleme e
                   WHERE e.KaynakSistemID = v_b.KaynakSistemID
                     AND e.DisUrunKodu = btrim(Stg_Stok.UrunKodu))) IS NULL;

        -- İG-2.10 dosya içi mükerrer ürün kodu: tüm satırlar geçersiz
        UPDATE Stg_Stok SET Gecerli = FALSE, HataMesaji = 'Dosya içinde mükerrer ürün kaydı'
         WHERE BatchID = p_BatchID AND Gecerli
           AND btrim(UrunKodu) IN (SELECT btrim(UrunKodu) FROM Stg_Stok
                                    WHERE BatchID = p_BatchID AND NULLIF(btrim(UrunKodu), '') IS NOT NULL
                                    GROUP BY btrim(UrunKodu) HAVING COUNT(*) > 1);

        -- Geçerli satırlar + çözümlenmiş merkezi UrunID
        DROP TABLE IF EXISTS tmp_stok_gecerli;
        CREATE TEMP TABLE tmp_stok_gecerli ON COMMIT DROP AS
        SELECT s.StgID,
               COALESCE((SELECT u.UrunID FROM Urun u WHERE u.UrunKodu = btrim(s.UrunKodu)),
                        (SELECT e.UrunID FROM UrunKodEsleme e
                          WHERE e.KaynakSistemID = v_b.KaynakSistemID
                            AND e.DisUrunKodu = btrim(s.UrunKodu))) AS UrunID,
               fn_GuvenliInt(s.MezaninStok) AS yeniM,
               fn_GuvenliInt(s.B2BStok)     AS yeniB
          FROM Stg_Stok s
         WHERE s.BatchID = p_BatchID AND s.Gecerli;

        -- Farklı kodlar aynı merkezi ürüne çözülüyorsa (ör. Urun kodu + dış kod) da mükerrerdir
        WITH d AS (
            DELETE FROM tmp_stok_gecerli
             WHERE UrunID IN (SELECT UrunID FROM tmp_stok_gecerli GROUP BY UrunID HAVING COUNT(*) > 1)
            RETURNING StgID)
        UPDATE Stg_Stok g SET Gecerli = FALSE, HataMesaji = 'Dosya içinde mükerrer ürün kaydı'
          FROM d WHERE g.StgID = d.StgID;

        -- İG-2.12 her alan için ayrı hareket kaydı (artış: DIS_KAYNAK -> alan, azalış: alan -> DIS_KAYNAK)
        INSERT INTO StokHareketi (DepoID, UrunID, HareketTipi, KaynakAlan, HedefAlan,
                                  Miktar, ReferansBatchID, KullaniciID)
        SELECT v_b.DepoID, t.UrunID, 'ACILIS_GUNCELLEME',
               CASE WHEN f.yeni > f.eski THEN 'DIS_KAYNAK' ELSE f.alan END,
               CASE WHEN f.yeni > f.eski THEN f.alan ELSE 'DIS_KAYNAK' END,
               ABS(f.yeni - f.eski), p_BatchID, v_b.YukleyenID
          FROM tmp_stok_gecerli t
          LEFT JOIN Stok s ON s.DepoID = v_b.DepoID AND s.UrunID = t.UrunID
          CROSS JOIN LATERAL (VALUES ('MEZANIN', COALESCE(s.MezaninStok, 0), t.yeniM),
                                     ('B2B',     COALESCE(s.B2BStok, 0),     t.yeniB)) f(alan, eski, yeni)
         WHERE f.yeni <> f.eski;

        -- Stok güncelle (yoksa oluştur); değişmeyen satırlara dokunma -> trg_Stok_Denetim
        INSERT INTO Stok (DepoID, UrunID, MezaninStok, B2BStok)
        SELECT v_b.DepoID, UrunID, yeniM, yeniB FROM tmp_stok_gecerli
        ON CONFLICT (DepoID, UrunID) DO UPDATE
            SET MezaninStok = EXCLUDED.MezaninStok,
                B2BStok = EXCLUDED.B2BStok,
                GuncellemeTarihi = CURRENT_TIMESTAMP
          WHERE Stok.MezaninStok IS DISTINCT FROM EXCLUDED.MezaninStok
             OR Stok.B2BStok     IS DISTINCT FROM EXCLUDED.B2BStok;

        SELECT COUNT(*), COUNT(*) FILTER (WHERE Gecerli)
          INTO v_toplam, v_gecerli FROM Stg_Stok WHERE BatchID = p_BatchID;

    /* ================================================================
       SATIS
       ================================================================ */
    ELSE
        IF NOT EXISTS (SELECT 1 FROM Stg_Satis WHERE BatchID = p_BatchID) THEN
            RAISE EXCEPTION 'Bu partide staging satırı yok (BatchID = %).', p_BatchID;
        END IF;
        IF EXISTS (SELECT 1 FROM Stg_Satis WHERE BatchID = p_BatchID AND Gecerli IS NOT NULL) THEN
            RAISE EXCEPTION 'Bu yükleme partisi zaten işlendi (BatchID = %).', p_BatchID;
        END IF;

        UPDATE Stg_Satis SET Gecerli = TRUE, HataMesaji = NULL WHERE BatchID = p_BatchID;

        -- İG-2.4 zorunlu alanlar
        UPDATE Stg_Satis SET Gecerli = FALSE, HataMesaji = 'Zorunlu alan boş bırakılamaz'
         WHERE BatchID = p_BatchID AND Gecerli
           AND (NULLIF(btrim(UrunKodu), '') IS NULL OR NULLIF(btrim(SatisTarihi), '') IS NULL
                OR NULLIF(btrim(Miktar), '') IS NULL);

        -- İG-2.5 sayısal olmayan miktar
        UPDATE Stg_Satis SET Gecerli = FALSE, HataMesaji = 'Sayısal olmayan veri tipi'
         WHERE BatchID = p_BatchID AND Gecerli AND fn_GuvenliInt(Miktar) IS NULL;

        -- İG-2.7 miktar sıfır veya negatif
        UPDATE Stg_Satis SET Gecerli = FALSE, HataMesaji = 'Satış miktarı sıfırdan büyük olmalıdır'
         WHERE BatchID = p_BatchID AND Gecerli AND fn_GuvenliInt(Miktar) <= 0;

        -- İG-2.8 geçersiz veya gelecek tarih
        UPDATE Stg_Satis SET Gecerli = FALSE, HataMesaji = 'Geçersiz veya gelecek satış tarihi'
         WHERE BatchID = p_BatchID AND Gecerli
           AND (fn_GuvenliTarih(SatisTarihi) IS NULL OR fn_GuvenliTarih(SatisTarihi) > CURRENT_DATE);

        -- İG-2.9 tanımsız ürün kodu
        UPDATE Stg_Satis SET Gecerli = FALSE, HataMesaji = 'Tanımsız ürün kodu'
         WHERE BatchID = p_BatchID AND Gecerli
           AND COALESCE(
                 (SELECT u.UrunID FROM Urun u WHERE u.UrunKodu = btrim(Stg_Satis.UrunKodu)),
                 (SELECT e.UrunID FROM UrunKodEsleme e
                   WHERE e.KaynakSistemID = v_b.KaynakSistemID
                     AND e.DisUrunKodu = btrim(Stg_Satis.UrunKodu))) IS NULL;

        DROP TABLE IF EXISTS tmp_satis_gecerli;
        CREATE TEMP TABLE tmp_satis_gecerli ON COMMIT DROP AS
        SELECT s.StgID,
               COALESCE((SELECT u.UrunID FROM Urun u WHERE u.UrunKodu = btrim(s.UrunKodu)),
                        (SELECT e.UrunID FROM UrunKodEsleme e
                          WHERE e.KaynakSistemID = v_b.KaynakSistemID
                            AND e.DisUrunKodu = btrim(s.UrunKodu))) AS UrunID,
               fn_GuvenliTarih(s.SatisTarihi) AS Tarih,
               fn_GuvenliInt(s.Miktar)        AS Miktar
          FROM Stg_Satis s
         WHERE s.BatchID = p_BatchID AND s.Gecerli;

        -- Aynı ürün-gün daha önce yüklenmişse reddet (Satis değiştirilemez; UNIQUE korur)
        WITH d AS (
            DELETE FROM tmp_satis_gecerli t
             USING Satis s
             WHERE s.DepoID = v_b.DepoID AND s.UrunID = t.UrunID AND s.SatisTarihi = t.Tarih
            RETURNING t.StgID)
        UPDATE Stg_Satis g SET Gecerli = FALSE,
               HataMesaji = 'Bu ürün için bu tarihin satışı zaten yüklenmiş'
          FROM d WHERE g.StgID = d.StgID;

        -- İG-2.13 aynı dosyadaki aynı ürün-gün satırları toplanarak tek satır eklenir
        INSERT INTO Satis (DepoID, UrunID, SatisTarihi, Miktar, BatchID)
        SELECT v_b.DepoID, UrunID, Tarih, SUM(Miktar)::INT, p_BatchID
          FROM tmp_satis_gecerli
         GROUP BY UrunID, Tarih;

        SELECT COUNT(*), COUNT(*) FILTER (WHERE Gecerli)
          INTO v_toplam, v_gecerli FROM Stg_Satis WHERE BatchID = p_BatchID;
    END IF;

    -- İG-2.14 özet sayıları ImportBatch'e yaz
    UPDATE ImportBatch
       SET ToplamSatir = v_toplam, GecerliSatir = v_gecerli, HataliSatir = v_toplam - v_gecerli
     WHERE BatchID = p_BatchID;
END $$;

/* Yetki: yalnızca Yönetici çalıştırabilir */
REVOKE ALL ON PROCEDURE sp_ExcelVeriDogrula(INT) FROM PUBLIC;
REVOKE ALL ON FUNCTION fn_GuvenliInt(TEXT), fn_GuvenliTarih(TEXT) FROM PUBLIC;
GRANT EXECUTE ON PROCEDURE sp_ExcelVeriDogrula(INT) TO rol_yonetici;