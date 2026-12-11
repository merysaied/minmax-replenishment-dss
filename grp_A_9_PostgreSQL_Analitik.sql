/* =====================================================================
   Martaş Otomotiv – Depo İçi Dinamik Min-Max İkmal Karar Destek Sistemi
   EK-D: Analitik Sorgular (IKM-İG-7.5, 7.6, 7.7)
   VTYS A Grubu – Grup 9          Platform: PostgreSQL 15+
   ---------------------------------------------------------------------
   Çalıştırma sırası: Tasarim.sql -> Roller.sql -> bu dosya
   Bu dosya tekrar çalıştırılabilir (görünümler önce silinip yeniden kurulur).
   Sorgular görünüm (VIEW) olarak tanımlıdır; arayüz doğrudan SELECT ile okur.
   ===================================================================== */

DROP VIEW IF EXISTS vw_AciliyetSirasi, vw_StokMutabakat, vw_VeriAktarimHata,
                    vw_KronikAlarm, vw_EmirSureleri;

/* ---------------------------------------------------------------------
   IKM-İG-7.5  Mezanin stok yeterlilik günü ve aciliyet sırası
   YeterlilikGunu = MezaninStok / GunlukSatisHizi
   - NULLIF: GunlukSatisHizi = 0 iken sıfıra bölme hatası oluşmaz (sonuç NULL).
   - NULLS LAST: satışı olmayan ürünler listenin sonunda yer alır.
   Teknikler: CTE, NULLIF, pencere fonksiyonu (RANK)
   --------------------------------------------------------------------- */
CREATE VIEW vw_AciliyetSirasi AS
WITH hesap AS (
    SELECT d.UrunKodu, d.UrunAdi, d.MezaninStok, d.B2BStok, d.GunlukSatisHizi,
           d.EtkinMinGun, d.MinimumStok,
           ROUND(d.MezaninStok / NULLIF(d.GunlukSatisHizi, 0), 1) AS YeterlilikGunu
    FROM vw_StokDurumu d
)
SELECT RANK() OVER (ORDER BY h.YeterlilikGunu ASC NULLS LAST) AS AciliyetSirasi,
       h.UrunKodu, h.UrunAdi, h.MezaninStok, h.B2BStok, h.GunlukSatisHizi,
       h.YeterlilikGunu, h.EtkinMinGun,
       CASE WHEN h.YeterlilikGunu IS NULL            THEN 'Satış yok'
            WHEN h.YeterlilikGunu < h.EtkinMinGun    THEN 'Acil'
            ELSE 'Yeterli' END AS Aciliyet
FROM hesap h
ORDER BY h.YeterlilikGunu ASC NULLS LAST, h.UrunKodu;

/* ---------------------------------------------------------------------
   IKM-İG-7.6 (a)  Stok hareketi mutabakatı
   Hareket bakiyesi = alana giren miktarlar - alandan çıkan miktarlar.
   Stok tablosundaki güncel bakiye ile karşılaştırılır; fark 0 ise 'Uyumlu'.
   Teknikler: CTE, koşullu toplama (CASE), LEFT JOIN, COALESCE
   --------------------------------------------------------------------- */
CREATE VIEW vw_StokMutabakat AS
WITH hareket AS (
    SELECT DepoID, UrunID,
           SUM(CASE WHEN HedefAlan = 'MEZANIN' THEN Miktar
                    WHEN KaynakAlan = 'MEZANIN' THEN -Miktar ELSE 0 END)::INT AS MezaninHareketBakiye,
           SUM(CASE WHEN HedefAlan = 'B2B' THEN Miktar
                    WHEN KaynakAlan = 'B2B' THEN -Miktar ELSE 0 END)::INT     AS B2BHareketBakiye,
           COUNT(*) AS HareketSayisi
    FROM StokHareketi
    GROUP BY DepoID, UrunID
)
SELECT u.UrunKodu, u.UrunAdi,
       s.MezaninStok,
       COALESCE(h.MezaninHareketBakiye, 0)                      AS MezaninHareketBakiye,
       s.MezaninStok - COALESCE(h.MezaninHareketBakiye, 0)      AS MezaninFark,
       s.B2BStok,
       COALESCE(h.B2BHareketBakiye, 0)                          AS B2BHareketBakiye,
       s.B2BStok - COALESCE(h.B2BHareketBakiye, 0)              AS B2BFark,
       COALESCE(h.HareketSayisi, 0)                             AS HareketSayisi,
       CASE WHEN s.MezaninStok = COALESCE(h.MezaninHareketBakiye, 0)
             AND s.B2BStok     = COALESCE(h.B2BHareketBakiye, 0)
            THEN 'Uyumlu' ELSE 'Uyumsuz' END                    AS Durum
