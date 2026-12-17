# P08 — Küçük İç Mekânda AP Yerleşimi (BTÜ Kablosuz Ağlar 2026–2027)

Bu çalışma alanı, **Kablosuz Ağlar Dönem Projesi — P08 ("AP odanın neresine konulmalı?")** için geliştirilen öğrenci kodu, kabul testleri, dondurulmuş çekirdek deney sonuçları, isteğe bağlı bonus uzantı sonuçları, analiz/grafik üretim betikleri ve final teknik raporunu içerir.

## Hızlı Özet

- **Proje Kimliği:** `P08` (Orta seviye, 30 zorunlu core koşu + 30 bonus uzantı koşusu)
- **Simülatör:** `ns-3.48` (resmî kaynak derlemesi, `--build-profile=optimized`)
- **Upstream Starter:** `https://github.com/ifs5/btu-wireless-calibrated-ns3` (commit `a4dd4e1`)
- **Ortak Kalibrasyon:** `class_calibration_v2.json` (`P0 = 2.000000`, `P1 = 0.489060`, `P2 = 0.321420`, `P3 = 1.650886`; SHA-256: `2ade82ba4d140b29420e40c0120e5c2147c1af02e9986d8db52227fdb86a0053`)
- **Bant Aktarım Politikası:** `transfer_24_to_5ghz_v2.json` (`PL(1m, 5 GHz) = 46.427183 dB` Friis; aynı `n` ders varsayımı)
- **RNG Politikası:** `seed = 20261005`, `run = 1, 2, 3, 4, 5`

## Dizin Yapısı

```text
P08-project/
├── README.md
├── AI_USAGE.md
├── upstream/starter-version.txt
├── code/
│   └── p08-spatial-wifi.cc
├── config/
│   ├── matrix.json
│   ├── class_calibration_v2.json
│   ├── transfer_24_to_5ghz_v2.json
│   └── APPROVED_CORE_CALIBRATION_v2.json
├── tests/
│   └── test_p08_acceptance.py
├── results/
│   ├── raw/
│   └── summary/
├── analysis/
│   ├── run_p08_spatial_and_bonus.py
│   ├── analyze_p08.py
│   └── build_pdf_report.py
├── figures/
└── report/
    ├── P08_Rapor.md
    └── P08_Rapor.pdf
```

## Yeniden Üretme (Reproducibility) Komutları

```bash
# 1. P0/P1 öğrenci pilotu (starter-repo kökünden)
python3 ../starter-repo/scripts/student_pilot.py \
  --ns3-root ../ns-3.48 --project P08

# 2. Resmî 30 çekirdek koşusu (değiştirilmemiş btu-calibrated-wifi.cc, SHA-256 manifestli)
python3 ../starter-repo/scripts/run_matrix.py \
  --ns3-root ../ns-3.48 \
  --matrix ../starter-repo/projects/P08/matrix.json \
  --calibration ../starter-repo/calibration/outputs/class_calibration_v2.json \
  --output results/raw/P08_raw.csv

# 3. Resmî doğrulama ve istatistik özeti
python3 ../starter-repo/scripts/validate_results.py results/raw/P08_raw.csv
python3 ../starter-repo/scripts/aggregate_results.py results/raw/P08_raw.csv \
  --output results/summary/P08_summary.csv

# 4. Öğrenci C++ katkısı: per-STA mekânsal telemetri (30 koşu) + bonus kümelenmiş desen (30 koşu)
python3 analysis/run_p08_spatial_and_bonus.py \
  --project-root . --ns3-root ../ns-3.48 --jobs 8

# 5. Otomatik kabul testleri (pozitif + sınır/olumsuz durumlar)
python3 tests/test_p08_acceptance.py --project-root . --ns3-root ../ns-3.48

# 6. İstatistiksel analiz ve tüm grafiklerin (fig1–fig6) yeniden üretimi
python3 analysis/analyze_p08.py --project-root . --olcumler-zip ../Ölçümler.zip

# 7. Teknik raporun Markdown -> PDF dönüşümü
python3 analysis/build_pdf_report.py report/P08_Rapor.md --pdf report/P08_Rapor.pdf
```
