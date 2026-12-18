"""Builds the scaled reproducible bilingual (TR + EN) technical corpus and query set.

Writes:
  - data/corpus.json  (400 multi-section technical documents -> 1,200 chunks)
      * 60 core service architecture documents (180 chunks)
      * 120 near-neighbor incident & error code catalog distractors (360 chunks)
      * 120 operational postmortem, changelog & capacity review distractors (360 chunks)
      * 100 auxiliary microservice SLA & config card distractors (300 chunks)
  - data/queries.json (100 labeled queries: 25 exact_term, 25 semantic, 25 contextual, 25 multi_hop)
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"


# =============================================================================
# 60 CORE TECHNICAL ARCHITECTURE DOCUMENTS (36 original + 24 new TR/EN services)
# =============================================================================
CORE_DOCUMENTS = [
    # --- FINTECH & PAYMENTS (16 core docs) ---
    {
        "id": "payment-router",
        "title": "PaymentRouter Servis Mimarisi ve Banka Yönlendirme",
        "domain": "fintech",
        "language": "tr",
        "entities": ["PaymentRouter", "FraudGuard", "AlphaPosAdapter", "Iso8583Bridge", "ERR5042"],
        "relations": [
            ["PaymentRouter", "calls", "FraudGuard"],
            ["PaymentRouter", "routes_to", "AlphaPosAdapter"],
            ["PaymentRouter", "falls_back_to", "Iso8583Bridge"],
        ],
        "content": """## Genel Bakış
PaymentRouter, sanal POS ödeme isteklerini BIN tablosuna göre doğru banka adaptörüne yönlendiren çekirdek ödeme servisidir. Her işlem önce FraudGuard servisinden risk skoru alır; skor 70 altındaysa işlem birincil banka kanalı olan AlphaPosAdapter üzerine iletilir.

