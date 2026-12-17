# AI Kullanım Beyanı (`AI_USAGE.md`)

Bu beyan, BTÜ Kablosuz Ağlar (2026–2027) dersi [AI/LLM Kullanım Politikası](../starter-repo/docs/AI_POLICY.md) gereğince projeyi maddi biçimde etkileyen yapay zekâ destekli adımları, yapılan bağımsız doğrulamaları ve insan/mühendislik kararlarını şeffaf biçimde belgeler. Hiçbir ölçüm verisi, simülasyon çıktısı, grafik veya kaynak uydurulmamıştır; tüm sayısal bulgular yerel `ns-3.48` derlemesi üzerinden gerçek simülasyon çalıştırmalarıyla elde edilmiştir.

## Kayıt 1 — Şartname, Kalibrasyon v2 ve Upstream Starter İncelemesi

**Araç:** Antigravity (Gemini tabanlı kodlama/araştırma asistanı)  
**Tarih:** 2026-12-12  
**Amaç:** Proje şartnamesini (`Kablosuz_Aglar_Donem_Projesi_Sartnamesi_Aciklamali_v2.docx`), public starter reposunu (`ifs5/btu-wireless-calibrated-ns3`, commit `a4dd4e1`), `projects/P08/STUDENT_TASKS.md` görev sözleşmesini ve güncel `class_calibration_v2.json` kararını doğrulamak.  
**Etkilenen dosya / analiz:** `Ölçümler.zip` bağımsız OLS regresyon doğrulaması, `config/` dosyaları, `upstream/starter-version.txt`.  
**AI ne önerdi?** Çalışma dizinindeki taslak v1 kalibrasyon dosyasının güncel olmadığını tespit ederek eğitmenin public GitHub reposunu klonlamayı, 11 Aralık 2026 tarihli `class_calibration_v2.json` dosyasını ve SHA-256 kilidini (`APPROVED_CORE_CALIBRATION_v2.json`) kullanmayı önerdi.  
**Nasıl doğruladık?** `Ölçümler.zip` içindeki 5 CSV dosyası (125 gözlem) bağımsız bir Python betiğiyle yeniden fit edildi; beş grubun `n` ve `R²` değerleri ile Excel `QUARTILE.INC` yöntemiyle `P1 = 0.489060`, `P2 = 0.321420`, `P3 = 1.650886` değerlerinin `CLASSROOM_CALIBRATION_V2.md` ile 6 ondalık basamağa kadar eşleştiği doğrulandı.  
**İnsan tarafından yapılan değişiklik / karar:** Eski v1 taslağı kullanılmayarak resmî v2 kalibrasyon ve aktarım politikası seçildi; ns-3.48 ile gerçek deneylerin yürütülmesi ve PDF + Markdown rapor üretilmesi kararlaştırıldı.

## Kayıt 2 — P08 Öğrenci C++ Katkısı (`p08-spatial-wifi.cc`) ve Bonus Yoğunluk Deseni

**Araç:** Antigravity  
**Tarih:** 2026-12-12  
**Amaç:** `projects/P08/STUDENT_TASKS.md` kapsamında istenen STA ID–(x,y)–throughput/PDR mekânsal kayıt kodunu (`--perStaCsv`) ve isteğe bağlı +0…5 bonus uzantısı için ikinci istemci yoğunluk desenini (`--staPattern=clustered`) `btu-calibrated-wifi.cc` üzerine eklemek.  
**Etkilenen dosya / analiz:** `code/p08-spatial-wifi.cc`, `analysis/run_p08_spatial_and_bonus.py`.  
**AI ne önerdi?** Mevcut RNG akışlarını, topoloji koordinatlarını ve trafik uygulamasını değiştirmeden, `Simulator::Run()` sonrasında her STA'nın IPv4 adresi üzerinden `FlowMonitor` istatistikleri ve `MobilityModel` konumlarını eşleyen `--perStaCsv` çıktısı ile 20×12 m oda içinde doğu-yoğunluklu `clustered` desenini (12 yoğun + 4 seyrek STA) önerdi.  
**Nasıl doğruladık?** `ns-3.48` ile derleme (`./ns3 build scratch/p08-spatial-wifi`) hatasız tamamlandı. Değiştirilmemiş `btu-calibrated-wifi.cc` ile üretilen 30 çekirdek koşu (`results/raw/P08_raw.csv`) ile `p08-spatial-wifi.cc` (`--staPattern=grid`) çıktıları satır satır karşılaştırıldı ve tüm metriklerin `< 1e-6` tolerans içinde birebir aynı olduğu `tests/test_p08_acceptance.py` ile kanıtlandı.  
**İnsan tarafından yapılan değişiklik / karar:** Çekirdek 30 koşunun dondurulmuş matristen değiştirilmeden resmî `run_matrix.py` ile ayrı yürütülmesine, bonus kümelenmiş desen sonuçlarının ayrı CSV dosyalarında tutulmasına karar verildi.

