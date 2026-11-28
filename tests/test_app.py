# app.py modülünün testleri.
# Hesap fonksiyonları doğrudan, arayüz ise Streamlit'in AppTest aracıyla
# (tarayıcı açmadan) test edilir.
import pytest
from streamlit.testing.v1 import AppTest

from encoding import text_to_bits

# AppTest yolu bu test dosyasına göre çözer; app.py bir üst klasörde.
APP_PATH = "../app.py"
from app import (
    run_simulation,
    received_text,
    count_correct_bits,
    compute_metrics,
    compare_protocols,
    throughput_sweep,
    count_results_per_frame,
    build_frame_chart,
    build_comparison_chart,
    build_sweep_chart,
)


# ---------------------------------------------------------------------------
# HESAP FONKSİYONLARI
# ---------------------------------------------------------------------------

# Protokol adına göre doğru fonksiyon çağrılmalı: yalnızca Go-Back-N "rounds" döndürür.
def test_run_simulation_selects_protocol():
    bits = text_to_bits("Hi")
    saw = run_simulation(bits, "Stop-and-Wait", "crc", 0.0, 8, 4, 10, 1)
    gbn = run_simulation(bits, "Go-Back-N", "crc", 0.0, 8, 4, 10, 1)

    assert "rounds" not in saw
    assert "rounds" in gbn
    assert saw["received_bits"] == bits
    assert gbn["received_bits"] == bits


# Tanımsız protokol hata vermeli.
def test_run_simulation_unknown_protocol():
    with pytest.raises(ValueError):
        run_simulation([1, 0], "Selective Repeat", "crc", 0.0, 8, 4, 10, 1)


# Tam baytlar metne çevrilmeli.
def test_received_text_full_bytes():
    assert received_text(text_to_bits("Hi")) == "Hi"


# Yarım kalan son bayt atılmalı: "A" + 2 fazla bit -> "A".
def test_received_text_drops_partial_byte():
    assert received_text([0, 1, 0, 0, 0, 0, 0, 1, 1, 0]) == "A"


# Hiç bit gelmediyse boş metin döner.
def test_received_text_empty():
    assert received_text([]) == ""


# Fonksiyonun yorumundaki örnek: ilk çerçeve doğru, ikincisinde 1 bit bozuk.
def test_count_correct_bits_example():
    sent = [1, 0, 1, 1, 0, 0, 1, 0]
    received = [1, 0, 1, 1, 0, 1, 1, 0]
    assert count_correct_bits(sent, received, 4) == 4


# Gelmeyen çerçeveler sayılmaz; hepsi doğruysa tüm bitler sayılır.
def test_count_correct_bits_partial_and_full():
    sent = [1, 0, 1, 1, 0, 0, 1, 0]
    assert count_correct_bits(sent, [1, 0, 1, 1], 4) == 4
    assert count_correct_bits(sent, sent, 4) == 8
    assert count_correct_bits(sent, [], 4) == 0


# Fonksiyonun yorumundaki örnek: 16 bit doğru, 32 bit gönderildi, 200 ms.
def test_compute_metrics_example():
    sent = text_to_bits("Hi")
    result = {"received_bits": sent, "total_time": 200.0, "total_bits_sent": 32}
    metrics = compute_metrics(sent, result, 8)

    assert metrics["correct_bits"] == 16
    assert metrics["throughput"] == 80.0
    assert metrics["channel_efficiency"] == 0.5


# Hiç gönderim yoksa sıfıra bölme hatası olmamalı.
def test_compute_metrics_zero_time():
    result = {"received_bits": [], "total_time": 0.0, "total_bits_sent": 0}
    metrics = compute_metrics([], result, 8)
    assert metrics["throughput"] == 0.0
    assert metrics["channel_efficiency"] == 0.0


# CRC-8 ile 8 bitlik çerçevede, hatasız kanalda bile kanalın yarısı kontrol bitine gider.
def test_channel_efficiency_counts_check_bits():
    bits = text_to_bits("Hi")
    crc = run_simulation(bits, "Stop-and-Wait", "crc", 0.0, 8, 4, 10, 1)
    parity = run_simulation(bits, "Stop-and-Wait", "parity", 0.0, 8, 4, 10, 1)

    assert compute_metrics(bits, crc, 8)["channel_efficiency"] == 0.5        # 8 / 16
    assert compute_metrics(bits, parity, 8)["channel_efficiency"] == 8 / 9   # 8 / 9


# Bozuk teslim edilen çerçeve "doğru bit" sayılmamalı.
# (Go-Back-N + parity + %2 hata + seed 1 -> bir çerçeve fark edilmeden bozuk gelir.)
def test_metrics_ignore_corrupted_delivery():
    bits = text_to_bits("Merhaba")
    result = run_simulation(bits, "Go-Back-N", "parity", 0.02, 8, 4, 10, 1)

    assert result["success"] is True
    assert result["received_bits"] != bits
    assert compute_metrics(bits, result, 8)["correct_bits"] < len(bits)


# Gecikme varken Go-Back-N daha kısa sürede bitirmeli ve throughput'u daha yüksek olmalı.
def test_compare_protocols_go_back_n_faster_with_delay():
    bits = text_to_bits("Merhaba")
    comparison = compare_protocols(bits, "crc", 0.0, 8, 4, 10, 1, 1000, 50)

    assert comparison["Go-Back-N"]["total_time"] < comparison["Stop-and-Wait"]["total_time"]
    assert comparison["Go-Back-N"]["throughput"] > comparison["Stop-and-Wait"]["throughput"]


