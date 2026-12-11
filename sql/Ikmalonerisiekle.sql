CREATE OR REPLACE PROCEDURE sp_IkmalOnerisiUret()
LANGUAGE plpgsql
AS $$
BEGIN

    /*
       IKM-FOG-1.2:
       Aktif ürünlerin tümü tek seferde, Set-Based SQL ile değerlendirilir.
       Satır satır FOR/LOOP veya Cursor kullanılmaz.
    */

    /* 1. B2B stoğu ihtiyacı karşılamayan ürünler için toplu alarm oluştur */
    WITH adaylar AS (
        SELECT
            DepoID,
            UrunID,
            UrunKodu,
            UrunAdi,
            MezaninStok,
            B2BStok,
            GunlukSatisHizi,
            MinimumStok,
            HedefStok,
            (HedefStok - MezaninStok)::INT AS IhtiyacMiktari
        FROM vw_StokDurumu
        WHERE MezaninStok < MinimumStok
          AND GunlukSatisHizi > 0
    ),
    alarm_adaylari AS (
        SELECT
            DepoID,
            UrunID,
            CASE
                WHEN B2BStok = 0 THEN
                    format(
                        'KRİTİK: %s (%s) ürünü için B2B stoğu sıfırdır. İhtiyaç miktarı: %s.',
                        UrunAdi,
                        UrunKodu,
                        IhtiyacMiktari
                    )
                ELSE
                    format(
                        'UYARI: %s (%s) ürünü için B2B stoğu yetersizdir. İhtiyaç: %s, mevcut B2B: %s, önerilen ikmal: %s.',
                        UrunAdi,
                        UrunKodu,
                        IhtiyacMiktari,
                        B2BStok,
                        LEAST(IhtiyacMiktari, B2BStok)
                    )
            END AS Mesaj
        FROM adaylar
        WHERE B2BStok < IhtiyacMiktari
    )
    INSERT INTO StokAlarm (
        DepoID,
        UrunID,
        Mesaj
    )
    SELECT
        DepoID,
        UrunID,
        Mesaj
    FROM alarm_adaylari
    ON CONFLICT (DepoID, UrunID)
        WHERE Kapandi = FALSE
    DO NOTHING;


    /* 2. B2B stoğu bulunan ürünler için toplu ikmal emri oluştur */
    WITH adaylar AS (
        SELECT
            DepoID,
            UrunID,
            MezaninStok,
            B2BStok,
            GunlukSatisHizi,
            HedefStok,
            (HedefStok - MezaninStok)::INT AS IhtiyacMiktari
        FROM vw_StokDurumu
        WHERE MezaninStok < MinimumStok
          AND GunlukSatisHizi > 0
          AND B2BStok > 0
    )
    INSERT INTO IkmalEmri (
        DepoID,
        UrunID,
        Durum,
        IhtiyacMiktari,
        OnerilenMiktar,
        MezaninStok,
        B2BStok,
        SatisHizi
    )
    SELECT
        DepoID,
        UrunID,
        'Bekliyor',
        IhtiyacMiktari,
        LEAST(IhtiyacMiktari, B2BStok),
        MezaninStok,
        B2BStok,
        GunlukSatisHizi
    FROM adaylar
    ON CONFLICT (DepoID, UrunID)
        WHERE Durum IN ('Bekliyor', 'Onaylandi')
    DO NOTHING;

END;
$$;


/* Prosedürün güvenli çalıştırılması ve yönetici yetkisi */
ALTER PROCEDURE sp_IkmalOnerisiUret()
    SECURITY DEFINER
    SET search_path = public, pg_temp;

REVOKE ALL ON PROCEDURE sp_IkmalOnerisiUret() FROM PUBLIC;

GRANT EXECUTE
ON PROCEDURE sp_IkmalOnerisiUret()
TO rol_yonetici;
