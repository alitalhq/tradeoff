#!/bin/bash
# demo.sh - sunum.pdf ile aynı anda ilerleyen canlı SQL demosu.
# Her slaytın bir fonksiyonu var. Slayt değişince Enter'a basılır, o slaytın SQL'i önce ekrana
# yazılır, sonra gerçek veritabanında çalışır. SQL dosyaları db/ornekler/ klasöründedir.
# Her şey ayrı bir veritabanında (tradeoff_sunum) olur ve her başlatmada sıfırdan kurulur;
# uygulamanın veritabanına dokunulmaz.
#
# Kullanım:
#   ./demo.sh            -> baştan başlar
#   ./demo.sh 12         -> 12. slayttan devam eder (demo yarıda kesilirse)
#   ./demo.sh --rapor    -> final raporundaki DML, sorgu, transaction, view ve yordamları çalıştırır
#   ./demo.sh --hepsi    -> beklemeden hepsini çalıştırır (prova için)
#   ./demo.sh --psql     -> aynı veritabanında serbest psql (soru-cevap için)

cd "$(dirname "$0")/../.." || exit 1
DB=tradeoff_sunum
PSQL=(docker compose exec -T db psql -U tradeoff -d "$DB" -X -P pager=off)

BEKLE=1
BASLA=0
RAPOR=0
case "${1:-}" in
    --psql)  exec docker compose exec db psql -U tradeoff -d "$DB" ;;
    --hepsi) BEKLE=0 ;;
    --rapor) RAPOR=1 ;;
    "")      ;;
    *)  if [[ ! $1 =~ ^[0-9]+$ ]]; then
            echo "Kullanım: $0 [SLAYT_NO | --hepsi | --rapor | --psql]" >&2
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
    if [ "$BEKLE" -eq 1 ] && { [ "$RAPOR" -eq 1 ] || [ "$no" -ge "$BASLA" ]; }; then
        echo
        read -r -p "--- devam için Enter ---"
        clear
    fi
}

# ---------------------------------------------------------------------
# SLAYTLAR
# ---------------------------------------------------------------------

# 7-13: Deniz kayıt olur, hesabı açılır, alır, satar, sıralamaya girer. 15: rapordaki ilk sorgu.
# Süre yetmezse 11 ve 15 listeden silinebilir; diğer adımlar birbirine bağlıdır.
SLAYTLAR="7 8 9 10 11 12 13 15"
# Rapordaki örneklerin tamamı, rapordaki sırayla
[ "$RAPOR" -eq 1 ] && SLAYTLAR="dml sorgu transaction view_yordam"

baslik() {
    case "$1" in
        7)  echo "Kayıt" ;;
        8)  echo "Hesap açılıyor" ;;
        9)  echo "Alış emri" ;;
        10) echo "Emir gerçekleşiyor" ;;
        11) echo "Para yetmezse" ;;
        12) echo "Satış" ;;
        13) echo "Sıralama" ;;
        15) echo "JOIN, GROUP BY, HAVING" ;;
        dml)         echo "Rapor, 7. soru: 5 DML" ;;
        sorgu)       echo "Rapor, 8. soru: 5 sorgu" ;;
        transaction) echo "Rapor: transaction" ;;
        view_yordam) echo "Rapor: view ve saklı yordam" ;;
    esac
}

etiket() { if [ "$RAPOR" -eq 1 ]; then baslik "$1"; else echo "Slayt $1: $(baslik "$1")"; fi; }

slayt_7()  { sql hikaye/1_kayit; }
slayt_8()  { sql hikaye/2_hesap; }
slayt_9()  { sql hikaye/3_emir; }
slayt_10() { sql hikaye/4_gerceklesme; }
slayt_11() { sql hikaye/5_yetersiz; }
slayt_12() { sql hikaye/6_satis; }
slayt_13() { sql view; }
slayt_15() { sql sorgu_1; }

slayt_dml()         { for i in 1 2 3 4 5; do sql "dml_$i"; [ "$i" -lt 5 ] && ara; done; }
slayt_sorgu()       { for i in 1 2 3 4 5; do sql "sorgu_$i"; [ "$i" -lt 5 ] && ara; done; }
slayt_transaction() { sql transaction_commit; ara; sql transaction_rollback; }
slayt_view_yordam() { sql view; ara; sql yordam; }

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
    if [ "$RAPOR" -eq 0 ] && [ "$no" -lt "$BASLA" ]; then
        "slayt_$no" > /dev/null 2>&1        # atlanan slaytların etkisi kalsın
        continue
    fi
    if [ "$BEKLE" -eq 1 ]; then
        echo
        read -r -p "--- $(etiket "$no") için Enter ---"
        clear
    fi
    printf '\033[1;33m%s\033[0m\n' "$(etiket "$no")"
    "slayt_$no"
done

echo
echo "Demo bitti. Sorular?   (serbest sorgu: ./demo.sh --psql)"