## Kayıt 3 — Otomatik Kabul Testleri, İstatistik Analizi ve Grafik Üretimi

**Araç:** Antigravity  
**Tarih:** 2026-12-12  
**Amaç:** P08 kabul ölçütlerini doğrulayan pozitif ve sınır/olumsuz otomatik test paketi yazmak, `N=5` tekrar için ortalama/SD/%95 normal-yaklaşım GA hesaplamak ve mekânsal performans haritalarını (`fig1`–`fig6`) üretmek.  
**Etkilenen dosya / analiz:** `tests/test_p08_acceptance.py`, `analysis/analyze_p08.py`, `figures/*.png`.  
**AI ne önerdi?** Üç AP konumunun tekilliğini, 16 STA koordinatının değişmezliğini, kayıt sayısının `nSta=16` oluşunu ve per-STA toplamlarının aggregate KPI'larla tutarlılığını kontrol eden pozitif testler ile geçersiz CLI argümanları (`apPlacement`, `staPattern`, `nSta=0`) ve bozulmuş CSV durumlarını yakalayan 6 olumsuz/sınır testi; ayrıca `P0` ve `P1` arasında ortaya çıkan mesafe–gecikme gradyanı ve alınan güç (SIR) yayılımını gösteren grafik tasarımı önerdi.  
**Nasıl doğruladık?** `validate_results.py`, `aggregate_results.py` ve `test_p08_acceptance.py` gerçek ns-3.48 çıktıları üzerinde çalıştırılarak `PASS` alındı; `P08_analysis_digest.json` değerleri ham CSV verileriyle çapraz kontrol edildi; üretilen tüm PNG grafikleri görsel olarak incelendi.  
**İnsan tarafından yapılan değişiklik / karar:** `mean_delay_ms` üzerinde P0 vs P1 farkının (çarpışma/SIR hayatta kalma mekanizması) raporun ana teknik bulgularından biri olarak hem mekânsal haritalarda hem de mesafe–KPI grafiklerinde öne çıkarılması benimsendi.

## Kayıt 4 — Teknik Rapor Yazımı ve PDF Dönüştürme Altyapısı

**Araç:** Antigravity  
**Tarih:** 2026-12-12  
**Amaç:** Şartname Bölüm 10'daki 7 bölümlü, 6–8 sayfa hedefli teknik raporu (`report/P08_Rapor.md`) yazmak ve LibreOffice headless üzerinden baskı kalitesinde PDF (`report/P08_Rapor.pdf`) üretmek.  
**Etkilenen dosya / analiz:** `report/P08_Rapor.md`, `report/P08_Rapor.pdf`, `analysis/build_pdf_report.py`.  
**AI ne önerdi?** Şartnamedeki tüm zorunlu bölümleri (Problem ve Hipotez, Kalibrasyon v2 ve Ölçüm Kaynağı, Simülasyon Kurulumu, Grafikler/İstatistikler, Yorum ve Sınırlar, Sonuç, Kaynakça ve Reproducibility/AI) içeren Markdown raporu ile ODT/PDF dönüştürücü betiği önerdi.  
**Nasıl doğruladık?** Rapordaki her sayısal tablo ve metin içi metrik doğrudan `results/summary/P08_summary.csv` ve `P08_analysis_digest.json` çıktılarıyla birebir doğrulandı; üretilen PDF'in tüm sayfaları `pdftoppm` ile PNG'ye çevrilerek sayfa sayısı (6–8 sayfa hedefi), Türkçe karakterler, tablo yerleşimi ve grafik okunabilirliği görsel olarak denetlendi.  
**İnsan tarafından yapılan değişiklik / karar:** Öğrenci ad-soyad/numara alanları şeffaf yer tutucu olarak bırakıldı; gerçek BTÜ kat planı olmadığı ve `class_calibration_v2`'nin ders amaçlı karma-bant varsayımı olduğu açık sınırlılık olarak vurgulandı.
