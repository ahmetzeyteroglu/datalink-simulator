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
    compute_efficiency,
    count_results_per_frame,
    build_frame_chart,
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


# Verimlilik = ACK sayısı / toplam gönderim.
def test_compute_efficiency():
    log = [{"result": "NAK"}, {"result": "ACK"}, {"result": "DISCARD"}, {"result": "ACK"}]
    assert compute_efficiency(log) == 0.5


# Hatasız iletimde verimlilik yüzde 100, boş log'da 0 olmalı.
def test_compute_efficiency_edge_cases():
    assert compute_efficiency([{"result": "ACK"}, {"result": "ACK"}]) == 1.0
    assert compute_efficiency([]) == 0.0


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
