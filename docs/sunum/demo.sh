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

# 3-9: Deniz kayıt olur, hesabı açılır, alır, satar, sıralamaya girer. 11: rapordaki ilk sorgu.
# Süre yetmezse 7 ve 11 listeden silinebilir; diğer adımlar birbirine bağlıdır.
SLAYTLAR="3 4 5 6 7 8 9 11"
# Rapordaki örneklerin tamamı, rapordaki sırayla
[ "$RAPOR" -eq 1 ] && SLAYTLAR="dml sorgu transaction view_yordam"

baslik() {
    case "$1" in
        3)  echo "Kayıt" ;;
        4)  echo "Hesap açılıyor" ;;
        5)  echo "Alış emri" ;;
        6)  echo "Emir gerçekleşiyor" ;;
        7)  echo "Para yetmezse" ;;
        8)  echo "Satış" ;;
        9)  echo "Sıralama" ;;
        11) echo "JOIN, GROUP BY, HAVING" ;;
        dml)         echo "Rapor, 7. soru: 5 DML" ;;
        sorgu)       echo "Rapor, 8. soru: 5 sorgu" ;;
        transaction) echo "Rapor: transaction" ;;
        view_yordam) echo "Rapor: view ve saklı yordam" ;;
    esac
}

etiket() { if [ "$RAPOR" -eq 1 ]; then baslik "$1"; else echo "Slayt $1: $(baslik "$1")"; fi; }

slayt_3()  { sql hikaye/1_kayit; }
slayt_4()  { sql hikaye/2_hesap; }
slayt_5()  { sql hikaye/3_emir; }
slayt_6()  { sql hikaye/4_gerceklesme; }
slayt_7()  { sql hikaye/5_yetersiz; }
slayt_8()  { sql hikaye/6_satis; }
slayt_9()  { sql view; }
slayt_11() { sql sorgu_1; }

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