## Hata Kodları ve Yedekleme
Birincil banka adaptöründen yanıt alınamazsa sistem `ERR5042` kodunu üretir ve 200 ms beklemeden sonra trafiği yedek kanal olan Iso8583Bridge üzerine devreder. Gün içi kesintilerde devre kesici beş ardışık zaman aşımında açılır.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 12 saniye, bağlantı havuzu tavanı 64, saatlik oran limiti 40.000 istek ve pod bellek sınırı 512 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "fraud-guard",
        "title": "FraudGuard Real-Time Risk Scoring Engine",
        "domain": "fintech",
        "language": "en",
        "entities": ["FraudGuard", "RiskReviewQueue", "VelocityCache", "ERR9014"],
        "relations": [
            ["FraudGuard", "reads", "VelocityCache"],
            ["FraudGuard", "publishes_to", "RiskReviewQueue"],
        ],
        "content": """## Overview
FraudGuard evaluates incoming card transactions in real time before authorization. It reads per-card transaction velocity counters from VelocityCache and combines them with device fingerprint and BIN geo-mismatch heuristics.

## Scoring Thresholds
Transactions scoring 85 or higher are rejected synchronously with `ERR9014`. Scores between 70 and 84 trigger soft-review events published to the Kafka topic `RiskReviewQueue` so manual analysts or downstream rules can inspect them.

## Operational Limits and SLA
This service enforces a default read timeout of 45 ms, connection pool cap of 96, hourly rate limit of 120,000 requests, and pod memory ceiling of 768 MB.""",
    },
    {
        "id": "risk-review-worker",
        "title": "RiskReviewWorker Tüketici ve Manuel İnceleme Akışı",
        "domain": "fintech",
        "language": "tr",
        "entities": ["RiskReviewWorker", "RiskReviewQueue", "CaseLedgerDb", "RISK_DLQ_302"],
        "relations": [
            ["RiskReviewWorker", "consumes", "RiskReviewQueue"],
            ["RiskReviewWorker", "writes_to", "CaseLedgerDb"],
        ],
        "content": """## Görev Tanımı
RiskReviewWorker, `RiskReviewQueue` kuyruğuna düşen şüpheli ödeme olaylarını tüketir ve operasyon ekibi için inceleme dosyası açar. Her olay benzersiz işlem kimliğiyle `CaseLedgerDb` veritabanına kaydedilir.

## Tekrar Deneme ve Ölü Mektup Politikası
Harici bildirim servisi yanıt vermezse işçi en fazla 4 kez üstel geri çekilme (2s, 8s, 32s, 120s) uygular. Dördüncü deneme de başarısız olursa mesaj `RISK_DLQ_302` etiketiyle dead-letter kuyruğuna aktarılır.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 8 saniye, bağlantı havuzu tavanı 24, saatlik oran limiti 9.500 istek ve pod bellek sınırı 256 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "idempotency-guard",
        "title": "IdempotencyGuard Duplicate Charge Prevention",
        "domain": "fintech",
        "language": "en",
        "entities": ["IdempotencyGuard", "RedisLockCluster", "PaymentRouter", "CFG7204"],
        "relations": [
            ["IdempotencyGuard", "uses", "RedisLockCluster"],
            ["IdempotencyGuard", "protects", "PaymentRouter"],
        ],
        "content": """## Overview
IdempotencyGuard prevents double-charging when mobile apps retry timed-out payment requests or users double-click the checkout button. Callers must attach a UUIDv4 in the `X-Idempotency-Key` HTTP header.

## Locking and Replay Semantics
On first arrival, the middleware acquires a distributed lock in RedisLockCluster and stores a SHA-256 fingerprint of the request payload. If a retry arrives with the same key and identical payload within the window, the cached response is replayed. A key reused after expiry returns `IDEMP_KEY_EXPIRED_410`.

## Retention and Window Limits
This layer retains completed transaction snapshots for 24 hours by default, and policy `CFG7204` (`X-Idempotency-TTL` override) accepts a maximum ceiling of 72 hours.""",
    },
    {
        "id": "settlement-batcher",
        "title": "SettlementBatcher Gece Mutabakat ve Takas İşi",
        "domain": "fintech",
        "language": "tr",
        "entities": ["SettlementBatcher", "LedgerWriter", "BkmClearingFile", "ERR4091"],
        "relations": [
            ["SettlementBatcher", "reads_from", "LedgerWriter"],
            ["SettlementBatcher", "generates", "BkmClearingFile"],
        ],
        "content": """## Akış Özeti
SettlementBatcher her gece 01:30'da gün içi onaylanan kart işlemlerini üye işyeri bazında gruplar, komisyon kesintilerini hesaplar ve `BkmClearingFile` takas dosyasını üretir. Girdi kayıtları doğrudan LedgerWriter tablolarından okunur.

## Çakışma ve Kilit Hataları
Aynı mutabakat dönemi iki ayrı işçi tarafından paralel tetiklenirse PostgreSQL advisory lock devreye girer ve ikinci süreç `ERR4091` hatasıyla sonlanır; bu durumda `settlement_batches` tablosu kilit altında kalır.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 45 saniye, bağlantı havuzu tavanı 12, saatlik oran limiti 1.200 istek ve pod bellek sınırı 1.5 GB olarak sabitlenmiştir.""",
    },
    {
        "id": "ledger-writer",
        "title": "LedgerWriter Double-Entry Accounting Service",
        "domain": "fintech",
        "language": "en",
        "entities": ["LedgerWriter", "PostgresPrimary", "OutboxDispatcher", "ERR5008"],
        "relations": [
            ["LedgerWriter", "writes_to", "PostgresPrimary"],
            ["LedgerWriter", "emits_via", "OutboxDispatcher"],
        ],
        "content": """## Architecture
LedgerWriter records immutable double-entry journal postings for every captured payment, refund, and merchant payout inside PostgresPrimary. Updates and deletes are prohibited at the database role level; corrections are posted as reversing entries.

## Consistency Checks
Every database transaction asserts that the sum of debits equals the sum of credits in minor currency units. Any mismatch aborts the transaction immediately with `ERR5008` and writes an outbox event via OutboxDispatcher only after commit succeeds.

## Operational Limits and SLA
This service enforces a default read timeout of 3 seconds, connection pool cap of 48, hourly rate limit of 55,000 requests, and pod memory ceiling of 1024 MB.""",
    },
    {
        "id": "three-ds-orchestrator",
        "title": "ThreeDSOrchestrator 3D Secure 2.2 Doğrulama Akışı",
        "domain": "fintech",
        "language": "tr",
        "entities": ["ThreeDSOrchestrator", "AcsDirectory", "PaymentRouter", "TDS_CHALLENGE_TIMEOUT_408"],
        "relations": [
            ["ThreeDSOrchestrator", "queries", "AcsDirectory"],
            ["ThreeDSOrchestrator", "returns_to", "PaymentRouter"],
        ],
        "content": """## Protokol Akışı
ThreeDSOrchestrator, EMV 3DS 2.2 sürtünmesiz (frictionless) ve SMS/uygulama onaylı (challenge) doğrulama adımlarını yönetir. Kart doğrulama isteği önce AcsDirectory sunucusuna iletilir, doğrulama tamamlanınca kriptogram PaymentRouter servisine geri döner.

## Zaman Aşımı Davranışı
Kart sahibi challenge ekranını 5 dakika içinde tamamlamazsa oturum düşer ve `TDS_CHALLENGE_TIMEOUT_408` kodu üretilir. İstemci tarafında eski bir `threeDSServerTransID` ile tekrar doğrulama yapılamaz.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 20 saniye, bağlantı havuzu tavanı 40, saatlik oran limiti 12.000 istek ve pod bellek sınırı 640 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "alpha-pos-adapter",
        "title": "AlphaPosAdapter Sanal POS Entegrasyon Katmanı",
        "domain": "fintech",
        "language": "mixed",
        "entities": ["AlphaPosAdapter", "HashValidator", "PaymentRouter", "ERR4012"],
        "relations": [
            ["AlphaPosAdapter", "uses", "HashValidator"],
        ],
        "content": """## Entegrasyon Özeti
AlphaPosAdapter, iç ödeme modelini AlphaPOS REST sözleşmesine dönüştürür. Taksit sorgulama (`get_installments`), 2D/3D provizyon ve iade uç noktaları tek bir adaptör arkasında toplanır.

## İmza Doğrulama
Giden her istekte `HashValidator` bileşeni `merchant_key` ve `app_secret` kullanarak SHA-512 tabanlı `hash_key` üretir. Callback yanıtındaki imza tutmazsa işlem iptal edilir ve `ERR4012` kaydı düşülür.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 9 saniye, bağlantı havuzu tavanı 32, saatlik oran limiti 18.000 istek ve pod bellek sınırı 384 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "webhook-relay",
        "title": "WebhookRelay Merchant Event Delivery",
        "domain": "fintech",
        "language": "en",
        "entities": ["WebhookRelay", "OutboxDispatcher", "MerchantEndpoint", "WH_SIG_HEADER_V2"],
        "relations": [
            ["WebhookRelay", "receives_from", "OutboxDispatcher"],
            ["WebhookRelay", "delivers_to", "MerchantEndpoint"],
        ],
        "content": """## Delivery Model
WebhookRelay receives committed payment status events from OutboxDispatcher and delivers signed JSON callbacks to registered MerchantEndpoint URLs. Payloads are signed using HMAC-SHA256 in the `X-Signature-V2` header (`WH_SIG_HEADER_V2` scheme).

## Failure Handling
Non-2xx merchant responses trigger jittered exponential backoff across 7 attempts spanning 12 hours. After 7 consecutive failures, the webhook subscription is paused and an alert email is sent to the merchant technical contact.

## Operational Limits and SLA
This service enforces a default read timeout of 5 seconds, connection pool cap of 40, hourly rate limit of 25,000 requests, and pod memory ceiling of 256 MB.""",
    },
    {
        "id": "refund-engine",
        "title": "RefundEngine Kısmi ve Tam İade Süreci",
        "domain": "fintech",
        "language": "tr",
        "entities": ["RefundEngine", "LedgerWriter", "AlphaPosAdapter", "REFUND_EXCEEDS_CAPTURE_422"],
        "relations": [
            ["RefundEngine", "checks", "LedgerWriter"],
            ["RefundEngine", "calls", "AlphaPosAdapter"],
        ],
        "content": """## İş Kuralları
RefundEngine, üye işyerlerinden gelen tam ve kısmi iade taleplerini işler. İade tutarı onaylanmadan önce LedgerWriter üzerinden orijinal tahsilat ve daha önce yapılmış kısmi iadelerin toplamı doğrulanır.

## Tutar Kontrolleri
Toplam iade miktarı orijinal tahsilatı aşarsa istek `REFUND_EXCEEDS_CAPTURE_422` hatasıyla reddedilir. Aynı gün içinde henüz takasa girmemiş işlemler için iade yerine iptal (void) akışı AlphaPosAdapter üzerinden çağrılır.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 15 saniye, bağlantı havuzu tavanı 16, saatlik oran limiti 3.600 istek ve pod bellek sınırı 384 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "iso8583-bridge",
        "title": "Iso8583Bridge Yedek Banka Switch Köprüsü",
        "domain": "fintech",
        "language": "tr",
        "entities": ["Iso8583Bridge", "HsmKeyPool", "PaymentRouter", "ERR6104"],
        "relations": [
            ["Iso8583Bridge", "signs_via", "HsmKeyPool"],
            ["Iso8583Bridge", "receives_fallback_from", "PaymentRouter"],
        ],
        "content": """## Switch Bağlantısı
Iso8583Bridge, birincil REST banka adaptörleri erişilemez olduğunda sabit TCP soketleri üzerinden ikili ISO-8583 mesaj çerçeveleriyle doğrudan banka switch'ine bağlanır. Mesaj bütünlüğü için MAC üretimi HsmKeyPool donanım modülünden geçirilir.

## Çerçeve ve Yanıt Kodları
Banka switch'i 0210 yanıtında geçersiz MAC veya bit-haritası uyumsuzluğu dönerse köprü soketi sıfırlar ve `ERR6104` kodunu loglar. Yeniden el sıkışma tamamlanana kadar yeni trafik kuyruğa alınmaz.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 7 saniye, bağlantı havuzu tavanı 18, saatlik oran limiti 14.000 istek ve pod bellek sınırı 320 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "hsm-key-pool",
        "title": "HsmKeyPool Hardware Security Module Pinblock Cluster",
        "domain": "fintech",
        "language": "en",
        "entities": ["HsmKeyPool", "Iso8583Bridge", "KmsSigner", "ERR6209"],
        "relations": [
            ["HsmKeyPool", "rotates_with", "KmsSigner"],
        ],
        "content": """## Hardware Custody
HsmKeyPool wraps dual active-active Luna HSM appliances that translate ISO-9564 pinblocks and compute MAC tags for Iso8583Bridge without ever exposing clear-text Zone Master Keys to application RAM.

## Slot Failover
If an HSM partition drops its cryptographic session or fails self-test, requests fail over to the standby appliance in under 150 ms; when both partitions exhaust command slots, calls abort with `ERR6209`.

## Operational Limits and SLA
This service enforces a default read timeout of 1.5 seconds, connection pool cap of 28, hourly rate limit of 95,000 requests, and pod memory ceiling of 448 MB.""",
    },
    {
        "id": "chargeback-desk",
        "title": "ChargebackDesk İtiraz ve Temsil Kanıt Yönetimi",
        "domain": "fintech",
        "language": "tr",
        "entities": ["ChargebackDesk", "LedgerWriter", "EvidenceStore", "ERR6318"],
        "relations": [
            ["ChargebackDesk", "fetches_evidence_from", "EvidenceStore"],
            ["ChargebackDesk", "holds_reserve_in", "LedgerWriter"],
        ],
        "content": """## İtiraz Yaşam Döngüsü
ChargebackDesk, kart şemalarından (Visa/Mastercard) gelen harcama itirazı (dispute) bildirimlerini işler ve üye işyeri bakiyesinde geçici teminat blokesi açmak için LedgerWriter servisine rezerv kaydı gönderir. Teslimat kanıtları EvidenceStore deposunda saklanır.

## Süre Aşımı ve Otomatik Kabul
Üye işyeri 7 takvim günü içinde fatura ve kargo kanıtı yüklemezse dosya otomatik olarak kapatılır ve `ERR6318` koduyla geri dönüşsüz borç kaydına çevrilir.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 18 saniye, bağlantı havuzu tavanı 22, saatlik oran limiti 4.800 istek ve pod bellek sınırı 576 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "bin-directory-sync",
        "title": "BinDirectorySync Card Issuer Range Catalog",
        "domain": "fintech",
        "language": "en",
        "entities": ["BinDirectorySync", "PaymentRouter", "CardSchemeFeed", "ERR6411"],
        "relations": [
            ["BinDirectorySync", "ingests", "CardSchemeFeed"],
            ["BinDirectorySync", "publishes_to", "PaymentRouter"],
        ],
        "content": """## Issuer Metadata Pipeline
BinDirectorySync downloads nightly 8-digit BIN prefix tables from CardSchemeFeed, normalizes domestic installment eligibility and debit/credit flags, and publishes immutable snapshots consumed by PaymentRouter.

## Checksum Validation
Before swapping the active lookup table, the pipeline verifies row count deltas and SHA-256 manifests. Any drop exceeding 5% of known Turkish issuer prefixes aborts the swap with `ERR6411` to prevent routing blackholes.

## Operational Limits and SLA
This service enforces a default read timeout of 25 seconds, connection pool cap of 10, hourly rate limit of 2,400 requests, and pod memory ceiling of 896 MB.""",
    },
    {
        "id": "payout-scheduler",
        "title": "PayoutScheduler Üye İşyeri Hakediş ve FAST Transferi",
        "domain": "fintech",
        "language": "tr",
        "entities": ["PayoutScheduler", "SettlementBatcher", "FastBankGateway", "ERR6527"],
        "relations": [
            ["PayoutScheduler", "consumes_output_of", "SettlementBatcher"],
            ["PayoutScheduler", "dispatches_via", "FastBankGateway"],
        ],
        "content": """## Hakediş Planlaması
PayoutScheduler, SettlementBatcher tarafından kesinleştirilen üye işyeri net alacaklarını valör kurallarına göre (T+1 veya haftalık) toplar ve FastBankGateway üzerinden üye işyerinin doğrulanmış IBAN hesabına aktarır.

## IBAN ve Limit Koruması
Alıcı IBAN sahibi vergi numarası sözleşme kaydıyla eşleşmezse transfer başlatılmaz ve `ERR6527` hata koduyla finans inceleme kuyruğuna yönlendirilir.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 30 saniye, bağlantı havuzu tavanı 14, saatlik oran limiti 6.200 istek ve pod bellek sınırı 704 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "token-vault-pci",
        "title": "TokenVaultPci Card PAN Tokenization Boundary",
        "domain": "fintech",
        "language": "en",
        "entities": ["TokenVaultPci", "KmsSigner", "PaymentRouter", "ERR6634"],
        "relations": [
            ["TokenVaultPci", "encrypts_with", "KmsSigner"],
            ["TokenVaultPci", "detokenizes_for", "PaymentRouter"],
        ],
        "content": """## PCI-DSS Scope Isolation
TokenVaultPci runs inside an isolated Cardholder Data Environment (CDE) subnet and converts raw 16-digit card PANs into format-preserving opaque network tokens using envelope encryption backed by KmsSigner.

## Detokenization Policy
Only mutually authenticated workloads on the PaymentRouter allowlist may detokenize a stored card token during recurring billing. Requests missing a valid merchant consent token fail immediately with `ERR6634`.

## Operational Limits and SLA
This service enforces a default read timeout of 2.5 seconds, connection pool cap of 56, hourly rate limit of 75,000 requests, and pod memory ceiling of 608 MB.""",
    },

    # --- BACKEND, MICROSERVICES & DATA (16 core docs) ---
    {
        "id": "outbox-dispatcher",
        "title": "OutboxDispatcher Transactional Event Publishing",
        "domain": "backend",
        "language": "en",
        "entities": ["OutboxDispatcher", "PostgresPrimary", "KafkaBroker", "ALRT6019"],
        "relations": [
            ["OutboxDispatcher", "polls", "PostgresPrimary"],
            ["OutboxDispatcher", "publishes_to", "KafkaBroker"],
        ],
        "content": """## Why Transactional Outbox
Dual-writing directly to PostgreSQL and Kafka causes silent data drift whenever a crash happens between the database commit and broker acknowledgment. OutboxDispatcher polls the `outbox_events` table inside PostgresPrimary using `FOR UPDATE SKIP LOCKED` and forwards committed records to KafkaBroker.

## Monitoring and Lag Alerts
OutboxDispatcher polls every 250 ms in batches of 100 events and deletes published rows after 7 days. If unpublished events remain older than 60 seconds, Prometheus triggers `ALRT6019`. Duplicate delivery is expected at-least-once, so every consumer must deduplicate on `event_id`.

## Operational Limits and SLA
This service enforces a default read timeout of 2 seconds, connection pool cap of 20, hourly rate limit of 80,000 requests, and pod memory ceiling of 512 MB.""",
    },
    {
        "id": "postgres-wal-tuning",
        "title": "PostgreSQL WAL Şişmesi ve Vacuum Operasyon Rehberi",
        "domain": "backend",
        "language": "tr",
        "entities": ["PostgresPrimary", "PgBouncer", "WalArchive", "ALRT7712"],
        "relations": [
            ["PgBouncer", "pools_for", "PostgresPrimary"],
            ["PostgresPrimary", "archives_to", "WalArchive"],
        ],
        "content": """## Sorun Tanımı
Yüksek güncelleme oranına sahip ödeme tablolarında terk edilmiş replication slot'ları ve uzun süren okuma işlemleri WAL (Write-Ahead Log) disk alanını hızla tüketir. Boş disk %15 altına indiğinde sistem `ALRT7712` alarmı üretir.

## Autovacuum ve Bağlantı Havuzu
`autovacuum_vacuum_scale_factor` değeri büyük tablolarda 0.02'ye çekilir, uygulama bağlantıları ise işlem bazlı (transaction pooling) modda PgBouncer üzerinden geçirilir. WAL segmentleri sürekli olarak WalArchive nesne depolamasına gönderilir.

## Bellek Ayarları
Bu veritabanı kümesinde `shared_buffers` toplam RAM'in %25'i (16 GB), `max_slot_wal_keep_size` üst sınırı ise 40 GB olarak yapılandırılmıştır.""",
    },
    {
        "id": "redis-lock-cluster",
        "title": "RedisLockCluster Dağıtık Kilit ve Eviction Politikası",
        "domain": "backend",
        "language": "tr",
        "entities": ["RedisLockCluster", "VelocityCache", "SentinelQuorum", "REDIS_OOM_NOEVICT"],
        "relations": [
            ["SentinelQuorum", "monitors", "RedisLockCluster"],
        ],
        "content": """## Kilit ve Önbellek Ayrımı
Dağıtık kilitler (`RedisLockCluster`) ile hız sayacı önbelleği (`VelocityCache`) asla aynı Redis örneğinde tutulmaz. Önbellek örneği `allkeys-lru` kullanırken, kilit kümesi anahtar kaybını önlemek için `noeviction` politikasıyla çalışır.

## Bellek Doluluğu ve Yük Devri
Kilit kümesi bellek tavanına ulaştığında yazma işlemleri `REDIS_OOM_NOEVICT` hatası döner. SentinelQuorum üç düğüm arasında 5 saniye içinde yeni birincil (failover) seçer.

## Anahtar Yaşam Süresi
Bu kümede oluşturulan tüm kilit anahtarları zorunlu olarak 30 saniyelik üst TTL taşır; süresi dolmamış kilitler yalnızca kendi benzersiz token'ını doğrulayan Lua betiğiyle bırakılır.""",
    },
    {
        "id": "kafka-backpressure",
        "title": "KafkaBroker Partitioning and Consumer Backpressure",
        "domain": "backend",
        "language": "en",
        "entities": ["KafkaBroker", "DeadLetterTopic", "OrderWorker", "KAFKA_REBALANCE_STORM"],
        "relations": [
            ["OrderWorker", "consumes", "KafkaBroker"],
            ["OrderWorker", "routes_failed_to", "DeadLetterTopic"],
        ],
        "content": """## Partition Key Design
High-throughput event streams in KafkaBroker are partitioned by `merchant_id` rather than random UUIDs so events belonging to the same merchant preserve strict ordering without hot-partitioning global keys.

## Rebalance Storms
When downstream processing stalls longer than `max.poll.interval.ms`, Kafka ejects the consumer and triggers `KAFKA_REBALANCE_STORM`. OrderWorker mitigates this by pausing partition fetch during slow external calls and pushing poisoned records to DeadLetterTopic.

## Retention and Compression
This messaging layer uses `zstd` compression, keeps active topic segments for 14 days, and caps single message size at 1 MB.""",
    },
    {
        "id": "order-worker",
        "title": "OrderWorker Sipariş Durum Makinesi ve Telafi Akışı",
        "domain": "backend",
        "language": "tr",
        "entities": ["OrderWorker", "DeadLetterTopic", "ReconciliationJob", "ORD_STATE_CONFLICT_409"],
        "relations": [
            ["ReconciliationJob", "drains", "DeadLetterTopic"],
        ],
        "content": """## Durum Geçişleri
OrderWorker, ödeme olaylarını tüketerek siparişleri `PENDING -> PAID -> FULFILLED` sırasıyla ilerletir. Geçersiz veya geri yönde bir durum geçişi geldiğinde olay `ORD_STATE_CONFLICT_409` koduyla reddedilir ve DeadLetterTopic üzerine bırakılır.

## Eşzamanlılık Koruması
Aynı siparişe paralel güncelleme çakışmalarını önlemek için satır üzerinde iyimser kilitleme (`version` kolonu) kullanılır.

## Yeniden İşleme Limiti
Bu işçi hata durumunda mesajı en fazla 3 kez dener; saat başı çalışan ReconciliationJob ise bekleyen ölü mesajları raporlayıp güvenli olanları tekrar kuyruğa besler.""",
    },
    {
        "id": "reconciliation-job",
        "title": "ReconciliationJob Dead-Letter Recovery and Drift Repair",
        "domain": "backend",
        "language": "en",
        "entities": ["ReconciliationJob", "DeadLetterTopic", "LedgerWriter", "RECON_DRIFT_ALERT_99"],
        "relations": [
            ["ReconciliationJob", "audits", "LedgerWriter"],
        ],
        "content": """## Recovery Workflow
ReconciliationJob runs hourly to inspect poisoned events accumulated in DeadLetterTopic and compare order payment flags against authoritative entries in LedgerWriter.

## Drift Detection
Whenever an order is marked paid in the operational database without a matching ledger entry, the job emits `RECON_DRIFT_ALERT_99` to PagerDuty and freezes automated merchant settlement for that batch.

## Concurrency Ceiling
This batch job processes at most 5,000 dead-letter messages per hourly run and refuses to auto-replay any event older than 48 hours without operator approval.""",
    },
    {
        "id": "api-gateway-edge",
        "title": "EdgeGateway Rate Limiting ve mTLS Sonlandırma",
        "domain": "backend",
        "language": "tr",
        "entities": ["EdgeGateway", "McpGateway", "WafPolicy", "EDGE_RATE_LIMIT_429"],
        "relations": [
            ["EdgeGateway", "forwards_to", "McpGateway"],
            ["EdgeGateway", "enforces", "WafPolicy"],
        ],
        "content": """## Kenar Katmanı Görevleri
EdgeGateway (Envoy tabanlı), tüm harici HTTPS trafiğinde TLS 1.3 ve kurumsal iş ortakları için karşılıklı TLS (mTLS) sonlandırması yapar. İstekler WafPolicy kurallarından geçtikten sonra arka uç mikroservislerine veya McpGateway katmanına aktarılır.

## Hız Sınırları
İstemci başına dakika limitini aşan çağrılar `EDGE_RATE_LIMIT_429` yanıtı ve `X-RateLimit-Reset` başlığıyla kesilir.

## Zaman Aşımı ve Gövde Sınırı
Bu kenar proxy tüm REST uç noktaları için 2 MB gövde limiti uygular; ancak `/mcp` alt yolunda akış (streaming) yanıtlarının tamponlanmaması için yanıt tamponlaması kapalı tutulur.""",
    },
    {
        "id": "grpc-deadline-propagation",
        "title": "gRPC Deadline Propagation Across Internal Microservices",
        "domain": "backend",
        "language": "en",
        "entities": ["GrpcMesh", "PaymentRouter", "FraudGuard", "DEADLINE_EXCEEDED_504"],
        "relations": [
            ["GrpcMesh", "connects", "PaymentRouter"],
        ],
        "content": """## Why Deadlines Must Propagate
Hardcoding identical 10-second timeouts at every hop causes cascading thread exhaustion when an upstream caller has already given up. GrpcMesh propagates remaining request budgets in the `grpc-timeout` header from PaymentRouter down to FraudGuard and downstream adapters.

## Cancellation Behavior
Once the remaining budget reaches zero, downstream services abort in-flight queries and return `DEADLINE_EXCEEDED_504` rather than wasting CPU on orphaned work.

## Default Budget Reserve
This transport policy subtracts a 50 ms serialization safety margin at each internal hop and disables automatic retries on non-idempotent RPC methods.""",
    },
    {
        "id": "zero-downtime-migrations",
        "title": "Sıfır Kesintili Şema Göçleri (Expand-Contract Pattern)",
        "domain": "backend",
        "language": "tr",
        "entities": ["MigrationRunner", "PostgresPrimary", "SchemaLockGuard", "ERR5503"],
        "relations": [
            ["MigrationRunner", "targets", "PostgresPrimary"],
        ],
        "content": """## Expand-Contract Yaklaşımı
Canlı veritabanında kolon yeniden adlandırmak veya `NOT NULL` kısıtını doğrudan eklemek uzun `ACCESS EXCLUSIVE` kilitlerine yol açar. MigrationRunner önce yeni kolonu nullable ekler (expand), çift yazmaya geçer, eski satırları doldurur ve ancak sonraki sürümde eski kolonu kaldırır (contract).

## Kilit Koruması
Her göç betiği başında `SET lock_timeout = '3s'` zorunludur; kilit alınamazsa `ERR5503` hatasıyla işlem güvenle iptal edilir ve canlı trafik bloklanmaz.

## İndeks Kurulumu
Bu boru hattı üretim tablolarında yalnızca `CREATE INDEX CONCURRENTLY` komutuna izin verir; normal indeks oluşturan PR'lar CI aşamasında otomatik reddedilir.""",
    },
    {
        "id": "feature-flags-rollout",
        "title": "FeatureFlagService Canary Rollout and Kill Switches",
        "domain": "backend",
        "language": "en",
        "entities": ["FeatureFlagService", "TelemetryCollector", "CanaryGuard", "FF_KILL_SWITCH_ACTIVE"],
        "relations": [
            ["CanaryGuard", "reads", "TelemetryCollector"],
            ["CanaryGuard", "toggles", "FeatureFlagService"],
        ],
        "content": """## Progressive Delivery
New payment adapters and scoring models roll out to 1%, 10%, 50%, and 100% of traffic using deterministic hashing on `merchant_id` inside FeatureFlagService.

## Automated Rollback
CanaryGuard watches error rates from TelemetryCollector every 30 seconds. If 5xx responses jump above 0.5%, it flips the kill switch (`FF_KILL_SWITCH_ACTIVE`) without requiring a redeployment.

## Evaluation Cache
This SDK evaluates flag rules locally in memory in under 0.1 ms and polls configuration deltas every 15 seconds with fallback to the last known safe snapshot.""",
    },
    {
        "id": "rate-limiter-redis",
        "title": "TokenBucketLimiter Dağıtık Hız Sınırlayıcı",
        "domain": "backend",
        "language": "tr",
        "entities": ["TokenBucketLimiter", "VelocityCache", "EdgeGateway", "POL7108"],
        "relations": [
            ["TokenBucketLimiter", "stores_counters_in", "VelocityCache"],
            ["EdgeGateway", "consults", "TokenBucketLimiter"],
        ],
        "content": """## Kayar Pencere Tasarımı
TokenBucketLimiter, sabit dakikalık pencerelerin sınır patlamalarını önlemek için VelocityCache üzerinde atomik Lua betikleriyle token-bucket algoritması çalıştırır. EdgeGateway her API anahtarının anlık kotasını bu servise sorar.

## Kota Aşımı ve Geri Bildirim
Üye işyeri saniye başı burst kotasını doldurduğunda servis `POL7108` karar kodu üretir ve istemciye bekleyeceği milisaniyeyi `Retry-After` başlığıyla bildirir.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 1 saniye, bağlantı havuzu tavanı 84, saatlik oran limiti 350.000 istek ve pod bellek sınırı 192 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "schema-registry-avro",
        "title": "SchemaRegistry Avro Evolution and Backward Compatibility",
        "domain": "backend",
        "language": "en",
        "entities": ["SchemaRegistry", "KafkaBroker", "OutboxDispatcher", "CFG7319"],
        "relations": [
            ["OutboxDispatcher", "validates_against", "SchemaRegistry"],
            ["SchemaRegistry", "governs", "KafkaBroker"],
        ],
        "content": """## Contract Governance
SchemaRegistry enforces `BACKWARD_TRANSITIVE` compatibility across every Avro event topic inside KafkaBroker so newly deployed consumers can always read historical partitions without deserialization crashes.

## Breaking Change Gate
CI pipelines reject any pull request that renames a required field or removes a default value, failing builds with `CFG7319` before an incompatible producer reaches production.

## Operational Limits and SLA
This service enforces a default read timeout of 3.5 seconds, connection pool cap of 30, hourly rate limit of 42,000 requests, and pod memory ceiling of 416 MB.""",
    },
    {
        "id": "read-replica-router",
        "title": "ReadReplicaRouter Okuma Trafiği ve Gecikme Koruması",
        "domain": "backend",
        "language": "tr",
        "entities": ["ReadReplicaRouter", "PostgresPrimary", "PgBouncer", "ALRT7422"],
        "relations": [
            ["ReadReplicaRouter", "routes_stale_to", "PostgresPrimary"],
            ["ReadReplicaRouter", "connects_via", "PgBouncer"],
        ],
        "content": """## Okuma Yönlendirmesi
ReadReplicaRouter, raporlama ve arama sorgularını iki salt-okunur PostgreSQL kopyasına dağıtarak PostgresPrimary üzerindeki CPU yükünü azaltır. Yazma sonrası hemen okuma gerektiren oturumlar 5 saniye boyunca birincil düğüme sabitlenir.

## Replikasyon Gecikmesi Devre Kesicisi
Herhangi bir okuma kopyasının replikasyon gecikmesi 1.500 ms sınırını aşarsa yönlendirici `ALRT7422` uyarısı üretir ve o düğümü otomatik olarak havuzdan çıkarır.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 4 saniye, bağlantı havuzu tavanı 72, saatlik oran limiti 110.000 istek ve pod bellek sınırı 288 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "cdc-debezium-bridge",
        "title": "DebeziumCdcBridge Logical Replication to Analytics Lake",
        "domain": "backend",
        "language": "en",
        "entities": ["DebeziumCdcBridge", "PostgresPrimary", "AnalyticsLake", "ALRT7536"],
        "relations": [
            ["DebeziumCdcBridge", "streams_wal_from", "PostgresPrimary"],
            ["DebeziumCdcBridge", "lands_parquet_in", "AnalyticsLake"],
        ],
        "content": """## Zero-Impact Analytics Ingestion
DebeziumCdcBridge attaches a dedicated PostgreSQL logical replication slot to PostgresPrimary and streams row-level inserts into Parquet tables inside AnalyticsLake without running heavy nightly `SELECT *` dumps.

## Heartbeat and Slot Safety
A synthetic heartbeat table updates every 60 seconds so WAL offsets advance during quiet periods; if connector lag crosses 10 minutes, monitoring fires `ALRT7536` before WAL bloat threatens primary disk space.

## Operational Limits and SLA
This service enforces a default read timeout of 11 seconds, connection pool cap of 14, hourly rate limit of 31,000 requests, and pod memory ceiling of 1280 MB.""",
    },
    {
        "id": "saga-coordinator",
        "title": "SagaCoordinator Dağıtık Telafi ve İptal Orkestratörü",
        "domain": "backend",
        "language": "tr",
        "entities": ["SagaCoordinator", "PaymentRouter", "RefundEngine", "ERR7645"],
        "relations": [
            ["SagaCoordinator", "orchestrates", "PaymentRouter"],
            ["SagaCoordinator", "compensates_via", "RefundEngine"],
        ],
        "content": """## Telafi Adımları
SagaCoordinator, çok servisli abonelik ve pazaryeri sepet işlemlerinde bir alt adım başarısız olduğunda önceki adımları ters sırada geri alır. Tahsilat tamamlanıp stok ayrımı çöktüğünde otomatik olarak RefundEngine üzerinden iptal çağırır.

## Kısmi Geri Alma Kilidi
Telafi adımı üç denemede de tamamlanamazsa saga durumu `COMPENSATION_STUCK` olarak işaretlenir ve `ERR7645` koduyla acil operasyon bileti açılır.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 14 saniye, bağlantı havuzu tavanı 26, saatlik oran limiti 16.500 istek ve pod bellek sınırı 480 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "bulkhead-proxy",
        "title": "BulkheadProxy Downstream Fault Isolation Pools",
        "domain": "backend",
        "language": "en",
        "entities": ["BulkheadProxy", "AlphaPosAdapter", "WebhookRelay", "SYS7751"],
        "relations": [
            ["BulkheadProxy", "isolates", "AlphaPosAdapter"],
            ["BulkheadProxy", "isolates", "WebhookRelay"],
        ],
        "content": """## Pool Partitioning
BulkheadProxy assigns isolated worker thread pools and bounded semaphore queues per external partner so a slow merchant webhook server never starves card authorization threads bound for AlphaPosAdapter.

## Fast-Fail Shedding
When a partner's isolated queue reaches 100% saturation for more than 2 seconds, incoming requests shed immediately with `SYS7751` instead of piling up memory in upstream callers.

## Operational Limits and SLA
This service enforces a default read timeout of 6.5 seconds, connection pool cap of 88, hourly rate limit of 145,000 requests, and pod memory ceiling of 352 MB.""",
    },

    # --- MCP, AI AGENTS & RAG (16 core docs) ---
    {
        "id": "mcp-protocol-core",
        "title": "MCP Protokol Çekirdeği: Host, Client, Server ve İlkeler",
        "domain": "ai-mcp",
        "language": "tr",
        "entities": ["McpHost", "McpClient", "McpServer", "StreamableHttp", "SYS1094"],
        "relations": [
            ["McpHost", "embeds", "McpClient"],
            ["McpClient", "connects_to", "McpServer"],
        ],
        "content": """## Mimari Roller
Model Context Protocol (MCP), yapay zekâ uygulamaları (McpHost) ile dış veri ve araç sağlayıcıları (McpServer) arasında tek bir JSON-RPC 2.0 sözleşmesi tanımlar. Host içindeki McpClient her sunucuyla 1:1 oturum tutar; yetenekler Tools, Resources ve Prompts olarak üçe ayrılır.

## Transport ve Log Tuzağı
Yerel süreçlerde `stdio`, uzak kurumsal sunucularda ise `StreamableHttp` (`POST /mcp` ve `Mcp-Session-Id`) kullanılır. Yerel `stdio` sunucusunda `stdout` kanalına düz log yazmak `SYS1094` protokol bozulmasına yol açar; tüm tanı logları `stderr` üzerinden basılmalıdır.

## Bağlam Limiti
Bu protokolde tek bir istemciye gereğinden fazla sunucu bağlandığında yüzlerce araç şeması bağlamı şişirir (tool bloat) ve modelin doğru aracı seçme oranı düşer.""",
    },
    {
        "id": "mcp-gateway-security",
        "title": "MCP Gateway OAuth 2.1, Tool RBAC and Secret Isolation",
        "domain": "ai-mcp",
        "language": "en",
        "entities": ["McpGateway", "VaultInjector", "AuditSink", "POL4031"],
        "relations": [
            ["McpGateway", "fetches_secrets_from", "VaultInjector"],
            ["McpGateway", "logs_to", "AuditSink"],
        ],
        "content": """## Trust Boundary
McpGateway sits between developer IDEs or autonomous agents and downstream MCP servers. Clients authenticate with corporate OAuth 2.1 PKCE tokens (or narrow workload identities for background agents) and never hold raw database or GitHub secrets.

## Dual-Stage RBAC
Policy is enforced twice: hidden tools are stripped from `tools/list`, and every `tools/call` is re-checked against role rules. Unauthorized or prompt-injected calls fail with `POL4031`. Approved calls receive backend credentials from VaultInjector server-side and emit structured events to AuditSink.

## Session Scaling
This control plane stores session metadata in shared Redis rather than process memory so multiple replicas scale horizontally without dropping active MCP sessions.""",
    },
    {
        "id": "vault-injector",
        "title": "VaultInjector Kısa Ömürlü Kimlik ve OBO Token Akışı",
        "domain": "ai-mcp",
        "language": "tr",
        "entities": ["VaultInjector", "McpGateway", "KmsSigner", "VAULT_LEASE_EXPIRED_401"],
        "relations": [
            ["VaultInjector", "signs_with", "KmsSigner"],
        ],
        "content": """## Sır İzolasyonu
VaultInjector, McpGateway tarafından onaylanan her araç çağrısı için hedef sistemin kimlik bilgisini bellek içi kısa ömürlü kiralamayla üretir. Geliştirici dizüstü bilgisayarlarında hiçbir kalıcı veritabanı şifresi tutulmaz.

## Kiralama ve Yenileme
Dinamik PostgreSQL kimlik bilgileri KmsSigner destekli kasa motorundan 15 dakikalık süreyle alınır. Süresi dolmuş bir kiralama kullanılmaya çalışılırsa `VAULT_LEASE_EXPIRED_401` döner ve gateway tek seferlik sessiz yenileme yapar.

## Denetim Maskelemesi
Bu bileşen hata yığınlarında ve HTTP izlerinde şifre veya Bearer token sızıntısını önlemek için tüm çıkış akışlarında otomatik redaksiyon filtresi uygular.""",
    },
    {
        "id": "audit-sink",
        "title": "AuditSink Structured Agent Telemetry and PII Masking",
        "domain": "ai-mcp",
        "language": "en",
        "entities": ["AuditSink", "McpGateway", "SiemArchive", "AUD8815"],
        "relations": [
            ["AuditSink", "ships_to", "SiemArchive"],
        ],
        "content": """## Immutable Agent Trail
Every tool invocation passing through McpGateway emits a JSON audit record to AuditSink containing actor subject, role, session ID, tool name, allow/deny decision, and latency in milliseconds. Records are streamed asynchronously to SiemArchive for compliance retention.

## PII Redaction
Before persisting tool arguments, regex and token detectors replace card PANs, Turkish TCKN numbers, emails, and SQL string literals with `AUD8815` placeholders.

## Operational Limits and SLA
This service enforces a default read timeout of 4 seconds, connection pool cap of 36, hourly rate limit of 90,000 requests, and pod memory ceiling of 640 MB.""",
    },
    {
        "id": "second-brain-memory",
        "title": "Second Brain MCP Yerel Hafıza ve SQLite FTS5 Arama",
        "domain": "ai-mcp",
        "language": "tr",
        "entities": ["SecondBrainMcp", "VaultMarkdown", "SqliteFts5Index", "BRAIN_SECRET_BLOCKED"],
        "relations": [
            ["SecondBrainMcp", "stores_in", "VaultMarkdown"],
            ["SecondBrainMcp", "indexes_with", "SqliteFts5Index"],
        ],
        "content": """## Yerel Hafıza Mimarisi
SecondBrainMcp, kodlama ajanlarının oturumlar ve farklı IDE'ler arasında bağlam kaybetmesini çözen yerel bir MCP sunucusudur. Tüm notlar `vault/*.md` altında Obsidian uyumlu düz Markdown (VaultMarkdown) olarak tutulur; arama motoru SqliteFts5Index üzerinde Unicode normalizasyonlu BM25 ve 1-hop graf bağlantıları kullanır.

## Güvenlik Kalkanları
Bir ajan API anahtarı, parola veya JWT kaydetmeye çalışırsa dahili sır filtresi işlemi `BRAIN_SECRET_BLOCKED` uyarısıyla reddeder. `visibility: private` notları ajan aramalarına hiç açılmaz.

## Arama Performansı
Bu yerel indeks harici embedding API'si olmadan yüzlerce çok dilli not arasında yaklaşık 1 ms gecikmeyle arama yapar ve istendiğinde Markdown dosyalarından sıfırdan yeniden üretilebilir.""",
    },
    {
        "id": "mcp-registry-spec",
        "title": "MCP Registry and server.json Manifest Specification",
        "domain": "ai-mcp",
        "language": "en",
        "entities": ["McpRegistry", "ServerJsonManifest", "McpPublisher", "REG_NAMESPACE_DENIED"],
        "relations": [
            ["McpPublisher", "submits_to", "McpRegistry"],
            ["McpRegistry", "validates", "ServerJsonManifest"],
        ],
        "content": """## Discovery Without Package Lock-In
McpRegistry (`registry.modelcontextprotocol.io`) is a metadata index rather than a replacement for npm, PyPI, or Docker Hub. Publishers submit a `server.json` (ServerJsonManifest) via McpPublisher describing local `packages` and hosted `remotes` endpoints.

## Ownership Enforcement
The `name` field requires reverse-DNS notation such as `io.github.username/server-name` backed by GitHub or DNS verification. Unverified namespaces are rejected with `REG_NAMESPACE_DENIED`, and version ranges like `^1.0.0` are disallowed in favor of exact semantic versions.

## Enterprise Sub-Registries
This specification allows organizations to mirror a curated subset of approved servers into private internal catalogs without modifying client discovery code.""",
    },
    {
        "id": "rag-chunking-pitfalls",
        "title": "RAG Parçalama (Chunking) Hataları ve Bağlam Kaybı",
        "domain": "ai-mcp",
        "language": "tr",
        "entities": ["ChunkPipeline", "ContextualEnricher", "ParentStore", "CHUNK_ORPHAN_PRONOUN"],
        "relations": [
            ["ChunkPipeline", "feeds", "ContextualEnricher"],
            ["ChunkPipeline", "links_to", "ParentStore"],
        ],
        "content": """## Sabit Uzunluklu Parçalamanın Zayıflığı
Belgeleri yalnızca karakter sayısına göre bölen basit ChunkPipeline kurulumları, alt bölümlerdeki zamirli ifadelerin ("bu servis", "yukarıdaki sınır") hangi bileşene ait olduğunu koparır. Değerlendirme raporlarında bu hata sınıfı `CHUNK_ORPHAN_PRONOUN` olarak etiketlenir.

## Bağlam Zenginleştirme
ContextualEnricher, her parçayı indekslemeden önce belgenin başlığı ve bölüm özetiyle 1-2 cümlelik bağlam öneki ekleyerek bu kopukluğu kapatır; ParentStore yaklaşımı ise küçük parçada arama yapıp modele üst bölümü verir.

## Örtüşme Ayarı
Bu akışta %15 civarı parça örtüşmesi (overlap) cümle ortası kopmaları azaltır ancak %30 üzerindeki örtüşme indeks boyutunu şişirip aynı paragrafı top-5 içinde tekrarlatır.""",
    },
    {
        "id": "rag-reranking-latency",
        "title": "Two-Stage Retrieval: Reranking Accuracy vs Latency Budget",
        "domain": "ai-mcp",
        "language": "en",
        "entities": ["HybridRetriever", "RerankerStage", "RrfFusion", "RERANK_BUDGET_EXCEEDED"],
        "relations": [
            ["HybridRetriever", "combines_with", "RrfFusion"],
            ["HybridRetriever", "passes_candidates_to", "RerankerStage"],
        ],
        "content": """## Two-Stage Pattern
Bi-encoder embeddings compress an entire paragraph into a single vector, losing fine-grained token interactions. HybridRetriever first merges BM25 and dense vector rankings via RrfFusion to pull the top 15–20 candidates, then hands them to RerankerStage for pairwise relevance scoring.

## Latency Trade-Off
While reranking consistently boosts MRR@5 and NDCG@5, calling a cross-encoder or LLM judge adds latency. Interactive search flows that surpass their SLA emit `RERANK_BUDGET_EXCEEDED` and fall back to the first-stage RRF ordering.

## Candidate Cutoff
This stage achieves most of its quality gain between top-10 and top-20 candidates; scoring 50+ passages triples latency with minimal recall improvement.""",
    },
    {
        "id": "agent-eval-harness",
        "title": "Ajan ve RAG Değerlendirme Metrikleri: Recall, MRR ve NDCG",
        "domain": "ai-mcp",
        "language": "tr",
        "entities": ["EvalHarness", "GoldenDataset", "JudgeModel", "EVAL_DRIFT_FAIL"],
        "relations": [
            ["EvalHarness", "loads", "GoldenDataset"],
            ["EvalHarness", "scores_with", "JudgeModel"],
        ],
        "content": """## Neden Önce Retrieval Ölçülür?
Bir RAG sistemi yanlış cevap verdiğinde sorun çoğu zaman dil modelinde değil, doğru belgeyi getiremeyen arama katmanındadır. EvalHarness, etiketli GoldenDataset üzerinde önce `Recall@5`, `MRR@5` ve `NDCG@5` ölçer; yanıt kalitesi ise ikinci adımda JudgeModel ile kontrol edilir.

## Regresyon Kapısı
Prompt, chunk boyutu veya embedding modeli değiştiğinde Recall@5 skoru taban çizgisinin %3 altına düşerse CI hattı `EVAL_DRIFT_FAIL` ile kırılır.

## Örneklem Büyüklüğü
Bu değerlendirme çerçevesi anlamlı karşılaştırma için soru kategorisi başına en az 20–25 etiketli sorgu önerir; 5 soruluk manuel testler istatistiksel gürültü üretir.""",
    },
    {
        "id": "llm-prompt-caching",
        "title": "LLM Context Caching and Token Cost Optimization",
        "domain": "ai-mcp",
        "language": "en",
        "entities": ["LlmAdapter", "PromptCache", "TokenMeter", "CACHE_PREFIX_MISS"],
        "relations": [
            ["LlmAdapter", "uses", "PromptCache"],
            ["LlmAdapter", "reports_to", "TokenMeter"],
        ],
        "content": """## Prefix Stability
Long system instructions, MCP tool schemas, and static policy docs should sit at the beginning of the prompt so PromptCache hits across consecutive turns. Injecting dynamic timestamps at the top invalidates the prefix and logs `CACHE_PREFIX_MISS`.

## Model Tiering
LlmAdapter routes high-volume tasks like query rewriting and reranking to Flash-tier models while reserving Pro-tier reasoning models for complex synthesis, reporting exact token counts to TokenMeter.

## Cache TTL
This caching layer keeps warm prompt prefixes alive for 5 minutes by default and cuts repeated input token bills by up to 75% on multi-turn agent workflows.""",
    },
    {
        "id": "prompt-injection-guard",
        "title": "PromptShield Dolaylı Enjeksiyon ve Araç Doğrulama Katmanı",
        "domain": "ai-mcp",
        "language": "tr",
        "entities": ["PromptShield", "McpGateway", "ContentSanitizer", "POL8124"],
        "relations": [
            ["PromptShield", "protects", "McpGateway"],
            ["PromptShield", "invokes", "ContentSanitizer"],
        ],
        "content": """## Dolaylı Enjeksiyon Riski
Ajanlar harici e-posta, PDF veya GitHub issue metinlerini okuduğunda belge içine gizlenmiş kötü amaçlı yönergeler modeli yetkisiz araç çağırmaya zorlayabilir. PromptShield tüm dış veri kaynaklarını ContentSanitizer üzerinden geçirip talimat benzeri dizileri işaretler.

## Zorunlu İnsan Onayı
Yüksek riskli yazma çağrısında dolaylı enjeksiyon skoru 0.80 üzerine çıkarsa yürütme durdurulur ve `POL8124` koduyla kullanıcıdan açık onay istenir.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 2 saniye, bağlantı havuzu tavanı 44, saatlik oran limiti 65.000 istek ve pod bellek sınırı 512 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "vector-index-hnsw",
        "title": "HnswVectorStore Approximate Nearest Neighbor Tuning",
        "domain": "ai-mcp",
        "language": "en",
        "entities": ["HnswVectorStore", "EmbeddingWorker", "MetadataFilter", "CFG8231"],
        "relations": [
            ["EmbeddingWorker", "upserts_into", "HnswVectorStore"],
            ["HnswVectorStore", "applies", "MetadataFilter"],
        ],
        "content": """## Graph Index Parameters
HnswVectorStore indexes 768-dimensional float16 vectors from EmbeddingWorker using `M=16` and `ef_construction=200` for balanced memory footprint and recall above 98% relative to brute-force exact search.

## Pre-Filter vs Post-Filter
When tenant isolation rules inside MetadataFilter match fewer than 5% of total chunks, post-filtering starves top-K results and triggers `CFG8231` warnings unless iterative filtered HNSW traversal is enabled.

## Operational Limits and SLA
This service enforces a default read timeout of 1.2 seconds, connection pool cap of 60, hourly rate limit of 210,000 requests, and pod memory ceiling of 2048 MB.""",
    },
    {
        "id": "embedding-drift-watcher",
        "title": "EmbeddingDriftWatcher Model Sürüm ve İndeks Geçişi",
        "domain": "ai-mcp",
        "language": "tr",
        "entities": ["EmbeddingDriftWatcher", "HnswVectorStore", "EvalHarness", "ALRT8340"],
        "relations": [
            ["EmbeddingDriftWatcher", "monitors", "HnswVectorStore"],
            ["EmbeddingDriftWatcher", "triggers", "EvalHarness"],
        ],
        "content": """## Vektör Uzayı Uyumsuzluğu
Farklı embedding sürümlerinden üretilen vektörler aynı indeks içinde karıştırıldığında kosinüs benzerliği anlamsızlaşır. EmbeddingDriftWatcher her koleksiyonun `model_version` ve boyut meta bilgisini zorunlu kılar ve sürüm değişiminde paralel gölge indeks (blue-green) kurar.

## Gölge Doğrulama Kapısı
Yeni indeks canlıya alınmadan önce EvalHarness üzerinde altın sorgular çalıştırılır; Recall@5 düşüşü %2 üzerinde kalırsa geçiş `ALRT8340` koduyla otomatik durdurulur.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 16 saniye, bağlantı havuzu tavanı 10, saatlik oran limiti 1.800 istek ve pod bellek sınırı 448 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "agent-sandbox-runner",
        "title": "AgentSandboxRunner Isolated Code Execution MicroVMs",
        "domain": "ai-mcp",
        "language": "en",
        "entities": ["AgentSandboxRunner", "McpGateway", "EgressFirewall", "POL8452"],
        "relations": [
            ["McpGateway", "dispatches_code_to", "AgentSandboxRunner"],
            ["AgentSandboxRunner", "enforces", "EgressFirewall"],
        ],
        "content": """## Ephemeral Compute Isolation
AgentSandboxRunner executes agent-generated Python and shell snippets inside short-lived Firecracker microVMs with read-only root filesystems and zero access to host environment variables or cloud metadata IPs.

## Egress Restriction
All outbound sockets pass through EgressFirewall. Any attempt to reach internal RFC-1918 addresses or unapproved external domains terminates the sandbox immediately with `POL8452`.

## Operational Limits and SLA
This service enforces a default read timeout of 35 seconds, connection pool cap of 18, hourly rate limit of 7,200 requests, and pod memory ceiling of 1536 MB.""",
    },
    {
        "id": "citation-verifier",
        "title": "CitationVerifier Kaynak Atıf ve Halüsinasyon Denetçisi",
        "domain": "ai-mcp",
        "language": "tr",
        "entities": ["CitationVerifier", "HybridRetriever", "LlmAdapter", "AUD8569"],
        "relations": [
            ["CitationVerifier", "checks_claims_against", "HybridRetriever"],
            ["CitationVerifier", "wraps", "LlmAdapter"],
        ],
        "content": """## İddia-Kaynak Eşleştirme
CitationVerifier, LlmAdapter tarafından üretilen son kullanıcı yanıtındaki her sayısal değeri ve politika iddiasını HybridRetriever'ın getirdiği ham metin parçalarıyla karşılaştırır.

## Desteksiz İddia İşaretleme
Yanıt içinde kaynak parçalarda geçmeyen bir zaman aşımı, komisyon oranı veya hata kodu tespit edilirse çıktı maskelenir ve `AUD8569` kaydıyla desteklenmeyen iddia raporu üretilir.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 5.5 saniye, bağlantı havuzu tavanı 34, saatlik oran limiti 28.000 istek ve pod bellek sınırı 512 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "semantic-cache-layer",
        "title": "SemanticCacheLayer Similarity-Based LLM Response Reuse",
        "domain": "ai-mcp",
        "language": "en",
        "entities": ["SemanticCacheLayer", "LlmAdapter", "VelocityCache", "CFG8673"],
        "relations": [
            ["LlmAdapter", "checks", "SemanticCacheLayer"],
            ["SemanticCacheLayer", "persists_in", "VelocityCache"],
        ],
        "content": """## Near-Duplicate Query Reuse
SemanticCacheLayer stores normalized query embeddings and validated answers inside VelocityCache so repeated FAQ and runbook questions bypass expensive generation calls when cosine similarity exceeds `0.96`.

## Stale Invalidation Rule
Whenever an underlying document version increments, associated cache keys are evicted asynchronously; serving a response whose source doc hash no longer matches emits `CFG8673` and forces a fresh generation.

## Operational Limits and SLA
This service enforces a default read timeout of 0.8 seconds, connection pool cap of 110, hourly rate limit of 260,000 requests, and pod memory ceiling of 384 MB.""",
    },

    # --- OBSERVABILITY, SECURITY & INFRASTRUCTURE (12 core docs) ---
    {
        "id": "otel-tracing-pipeline",
        "title": "OpenTelemetry Dağıtık İzleme ve Örnekleme Stratejisi",
        "domain": "infra",
        "language": "tr",
        "entities": ["TelemetryCollector", "TempoStore", "TailSampler", "OTEL_DROP_QUEUE_FULL"],
        "relations": [
            ["TelemetryCollector", "filters_via", "TailSampler"],
            ["TelemetryCollector", "exports_to", "TempoStore"],
        ],
        "content": """## Kuyruk Tabanlı Örnekleme
Yüksek trafikli ödeme servislerinde tüm başarılı izleri saklamak depolama maliyetini patlatır. TelemetryCollector gelen span'ları TailSampler üzerinden geçirerek tüm hatalı ve p95 üstü yavaş isteklerin %100'ünü, sağlıklı trafiğin ise yalnızca %5'ini TempoStore'a yazar.

## Geri Basınç Uyarısı
Toplayıcı bellek tamponu dolduğunda yeni span'lar düşürülür ve `OTEL_DROP_QUEUE_FULL` metriği artar.

## İlişkilendirme Başlığı
Bu izleme hattı tüm HTTP ve Kafka sınırlarında W3C `traceparent` başlığını taşır; 30 günden eski ham iz kayıtları otomatik silinir.""",
    },
    {
        "id": "k8s-hpa-scaling",
        "title": "Kubernetes HPA, Pod Disruption Budgets and Cold Starts",
        "domain": "infra",
        "language": "en",
        "entities": ["KubeHpa", "MetricsAdapter", "ReadinessProbe", "K8S_OOMKILLED_137"],
        "relations": [
            ["KubeHpa", "queries", "MetricsAdapter"],
        ],
        "content": """## Beyond CPU Scaling
CPU-only autoscaling reacts too slowly for I/O-bound payment gateways and LLM proxies. KubeHpa reads custom queue depth and active in-flight request metrics from MetricsAdapter to scale replicas ahead of saturation.

## Memory Protection
Pods exceeding their cgroup memory limit terminate abruptly with `K8S_OOMKILLED_137`. Every stateful worker defines a PodDisruptionBudget keeping at least 2 replicas online during node drains, and ReadinessProbe verifies downstream DB connectivity before joining service endpoints.

## Operational Limits and SLA
This service enforces a default read timeout of 6 seconds, connection pool cap of 16, hourly rate limit of 6,000 requests, and pod memory ceiling of 320 MB.""",
    },
    {
        "id": "ci-docker-caching",
        "title": "CI/CD Docker BuildKit Önbellekleme ve Derleme Hızı",
        "domain": "infra",
        "language": "tr",
        "entities": ["CiRunner", "BuildKitCache", "ContainerRegistry", "CI_CACHE_MISS_LAYER"],
        "relations": [
            ["CiRunner", "pushes_to", "ContainerRegistry"],
            ["CiRunner", "uses", "BuildKitCache"],
        ],
        "content": """## Katman Sırası ve Monorepo Önbelleği
Çok aşamalı Dockerfile'larda `package.json` veya `uv.lock` kopyalanmadan tüm kaynak kodun eklenmesi her commit'te bağımlılık kurulumunu sıfırdan tetikler ve `CI_CACHE_MISS_LAYER` uyarısı üretir. CiRunner, BuildKitCache ile uzak kayıt defterinde inline katman önbelleği saklar.

## Görüntü Güvenliği
Üretim imajları distroless taban üzerinde root olmayan kullanıcıyla paketlenir ve ContainerRegistry'ye itilmeden önce SBOM ve kritik CVE taramasından geçer.

## Derleme Süresi Hedefi
Bu CI hattı sıcak önbellekle ortalama 4 dakikada derlemeyi bitirir; 15 dakikayı aşan işler otomatik zaman aşımına uğrar.""",
    },
    {
        "id": "tls-cert-rotation",
        "title": "Automated mTLS Certificate Rotation with CertManager",
        "domain": "infra",
        "language": "en",
        "entities": ["CertManager", "InternalCa", "EdgeGateway", "TLS_CERT_EXPIRING_7D"],
        "relations": [
            ["CertManager", "requests_from", "InternalCa"],
            ["CertManager", "updates", "EdgeGateway"],
        ],
        "content": """## Zero-Touch Renewal
Manual TLS renewal inevitably leads to weekend outages. CertManager requests short-lived leaf certificates from InternalCa and hot-reloads secrets into EdgeGateway and internal mesh proxies without restarting pods.

## Expiry Alerting
Certificates renew automatically at two-thirds of their lifetime. If any leaf certificate drops below 7 days remaining, monitoring fires `TLS_CERT_EXPIRING_7D` as a high-priority page.

## Validity Window
This PKI policy issues 30-day leaf certificates for internal mTLS workloads using ECDSA P-256 keys and rejects RSA keys shorter than 2048 bits.""",
    },
    {
        "id": "secret-scanning-ci",
        "title": "Git Sır Tarama ve Pre-Commit Güvenlik Kapıları",
        "domain": "infra",
        "language": "tr",
        "entities": ["SecretScanner", "CiRunner", "KmsSigner", "SEC_LEAK_BLOCK_COMMIT"],
        "relations": [
            ["CiRunner", "runs", "SecretScanner"],
        ],
        "content": """## Sızıntıyı Kaynakta Engelleme
API anahtarlarının Git geçmişine bir kez girmesi, sonraki commit'te silinse bile anahtarın geçersiz kılınmasını gerektirir. SecretScanner hem yerel pre-commit kancasında hem CiRunner üzerinde yüksek entropili dizeleri ve sağlayıcı öneklerini (`AIza`, `gho_`, `sk-`) tarar.

## Engelleme Kuralı
Eşleşme bulunduğunda push `SEC_LEAK_BLOCK_COMMIT` koduyla durdurulur; gerçek test verisi için sentetik sahte anahtarlar yalnızca `.allowlist` desenleriyle istisna tutulabilir.

## Çalışma Süresi
Bu tarayıcı yerel commit sırasında yalnızca değişen diff satırlarını denetlediği için 300 ms altında tamamlanır.""",
    },
    {
        "id": "incident-postmortem-runbook",
        "title": "Blameless Incident Response and Postmortem Playbook",
        "domain": "infra",
        "language": "en",
        "entities": ["IncidentCommander", "TelemetryCollector", "StatusPage", "SEV1_ACK_5MIN"],
        "relations": [
            ["IncidentCommander", "monitors", "TelemetryCollector"],
            ["IncidentCommander", "updates", "StatusPage"],
        ],
        "content": """## Severity and Response SLA
Payment processing outages and authentication failures are classified as SEV-1. On-call engineers must acknowledge alerts within 5 minutes (`SEV1_ACK_5MIN`), appoint an IncidentCommander, and publish customer updates on StatusPage every 30 minutes while reading live error metrics from TelemetryCollector.

## Postmortem Discipline
Every SEV-1 and SEV-2 incident produces a blameless postmortem within 48 business hours documenting timeline, root cause, contributing factors, and tracked corrective tickets.

## Action Item Tracking
This runbook requires all high-priority remediation tasks from a postmortem to be prioritized into the very next sprint before new feature work starts.""",
    },
    {
        "id": "dr-failover-drill",
        "title": "DisasterRecoveryDrill Çok Bölge Yük Devri ve RPO Hedefi",
        "domain": "infra",
        "language": "tr",
        "entities": ["DrOrchestrator", "WalArchive", "PostgresPrimary", "SYS9107"],
        "relations": [
            ["DrOrchestrator", "restores_from", "WalArchive"],
            ["DrOrchestrator", "promotes_standby_for", "PostgresPrimary"],
        ],
        "content": """## Çeyreklik Yük Devri Tatbikatı
DrOrchestrator her çeyrekte İstanbul birincil bölgesinden Ankara ikincil bölgesine kontrollü DNS ve veritabanı yük devri tatbikatı yürütür. Hedef RPO 30 saniye altı, tam servis dönüş süresi (RTO) ise 12 dakika altındadır.

## Bölünmüş Beyin Koruması
Yük devri sırasında eski birincil bölgeye yanlışlıkla yazma yapılmasını önlemek için STONITH çiti uygulanır; kilit doğrulanamazsa terfi `SYS9107` hatasıyla durdurulur.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 40 saniye, bağlantı havuzu tavanı 8, saatlik oran limiti 600 istek ve pod bellek sınırı 768 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "dns-anycast-health",
        "title": "AnycastHealthProbe Multi-POP BGP Traffic Steering",
        "domain": "infra",
        "language": "en",
        "entities": ["AnycastHealthProbe", "EdgeGateway", "StatusPage", "ALRT9215"],
        "relations": [
            ["AnycastHealthProbe", "probes", "EdgeGateway"],
            ["AnycastHealthProbe", "notifies", "StatusPage"],
        ],
        "content": """## Automated Route Withdrawal
AnycastHealthProbe sends synthetic TLS health checks to every regional EdgeGateway POP every 5 seconds. Three consecutive probe failures withdraw the affected POP's BGP route automatically within 15 seconds.

## Flap Suppression
To prevent global BGP oscillation during intermittent ISP packet loss, a withdrawn POP must pass 12 clean checks before re-advertising; repeated oscillations within 10 minutes trigger `ALRT9215` and lock manual review.

## Operational Limits and SLA
This service enforces a default read timeout of 2.2 seconds, connection pool cap of 64, hourly rate limit of 180,000 requests, and pod memory ceiling of 192 MB.""",
    },
    {
        "id": "k8s-network-policy",
        "title": "CiliumNetPolicy Sıfır Güven Pod Ağ İzolasyonu",
        "domain": "infra",
        "language": "tr",
        "entities": ["CiliumNetPolicy", "TokenVaultPci", "AuditSink", "POL9328"],
        "relations": [
            ["CiliumNetPolicy", "isolates", "TokenVaultPci"],
            ["CiliumNetPolicy", "exports_drops_to", "AuditSink"],
        ],
        "content": """## Varsayılan Reddetme Modeli
CiliumNetPolicy, ödeme ve PCI ad alanlarındaki tüm pod'lar için varsayılan `deny-all` giriş/çıkış kuralları uygular; yalnızca SPIFFE kimliği doğrulanmış servisler arası L7 izin listesi açık tutulur.

## Düşürülen Paket Denetimi
İzinsiz bir pod TokenVaultPci ağına TCP bağlantısı açmaya çalıştığında eBPF veri düzlemi paketi düşürür ve `POL9328` güvenlik olayını AuditSink hattına gönderir.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 1.8 saniye, bağlantı havuzu tavanı 52, saatlik oran limiti 130.000 istek ve pod bellek sınırı 384 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "terraform-drift-bot",
        "title": "TerraformDriftBot Infrastructure-as-Code Reconciliation",
        "domain": "infra",
        "language": "en",
        "entities": ["TerraformDriftBot", "CiRunner", "StatusPage", "CFG9439"],
        "relations": [
            ["TerraformDriftBot", "runs_on", "CiRunner"],
        ],
        "content": """## Console Change Detection
TerraformDriftBot runs scheduled `terraform plan -detailed-exitcode` checks every 6 hours across production VPC, IAM, and RDS modules via CiRunner to catch emergency console clicks before they diverge permanently from Git.

## Protected Resource Lock
Manual security group edits on production database subnets trigger `CFG9439` and open a mandatory reconciliation PR rather than silently reverting live traffic rules.

## Operational Limits and SLA
This service enforces a default read timeout of 50 seconds, connection pool cap of 6, hourly rate limit of 360 requests, and pod memory ceiling of 512 MB.""",
    },
    {
        "id": "log-retention-tiering",
        "title": "LogTieringWorker Sıcak/Soğuk Günlük Yaşam Döngüsü",
        "domain": "infra",
        "language": "tr",
        "entities": ["LogTieringWorker", "SiemArchive", "AuditSink", "CFG9544"],
        "relations": [
            ["LogTieringWorker", "compacts_from", "AuditSink"],
            ["LogTieringWorker", "archives_into", "SiemArchive"],
        ],
        "content": """## Depolama Maliyeti Katmanlaması
LogTieringWorker, AuditSink üzerinden toplanan yüksek hacimli JSON uygulama günlüklerini ilk 14 gün sıcak NVMe indekslerinde tutar, ardından zstd sıkıştırmasıyla SiemArchive nesne deposuna aktarır.

## Yasal Saklama Kilidi
Finansal denetim kapsamındaki günlük dilimleri WORM nesne kilidi olmadan silinmeye çalışılırsa iş durur ve `CFG9544` uyumluluk ihlali kaydı düşülür.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı 28 saniye, bağlantı havuzu tavanı 16, saatlik oran limiti 4.500 istek ve pod bellek sınırı 1152 MB olarak sabitlenmiştir.""",
    },
    {
        "id": "chaos-fault-injector",
        "title": "ChaosFaultInjector Controlled Latency and Packet Drop Drills",
        "domain": "infra",
        "language": "en",
        "entities": ["ChaosFaultInjector", "GrpcMesh", "CanaryGuard", "SYS9653"],
        "relations": [
            ["ChaosFaultInjector", "injects_into", "GrpcMesh"],
            ["ChaosFaultInjector", "aborts_on", "CanaryGuard"],
        ],
        "content": """## GameDay Resilience Testing
ChaosFaultInjector introduces bounded 300 ms latency and 2% synthetic timeouts on staging and shadow GrpcMesh routes to prove deadline propagation and circuit breakers degrade cleanly under stress.

## Automatic Safety Abort
If CanaryGuard detects real customer 5xx rates rising above 0.25% during an experiment, fault injection halts immediately with `SYS9653` and restores baseline mesh routing within 3 seconds.

## Operational Limits and SLA
This service enforces a default read timeout of 3.2 seconds, connection pool cap of 20, hourly rate limit of 5,400 requests, and pod memory ceiling of 256 MB.""",
    },
]


# =============================================================================
# DETERMINISTIC HARD-DISTRACTOR GENERATORS (340 docs -> 1,020 chunks)
# Carefully guarantees ZERO collision with any target error code or core doc ID.
# =============================================================================

TARGET_CODES = {
    "ERR4091", "ERR5042", "ERR9014", "CFG7204", "ERR5008", "ERR4012",
    "ALRT6019", "ALRT7712", "ERR5503", "POL4031", "SYS1094", "AUD8815",
    "ERR6104", "ERR6209", "ERR6318", "ERR6411", "ERR6527", "ERR6634",
    "POL7108", "CFG7319", "ALRT7422", "ALRT7536", "ERR7645", "SYS7751",
    "POL8124", "CFG8231", "ALRT8340", "POL8452", "AUD8569", "CFG8673",
    "SYS9107", "ALRT9215", "POL9328", "CFG9439", "CFG9544", "SYS9653",
}


def build_near_neighbor_incident_distractors() -> list[dict]:
    """120 high-similarity error/incident runbooks with adjacent opaque codes (360 chunks)."""
    # Neighboring code families right next to target codes to challenge dense embeddings!
    code_seeds = [
        ("ERR4090", "ERR4092", "ERR4093", "fintech", "tr", "Takas ön kontrolü", "clearing_staging"),
        ("ERR5041", "ERR5043", "ERR5044", "fintech", "tr", "Banka bağlantısı ısıtma", "pos_standby_pool"),
        ("ERR9013", "ERR9015", "ERR9016", "fintech", "en", "BIN velocity cold cache", "velocity_snapshots"),
        ("CFG7203", "CFG7205", "CFG7206", "fintech", "en", "Idempotency header skew", "replay_buckets"),
        ("ERR5007", "ERR5009", "ERR5010", "fintech", "en", "Currency rounding drift", "journal_staging"),
        ("ERR4011", "ERR4013", "ERR4014", "fintech", "tr", "Callback zaman damgası sapması", "pos_nonce_cache"),
        ("ALRT6018", "ALRT6020", "ALRT6021", "backend", "en", "Outbox relay worker heartbeat", "outbox_archive"),
        ("ALRT7711", "ALRT7713", "ALRT7714", "backend", "tr", "WAL sıkıştırma gecikmesi", "pg_stat_slots"),
        ("ERR5502", "ERR5504", "ERR5505", "backend", "tr", "Şema göçü indeks ön denetimi", "migration_history"),
        ("POL4030", "POL4032", "POL4033", "ai-mcp", "en", "MCP scope token expiry", "mcp_acl_cache"),
        ("SYS1093", "SYS1095", "SYS1096", "ai-mcp", "tr", "MCP JSON-RPC çerçeve boyutu", "stdio_frame_buf"),
        ("AUD8814", "AUD8816", "AUD8817", "ai-mcp", "en", "Audit pipeline batch flush", "audit_spool_dir"),
        ("ERR6103", "ERR6105", "ERR6106", "fintech", "tr", "ISO-8583 echo heartbeat", "switch_keepalive"),
        ("ERR6208", "ERR6210", "ERR6211", "fintech", "en", "HSM session key warmup", "hsm_slot_metrics"),
        ("ERR6317", "ERR6319", "ERR6320", "fintech", "tr", "İtiraz dosya ek boyutu", "evidence_thumbs"),
        ("ERR6410", "ERR6412", "ERR6413", "fintech", "en", "BIN feed gzip checksum", "bin_delta_stage"),
        ("ERR6526", "ERR6528", "ERR6529", "fintech", "tr", "FAST aktarım pencere kapanışı", "payout_queue_v2"),
        ("ERR6633", "ERR6635", "ERR6636", "fintech", "en", "Token format check digit", "cde_audit_ring"),
        ("POL7107", "POL7109", "POL7110", "backend", "tr", "Burst kova yenileme hızı", "quota_bucket_v3"),
        ("CFG7318", "CFG7320", "CFG7321", "backend", "en", "Avro enum default lint", "schema_cache_dir"),
        ("ALRT7421", "ALRT7423", "ALRT7424", "backend", "tr", "Okuma kopyası havuz ağırlığı", "replica_probe_log"),
        ("ALRT7535", "ALRT7537", "ALRT7538", "backend", "en", "CDC snapshot chunk pause", "cdc_offset_store"),
        ("ERR7644", "ERR7646", "ERR7647", "backend", "tr", "Saga zamanlayıcı kilit devri", "saga_timers_tbl"),
        ("SYS7750", "SYS7752", "SYS7753", "backend", "en", "Bulkhead semaphore refill", "partner_pool_stat"),
        ("POL8123", "POL8125", "POL8126", "ai-mcp", "tr", "Dolaylı metin temizleme eşiği", "sanitizer_rules"),
        ("CFG8230", "CFG8232", "CFG8233", "ai-mcp", "en", "HNSW segment compaction", "vector_shards_v2"),
        ("ALRT8339", "ALRT8341", "ALRT8342", "ai-mcp", "tr", "Gölge indeks boyut farkı", "embed_meta_tbl"),
        ("POL8451", "POL8453", "POL8454", "ai-mcp", "en", "MicroVM rootfs quota guard", "sandbox_cgroups"),
        ("AUD8568", "AUD8570", "AUD8571", "ai-mcp", "tr", "Atıf span eşleme zaman aşımı", "citation_spans"),
        ("CFG8672", "CFG8674", "CFG8675", "ai-mcp", "en", "Semantic cache TTL jitter", "cache_bloom_v1"),
        ("SYS9106", "SYS9108", "SYS9109", "infra", "tr", "DR yedek DNS ağırlık kontrolü", "dr_dns_weights"),
        ("ALRT9214", "ALRT9216", "ALRT9217", "infra", "en", "Anycast synthetic TLS jitter", "pop_probe_ring"),
        ("POL9327", "POL9329", "POL9330", "infra", "tr", "Cilium L7 HTTP başlık filtresi", "ebpf_drop_ring"),
        ("CFG9438", "CFG9440", "CFG9441", "infra", "en", "Terraform state lock timeout", "tf_lock_leases"),
        ("CFG9543", "CFG9545", "CFG9546", "infra", "tr", "Soğuk arşiv parça doğrulama", "cold_manifest_v4"),
        ("SYS9652", "SYS9654", "SYS9655", "infra", "en", "Chaos staging schedule window", "fault_plan_log"),
        ("ERR3101", "ERR3102", "ERR3103", "fintech", "tr", "Komisyon tablosu geçerlilik tarihi", "commission_tiers"),
        ("ERR3201", "ERR3202", "ERR3203", "backend", "en", "gRPC keepalive ping backoff", "mesh_ping_stats"),
        ("POL3301", "POL3302", "POL3303", "ai-mcp", "tr", "MCP araç şema sürüm uyuşmazlığı", "tool_schema_reg"),
        ("ALRT3401", "ALRT3402", "ALRT3403", "infra", "en", "Node disk inode pressure warning", "kube_node_stat"),
    ]

    docs: list[dict] = []
    idx = 0
    for c1, c2, c3, domain, lang, topic, table_ref in code_seeds:
        for variant_i, code in enumerate((c1, c2, c3), start=1):
            assert code not in TARGET_CODES, f"Distractor code collided with target: {code}"
            idx += 1
            doc_id = f"inc-catalog-{idx:03d}"
            svc = f"AuxCatalogNode{idx:03d}"
            if lang == "tr":
                content = f"""## Olay Bağlamı
{svc} bileşeni {topic} aşamasında yardımcı ön doğrulama görevini yürütür. Bu kayıt yalnızca yan operasyon kataloğu ({table_ref}) için izleme referansı sağlar ve çekirdek yönlendirme kararını değiştirmez.

## Hata Kodu ve Aksiyon
Eşik sapması algılandığında `{code}` uyarı kaydı üretilir ve ilgili `{table_ref}` yardımcı tablosu salt-okunur inceleme moduna alınır. Varyant #{variant_i} kapsamında iki ardışık sağlıklı döngü sonrası alarm kendiliğinden kapanır.

## İnceleme Notları
Bu yardımcı kayıt haftalık operasyon özetinde raporlanır; otomatik sayfa uyarısı üretmez ve 14 gün sonunda soğuk arşive taşınır."""
                title = f"{svc}: {code} Yardımcı Olay Katalog Kaydı ({topic})"
            else:
                content = f"""## Incident Context
{svc} runs auxiliary pre-flight checks during {topic}. This catalog entry tracks secondary operational telemetry inside `{table_ref}` without altering primary core routing or authorization rules.

## Error Code and Remediation
When threshold variance exceeds baseline, the worker emits `{code}` and marks `{table_ref}` for non-blocking diagnostics. Under variant #{variant_i}, two clean health cycles clear the advisory automatically.

## Review Cadence
This secondary catalog note rolls up into weekly engineering triage digests, does not wake on-call responders, and expires to cold archives after 14 days."""
                title = f"{svc}: {code} Auxiliary Incident Catalog ({topic})"

            docs.append(
                {
                    "id": doc_id,
                    "title": title,
                    "domain": domain,
                    "language": lang,
                    "entities": [svc, code, table_ref],
                    "relations": [[svc, "records_in", table_ref]],
                    "content": content,
                }
            )
    return docs  # 40 * 3 = 120 docs (360 chunks)


def build_operational_changelog_distractors() -> list[dict]:
    """120 realistic TR & EN weekly release notes, postmortems, and capacity reviews (360 chunks)."""
    themes = [
        ("fintech", "tr", "Sanal POS Kart Akışı", "taksit matrisi", "BIN önbelleği", "provizyon kuyruğu"),
        ("fintech", "en", "Card Settlement & Clearing", "merchant payout batch", "FX rounding helper", "clearing ledger view"),
        ("fintech", "tr", "3DS Doğrulama ve Risk", "cihaz parmak izi", "kural motoru ağırlığı", "inceleme ekranı"),
        ("fintech", "en", "Webhook & Refund Operations", "merchant callback retry", "partial refund audit", "dispute attachment zip"),
        ("backend", "tr", "PostgreSQL ve Bağlantı Havuzu", "autovacuum maliyeti", "okuma kopyası ağırlığı", "indeks bakım penceresi"),
        ("backend", "en", "Kafka & Outbox Throughput", "partition rebalance tuning", "consumer prefetch batch", "dead-letter triage UI"),
        ("backend", "tr", "Redis ve Dağıtık Kilitleme", "anahtar ön eki temizliği", "sentinel izleme aralığı", "bellek parçalanma oranı"),
        ("backend", "en", "gRPC Mesh & Migration Safety", "keepalive idle timeout", "expand-contract checklist", "canary metric scrape"),
        ("ai-mcp", "tr", "MCP Sunucu ve Ajan Araçları", "araç şema boyutu", "yerel oturum günlüğü", "bağlam penceresi bütçesi"),
        ("ai-mcp", "en", "RAG Retrieval & Evaluation", "chunk overlap telemetry", "reranker batch sizing", "embedding index warmup"),
        ("infra", "tr", "Kubernetes ve Gözlemlenebilirlik", "pod açılış gecikmesi", "span kuyruk boyutu", "BuildKit katman boyutu"),
        ("infra", "en", "mTLS Security & DR Readiness", "leaf cert renewal log", "egress firewall rule diff", "regional failover checklist"),
    ]

    docs: list[dict] = []
    for i in range(120):
        domain, lang, area, term_a, term_b, term_c = themes[i % len(themes)]
        week = (i % 48) + 1
        quarter = ((week - 1) // 12) + 1
        release_tag = f"rel-2026-q{quarter}-w{week:02d}-{i + 1:03d}"
        doc_id = f"ops-log-{i + 1:03d}"
        team = f"PlatformSquad{(i % 6) + 1}"

        if lang == "tr":
            title = f"Haftalık Sürüm ve Kapasite Özeti ({release_tag}): {area}"
            content = f"""## Sürüm Özeti
{team} ekibi {release_tag} penceresinde {area} alanında bakım güncellemeleri yayınladı. Bu sürümde {term_a} için metrik etiketleri sadeleştirildi ve {term_b} izleme panolarına p90 gecikme grafiği eklendi.

## Gözlenen Metrikler
Hafta içi pik trafikte {term_c} tarafında bellek kullanımı %{(i % 19) + 42} bandında sabit kaldı. Herhangi bir çekirdek hata kodu veya acil geri alma tetiklenmedi; yalnızca staging ortamında sentetik yük testi koşturuldu.

## Sonraki Hafta Planı
Bir sonraki bakım penceresinde eski telemetri panoları arşivlenecek ve {term_a} için gereksiz debug günlükleri kapatılacaktır."""
        else:
            title = f"Weekly Release & Capacity Digest ({release_tag}): {area}"
            content = f"""## Release Summary
{team} shipped routine maintenance updates for {area} during window {release_tag}. Label cardinality on {term_a} dashboards was reduced and a p90 trend panel was added for {term_b} monitoring.

## Observed Telemetry
During weekday peak load, memory utilization across {term_c} stayed steady around {(i % 19) + 42}%. Zero production incidents or emergency rollbacks occurred; synthetic load verification completed cleanly in staging.

## Next Sprint Follow-Up
In the upcoming maintenance window, deprecated alert rules will be pruned and verbose debug logging on {term_a} will be dialed back to info level."""

        docs.append(
            {
                "id": doc_id,
                "title": title,
                "domain": domain,
                "language": lang,
                "entities": [team, release_tag],
                "relations": [[team, "published", release_tag]],
                "content": content,
            }
        )
    return docs  # 120 docs (360 chunks)


def build_auxiliary_sla_distractors() -> list[dict]:
    """100 auxiliary microservices sharing the exact standardized #c2 SLA template (300 chunks)."""
    tr_services = [
        ("InvoiceMailer", "fintech", "e-fatura PDF eklerini üye işyerlerine e-posta ile ileten"),
        ("ReceiptPdfBuilder", "fintech", "işlem dekontlarını şablon motoruyla PDF çıktısına çeviren"),
        ("CurrencyFeedSync", "fintech", "TCMB ve piyasa döviz kurlarını saatlik önbelleğe alan"),
        ("MerchantPortalBff", "fintech", "üye işyeri yönetim paneli için özet grafik verisi toplayan"),
        ("KycDocumentProxy", "fintech", "kimlik ve imza sirküleri taramalarını nesne depolamaya aktaran"),
        ("SftpClearingRelay", "fintech", "banka SFTP dizinlerinden gün sonu özet dosyalarını çeken"),
        ("InstallmentCalcApi", "fintech", "sepet tutarına göre taksit vade farkı ön izlemesi dönen"),
        ("LoyaltyPointsEngine", "fintech", "kampanya puan kazanım ve harcama bakiyesini hesaplayan"),
        ("MerchantOnboardingApi", "fintech", "yeni üye işyeri başvuru formlarını doğrulayan"),
        ("PosTerminalRegistry", "fintech", "fiziksel ve sanal terminal seri numaralarını takip eden"),
        ("VatReportGenerator", "fintech", "aylık komisyon KDV icmal raporlarını CSV olarak hazırlayan"),
        ("BlacklistSyncJob", "fintech", "harici yaptırım listelerini gece taramasıyla güncelleyen"),
        ("BillingCycleCron", "fintech", "aylık abonelik yenileme kuyruğunu planlayan"),
        ("MerchantNotifySms", "fintech", "operasyonel OTP ve bilgilendirme SMS mesajlarını gönderen"),
        ("CardArtCdnProxy", "fintech", "banka kart görsellerini kenar önbellekten servis eden"),
        ("SessionRevoker", "backend", "süresi dolan kullanıcı yenileme belirteçlerini iptal eden"),
        ("ConfigSnapshotApi", "backend", "uygulama başlatma sırasında salt-okunur ayar paketi dağıtan"),
        ("CronLockLease", "backend", "zamanlanmış görevlerin tek pod üzerinde çalışmasını sağlayan"),
        ("ExportCsvWorker", "backend", "büyük tablo dışa aktarımlarını arka planda sıkıştıran"),
        ("WebhookTestEcho", "backend", "geliştirici sandbox ortamında test callback yanıtı üreten"),
        ("HealthAggregator", "backend", "alt servislerin canlılık uç noktalarını tek ekranda birleştiren"),
        ("PayloadArchiveJob", "backend", "eski HTTP istek özetlerini soğuk depoya taşıyan"),
        ("TenantQuotaSync", "backend", "üye işyeri paket limitlerini önbellekle eşitleyen"),
        ("IdGeneratorNode", "backend", "zaman sıralı benzersiz işlem kimlikleri üreten"),
        ("LocaleBundleApi", "backend", "çok dilli hata metinlerini istemcilere servis eden"),
        ("StaticAssetSigner", "backend", "geçici imzalı dosya indirme bağlantıları oluşturan"),
        ("SearchSuggestApi", "backend", "panel arama kutusu için otomatik tamamlama öneren"),
        ("ReportEmailer", "backend", "zamanlanmış finans özetlerini ekip listesine yollayan"),
        ("PromptTemplateStore", "ai-mcp", "sürümlenmiş sistem prompt şablonlarını salt-okunur sunan"),
        ("TokenUsageRollup", "ai-mcp", "ekip bazlı günlük LLM token özetlerini toplayan"),
        ("EvalDatasetViewer", "ai-mcp", "altın test setindeki sorgu etiketlerini görüntüleyen"),
        ("ToolCatalogCache", "ai-mcp", "onaylı iç MCP sunucu açıklamalarını önbellekte tutan"),
        ("DocIngestPoller", "ai-mcp", "Confluence ve Git depolarındaki yeni Markdown değişikliklerini tarayan"),
        ("ChunkPreviewApi", "ai-mcp", "geliştiricilerin belge parçalama sınırlarını görmesini sağlayan"),
        ("FeedbackCollector", "ai-mcp", "kullanıcıların yanıt beğenme/beğenmeme işaretlerini kaydeden"),
        ("EmbeddingWarmupJob", "ai-mcp", "sık sorulan terimlerin vektör önbelleğini önceden ısıtan"),
        ("ModelHealthProbe", "ai-mcp", "harici LLM uç noktalarının erişilebilirliğini ölçen"),
        ("GuardrailRuleSync", "ai-mcp", "PII maskeleme düzenli ifadelerini pod'lara dağıtan"),
        ("BackupVerifyCron", "infra", "haftalık PostgreSQL yedeklerinin geri yükleme bütünlüğünü doğrulayan"),
        ("CertExpiryWatcher", "infra", "alan adı SSL bitiş tarihlerini günlük raporlayan"),
        ("ImageTagPruner", "infra", "kayıt defterindeki kullanılmayan eski test imajlarını temizleyen"),
        ("KubeEventShipper", "infra", "küme pod yeniden başlama olaylarını günlük deposuna aktaran"),
        ("NodeDrainHelper", "infra", "bakım penceresinde iş yüklerini düzenli boşaltan"),
        ("CostAllocationJob", "infra", "ad alanı bazında bulut CPU/RAM maliyetini etiketleyen"),
        ("DnsRecordAuditor", "infra", "yetkisiz alt alan adı değişikliklerini günlük kontrol eden"),
        ("SshBastionLogger", "infra", "geçici bakım oturumu kayıtlarını merkezileştiren"),
        ("RegistryMirrorSync", "infra", "temel konteyner imajlarını iç kayıt defterine kopyalayan"),
        ("SyntheticPingBot", "infra", "kamuya açık durum sayfası için dış gecikme ölçümü yapan"),
        ("AlertSilenceApi", "infra", "planlı bakım sırasında alarm susturma pencerelerini yöneten"),
        ("MetricLabelLinter", "infra", "yüksek kardinaliteli Prometheus metriklerini tespit eden"),
    ]

    en_services = [
        ("FxRateCache", "fintech", "caches intraday foreign exchange conversion quotes for settlement previews"),
        ("StatementPdfWorker", "fintech", "renders monthly merchant account statements into signed PDF archives"),
        ("CardSchemeNoticeBot", "fintech", "parses quarterly Visa and Mastercard compliance bulletin feeds"),
        ("MerchantFeeSimulator", "fintech", "estimates blended interchange and acquirer fees for sales quotes"),
        ("PayoutReceiptMailer", "fintech", "dispatches confirmed bank transfer receipts to merchant finance teams"),
        ("SubMerchantSync", "fintech", "synchronizes marketplace sub-merchant verification states across ledgers"),
        ("DisputeDocUploader", "fintech", "validates PDF mime types and page counts for chargeback attachments"),
        ("InstallmentBannerApi", "fintech", "serves lightweight installment badge JSON to checkout widgets"),
        ("PosHeartbeatMonitor", "fintech", "tracks idle keepalive counters across physical merchant terminals"),
        ("TaxIdLookupProxy", "fintech", "caches corporate tax identification checks during merchant onboarding"),
        ("DailyVolumeRollup", "fintech", "aggregates hourly gross payment volume counters for executive dashboards"),
        ("PromoCodeValidator", "fintech", "verifies campaign eligibility rules before checkout discount application"),
        ("CardBinStatsJob", "fintech", "computes issuer authorization approval ratios across rolling 7-day windows"),
        ("ClearingFileArchiver", "fintech", "encrypts and stores historical clearing exports in cold object buckets"),
        ("SandboxFakerApi", "fintech", "simulates deterministic test card responses in non-production environments"),
        ("GraphqlBffEdge", "backend", "stitches read-only profile and order summaries for mobile clients"),
        ("AsyncExportQueue", "backend", "streams filtered CSV reports to pre-signed download links"),
        ("ConfigFlagMirror", "backend", "replicates non-sensitive runtime flags to regional edge caches"),
        ("ShortLinkResolver", "backend", "resolves expiring payment link slugs with click telemetry"),
        ("WebhookReplayCli", "backend", "replays filtered historical webhook payloads for staging tests"),
        ("DbStatsCollector", "backend", "scrapes table bloat and index hit ratios for capacity dashboards"),
        ("QueueDepthExporter", "backend", "exposes per-partition consumer lag gauges to Prometheus"),
        ("TenantThemeService", "backend", "serves custom merchant checkout logos and monochrome themes"),
        ("ClockSkewWatcher", "backend", "alerts when worker NTP drift exceeds 250 milliseconds"),
        ("IdempotencyPruner", "backend", "sweeps expired key metadata partitions during off-peak hours"),
        ("EmailBounceTracker", "backend", "suppresses hard-bounced notification addresses automatically"),
        ("GeoIpLookupSidecar", "backend", "resolves client IP country codes from local MMDB snapshots"),
        ("PdfWatermarkFilter", "backend", "stamps audit timestamps onto downloaded compliance exports"),
        ("PromptRegistryApi", "ai-mcp", "serves version-pinned agent prompt bundles to internal workers"),
        ("EvalReportPublisher", "ai-mcp", "formats weekly retrieval regression deltas as static HTML reports"),
        ("CorpusDiffScanner", "ai-mcp", "detects modified Markdown sections queued for incremental re-indexing"),
        ("RerankLatencyProbe", "ai-mcp", "samples synthetic reranker p95 latency across staging clusters"),
        ("ToolUsageAnalytics", "ai-mcp", "aggregates anonymized MCP tool call counts per developer role"),
        ("VectorBackupCron", "ai-mcp", "snapshots HNSW index files to encrypted regional storage nightly"),
        ("ContextBudgetMeter", "ai-mcp", "tracks prompt token fill percentages across multi-turn agent sessions"),
        ("TokenizerBenchSvc", "ai-mcp", "estimates Turkish and English token ratios for cost forecasting"),
        ("DocAccessSync", "ai-mcp", "mirrors document group ACL tags into retrieval metadata filters"),
        ("AgentTraceViewer", "ai-mcp", "renders step-by-step tool invocation timelines for debugging"),
        ("KubePodJanitor", "infra", "cleans up completed evicted pods older than 24 hours"),
        ("SecretRotationNag", "infra", "notifies service owners 14 days before static partner keys expire"),
        ("DockerSbomIndexer", "infra", "stores CycloneDX dependency manifests for released containers"),
        ("ClusterUpgradeGate", "infra", "verifies PodDisruptionBudget readiness before Kubernetes minor upgrades"),
        ("LogQuotaEnforcer", "infra", "caps noisy debug log streams per namespace to protect ingest budgets"),
        ("BgpRouteAuditor", "infra", "compares live edge announcements against approved RPKI prefixes"),
        ("SloBurnCalculator", "infra", "computes 28-day error budget burn rates for paging policies"),
        ("VaultAuditForwarder", "infra", "streams secret lease metadata to central compliance buckets"),
        ("TlsCipherScanner", "infra", "checks public endpoints nightly for deprecated TLS 1.1 fallback"),
        ("DiskForecastJob", "infra", "projects PVC storage exhaustion dates from 30-day growth slopes"),
        ("AlertDedupProxy", "infra", "groups correlated infrastructure pages during upstream ISP flaps"),
        ("RunbookLinkChecker", "infra", "verifies that every Prometheus alert annotation points to a live doc"),
    ]

    docs: list[dict] = []
    for i, (svc, domain, desc) in enumerate(tr_services, start=1):
        timeout_s = 3 + (i % 19)
        pool_cap = 12 + (i % 11) * 4
        rate_lim = f"{2 + (i % 15)}.{(i % 9)}00"
        mem_mb = 128 + (i % 8) * 64
        docs.append(
            {
                "id": f"aux-svc-tr-{i:03d}",
                "title": f"{svc} Yardımcı Servis Spesifikasyonu",
                "domain": domain,
                "language": "tr",
                "entities": [svc],
                "relations": [],
                "content": f"""## Görev Özeti
{svc}, platform içinde {desc} yardımcı bir mikroservistir. Çekirdek ödeme yönlendirme veya yetki zincirinin doğrudan parçası değildir ve asenkron arka plan görevleriyle çalışır.

## Sağlık Kontrolü ve İzleme
Servis `/healthz` uç noktasından durum bildirir ve yapısal JSON günlüklerini standart çıkış yerine merkezi toplayıcıya aktarır. Hata oranı %1 üzerine çıkarsa düşük öncelikli ekip kanalına özet düşer.

## Operasyonel Limitler ve SLA
Bu servis için varsayılan okuma zaman aşımı {timeout_s} saniye, bağlantı havuzu tavanı {pool_cap}, saatlik oran limiti {rate_lim} istek ve pod bellek sınırı {mem_mb} MB olarak sabitlenmiştir.""",
            }
        )

    for i, (svc, domain, desc) in enumerate(en_services, start=1):
        timeout_s = 2 + (i % 17)
        pool_cap = 10 + (i % 12) * 4
        rate_lim = f"{3 + (i % 18)},{(i % 9)}00"
        mem_mb = 160 + (i % 8) * 64
        docs.append(
            {
                "id": f"aux-svc-en-{i:03d}",
                "title": f"{svc} Auxiliary Service Specification",
                "domain": domain,
                "language": "en",
                "entities": [svc],
                "relations": [],
                "content": f"""## Service Overview
{svc} is an auxiliary platform microservice that {desc}. It operates outside the synchronous payment authorization path and consumes read-only projections.

## Health Checks and Telemetry
The service exposes `/healthz` readiness probes and ships structured JSON logs to the central telemetry collector. Elevated error ratios emit a low-priority summary to the owning squad channel.

## Operational Limits and SLA
This service enforces a default read timeout of {timeout_s} seconds, connection pool cap of {pool_cap}, hourly rate limit of {rate_lim} requests, and pod memory ceiling of {mem_mb} MB.""",
            }
        )

    return docs  # 50 + 50 = 100 docs (300 chunks)


# =============================================================================
# 100 LABELED QUERIES (25 per category across the 60 core docs)
# =============================================================================
QUERIES = [
    # =========================================================================
    # 1. EXACT_TERM (25 queries: opaque error/policy/alert/config codes)
    # =========================================================================
    {"id": "q-exact-01", "category": "exact_term", "language": "tr", "query": "ERR4091 hatası alındığında hangi tablo kilit altında kalır?", "relevant_chunk_ids": ["settlement-batcher#c1"]},
    {"id": "q-exact-02", "category": "exact_term", "language": "tr", "query": "ERR5042 kodu üretildiğinde trafik hangi yedek kanala devredilir?", "relevant_chunk_ids": ["payment-router#c1"]},
    {"id": "q-exact-03", "category": "exact_term", "language": "en", "query": "What score threshold triggers ERR9014?", "relevant_chunk_ids": ["fraud-guard#c1"]},
    {"id": "q-exact-04", "category": "exact_term", "language": "tr", "query": "CFG7204 kuralının izin verdiği en yüksek saklama süresi kaç saattir?", "relevant_chunk_ids": ["idempotency-guard#c2"]},
    {"id": "q-exact-05", "category": "exact_term", "language": "en", "query": "What condition causes ERR5008 to abort the operation?", "relevant_chunk_ids": ["ledger-writer#c1"]},
    {"id": "q-exact-06", "category": "exact_term", "language": "tr", "query": "ERR4012 kaydı hangi doğrulama başarısız olduğunda düşülür?", "relevant_chunk_ids": ["alpha-pos-adapter#c1"]},
    {"id": "q-exact-07", "category": "exact_term", "language": "en", "query": "What age threshold triggers ALRT6019?", "relevant_chunk_ids": ["outbox-dispatcher#c1"]},
    {"id": "q-exact-08", "category": "exact_term", "language": "tr", "query": "ALRT7712 alarmı hangi doluluk eşiğinde tetiklenir?", "relevant_chunk_ids": ["postgres-wal-tuning#c0"]},
    {"id": "q-exact-09", "category": "exact_term", "language": "tr", "query": "ERR5503 hatası hangi zaman aşımı ayarı yüzünden oluşur?", "relevant_chunk_ids": ["zero-downtime-migrations#c1"]},
    {"id": "q-exact-10", "category": "exact_term", "language": "en", "query": "What kind of incoming request is rejected with POL4031?", "relevant_chunk_ids": ["mcp-gateway-security#c1"]},
    {"id": "q-exact-11", "category": "exact_term", "language": "tr", "query": "SYS1094 bozulmasını önlemek için tanı logları nereye yazılmalı?", "relevant_chunk_ids": ["mcp-protocol-core#c1"]},
    {"id": "q-exact-12", "category": "exact_term", "language": "en", "query": "What sensitive fields does AUD8815 replace before storage?", "relevant_chunk_ids": ["audit-sink#c1"]},
    {"id": "q-exact-13", "category": "exact_term", "language": "tr", "query": "ERR6104 kodu loglandığında köprü sokete ne yapar?", "relevant_chunk_ids": ["iso8583-bridge#c1"]},
    {"id": "q-exact-14", "category": "exact_term", "language": "en", "query": "When do calls abort with ERR6209?", "relevant_chunk_ids": ["hsm-key-pool#c1"]},
    {"id": "q-exact-15", "category": "exact_term", "language": "tr", "query": "ERR6318 kodu kaç takvim günü kanıt yüklenmezse oluşur?", "relevant_chunk_ids": ["chargeback-desk#c1"]},
    {"id": "q-exact-16", "category": "exact_term", "language": "en", "query": "What drop percentage aborts the table swap with ERR6411?", "relevant_chunk_ids": ["bin-directory-sync#c1"]},
    {"id": "q-exact-17", "category": "exact_term", "language": "tr", "query": "ERR6527 hatası hangi uyuşmazlıkta transferi durdurur?", "relevant_chunk_ids": ["payout-scheduler#c1"]},
    {"id": "q-exact-18", "category": "exact_term", "language": "en", "query": "What missing token triggers ERR6634 during detokenization?", "relevant_chunk_ids": ["token-vault-pci#c1"]},
    {"id": "q-exact-19", "category": "exact_term", "language": "tr", "query": "POL7108 karar kodu üretildiğinde istemciye hangi başlık dönülür?", "relevant_chunk_ids": ["rate-limiter-redis#c1"]},
    {"id": "q-exact-20", "category": "exact_term", "language": "en", "query": "What pull request violation fails CI builds with CFG7319?", "relevant_chunk_ids": ["schema-registry-avro#c1"]},
    {"id": "q-exact-21", "category": "exact_term", "language": "tr", "query": "ALRT7422 uyarısı hangi milisaniye gecikme sınırında tetiklenir?", "relevant_chunk_ids": ["read-replica-router#c1"]},
    {"id": "q-exact-22", "category": "exact_term", "language": "en", "query": "What lag threshold causes monitoring to fire ALRT7536?", "relevant_chunk_ids": ["cdc-debezium-bridge#c1"]},
    {"id": "q-exact-23", "category": "exact_term", "language": "tr", "query": "POL8124 kodu hangi skor eşiğinin üzerinde kullanıcı onayı ister?", "relevant_chunk_ids": ["prompt-injection-guard#c1"]},
    {"id": "q-exact-24", "category": "exact_term", "language": "en", "query": "What outbound attempt causes immediate termination with POL8452?", "relevant_chunk_ids": ["agent-sandbox-runner#c1"]},
    {"id": "q-exact-25", "category": "exact_term", "language": "tr", "query": "SYS9107 hatası hangi güvenlik mekanizması doğrulanamadığında terfiyi durdurur?", "relevant_chunk_ids": ["dr-failover-drill#c1"]},

    # =========================================================================
    # 2. SEMANTIC (25 queries: cross-lingual TR<->EN & paraphrased)
    # =========================================================================
    {"id": "q-sem-01", "category": "semantic", "language": "tr", "query": "Müşteri ödeme ekranında düğmeye iki kez bastığında karttan mükerrer çekim olmasını nasıl engelliyoruz?", "relevant_chunk_ids": ["idempotency-guard#c0"]},
    {"id": "q-sem-02", "category": "semantic", "language": "en", "query": "How do we avoid dropping customer traffic while renaming a column or adding indexes on a live production database?", "relevant_chunk_ids": ["zero-downtime-migrations#c0"]},
    {"id": "q-sem-03", "category": "semantic", "language": "tr", "query": "Veritabanına yazıp aynı anda mesaj kuyruğuna gönderirken aradaki çökme yüzünden veri tutarsızlığı oluşmasını nasıl önleriz?", "relevant_chunk_ids": ["outbox-dispatcher#c0"]},
    {"id": "q-sem-04", "category": "semantic", "language": "en", "query": "How can coding agents keep remembering past engineering choices locally without paying for cloud vector databases?", "relevant_chunk_ids": ["second-brain-memory#c0"]},
    {"id": "q-sem-05", "category": "semantic", "language": "tr", "query": "İki aşamalı aramada ikinci skorlama katmanının gecikme maliyeti ile kalite kazancı arasındaki denge nedir?", "relevant_chunk_ids": ["rag-reranking-latency#c1"]},
    {"id": "q-sem-06", "category": "semantic", "language": "en", "query": "Why shouldn't distributed locks and rate counter caches live in the exact same in-memory store instance?", "relevant_chunk_ids": ["redis-lock-cluster#c0"]},
    {"id": "q-sem-07", "category": "semantic", "language": "tr", "query": "Üye işyerlerine giden asenkron ödeme bildirimleri başarısız olduğunda ne kadar süre boyunca tekrar deneniyor?", "relevant_chunk_ids": ["webhook-relay#c1"]},
    {"id": "q-sem-08", "category": "semantic", "language": "en", "query": "How do we stop developers from accidentally committing cloud credentials or tokens into Git history?", "relevant_chunk_ids": ["secret-scanning-ci#c0"]},
    {"id": "q-sem-09", "category": "semantic", "language": "tr", "query": "Yeni bir özelliği aşamalı açarken hata oranı yükselirse yeniden deploy yapmadan nasıl geri kapatıyoruz?", "relevant_chunk_ids": ["feature-flags-rollout#c1"]},
    {"id": "q-sem-10", "category": "semantic", "language": "en", "query": "What happens when an LLM prompt puts a changing timestamp at the very start of the system instructions?", "relevant_chunk_ids": ["llm-prompt-caching#c0"]},
    {"id": "q-sem-11", "category": "semantic", "language": "tr", "query": "Sertifikaların hafta sonu süresi dolup kesinti çıkarmaması için yenileme süreci nasıl otomatikleştiriliyor?", "relevant_chunk_ids": ["tls-cert-rotation#c0"]},
    {"id": "q-sem-12", "category": "semantic", "language": "en", "query": "How do we verify that a RAG change actually improved retrieval before trusting LLM answer quality?", "relevant_chunk_ids": ["agent-eval-harness#c0"]},
    {"id": "q-sem-13", "category": "semantic", "language": "tr", "query": "Açık metin kart anahtarlarını uygulama belleğine hiç çıkarmadan donanım üzerinde PIN ve MAC işlemleri nasıl yapılıyor?", "relevant_chunk_ids": ["hsm-key-pool#c0"]},
    {"id": "q-sem-14", "category": "semantic", "language": "en", "query": "How do we prevent external PDFs or GitHub issues from tricking an autonomous agent into calling unauthorized tools?", "relevant_chunk_ids": ["prompt-injection-guard#c0"]},
    {"id": "q-sem-15", "category": "semantic", "language": "tr", "query": "Yavaş çalışan bir iş ortağı webhook sunucusunun tüm kart provizyon iş parçacıklarını kilitlemesini nasıl önlüyoruz?", "relevant_chunk_ids": ["bulkhead-proxy#c0"]},
    {"id": "q-sem-16", "category": "semantic", "language": "en", "query": "How do we protect database consistency if a multi-step checkout succeeds on payment capture but fails when reserving stock?", "relevant_chunk_ids": ["saga-coordinator#c0"]},
    {"id": "q-sem-17", "category": "semantic", "language": "tr", "query": "Ajanın ürettiği Python kodlarını ana sunucunun ortam değişkenlerine erişemeyecek şekilde nerede ve nasıl çalıştırıyoruz?", "relevant_chunk_ids": ["agent-sandbox-runner#c0"]},
    {"id": "q-sem-18", "category": "semantic", "language": "en", "query": "How do we prevent mixing incompatible embedding vector versions inside the same search index during a model upgrade?", "relevant_chunk_ids": ["embedding-drift-watcher#c0"]},
    {"id": "q-sem-19", "category": "semantic", "language": "tr", "query": "Birbirine çok benzeyen sık sorulan sorularda dil modelini tekrar çağırmadan önceki yanıtı nasıl yeniden kullanıyoruz?", "relevant_chunk_ids": ["semantic-cache-layer#c0"]},
    {"id": "q-sem-20", "category": "semantic", "language": "en", "query": "How do we automatically catch unsupported numbers or invented policies in an LLM answer before showing it to users?", "relevant_chunk_ids": ["citation-verifier#c0"]},
    {"id": "q-sem-21", "category": "semantic", "language": "tr", "query": "Üretim veritabanında gece ağır SELECT dökümü almadan satır değişikliklerini analitik veri gölüne nasıl aktarıyoruz?", "relevant_chunk_ids": ["cdc-debezium-bridge#c0"]},
    {"id": "q-sem-22", "category": "semantic", "language": "en", "query": "How do we keep regional disaster recovery drills under 30 seconds of data loss without split-brain writes?", "relevant_chunk_ids": ["dr-failover-drill#c0"]},
    {"id": "q-sem-23", "category": "semantic", "language": "tr", "query": "Bulut konsolundan elle yapılan acil güvenlik grubu değişikliklerini Git koduyla sapmadan nasıl yakalıyoruz?", "relevant_chunk_ids": ["terraform-drift-bot#c0"]},
    {"id": "q-sem-24", "category": "semantic", "language": "en", "query": "How do we cut log storage costs while keeping recent JSON traces fast on NVMe and older records compliant?", "relevant_chunk_ids": ["log-retention-tiering#c0"]},
    {"id": "q-sem-25", "category": "semantic", "language": "tr", "query": "Bölgesel bir uç sunucu erişilemez olduğunda BGP rotasını otomatik geri çekip trafik salınımını nasıl engelliyoruz?", "relevant_chunk_ids": ["dns-anycast-health#c0"]},

    # =========================================================================
    # 3. CONTEXTUAL (25 queries: standardized #c2 SLA chunks among 125+ identical templates!)
    # =========================================================================
    {"id": "q-ctx-01", "category": "contextual", "language": "tr", "query": "PaymentRouter servisinin varsayılan okuma zaman aşımı ve pod bellek sınırı nedir?", "relevant_chunk_ids": ["payment-router#c2"]},
    {"id": "q-ctx-02", "category": "contextual", "language": "en", "query": "What are FraudGuard's default read timeout and pod memory ceiling?", "relevant_chunk_ids": ["fraud-guard#c2"]},
    {"id": "q-ctx-03", "category": "contextual", "language": "tr", "query": "SettlementBatcher servisinin bağlantı havuzu tavanı ve pod bellek sınırı nedir?", "relevant_chunk_ids": ["settlement-batcher#c2"]},
    {"id": "q-ctx-04", "category": "contextual", "language": "en", "query": "What hourly rate limit and connection pool cap does LedgerWriter enforce?", "relevant_chunk_ids": ["ledger-writer#c2"]},
    {"id": "q-ctx-05", "category": "contextual", "language": "tr", "query": "ThreeDSOrchestrator servisinin varsayılan okuma zaman aşımı ve saatlik oran limiti nedir?", "relevant_chunk_ids": ["three-ds-orchestrator#c2"]},
    {"id": "q-ctx-06", "category": "contextual", "language": "tr", "query": "AlphaPosAdapter servisinin bağlantı havuzu tavanı ve saatlik oran limiti nedir?", "relevant_chunk_ids": ["alpha-pos-adapter#c2"]},
    {"id": "q-ctx-07", "category": "contextual", "language": "en", "query": "What default read timeout and pod memory ceiling does WebhookRelay enforce?", "relevant_chunk_ids": ["webhook-relay#c2"]},
    {"id": "q-ctx-08", "category": "contextual", "language": "tr", "query": "RefundEngine servisinin varsayılan okuma zaman aşımı ve saatlik oran limiti nedir?", "relevant_chunk_ids": ["refund-engine#c2"]},
    {"id": "q-ctx-09", "category": "contextual", "language": "en", "query": "What connection pool cap and hourly rate limit does OutboxDispatcher enforce?", "relevant_chunk_ids": ["outbox-dispatcher#c2"]},
    {"id": "q-ctx-10", "category": "contextual", "language": "tr", "query": "RiskReviewWorker servisinin varsayılan okuma zaman aşımı ve pod bellek sınırı nedir?", "relevant_chunk_ids": ["risk-review-worker#c2"]},
    {"id": "q-ctx-11", "category": "contextual", "language": "en", "query": "What default read timeout and hourly rate limit does AuditSink enforce?", "relevant_chunk_ids": ["audit-sink#c2"]},
    {"id": "q-ctx-12", "category": "contextual", "language": "en", "query": "What connection pool cap and pod memory ceiling does KubeHpa enforce?", "relevant_chunk_ids": ["k8s-hpa-scaling#c2"]},
    {"id": "q-ctx-13", "category": "contextual", "language": "tr", "query": "Iso8583Bridge servisinin varsayılan okuma zaman aşımı ve bağlantı havuzu tavanı nedir?", "relevant_chunk_ids": ["iso8583-bridge#c2"]},
    {"id": "q-ctx-14", "category": "contextual", "language": "en", "query": "What default read timeout and hourly rate limit does HsmKeyPool enforce?", "relevant_chunk_ids": ["hsm-key-pool#c2"]},
    {"id": "q-ctx-15", "category": "contextual", "language": "tr", "query": "ChargebackDesk servisinin saatlik oran limiti ve pod bellek sınırı nedir?", "relevant_chunk_ids": ["chargeback-desk#c2"]},
    {"id": "q-ctx-16", "category": "contextual", "language": "en", "query": "What connection pool cap and pod memory ceiling does BinDirectorySync enforce?", "relevant_chunk_ids": ["bin-directory-sync#c2"]},
    {"id": "q-ctx-17", "category": "contextual", "language": "tr", "query": "PayoutScheduler servisinin varsayılan okuma zaman aşımı ve pod bellek sınırı nedir?", "relevant_chunk_ids": ["payout-scheduler#c2"]},
    {"id": "q-ctx-18", "category": "contextual", "language": "en", "query": "What default read timeout and connection pool cap does TokenVaultPci enforce?", "relevant_chunk_ids": ["token-vault-pci#c2"]},
    {"id": "q-ctx-19", "category": "contextual", "language": "tr", "query": "TokenBucketLimiter servisinin saatlik oran limiti ve pod bellek sınırı nedir?", "relevant_chunk_ids": ["rate-limiter-redis#c2"]},
    {"id": "q-ctx-20", "category": "contextual", "language": "en", "query": "What default read timeout and hourly rate limit does SchemaRegistry enforce?", "relevant_chunk_ids": ["schema-registry-avro#c2"]},
    {"id": "q-ctx-21", "category": "contextual", "language": "tr", "query": "ReadReplicaRouter servisinin bağlantı havuzu tavanı ve saatlik oran limiti nedir?", "relevant_chunk_ids": ["read-replica-router#c2"]},
    {"id": "q-ctx-22", "category": "contextual", "language": "en", "query": "What connection pool cap and pod memory ceiling does DebeziumCdcBridge enforce?", "relevant_chunk_ids": ["cdc-debezium-bridge#c2"]},
    {"id": "q-ctx-23", "category": "contextual", "language": "tr", "query": "PromptShield servisinin varsayılan okuma zaman aşımı ve bağlantı havuzu tavanı nedir?", "relevant_chunk_ids": ["prompt-injection-guard#c2"]},
    {"id": "q-ctx-24", "category": "contextual", "language": "en", "query": "What default read timeout and pod memory ceiling does HnswVectorStore enforce?", "relevant_chunk_ids": ["vector-index-hnsw#c2"]},
    {"id": "q-ctx-25", "category": "contextual", "language": "tr", "query": "CiliumNetPolicy servisinin saatlik oran limiti ve pod bellek sınırı nedir?", "relevant_chunk_ids": ["k8s-network-policy#c2"]},

    # =========================================================================
    # 4. MULTI_HOP (25 queries: 2 exact chunks across 2 connected documents)
    # =========================================================================
    {"id": "q-mh-01", "category": "multi_hop", "language": "tr", "query": "FraudGuard 70-84 arası risk skoru ürettiğinde olay hangi kuyruğa yazılır ve o kuyruğu tüketen işçinin tekrar deneme politikası nedir?", "relevant_chunk_ids": ["fraud-guard#c1", "risk-review-worker#c1"]},
    {"id": "q-mh-02", "category": "multi_hop", "language": "en", "query": "How does PaymentRouter route primary card authorizations and how does the downstream AlphaPOS adapter validate callback hashes?", "relevant_chunk_ids": ["payment-router#c0", "alpha-pos-adapter#c1"]},
    {"id": "q-mh-03", "category": "multi_hop", "language": "tr", "query": "LedgerWriter kayıtları kesinleştikten sonra olayları hangi bileşen üzerinden Kafka'ya çıkarır ve o bileşen ne sıklıkla yoklama yapar?", "relevant_chunk_ids": ["ledger-writer#c1", "outbox-dispatcher#c1"]},
    {"id": "q-mh-04", "category": "multi_hop", "language": "en", "query": "When OrderWorker rejects an invalid state transition to DeadLetterTopic, how does the hourly recovery job audit and replay those messages?", "relevant_chunk_ids": ["order-worker#c0", "reconciliation-job#c0"]},
    {"id": "q-mh-05", "category": "multi_hop", "language": "tr", "query": "McpGateway onayladığı araç çağrıları için gizli anahtarı hangi bileşenden çeker ve o bileşende dinamik DB kiralama süresi kaç dakikadır?", "relevant_chunk_ids": ["mcp-gateway-security#c1", "vault-injector#c1"]},
    {"id": "q-mh-06", "category": "multi_hop", "language": "en", "query": "Where does McpGateway send structured allow/deny tool events and how are PII fields masked before archiving?", "relevant_chunk_ids": ["mcp-gateway-security#c1", "audit-sink#c1"]},
    {"id": "q-mh-07", "category": "multi_hop", "language": "tr", "query": "EdgeGateway /mcp trafiğini hangi katmana aktarır ve bu katman oturum bilgisini yatay ölçekleme için nerede saklar?", "relevant_chunk_ids": ["api-gateway-edge#c0", "mcp-gateway-security#c2"]},
    {"id": "q-mh-08", "category": "multi_hop", "language": "en", "query": "How does IdempotencyGuard lock duplicate payment retries and why must its Redis cluster use noeviction?", "relevant_chunk_ids": ["idempotency-guard#c1", "redis-lock-cluster#c0"]},
    {"id": "q-mh-09", "category": "multi_hop", "language": "tr", "query": "OutboxDispatcher üzerinden çıkan ödeme durumu olaylarını hangi servis üye işyerine iletir ve imza için hangi başlık kullanılır?", "relevant_chunk_ids": ["outbox-dispatcher#c0", "webhook-relay#c0"]},
    {"id": "q-mh-10", "category": "multi_hop", "language": "en", "query": "How does RefundEngine verify prior captured amounts before refunding, and what invariant protects double-entry balances?", "relevant_chunk_ids": ["refund-engine#c0", "ledger-writer#c1"]},
    {"id": "q-mh-11", "category": "multi_hop", "language": "tr", "query": "CanaryGuard hata artışını hangi telemetri hattından izler ve o hat sağlıklı trafiğin yüzde kaçını örnekler?", "relevant_chunk_ids": ["feature-flags-rollout#c1", "otel-tracing-pipeline#c0"]},
    {"id": "q-mh-12", "category": "multi_hop", "language": "en", "query": "How does CertManager rotate EdgeGateway mTLS certificates and what body limit does EdgeGateway apply to REST endpoints?", "relevant_chunk_ids": ["tls-cert-rotation#c0", "api-gateway-edge#c2"]},
    {"id": "q-mh-13", "category": "multi_hop", "language": "tr", "query": "PaymentRouter birincil adaptörden yanıt alamayınca hangi yedek köprüye geçer ve o köprü MAC üretimi için hangi donanım havuzunu kullanır?", "relevant_chunk_ids": ["payment-router#c1", "iso8583-bridge#c0"]},
    {"id": "q-mh-14", "category": "multi_hop", "language": "en", "query": "How does Iso8583Bridge compute MAC tags and how fast does HsmKeyPool fail over when an HSM partition drops its session?", "relevant_chunk_ids": ["iso8583-bridge#c0", "hsm-key-pool#c1"]},
    {"id": "q-mh-15", "category": "multi_hop", "language": "tr", "query": "SettlementBatcher gece mutabakatını nereden okuyup üretir ve kesinleşen üye işyeri hakedişleri hangi servisle IBAN'a aktarılır?", "relevant_chunk_ids": ["settlement-batcher#c0", "payout-scheduler#c0"]},
    {"id": "q-mh-16", "category": "multi_hop", "language": "en", "query": "Which service publishes nightly 8-digit BIN snapshots to PaymentRouter, and how does PaymentRouter route cards below risk score 70?", "relevant_chunk_ids": ["bin-directory-sync#c0", "payment-router#c0"]},
    {"id": "q-mh-17", "category": "multi_hop", "language": "tr", "query": "EdgeGateway istemci kotalarını hangi hız sınırlayıcı servise sorar ve o servis sabit pencere patlamasını önlemek için hangi algoritmayı kullanır?", "relevant_chunk_ids": ["rate-limiter-redis#c0", "api-gateway-edge#c1"]},
    {"id": "q-mh-18", "category": "multi_hop", "language": "en", "query": "How does SagaCoordinator recover when stock reservation fails after capture, and how does RefundEngine handle same-day unsettled payments?", "relevant_chunk_ids": ["saga-coordinator#c0", "refund-engine#c1"]},
    {"id": "q-mh-19", "category": "multi_hop", "language": "tr", "query": "McpGateway kod çalıştırma isteklerini hangi izole mikroVM ortamına gönderir ve o ortam yetkisiz dış ağ erişiminde hangi hata kodunu döner?", "relevant_chunk_ids": ["mcp-gateway-security#c0", "agent-sandbox-runner#c1"]},
    {"id": "q-mh-20", "category": "multi_hop", "language": "en", "query": "How does EmbeddingDriftWatcher validate a blue-green vector index upgrade, and what regression threshold breaks CI in EvalHarness?", "relevant_chunk_ids": ["embedding-drift-watcher#c1", "agent-eval-harness#c1"]},
    {"id": "q-mh-21", "category": "multi_hop", "language": "tr", "query": "LlmAdapter tekrarlanan sorularda maliyeti düşürmek için hangi önbellek katmanını kontrol eder ve o katman hangi kosinüs eşiğinde yanıtı tekrar kullanır?", "relevant_chunk_ids": ["semantic-cache-layer#c0", "llm-prompt-caching#c1"]},
    {"id": "q-mh-22", "category": "multi_hop", "language": "en", "query": "How does CitationVerifier check generated policy claims, and how does HybridRetriever assemble candidates before reranking?", "relevant_chunk_ids": ["citation-verifier#c0", "rag-reranking-latency#c0"]},
    {"id": "q-mh-23", "category": "multi_hop", "language": "tr", "query": "CiliumNetPolicy hangi PCI servisini varsayılan deny-all ile izole eder ve yetkisiz detokenize isteği o serviste hangi hata kodunu döner?", "relevant_chunk_ids": ["k8s-network-policy#c1", "token-vault-pci#c1"]},
    {"id": "q-mh-24", "category": "multi_hop", "language": "en", "query": "How does LogTieringWorker compact AuditSink logs into SiemArchive, and what retention window applies to hot NVMe indices?", "relevant_chunk_ids": ["log-retention-tiering#c0", "audit-sink#c0"]},
    {"id": "q-mh-25", "category": "multi_hop", "language": "tr", "query": "ChaosFaultInjector hangi servis ağına sentetik gecikme enjekte eder ve o ağda kalan bütçe sıfırlanınca hangi hata kodu döner?", "relevant_chunk_ids": ["chaos-fault-injector#c0", "grpc-deadline-propagation#c1"]},
]


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    all_docs = (
        CORE_DOCUMENTS
        + build_near_neighbor_incident_distractors()
        + build_operational_changelog_distractors()
        + build_auxiliary_sla_distractors()
    )

    doc_ids = {d["id"] for d in all_docs}
    assert len(doc_ids) == len(all_docs), "Duplicate document IDs detected"
    assert len(all_docs) == 400, f"Expected 400 documents, got {len(all_docs)}"
    assert len(QUERIES) == 100, f"Expected 100 queries, got {len(QUERIES)}"

    valid_chunks = {f"{d['id']}#c{idx}" for d in all_docs for idx in range(3)}
    cat_counts: dict[str, int] = {}
    for q in QUERIES:
        cat_counts[q["category"]] = cat_counts.get(q["category"], 0) + 1
        for cid in q["relevant_chunk_ids"]:
            assert cid in valid_chunks, f"Query {q['id']} references unknown chunk_id: {cid}"
        if q["category"] == "multi_hop":
            assert len(q["relevant_chunk_ids"]) == 2
            # Ensure multi_hop connects two distinct documents
            assert len({cid.split("#", 1)[0] for cid in q["relevant_chunk_ids"]}) == 2

    assert cat_counts == {"exact_term": 25, "semantic": 25, "contextual": 25, "multi_hop": 25}, cat_counts

    (DATA_DIR / "corpus.json").write_text(
        json.dumps(all_docs, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (DATA_DIR / "queries.json").write_text(
        json.dumps(QUERIES, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Wrote {len(all_docs)} documents ({len(all_docs) * 3} chunks) and {len(QUERIES)} queries into {DATA_DIR}")


if __name__ == "__main__":
    main()
