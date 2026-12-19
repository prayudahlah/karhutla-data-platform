# F-05 — Event-time, Data Terlambat, Dedup, DLQ, dan Replay

Tanggal verifikasi: 2026-12-19 (UTC 2026-12-18 23:xx–23:44)
Environment: sama dengan F-04; topik uji terisolasi `firms.hotspot.test` /
`firms.hotspot.test.dlq`, group `pkgb-test-20261219`.

Kebijakan lengkap: `docs/streaming-policy.md` dan `docs/transform-policy.md`.

## 1. Policy yang diuji

- `event_time` = `acq_ts_utc` (waktu observasi satelit); `processing_time` =
  `ingested_at` (waktu producer memproses). Keduanya field wajib schema v1.
- Watermark per sumber = `max(acq_ts_utc)` yang masuk Bronze, disimpan di
  `data/batch/state/watermark.json`; naik monoton.
- Allowed lateness default **6 jam** (`ALLOWED_LATENESS_HOURS`). Event dengan
  `watermark - acq_ts_utc > 6 jam` ditolak, dihitung pada
  `firms_late_dropped_total{source=...}`, tetapi offsetnya tetap di-commit agar tidak
  looping. Event yang lebih tua dari watermark namun masih dalam 6 jam diproses normal
  (out-of-order accepted); event yang lebih baru dari watermark menaikkan watermark.
- Pesan gagal JSON/validasi dikirim ke DLQ dengan header `error`, `source`,
  `failed_at`, `src_partition`, `src_offset`; offset tetap di-commit.
- Dedup: producer menyaring duplikat polling lewat `firms_seen.json`; dedup resmi di
  Silver berdasarkan `event_id` dengan prioritas sumber SP > non-NRT > NRT, lalu
  `ingested_at` terbaru dan `source_file` terbesar.

## 2. Uji terkontrol dengan salinan event asli (terisolasi)

Event dasar: salinan event asli `MODIS_NRT` dari spool
(`event_id` asli `2e91bbaff40947929ccb4435bc4a72238bfd5ecc`, `acq_ts_utc`
`2026-12-18T20:04:00Z`). Untuk skenario, field `event_id`/`acq_ts_utc`/`acq_date`/
`acq_time` diubah sengaja; semua event hanya dikirim ke topik uji terisolasi.
Watermark `MODIS_NRT` sebelum uji: `2026-12-18T20:08:00Z`.

| Skenario | Event uji | Hasil | Bukti |
|---|---|---|---|
| Late >6 jam | salinan `event_id=b7cbd745...`, `acq_ts_utc=2026-12-18T10:00:00Z` (10,13 jam di belakang watermark) | Ditolak; warning log; `firms_late_dropped_total{source="MODIS_NRT"}=1`; offset di-commit; tidak masuk Bronze; watermark tetap `20:08:00Z` | `logs/f05-late-ooo.log`, `logs/f05-metrics-after-late-ooo.txt` |
| Out-of-order dalam lateness | salinan `event_id=a6a9cef5...`, `acq_ts_utc=2026-12-18T18:30:00Z` (1,63 jam di belakang watermark) | Diterima dan masuk Bronze (`part-p0-000000000005-000000000005.jsonl`, 1 event); watermark tidak turun tetap `20:08:00Z`; `consumed_total` (sejak restart uji) = 1 | log yang sama; file Bronze di `data/batch/_pkgb_test_data` |
| Malformed -> DLQ | salinan `event_id=83fcb220...` dihapus field `acq_ts_utc` | Masuk DLQ `firms.hotspot.test.dlq` offset 0; `firms_dlq_messages_total=1`; offset di-commit; Bronze tidak bertambah (tetap 4 file saat itu); alert DLQ Telegram dipanggil (token/chat_id uji tidak diset sehingga dilewati) | `logs/f05-malformed.log`, `logs/f05-dlq-record.json`, `logs/f05-metrics-after-malformed.txt` |
| Repair + replay manual | salinan `event_id=83fcb220...` diperbaiki dengan memulihkan `acq_ts_utc=2026-12-18T20:04:00Z` lalu diproduksi ke topik raw | Diterima; masuk Bronze `part-p0-000000000007-000000000007.jsonl`; `firms_events_consumed_total` naik 1→2; `firms_dlq_messages_total` tetap 1 | `logs/f05-replay.log`, `logs/f05-repaired-in-bronze.json`, `logs/f05-metrics-after-replay.txt` |
| Replay script DLQ | tambah 1 record valid di DLQ (`event_id=ed4898db...`), jalankan `stream/src/replay_dlq.py` | Dry-run: `seen=2, valid=1, invalid=1, replayed=0`; real run: `seen=2, valid=1, invalid=1, replayed=1`; record invalid (malformed) dilewati & tetap di DLQ; record valid dipublish ke raw dan masuk Bronze `part-p0-000000000008-000000000008.jsonl`; `dlq_messages_total` tetap 1 | `logs/f05-replay-dlq-dryrun.log`, `logs/f05-replay-dlq-real.log`, `logs/f05-script-event-in-bronze.json`, `logs/f05-metrics-after-replay-dlq.txt` |

