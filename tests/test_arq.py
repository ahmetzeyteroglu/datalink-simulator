# arq.py modülünün testleri.
import pytest

from encoding import text_to_bits
from arq import (
    split_into_frames,
    protect_frame,
    is_frame_valid,
    strip_check_bits,
    transmission_seed,
    send_time_ms,
    stop_and_wait,
    go_back_n,
)


# ---------------------------------------------------------------------------
# YARDIMCI FONKSİYONLAR
# ---------------------------------------------------------------------------

# 5 bit, 2'şerli bölünür: son çerçeve tek bit kalır.
def test_split_into_frames():
    assert split_into_frames([1, 0, 1, 1, 0], 2) == [[1, 0], [1, 1], [0]]


# Boş liste hiç çerçeve üretmez.
def test_split_into_frames_empty():
    assert split_into_frames([], 4) == []


# Çerçeve boyutu 0 olamaz.
def test_split_into_frames_invalid_size():
    with pytest.raises(ValueError):
        split_into_frames([1, 0], 0)


# Kontrol bitleri eklenip sonra atılınca orijinal veri geri gelmeli.
@pytest.mark.parametrize("method", ["parity", "crc"])
def test_protect_and_strip_round_trip(method):
    data = [1, 0, 1, 1, 0, 0, 1, 0]
    frame = protect_frame(data, method)
    assert is_frame_valid(frame, method)
    assert strip_check_bits(frame, method) == data


# Parity 1 bit, CRC-8 ise 8 bit eklemeli.
def test_protect_frame_lengths():
    data = [1, 0, 1, 1]
    assert len(protect_frame(data, "parity")) == 5
    assert len(protect_frame(data, "crc")) == 12


# Tanımsız yöntem hata vermeli.
def test_unknown_method():
    with pytest.raises(ValueError):
        protect_frame([1, 0], "hamming")
    with pytest.raises(ValueError):
        is_frame_valid([1, 0], "hamming")


# Seed her gönderimde sayaç kadar artmalı; seed yoksa None kalmalı.
def test_transmission_seed():
    assert transmission_seed(42, 0) == 42
    assert transmission_seed(42, 3) == 45
    assert transmission_seed(None, 3) is None


# ---------------------------------------------------------------------------
# STOP-AND-WAIT
# ---------------------------------------------------------------------------

# Hatasız kanal: her çerçeve ilk denemede ACK alır.
def test_stop_and_wait_no_errors():
    bits = text_to_bits("Hi")          # 16 bit -> 8'lik 2 çerçeve
    result = stop_and_wait(bits, frame_size=8, error_rate=0.0)

    assert result["success"] is True
    assert result["received_bits"] == bits
    assert result["total_transmissions"] == 2
    assert result["log"] == [
        {"frame": 0, "attempt": 1, "result": "ACK"},
        {"frame": 1, "attempt": 1, "result": "ACK"},
    ]


# Her bit bozulursa (error_rate=1.0) 4 veri + 1 parity = 5 bitin hepsi döner.
# 1'lerin sayısı tek-çift değiştirir, parity her seferinde hatayı yakalar.
# Sonuç: hiçbir çerçeve geçemez, deneme hakkı biter, iletim durur.
def test_stop_and_wait_gives_up():
    result = stop_and_wait([1, 0, 1, 1], frame_size=4, error_rate=1.0,
                           method="parity", max_attempts=3)

    assert result["success"] is False
    assert result["received_bits"] == []
    assert result["total_transmissions"] == 3
    for entry in result["log"]:
        assert entry["result"] == "NAK"


# İlk çerçeve geçemezse ikinci çerçeve hiç gönderilmemeli.
def test_stop_and_wait_stops_at_failed_frame():
    result = stop_and_wait([1, 0, 1, 1, 0, 0, 1, 0], frame_size=4,
                           error_rate=1.0, method="parity", max_attempts=2)

    for entry in result["log"]:
        assert entry["frame"] == 0


# Gürültülü kanal: bazı çerçeveler tekrar gönderilir ama mesaj eksiksiz ulaşır.
def test_stop_and_wait_with_noise():
    bits = [1, 0, 1, 1, 0, 0, 1, 0]
    result = stop_and_wait(bits, frame_size=4, error_rate=0.1,
                           method="crc", seed=3)

    assert result["success"] is True
    assert result["received_bits"] == bits
    # 2 çerçeve var; tekrar gönderim olduysa toplam 2'den fazla olmalı.
    assert result["total_transmissions"] > 2


# Aynı seed ile çalıştırınca sonuç birebir aynı olmalı (sunumda tekrarlanabilirlik).
def test_stop_and_wait_same_seed_same_result():
    bits = text_to_bits("Merhaba")
    first = stop_and_wait(bits, error_rate=0.05, seed=7)
    second = stop_and_wait(bits, error_rate=0.05, seed=7)
    assert first == second


# ---------------------------------------------------------------------------
# GO-BACK-N
# ---------------------------------------------------------------------------

# Hatasız kanal: 4 çerçevenin hepsi tek turda ACK alır.
def test_go_back_n_no_errors():
    bits = text_to_bits("Hi")          # 16 bit -> 4'lük 4 çerçeve
    result = go_back_n(bits, frame_size=4, window_size=4, error_rate=0.0)

    assert result["success"] is True
    assert result["received_bits"] == bits
    assert result["total_transmissions"] == 4
    assert result["rounds"] == 1
    for entry in result["log"]:
        assert entry["result"] == "ACK"


# Pencere 2 ise 4 çerçeve 2 turda gönderilir.
def test_go_back_n_window_slides():
    bits = text_to_bits("Hi")
    result = go_back_n(bits, frame_size=4, window_size=2, error_rate=0.0)

    assert result["rounds"] == 2
    assert result["log"][2] == {"round": 2, "frame": 2, "result": "ACK"}


