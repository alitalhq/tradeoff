#!/bin/bash
# demo.sh - sunum.pdf ile aynı anda ilerleyen canlı SQL demosu.
# Her slaytın bir fonksiyonu var. Slayt değişince Enter'a basılır, o slaytın SQL'i önce ekrana
# yazılır, sonra gerçek veritabanında çalışır. SQL dosyaları db/ornekler/ klasöründedir.
# Her şey ayrı bir veritabanında (tradeoff_sunum) olur ve her başlatmada sıfırdan kurulur;
# uygulamanın veritabanına dokunulmaz.
#
# Kullanım:
#   ./demo.sh            -> baştan başlar
#   ./demo.sh 8          -> 8. slayttan devam eder (demo yarıda kesilirse)
#   ./demo.sh --hepsi    -> beklemeden hepsini çalıştırır (prova için)
#   ./demo.sh --psql     -> aynı veritabanında serbest psql (soru-cevap için)

cd "$(dirname "$0")/../.." || exit 1
DB=tradeoff_sunum
PSQL=(docker compose exec -T db psql -U tradeoff -d "$DB" -X -P pager=off)

BEKLE=1
BASLA=0
case "${1:-}" in
    --psql)  exec docker compose exec db psql -U tradeoff -d "$DB" ;;
    --hepsi) BEKLE=0 ;;
    "")      ;;
    *)  if [[ ! $1 =~ ^[0-9]+$ ]]; then
            echo "Kullanım: $0 [SLAYT_NO | --hepsi | --psql]" >&2
            exit 1
        fi
        BASLA=$1 ;;
esac

# SQL dosyasını yeşil renkle yazar, sonra çalıştırır
sql() {
    printf '\n\033[1;32m'
    cat "db/ornekler/$1.sql"
    printf '\033[0m\n'
    "${PSQL[@]}" < "db/ornekler/$1.sql" 2>&1 | grep -v '^CONTEXT\|^PL/pgSQL\|^    SET cash\|^    WHERE id = ord'
}

# Aynı slaytta iki uzun SQL varsa araya girer: Enter'a basınca ekran temizlenir, ikincisi çalışır
ara() {
    if [ "$BEKLE" -eq 1 ] && [ "$no" -ge "$BASLA" ]; then
        echo
        read -r -p "--- devam için Enter ---"
        clear
    fi
}

# ---------------------------------------------------------------------
# SLAYTLAR
# ---------------------------------------------------------------------

# 1-4, 11 ve 13 sadece anlatılır. Bir slaytı demodan çıkarmak için numarasını silmek yeterli.
SLAYTLAR="5 6 7 8 9 10 12"

baslik() {
    case "$1" in
        5)  echo "Kuralları veritabanı koruyor" ;;
        6)  echo "Transaction: ya hepsi ya hiçbiri" ;;
        7)  echo "INSERT, UPDATE, DELETE" ;;
        8)  echo "JOIN, GROUP BY, HAVING" ;;
        9)  echo "View ve saklı yordam" ;;
        10) echo "Oturum geleceği göremez" ;;
        12) echo "Ajan yarışması" ;;
    esac
}

slayt_5()  { sql tetikleyici; }
slayt_6()  { sql transaction_commit; ara; sql transaction_rollback; }
slayt_7()  { sql dml_1; sql dml_2; ara; sql dml_4; sql dml_5; }
slayt_8()  { sql sorgu_1; }
slayt_9()  { sql view; ara; sql yordam; sql view; }
slayt_10() { sql gelecek; }
slayt_12() { sql sorgu_4; }

# ---------------------------------------------------------------------
# HAZIRLIK
# ---------------------------------------------------------------------
echo "Örnek veritabanı kuruluyor (birkaç saniye)..."
if ! CIKTI=$(db/seed/kur.sh "$DB" 2>&1); then
    echo "$CIKTI" >&2
    echo "Kurulamadı. Docker açık mı?" >&2
    exit 1
fi

# ---------------------------------------------------------------------
# AKIŞ
# ---------------------------------------------------------------------
for no in $SLAYTLAR; do
    if [ "$no" -lt "$BASLA" ]; then
        "slayt_$no" > /dev/null 2>&1        # atlanan slaytların etkisi kalsın
        continue
    fi
    if [ "$BEKLE" -eq 1 ]; then
        echo
        read -r -p "--- Slayt $no için Enter ($(baslik "$no")) ---"
        clear
    fi
    printf '\033[1;33m[Slayt %s] %s\033[0m\n' "$no" "$(baslik "$no")"
    "slayt_$no"
done

echo
echo "Demo bitti. Sorular?   (serbest sorgu: ./demo.sh --psql)"