# Ortalama eğrisi: her protokol için hata oranı kadar değer olmalı;
# hatasız kanalda throughput, hata oranı yüksekken olandan büyük olmalı.
def test_throughput_sweep_shape():
    bits = text_to_bits("Hi")
    error_rates = [0.0, 0.05, 0.1]
    sweep = throughput_sweep(bits, "crc", 8, 4, 10, 1000, 50, error_rates, runs=5)

    for protocol in ["Stop-and-Wait", "Go-Back-N"]:
        assert len(sweep[protocol]) == 3
        assert sweep[protocol][0] > sweep[protocol][2]


# Fonksiyonun yorumundaki örnek.
def test_count_results_per_frame_example():
    log = [
        {"frame": 0, "result": "NAK"},
        {"frame": 0, "result": "ACK"},
        {"frame": 1, "result": "ACK"},
    ]
    assert count_results_per_frame(log, 2) == {
        "ACK": [1, 1],
        "NAK": [1, 0],
        "DISCARD": [0, 0],
    }


# Boş log'da bütün sayaçlar 0 kalmalı.
def test_count_results_per_frame_empty_log():
    assert count_results_per_frame([], 3) == {
        "ACK": [0, 0, 0],
        "NAK": [0, 0, 0],
        "DISCARD": [0, 0, 0],
    }


# Gerçek bir simülasyonda tüm sayaçların toplamı toplam gönderim sayısına eşit olmalı.
def test_count_results_matches_total_transmissions():
    bits = text_to_bits("Merhaba")
    result = run_simulation(bits, "Go-Back-N", "crc", 0.05, 8, 4, 10, 1)
    counts = count_results_per_frame(result["log"], 7)

    total = 0
    for result_name in counts:
        total += sum(counts[result_name])
    assert total == result["total_transmissions"]


# Grafikte 3 parça (ACK, NAK, DISCARD) olmalı ve yığılmış çizilmeli.
def test_build_frame_chart():
    counts = {"ACK": [1, 1], "NAK": [1, 0], "DISCARD": [0, 0]}
    figure = build_frame_chart(counts, 2)

    assert len(figure.data) == 3
    assert figure.layout.barmode == "stack"
    assert list(figure.data[0].y) == [1, 1]     # ilk parça ACK
    assert list(figure.data[1].y) == [1, 0]     # ikinci parça NAK


# Karşılaştırma grafiğinde her protokol için bir çubuk olmalı.
def test_build_comparison_chart():
    comparison = {
        "Stop-and-Wait": {"total_time": 500.0},
        "Go-Back-N": {"total_time": 200.0},
    }
    figure = build_comparison_chart(comparison, "total_time", "Süre", "ms")

    assert len(figure.data) == 2
    assert list(figure.data[0].y) == [500.0]
    assert list(figure.data[1].y) == [200.0]


# Eğri grafiğinde x ekseni yüzde olarak çizilmeli.
def test_build_sweep_chart():
    sweep = {"Stop-and-Wait": [100, 50], "Go-Back-N": [200, 80]}
    figure = build_sweep_chart([0.0, 0.05], sweep)

    assert len(figure.data) == 2
    assert list(figure.data[0].x) == [0.0, 5.0]
    assert list(figure.data[1].y) == [200, 80]


# ---------------------------------------------------------------------------
# ARAYÜZ (duman testi: sayfa hatasız açılıyor mu?)
# ---------------------------------------------------------------------------

# Varsayılan ayarlarla sayfa hatasız çizilmeli ve mesaj teslim edilmeli.
def test_app_runs_with_defaults():
    app = AppTest.from_file(APP_PATH).run(timeout=60)

    assert len(app.exception) == 0
    assert app.success[0].value == "Merhaba"


# Go-Back-N seçilince pencere boyutu ayarı görünmeli.
def test_app_shows_window_slider_for_go_back_n():
    app = AppTest.from_file(APP_PATH).run(timeout=60)
    app.sidebar.radio[0].set_value("Go-Back-N").run(timeout=60)

    assert len(app.exception) == 0
    slider_labels = []
    for slider in app.sidebar.slider:
        slider_labels.append(slider.label)
    assert "Pencere boyutu" in slider_labels


# Parity çift bit hatasını kaçırınca mesaj bozuk teslim edilir.
# Bu durumda yeşil "başarılı" kutusu değil, uyarı gösterilmeli.
# (Go-Back-N + parity + %2 hata + seed 1 -> "Merhaba" yerine "Merha&a" gelir.)
def test_app_warns_on_undetected_error():
    app = AppTest.from_file(APP_PATH).run(timeout=60)
    app.sidebar.radio[0].set_value("Go-Back-N")
    app.sidebar.radio[1].set_value("Parity (çift)")
    app.sidebar.number_input[1].set_value(1)      # seed
    app.run(timeout=60)

    assert len(app.exception) == 0
    assert len(app.success) == 0
    assert "BOZUK" in app.warning[0].value


# Mesaj boşsa uyarı gösterilmeli, simülasyon çalışmamalı.
def test_app_empty_message_warning():
    app = AppTest.from_file(APP_PATH).run(timeout=60)
    app.sidebar.text_input[0].set_value("").run(timeout=60)

    assert len(app.exception) == 0
    assert len(app.warning) == 1