Record DLQ malformed (header dari topik uji):

```json
{
  "topic": "firms.hotspot.test.dlq",
  "partition": 0,
  "offset": 0,
  "headers": {
    "error": "field wajib kosong: acq_ts_utc",
    "source": "MODIS_NRT",
    "failed_at": "2026-12-18T23:43:08Z",
    "src_partition": "0",
    "src_offset": "6"
  }
}
```

Akumulasi metrik consumer uji setelah seluruh skenario: `firms_events_consumed_total=3`
(1 out-of-order + 2 replay valid setelah restart uji), `firms_bronze_batches_total=3`,
`firms_dlq_messages_total=1`, `firms_late_dropped_total{source="MODIS_NRT"}=1`,
`firms_consumer_lag=0`; total file Bronze 6 (1 event awal + 3 pending F-04 + 1
out-of-order + 1 replay manual + 1 replay script).

## 3. Bug yang ditemukan dan diperbaiki saat uji

Uji late/DLQ pertama membuat consumer crash:

```text
TypeError: '>' not supported between instances of 'builtin_function_or_method' and 'int'
  File "/app/stream/src/consumer.py", line 372, in main
    buffer.high[msg.partition()] = max(
```

Penyebab: cabang commit offset untuk outcome `late`/DLQ memanggil `msg.offset` tanpa
tanda kurung. Perbaikan: tambah `BatchBuffer.mark_offset(partition, offset)` yang
memakai `msg.offset()` dan dipakai di kedua cabang; ditambah 5 test regresi di
`tests/unit/test_stream_consumer_policy.py`. Image `karhutla/firms-consumer:local`
dibangun ulang dan container produksi diredeploy; setelah itu uji diulang dan lulus
seperti tabel di atas. Ini bukti nyata manfaat uji terisolasi sebelum produksi.

## 4. Dedup sebelum–sesudah pada data nyata

Query DuckDB atas data Silver FIRMS (lihat
`evidence/artifacts/f05-dedup-realdata-20261219.json`):

| Lapisan | Baris | `event_id` unik / baris Silver | Duplikat dibuang |
|---|---:|---:|---:|
| Normalized FIRMS (`data/silver/_normalized/firms/...`) | 1.067.504 | 1.064.494 | 3.010 |
| Silver published (`silver/published/firms/hotspot/...`) | 1.064.494 | — | hasil akhir = jumlah `event_id` unik |

Rincian per sumber normalized: `VIIRS_NOAA20_NRT` 487.996 → 486.856 (1.140 duplikat),
`VIIRS_NOAA21_NRT` 480.062 → 478.510 (1.552), `MODIS_NRT` 99.446 → 99.128 (318).
Jumlah baris Silver published **sama persis** dengan jumlah `event_id` unik normalized
(1.064.494), membuktikan setiap duplikat dihitung satu event.

## 5. Artefak & reproduksi

- Ringkasan JSON: `evidence/artifacts/f05-streaming-20261219.json`.
- Dedup query: `evidence/artifacts/f05-dedup-realdata-20261219.json`.
- Script replay DLQ: `stream/src/replay_dlq.py` (`--dry-run`, `--limit`,
  `--idle-seconds`, `--raw-topic`, `--dlq-topic`).
- Log mentah lokal ada di `logs/` (gitignored); kutipan log, record DLQ, dan metrik sudah disematkan di `evidence/artifacts/f05-streaming-20261219.json`.
- Validasi: `pytest -q tests/unit/test_stream_consumer_policy.py` lulus;
  `ruff check stream/src` bersih.
- Topik uji dan container/prefix uji sudah dibersihkan setelah bukti disimpan; group uji
  `pkgb-test-20261219` masih tercatat di coordinator Redpanda sebagai group kosong
  (offset committed) dan tidak dipakai produksi. Data produksi tidak diubah oleh
  pengujian F-05 (selain redeploy consumer untuk perbaikan bug).