FROM Stok s
JOIN Urun u ON u.UrunID = s.UrunID
LEFT JOIN hareket h ON h.DepoID = s.DepoID AND h.UrunID = s.UrunID
ORDER BY ABS(s.MezaninStok - COALESCE(h.MezaninHareketBakiye, 0))
       + ABS(s.B2BStok     - COALESCE(h.B2BHareketBakiye, 0)) DESC, u.UrunKodu;

/* ---------------------------------------------------------------------
   IKM-İG-7.6 (b)  Kaynak sistem bazında veri aktarım hata oranı
   HataOrani      = hatalı satır / toplam satır (%)
   ToplamHatadaPay = kaynağın, tüm hatalar içindeki payı (%)
   Teknikler: LEFT JOIN, GROUP BY, toplama üzerinde pencere fonksiyonu
   --------------------------------------------------------------------- */
CREATE VIEW vw_VeriAktarimHata AS
SELECT k.SistemKodu, k.SistemAdi,
       COUNT(b.BatchID)                    AS DosyaSayisi,
       COALESCE(SUM(b.ToplamSatir), 0)     AS ToplamSatir,
       COALESCE(SUM(b.GecerliSatir), 0)    AS GecerliSatir,
       COALESCE(SUM(b.HataliSatir), 0)     AS HataliSatir,
       ROUND(100.0 * SUM(b.HataliSatir) / NULLIF(SUM(b.ToplamSatir), 0), 2)            AS HataOrani,
       ROUND(100.0 * SUM(b.HataliSatir) / NULLIF(SUM(SUM(b.HataliSatir)) OVER (), 0), 2) AS ToplamHatadaPay
FROM KaynakSistem k
LEFT JOIN ImportBatch b ON b.KaynakSistemID = k.KaynakSistemID
GROUP BY k.KaynakSistemID, k.SistemKodu, k.SistemAdi
ORDER BY HataOrani DESC NULLS LAST, k.SistemKodu;

/* ---------------------------------------------------------------------
   IKM-İG-7.7 (a)  En çok stok alarmı üreten ürünler (kronik B2B yetersizliği)
   Teknikler: GROUP BY, FILTER, RANK
   --------------------------------------------------------------------- */
CREATE VIEW vw_KronikAlarm AS
SELECT RANK() OVER (ORDER BY COUNT(a.AlarmID) DESC) AS Sira,
       u.UrunKodu, u.UrunAdi,
       COUNT(a.AlarmID)                                          AS AlarmSayisi,
       COUNT(*) FILTER (WHERE NOT a.Kapandi)                     AS AcikAlarm,
       COUNT(*) FILTER (WHERE a.AlarmTarihi >= CURRENT_DATE - 30) AS Son30Gun,
       MIN(a.AlarmTarihi) AS IlkAlarm,
       MAX(a.AlarmTarihi) AS SonAlarm
FROM StokAlarm a
JOIN Urun u ON u.UrunID = a.UrunID
GROUP BY u.UrunID, u.UrunKodu, u.UrunAdi
ORDER BY AlarmSayisi DESC, u.UrunKodu;

/* ---------------------------------------------------------------------
   IKM-İG-7.7 (b)  Tamamlanan emirlerin ortalama onay / transfer süreleri (dakika)
   Ürün bazında satırlar + en üstte genel ortalama (GROUPING SETS).
   OrtOnaySuresi     = OnayTarihi     - OlusturmaTarihi
   OrtTransferSuresi = TransferTarihi - OnayTarihi
   --------------------------------------------------------------------- */
CREATE VIEW vw_EmirSureleri AS
SELECT COALESCE(u.UrunKodu, 'GENEL')                       AS UrunKodu,
       COALESCE(u.UrunAdi, 'Tüm ürünler (genel ortalama)') AS UrunAdi,
       COUNT(*)                                            AS TamamlananEmir,
       ROUND((AVG(EXTRACT(EPOCH FROM (e.OnayTarihi - e.OlusturmaTarihi))) / 60)::NUMERIC, 1)     AS OrtOnaySuresiDk,
       ROUND((AVG(EXTRACT(EPOCH FROM (e.TransferTarihi - e.OnayTarihi))) / 60)::NUMERIC, 1)      AS OrtTransferSuresiDk,
       ROUND((AVG(EXTRACT(EPOCH FROM (e.TransferTarihi - e.OlusturmaTarihi))) / 60)::NUMERIC, 1) AS OrtToplamSureDk
FROM IkmalEmri e
JOIN Urun u ON u.UrunID = e.UrunID
WHERE e.Durum = 'Tamamlandi'
GROUP BY GROUPING SETS ((u.UrunKodu, u.UrunAdi), ())
ORDER BY (u.UrunKodu IS NULL) DESC, u.UrunKodu;

/* Yetki: yalnızca Yönetici okuyabilir */
GRANT SELECT ON vw_AciliyetSirasi, vw_StokMutabakat, vw_VeriAktarimHata,
                vw_KronikAlarm, vw_EmirSureleri TO rol_yonetici;