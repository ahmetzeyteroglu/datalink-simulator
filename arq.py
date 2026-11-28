# arq.py
# ARQ (Automatic Repeat reQuest) modülü: Stop-and-Wait ve Go-Back-N.
# Gönderici veriyi çerçevelere böler, her çerçeveye hata kontrol bitleri ekler
# ve kanaldan gönderir. Alıcı çerçeveyi bozuk bulursa gönderici onu tekrar yollar.
#
# Basitleştirme: ACK/NAK mesajlarının kanalda hiç bozulmadığını varsayıyoruz.
# Yalnızca veri çerçeveleri gürültüden etkilenir.

from channel import transmit
from error_control import add_parity, check_parity, add_crc, check_crc, CRC8_POLY


# ---------------------------------------------------------------------------
# YARDIMCI FONKSİYONLAR
# ---------------------------------------------------------------------------

# Bit listesini frame_size uzunluğunda parçalara (çerçevelere) böler.
# Son parça daha kısa olabilir.
# Örnek: split_into_frames([1, 0, 1, 1, 0], 2) -> [[1, 0], [1, 1], [0]]
def split_into_frames(bits, frame_size):
    if frame_size <= 0:
        raise ValueError("Çerçeve boyutu 0'dan büyük olmalı.")

    frames = []
    for start in range(0, len(bits), frame_size):
        frames.append(bits[start:start + frame_size])
    return frames


# Veriye seçilen yöntemle hata kontrol bitlerini ekler (gönderici tarafı).
# Örnek: protect_frame([1, 0, 1, 1], "parity") -> [1, 0, 1, 1, 1]
def protect_frame(data, method):
    if method == "parity":
        return add_parity(data, "even")
    elif method == "crc":
        return add_crc(data, CRC8_POLY)
    else:
        raise ValueError("Yöntem 'parity' veya 'crc' olmalı.")


# Alınan çerçevede hata görülüp görülmediğini kontrol eder (alıcı tarafı).
# True -> hata görülmedi (ACK gönderilir), False -> hata var (NAK gönderilir).
def is_frame_valid(frame, method):
    if method == "parity":
        return check_parity(frame, "even")
    elif method == "crc":
        return check_crc(frame, CRC8_POLY)
    else:
        raise ValueError("Yöntem 'parity' veya 'crc' olmalı.")


# Çerçevenin sonundaki kontrol bitlerini atıp yalnızca veriyi döndürür.
# Parity 1 bit, CRC-8 ise 8 bit ekler.
# Örnek: strip_check_bits([1, 0, 1, 1, 1], "parity") -> [1, 0, 1, 1]
def strip_check_bits(frame, method):
    if method == "parity":
        check_length = 1
    else:
        check_length = len(CRC8_POLY) - 1
    return frame[:len(frame) - check_length]


# Her gönderim için farklı bir seed üretir.
# Aynı seed tekrar kullanılırsa kanal çerçeveyi hep aynı yerden bozar
# ve yeniden gönderim hiç başarılı olamaz. Bu yüzden sayaç ekliyoruz.
# Örnek: transmission_seed(42, 3) -> 45,  transmission_seed(None, 3) -> None
def transmission_seed(seed, transmission_count):
    if seed is None:
        return None
    return seed + transmission_count


# ---------------------------------------------------------------------------
# STOP-AND-WAIT
# ---------------------------------------------------------------------------

# Stop-and-Wait: gönderici bir çerçeve yollar ve cevabı bekler.
#   ACK gelirse -> sıradaki çerçeveye geçer.
#   NAK gelirse -> aynı çerçeveyi tekrar yollar.
# Bir çerçeve max_attempts denemede geçemezse iletim durdurulur.
#
# Dönen sözlük:
#   "received_bits"       : alıcının kabul ettiği veri bitleri
#   "log"                 : her gönderimin kaydı, ör. {"frame": 0, "attempt": 1, "result": "ACK"}
#   "total_transmissions" : kanaldan toplam kaç çerçeve geçti
#   "success"             : tüm çerçeveler teslim edildiyse True
def stop_and_wait(bits, frame_size=8, error_rate=0.0, method="crc",
                  max_attempts=10, seed=None):
    frames = split_into_frames(bits, frame_size)
    received_bits = []
    log = []
    transmission_count = 0
    success = True

    for frame_number in range(len(frames)):
        frame = protect_frame(frames[frame_number], method)
        attempt = 0
        delivered = False

        # Çerçeve teslim edilene ya da deneme hakkı bitene kadar tekrar gönder.
        while attempt < max_attempts and not delivered:
            attempt += 1
            received_frame = transmit(frame, error_rate,
                                      transmission_seed(seed, transmission_count))
            transmission_count += 1
            is_valid = is_frame_valid(received_frame, method)

            if is_valid:
                # ACK: çerçeve sağlam geldi, alıcı kabul ediyor.
                log.append({"frame": frame_number, "attempt": attempt, "result": "ACK"})
                # Kontrol bitlerini at, kalan veriyi alıcının listesine ekle.
                received_bits.extend(strip_check_bits(received_frame, method))
                # Çerçeve teslim edildi: while döngüsü durur, sıradaki çerçeveye geçilir.
                delivered = True
            else:
                # NAK: çerçeve bozuk geldi, while döngüsü onu tekrar gönderecek.
                log.append({"frame": frame_number, "attempt": attempt, "result": "NAK"})

        # Deneme hakkı bitti ama çerçeve geçemedi: iletimi durdur.
        if not delivered:
            success = False
            break

    return {
        "received_bits": received_bits,
        "log": log,
        "total_transmissions": transmission_count,
        "success": success,
    }