# Pencere boyutu 0 olamaz.
def test_go_back_n_invalid_window():
    with pytest.raises(ValueError):
        go_back_n([1, 0, 1, 1], window_size=0)


# Her bit bozulursa (parity hep yakalar): her turda frame 0 NAK, frame 1 DISCARD.
# 3 tur üst üste ilerleme olmayınca iletim durur.
def test_go_back_n_gives_up():
    result = go_back_n([1, 0, 1, 1, 0, 0, 1, 0], frame_size=4, window_size=2,
                       error_rate=1.0, method="parity", max_attempts=3)

    assert result["success"] is False
    assert result["received_bits"] == []
    assert result["rounds"] == 3
    assert result["total_transmissions"] == 6
    assert result["log"][0] == {"round": 1, "frame": 0, "result": "NAK"}
    assert result["log"][1] == {"round": 1, "frame": 1, "result": "DISCARD"}


# Gürültülü kanal: tekrar gönderimler olur ama mesaj eksiksiz ve sırayla ulaşır.
def test_go_back_n_with_noise():
    bits = [1, 0, 1, 1, 0, 0, 1, 0, 1, 1, 1, 0, 0, 1, 0, 1]
    result = go_back_n(bits, frame_size=4, window_size=4, error_rate=0.05,
                       method="crc", seed=1)

    assert result["success"] is True
    assert result["received_bits"] == bits
    assert result["total_transmissions"] > 4


# Go-Back-N kuralı: bir turda NAK görüldükten sonra o turdaki her çerçeve DISCARD olmalı.
def test_go_back_n_discards_after_nak():
    bits = text_to_bits("Merhaba")
    result = go_back_n(bits, frame_size=8, window_size=4, error_rate=0.05, seed=1)

    current_round = 0
    nak_seen = False
    for entry in result["log"]:
        # Yeni tura geçince bayrağı sıfırla.
        if entry["round"] != current_round:
            current_round = entry["round"]
            nak_seen = False
        if nak_seen:
            assert entry["result"] == "DISCARD"
        if entry["result"] == "NAK":
            nak_seen = True


# Pencere 1 olunca Go-Back-N, Stop-and-Wait ile aynı şekilde çalışmalı.
def test_go_back_n_window_one_equals_stop_and_wait():
    bits = text_to_bits("Merhaba")
    gbn = go_back_n(bits, window_size=1, error_rate=0.05, seed=7)
    saw = stop_and_wait(bits, error_rate=0.05, seed=7)

    assert gbn["received_bits"] == saw["received_bits"]
    assert gbn["total_transmissions"] == saw["total_transmissions"]
    assert gbn["success"] == saw["success"]


# Aynı seed ile çalıştırınca sonuç birebir aynı olmalı.
def test_go_back_n_same_seed_same_result():
    bits = text_to_bits("Merhaba")
    first = go_back_n(bits, error_rate=0.05, seed=7)
    second = go_back_n(bits, error_rate=0.05, seed=7)
    assert first == second


# ---------------------------------------------------------------------------
# ZAMAN MODELİ
# ---------------------------------------------------------------------------

# 16 bit, 1000 bit/s -> 16 ms gönderim + 2 * 50 ms bekleme = 116 ms.
def test_send_time_ms():
    assert send_time_ms(16, 1000, 50) == 116.0
    assert send_time_ms(16, 1000, 0) == 16.0


# Kanal hızı 0 ya da gecikme negatif olamaz.
def test_send_time_ms_invalid():
    with pytest.raises(ValueError):
        send_time_ms(16, 0, 50)
    with pytest.raises(ValueError):
        send_time_ms(16, 1000, -1)


# Stop-and-Wait: "Hi" = 2 çerçeve, her biri 8 veri + 8 CRC = 16 bit.
# Her gönderim ayrı bekler: 2 * (16 ms + 100 ms) = 232 ms.
def test_stop_and_wait_time_no_errors():
    result = stop_and_wait(text_to_bits("Hi"), frame_size=8, error_rate=0.0,
                           bit_rate=1000, propagation_delay=50)
    assert result["total_bits_sent"] == 32
    assert result["total_time"] == 232.0


# Go-Back-N: aynı 2 çerçeve tek turda art arda gider, bir kez beklenir:
# 32 ms + 100 ms = 132 ms. Stop-and-Wait'ten 100 ms (bir bekleme) kısa.
def test_go_back_n_time_no_errors():
    result = go_back_n(text_to_bits("Hi"), frame_size=8, window_size=4, error_rate=0.0,
                       bit_rate=1000, propagation_delay=50)
    assert result["total_bits_sent"] == 32
    assert result["total_time"] == 132.0


# Tekrar gönderimler de kanaldan geçen bite ve süreye eklenmeli.
def test_retransmissions_count_in_bits_and_time():
    result = stop_and_wait([1, 0, 1, 1], frame_size=4, error_rate=1.0,
                           method="parity", max_attempts=3,
                           bit_rate=1000, propagation_delay=10)
    # 3 deneme * 5 bit = 15 bit; 3 * (5 ms + 20 ms) = 75 ms
    assert result["total_bits_sent"] == 15
    assert result["total_time"] == 75.0


# Pencere 1 olunca süre de Stop-and-Wait ile aynı olmalı.
def test_go_back_n_window_one_same_time_as_stop_and_wait():
    bits = text_to_bits("Merhaba")
    gbn = go_back_n(bits, window_size=1, error_rate=0.05, seed=7,
                    bit_rate=1000, propagation_delay=50)
    saw = stop_and_wait(bits, error_rate=0.05, seed=7,
                        bit_rate=1000, propagation_delay=50)
    assert gbn["total_time"] == saw["total_time"]
