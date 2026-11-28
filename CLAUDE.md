# Proje: Veri Bağı Katmanı Simülatörü
Veri iletişimi dersi projesi. Python + Streamlit. Teslim süresi 20 gün.

## Amaç
Kullanıcının girdiği mesajı bitlere çevirip gürültülü bir kanaldan geçiren,
hata kontrolü (Parity, CRC) yapan ve ARQ protokolleriyle
(Stop-and-Wait, Go-Back-N) iletimi simüle eden bir uygulama.

## Kurallar
- Ben bu konuları yeni öğreniyorum. Her kodu yazdıktan sonra ne yaptığını
  Türkçe ve basitçe, örnekle açıkla.
- Kod sade ve okunabilir olsun. İleri seviye Python hileleri kullanma.
- Her fonksiyona Türkçe yorum satırı ekle.
- Her modül için pytest ile basit testler yaz.
- Bir seferde sadece istediğim kısmı yap, sonraki adımlara geçme.
- Grafiklerde Plotly kullan.

## Modüller
encoding.py      -> metin <-> bit dönüşümü
channel.py       -> gürültülü kanal
error_control.py -> parity ve CRC
arq.py           -> Stop-and-Wait ve Go-Back-N
app.py           -> Streamlit arayüzü
tests/           -> testler

## Yol haritası ve kurulum
Ayrıntılar için README.md dosyasına bak.

## Durum
- [x] Kurulum (.venv, requirements.txt, .gitignore)
- [x] encoding.py: text_to_bits, byte_to_int, bits_to_text + testler
- [x] channel.py: transmit(bits, error_rate, seed), find_error_positions + testler
- [x] error_control.py: compute_parity_bit/add_parity/check_parity ("even"/"odd"),
      crc_remainder/add_crc/check_crc (CRC8_POLY varsayılan, CRC3_POLY elle örnek) + testler
- [x] arq.py: yardımcılar (split_into_frames, protect_frame, is_frame_valid,
      strip_check_bits, transmission_seed) + stop_and_wait + testler
- [x] arq.py: go_back_n (tur tabanlı; log'da ACK/NAK/DISCARD, sonuçta "rounds") + testler
- [x] app.py: hesap fonksiyonları (run_simulation, received_text, compute_efficiency,
      count_results_per_frame, build_frame_chart) + main() arayüzü + testler (AppTest dahil)
- [x] Entegrasyon: uçtan uca deneme; parity'nin kaçırdığı hatalar artık arayüzde
      "BOZUK" uyarısıyla gösteriliyor + test; README'ye çalıştırma/kullanım eklendi
- [x] Zaman modeli: send_time_ms (bit/bit_rate + 2*propagation_delay); SAW her
      gönderimde, GBN tur başına bekler; sonuçlarda total_time, total_bits_sent.
      app.py: compute_efficiency kaldırıldı -> count_correct_bits, compute_metrics
      (throughput, channel_efficiency), compare_protocols, throughput_sweep + grafikler
- [ ] Teslim: ekran görüntüleri, rapor, sunum (sıradaki adım)
- Not: .venv OneDrive içinde; yeniden başlatmadan sonra ilk import (pandas/streamlit)
  birkaç dakika sürebilir, sonrakiler hızlı.
- GitHub: https://github.com/ahmetzeyteroglu/datalink-simulator (main dalı)

## Çalışma şekli
- Bitler 0/1 tamsayı listesi olarak tutulur (ör. [0, 1, 0, 0, 0, 0, 0, 1]).
- Kod adları (fonksiyon, değişken, test adları) İngilizce; yorumlar ve
  kullanıcıya görünen mesajlar (hata mesajları, arayüz metinleri) Türkçe.
- Her modülde kilit kısmı (2-10 satır) TODO(human) olarak ben yazıyorum;
  sen iskeleti hazırlayıp, kodumu kontrol edip açıklıyorsun.
- Testleri benim kodum bittikten sonra yaz, önce değil.
- Testler: `.venv\Scripts\python.exe -m pytest -v`
