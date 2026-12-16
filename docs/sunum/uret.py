"""Slaytları üretir: python3 docs/sunum/uret.py"""
import os
import random
import subprocess
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

# Her tablo grubunun rengi bütün slaytlarda aynıdır.
MAVI, MOR, YESIL, TURUNCU, PEMBE, GRI = "#2b6fd6", "#7b52c7", "#0e9267", "#e37a12", "#d23c77", "#5f6f80"
KIRMIZI, SIYAH, SOLUK = "#d3382f", "#1d2430", "#dfe3e6"
RENK = {"app_user": MAVI, "sim_session": MOR, "portfolio": YESIL, "trade_order": YESIL, "fill": YESIL,
        "asset": TURUNCU, "price_bar": TURUNCU, "news": TURUNCU, "news_asset": TURUNCU, "agent_decision": PEMBE}

CSS = f"""
@page {{ size: 1280px 720px; margin: 0 }}
* {{ box-sizing: border-box }}
body {{ margin: 0; font-family: "Avenir Next", "Segoe UI", Arial, sans-serif; color: {SIYAH}; -webkit-print-color-adjust: exact }}
section {{ width: 1280px; height: 720px; position: relative; overflow: hidden; background: #fff; break-after: page }}
section.kapak {{ background: {YESIL}; color: #fff }}
h1 {{ font-size: 104px; margin: 0; line-height: 1 }}
h2 {{ position: absolute; left: 70px; top: 46px; font-size: 44px; line-height: 1.1; margin: 0 }}
svg.zemin {{ position: absolute; left: 0; top: 0 }}
.k {{ position: absolute }}
.no {{ position: absolute; right: 44px; bottom: 26px; font-size: 17px; color: {GRI} }}
code, pre {{ font-family: Menlo, Consolas, monospace }}
pre {{ margin: 0; font-size: 19px; line-height: 1.5 }}
"""


def k(x, y, icerik, stil=""):
    return f'<div class="k" style="left:{x}px;top:{y}px;{stil}">{icerik}</div>'


def zemin(icerik):
    oklar = "".join(
        f'<marker id="ok{ad}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">'
        f'<path d="M0,0 L10,5 L0,10 z" fill="{renk}"/></marker>' for ad, renk in (("s", SIYAH), ("k", KIRMIZI), ("p", PEMBE)))
    return f'<svg class="zemin" width="1280" height="720"><defs>{oklar}</defs>{icerik}</svg>'


def ok(d, ad="s", kalin=4):
    renk = {"s": SIYAH, "k": KIRMIZI, "p": PEMBE}[ad]
    return f'<path d="{d}" fill="none" stroke="{renk}" stroke-width="{kalin}" marker-end="url(#ok{ad})"/>'


def satir(x, y, tablo, icerik, w=210, h=150, renk=None):
    """Bir tablonun tek satırı: renkli başlık, altında değerler."""
    renk = renk or RENK[tablo]
    return k(x, y, f'<div style="background:{renk};color:#fff;font:600 20px Menlo,monospace;padding:9px 14px">{tablo}</div>'
                   f'<div style="padding:12px 14px;font-size:22px;line-height:1.35">{icerik}</div>',
             f"width:{w}px;height:{h}px;border:3px solid {renk};background:#fff")


def mumlar(x, y, w, h, n, seed):
    r, p, o, adim = random.Random(seed), 0.2, [], w / n
    for i in range(n):
        yeni = min(0.93, max(0.08, p + r.uniform(-0.10, 0.16)))
        ust, alt = max(p, yeni) + r.uniform(0.01, 0.06), min(p, yeni) - r.uniform(0.01, 0.06)
        renk, cx = ("#ffffff" if yeni >= p else "#ffc93c"), x + adim * (i + 0.5)
        o.append(f'<path d="M{cx:.1f},{y + h * (1 - ust):.1f} V{y + h * (1 - alt):.1f}" stroke="{renk}" stroke-width="4"/>'
                 f'<rect x="{cx - adim * 0.33:.1f}" y="{y + h * (1 - max(p, yeni)):.1f}" width="{adim * 0.66:.1f}" '
                 f'height="{max(5, h * abs(yeni - p)):.1f}" fill="{renk}"/>')
        p = yeni
    return "".join(o)


S = []

# 1 Kapak
S.append(("kapak", zemin(mumlar(640, 90, 570, 520, 13, 8)) + k(70, 190, "<h1>Tradeoff</h1>")
          + k(74, 318, "Sanal parayla alım satım", "font-size:36px")
          + k(74, 560, "Ali Talha Yurtseven<br>Ahmet Bilal Yazıcıoğlu<br>BLM3001 Veritabanı Yönetim Sistemleri", "font-size:22px;line-height:1.5")))

# 2 Proje
S.append(("", "<h2>10.000 dolarla başlıyoruz</h2>"
          + k(500, 140, '<img src="../report/img/trade.png" style="width:710px;display:block">')
          + "".join(k(70, y, f'<div style="font-size:54px;font-weight:700;color:{r};line-height:1.1">{a}</div><div style="font-size:24px">{b}</div>')
                    for y, a, b, r in ((150, "6", "kripto para, canlı fiyat", TURUNCU), (290, "2 kat", "hedefimiz parayı ikiye katlamak", YESIL),
                                       (430, "AI", "ajanlar da yarışabiliyor", PEMBE)))))

# 3 Tablolar
kareler, x = "", 70
for ad, renk, n in (("Kullanıcı", MAVI, 3), ("Oturum", MOR, 4), ("İşlem", YESIL, 4), ("Piyasa", TURUNCU, 9), ("Yarışma", PEMBE, 9), ("Karne", GRI, 3)):
    kareler += "".join(f'<rect x="{x + i * 32}" y="520" width="27" height="27" fill="{renk}"/>' for i in range(n))
    kareler += f'<text x="{x}" y="580" font-size="20" font-weight="600" fill="{renk}">{ad}</text>'
    x += n * 32 + 24
S.append(("", "<h2>Ayşe 20 adet GAMA alıyor</h2>"
          + zemin("".join(ok(f"M{a},235 H{a + 22}") for a in (272, 506, 740, 974)) + kareler)
          + satir(70, 160, "app_user", "Ayşe Demir", 200) + satir(304, 160, "sim_session", "saat:<br>16 Haziran 2025", 200)
          + satir(538, 160, "portfolio", "nakit:<br>6.545,70", 200) + satir(772, 160, "trade_order", "buy<br>20 GAMA", 200)
          + satir(1006, 160, "fill", "20 × 54,23", 200)
          + k(70, 440, "Veritabanının tamamı: 32 tablo", "font-size:28px;font-weight:700")))


# 4 Normalizasyon
def hucreler(x, y, basliklar, satirlar, genislik, renk, h=50):
    o = ""
    for i, st in enumerate([basliklar] + satirlar):
        cx = x
        for hucre, w in zip(st, genislik):
            dolgu, yazi = (renk, "#fff") if i == 0 else ("#fff", SIYAH)
            if isinstance(hucre, tuple):
                hucre, dolgu = hucre
            o += k(cx, y + i * h, hucre, f"width:{w}px;height:{h}px;background:{dolgu};color:{yazi};border:2px solid {renk};"
                                         f"font-size:21px;line-height:{h - 5}px;padding:0 12px;white-space:nowrap;margin-right:-2px")
            cx += w - 2
    return o


A, B, C = "#fde3bd", "#ffc97d", "#f9d9e5"
S.append(("", "<h2>Bir hücrede iki değer olmaz</h2>"
          + k(70, 140, "haber_ham", f"font:600 24px Menlo,monospace;color:{KIRMIZI}")
          + hucreler(70, 182, ["id", "headline", "asset_ids"], [["1", "Teknoloji sektörü...", (f"<b>1, 2</b>", A)], ["2", "Alfa yeni ürün...", ("<b>1</b>", C)]], (60, 240, 130), KIRMIZI)
          + zemin(ok("M520,256 H588"))
          + k(620, 140, "news", f"font:600 24px Menlo,monospace;color:{TURUNCU}")
          + hucreler(620, 182, ["id", "headline"], [["1", "Teknoloji sektörü..."], ["2", "Alfa yeni ürün..."]], (60, 240), TURUNCU)
          + k(960, 140, "news_asset", f"font:600 24px Menlo,monospace;color:{TURUNCU}")
          + hucreler(960, 182, ["news_id", "asset_id"], [["1", ("<b>1</b>", A)], ["1", ("<b>2</b>", A)], ["2", ("<b>1</b>", C)]], (120, 120), TURUNCU)
          + "".join(k(70 + i * 285, 470, f'<div style="font-size:36px;font-weight:700;color:{r}">{a}</div><div style="font-size:21px;line-height:1.4">{b}</div>', "width:270px")
                    for i, (a, b, r) in enumerate((("1NF", "news<br>news_asset", TURUNCU), ("2NF", "asset, price_bar<br>llm_provider, llm_model", TURUNCU),
                                                   ("3NF", "sector, exchange<br>asset", TURUNCU), ("BCNF", "agent<br>competitor", PEMBE))))))

# 5 Kurallar
KILIT = f'<rect x="-34" y="-8" width="68" height="54" fill="{YESIL}"/><path d="M-22,-8 V-28 a22,22 0 0 1 44,0 V-8" fill="none" stroke="{YESIL}" stroke-width="10"/><circle cx="0" cy="18" r="8" fill="#fff"/>'
SAAT = f'<circle r="42" fill="none" stroke="{MOR}" stroke-width="9"/><path d="M0,-24 V0 L-18,12" fill="none" stroke="{MOR}" stroke-width="8" stroke-linecap="round"/>'
PARA = f'<circle r="44" fill="{YESIL}"/><text y="17" font-size="46" font-weight="700" fill="#fff" text-anchor="middle">−1</text>'
S.append(("", "<h2>Veritabanı “hayır” diyor</h2>"
          + zemin("".join(f'<g transform="translate({x},210)">{i}</g>' for x, i in ((120, KILIT), (520, SAAT), (920, PARA))))
          + "".join(k(x, 290, f'<div style="font-size:28px;font-weight:700;line-height:1.25;height:80px">{b}</div>'
                              f'<pre style="height:120px;font-size:18px">{escape(q)}</pre>'
                              f'<div style="background:{KIRMIZI};color:#fff;font:600 17px Menlo,monospace;padding:11px 14px;display:inline-block">{h}</div>', "width:350px")
                    for x, b, q, h in ((70, "Gerçekleşen işlem<br>değiştirilemez", "UPDATE fill\nSET price = 1", "fill_is_immutable"),
                                       (470, "Oturum saati<br>geri alınamaz", "UPDATE sim_session\nSET sim_time =\n  sim_time - '1 day'", "clock_moved_backwards"),
                                       (870, "Nakit<br>eksiye düşemez", "UPDATE portfolio\nSET cash = -1", "portfolio_cash_check")))))


# 6 Transaction
def adim(x, y, ad, alt, renk):
    return k(x, y, f'<div style="font-size:25px;font-weight:700">{ad}</div><div style="font-size:19px">{alt}</div>',
             f"width:202px;height:92px;background:{renk};color:#fff;padding:14px 16px")


S.append(("", "<h2>Ya hepsi ya hiçbiri</h2>"
          + zemin("".join(ok(f"M{x},{y} H{x + 40}") for y in (236, 466) for x in (457, 710, 963))
                  + ok("M1105,516 V590 H350 V524", "k"))
          + k(70, 200, "20 adet", "font-size:32px;font-weight:700") + k(70, 240, "nakit 6.545,70", "font-size:21px")
          + adim(250, 190, "Emir", "trade_order", YESIL) + adim(503, 190, "Saat", "sim_session", MOR)
          + adim(756, 190, "Gerçekleşme", "fill", YESIL) + adim(1008, 190, "COMMIT", "nakit 5.461,10", SIYAH)
          + k(70, 430, "5.000 adet", "font-size:30px;font-weight:700") + k(70, 470, "nakit 5.461,10", "font-size:21px")
          + adim(250, 420, "Emir", "trade_order", YESIL) + adim(503, 420, "Gerçekleşme", "fill", YESIL)
          + adim(756, 420, "Hata", "para yetmiyor", KIRMIZI) + adim(1008, 420, "ROLLBACK", "nakit 5.461,10", SIYAH)
          + k(520, 600, "emir de silinir, baştaki hâle döner", f"font-size:23px;font-weight:600;color:{KIRMIZI}")))

# 7 DML
S.append(("", "<h2>Ekle, güncelle, sil</h2>"
          + zemin(ok("M480,250 H768") + ok("M480,500 H768"))
          + satir(70, 170, "trade_order", "20 GAMA, 50 dolar<br><b>pending</b>", 400, 150)
          + satir(780, 170, "trade_order", "20 GAMA, 50 dolar<br><b style='color:#b45a00'>cancelled</b>", 400, 150)
          + satir(70, 410, "news", "Alfa ve Beta ortak ürün...<br><b>+ 2 hisse bağlantısı</b>", 400, 160)
          + satir(780, 410, "news", f"<span style='color:{GRI};text-decoration:line-through'>Alfa ve Beta ortak ürün...<br>+ 2 hisse bağlantısı</span>", 400, 160, "#a9b3bb")
          + "".join(k(x, y, f'<b style="font-size:26px;color:{r}">{t}</b>', "width:200px;text-align:center") for x, y, t, r in
                    ((525, 200, "UPDATE", "#b45a00"), (525, 450, "DELETE", KIRMIZI)))
          + k(490, 515, "CASCADE ile<br>bağlantılar da gider", "width:270px;text-align:center;font-size:19px;line-height:1.3")
          + k(70, 128, "INSERT", f"font-size:26px;font-weight:700;color:{YESIL}") + k(70, 368, "INSERT", f"font-size:26px;font-weight:700;color:{TURUNCU}")))

# 8 Sorgu
cubuk, yazi = "", ""
for i, (ad, n, hacim) in enumerate((("Zeynep", 9, 34087.09), ("Can", 5, 28836.50), ("Elif", 9, 22863.41), ("Ayşe", 9, 21401.58), ("Mehmet", 7, 16698.70))):
    y, w, can = 180 + i * 82, hacim / 34087.09 * 400, ad == "Can"
    cubuk += f'<rect x="770" y="{y}" width="{w:.0f}" height="50" fill="{"#fff" if can else MAVI}" stroke="{KIRMIZI if can else MAVI}" stroke-width="3" stroke-dasharray="{"8 6" if can else "0"}"/>'
    yazi += k(640, y + 8, ad, "width:118px;text-align:right;font-size:24px;font-weight:600")
    yazi += k(784, y + 11, f"{hacim:,.0f} $, {n} işlem".replace(",", ".", 1), f"font-size:20px;font-weight:600;color:{KIRMIZI if can else '#fff'};white-space:nowrap")
S.append(("", "<h2>İşlem hacminde kim önde?</h2>" + zemin(cubuk) + yazi
          + k(70, 172, f"""<pre style="line-height:1.62">SELECT u.display_name,
       count(f.id),
       sum(f.price * f.quantity)
FROM <b style="color:{MAVI}">app_user</b> u
JOIN <b style="color:{YESIL}">portfolio</b> p   ON ...
JOIN <b style="color:{YESIL}">trade_order</b> o ON ...
JOIN <b style="color:{YESIL}">fill</b> f        ON ...
GROUP BY u.id, u.display_name
<b style="color:{KIRMIZI}">HAVING count(f.id) > 5</b>
ORDER BY 3 DESC;</pre>""")
          + k(770, 600, "Can 5 işlemde kaldığı için HAVING eliyor", f"font-size:22px;font-weight:600;color:{KIRMIZI}")))


# 9 View ve yordam
def siralama(x, isimler):
    o = ""
    for i, (ad, d) in enumerate(isimler):
        can = ad == "Can"
        o += k(x, 200 + i * 62, f'<span style="display:inline-block;width:44px">{i + 1}</span>{ad}<span style="float:right">{d}</span>',
               f"width:390px;height:54px;padding:0 18px;line-height:54px;font-size:25px;font-weight:{700 if can else 500};"
               f"background:{'#ffc93c' if can else '#e6eefb'}")
    return o


S.append(("", "<h2>Can hesabını sıfırlıyor</h2>"
          + siralama(70, (("Zeynep", "10.135,40"), ("Ayşe", "10.062,58"), ("Elif", "10.021,11"), ("Mehmet", "9.928,83"), ("Can", "9.761,50")))
          + siralama(820, (("Zeynep", "10.135,40"), ("Ayşe", "10.062,58"), ("Elif", "10.021,11"), ("Can", "10.000,00"), ("Mehmet", "9.928,83")))
          + zemin(ok("M480,350 H800", kalin=6))
          + k(480, 278, "CALL<br>reset_main_account(4)", "width:310px;text-align:center;font:600 19px/1.45 Menlo,monospace")
          + k(480, 372, "eski hesap kapanır<br>bekleyen emirler iptal olur<br>yeni hesap açılır", "width:310px;text-align:center;font-size:21px;line-height:1.5")
          + k(70, 140, f'<b>View:</b> <code style="font-size:21px">account_leaderboard</code>', f"font-size:24px;color:{MAVI}")
          + k(820, 140, "Aynı view, yordamdan sonra", f"font-size:24px;font-weight:700;color:{MAVI}")))

# 10 Geçmiş tarihli oturum: GAMA günlük kapanışları (db/seed/ornek_veri.sql), her dördüncü gün
GAMA = [float(v) for v in """71.8,71.9,71.4,66.1,66.6,68.2,60.5,63.8,64.9,63.5,67.6,67.0,71.2,69.1,68.8,67.1,67.8,71.6,71.1,68.0,66.1,63.6,62.3,64.0,63.6,
62.8,59.6,55.2,56.7,51.1,52.2,49.8,48.4,46.5,47.1,47.4,48.6,51.1,48.0,51.6,53.9,54.7,56.3,52.5,54.1,53.9,55.1,55.2,57.1,53.6,50.9,52.5,56.6,59.2,59.7,62.7,67.3,
63.1,63.5,60.5,57.5,54.8,54.9,60.0,58.9,55.1,56.9,55.8,57.4,58.7,59.8,55.5,57.2,55.7,57.3,57.7,53.2,53.0,52.8,51.0,52.4,55.3,56.0,53.1,53.4,55.0,55.5,56.4,51.6,
49.4,53.1,53.7,54.6,57.1,56.7,55.1,55.9,56.6,50.5,51.2,54.2,54.1,52.2,53.7,57.0,58.1,56.4,56.2,59.1,63.1,60.9,61.2,58.3,63.7,56.9,59.9,62.7,60.4,59.0,60.5,60.1,
55.5,54.1,52.0,48.2,47.2,45.9,45.3,45.8,42.8,43.2""".replace("\n", "").split(",")]


def cizgi(degerler, x0, adim_x, alt, ust, y0, h):
    return " ".join(f"{x0 + i * adim_x:.1f},{y0 + h * (1 - (v - alt) / (ust - alt)):.1f}" for i, v in enumerate(degerler))


ax, kes = 1140 / (len(GAMA) - 1), 95
sx = 70 + kes * ax
S.append(("", "<h2>Ayşe geleceği göremez</h2>"
          + zemin(f'<rect x="{sx:.0f}" y="150" width="{1210 - sx:.0f}" height="330" fill="#eceff1"/>'
                  f'<polyline points="{cizgi(GAMA[:kes + 1], 70, ax, 40, 75, 170, 290)}" fill="none" stroke="{TURUNCU}" stroke-width="5" stroke-linejoin="round"/>'
                  f'<polyline points="{cizgi(GAMA[kes:], sx, ax, 40, 75, 170, 290)}" fill="none" stroke="#aeb8c0" stroke-width="4" stroke-dasharray="3 8"/>'
                  f'<path d="M{sx:.0f},140 V490" stroke="{MOR}" stroke-width="5"/>')
          + k(sx - 300, 500, "oturum saati: 17 Haziran 2025", f"width:600px;text-align:center;font-size:23px;font-weight:700;color:{MOR}")
          + k(70, 500, "GAMA, Ocak 2024", f"font-size:20px;color:{GRI}") + k(1010, 500, "Aralık 2025", f"width:200px;text-align:right;font-size:20px;color:{GRI}")
          + k(sx + 92, 180, "gizli", f"font-size:34px;font-weight:700;color:{GRI}")
          + k(70, 574, f'<pre style="font-size:23px">WHERE b.bar_end &lt;= <b style="color:{MOR}">s.sim_time</b></pre>')
          + k(650, 570, "Sonraki günler tabloda var, sorgudan dönmüyor.", "font-size:23px")))


# 11 Ajan nasıl karar veriyor
def tur(x, y, baslik, govde, renk):
    return k(x, y, f'<div style="font-size:25px;font-weight:700;color:#fff;background:{renk};padding:9px 16px">{baslik}</div>'
                   f'<div style="font-size:21px;line-height:1.45;padding:14px 16px">{govde}</div>', f"width:260px;height:210px;border:3px solid {renk}")


S.append(("", "<h2>Ajan nasıl karar veriyor?</h2>"
          + zemin("".join(ok(f"M{x},265 H{x + 24}", kalin=3) for x in (332, 625, 918)) + ok("M1080,372 V450 H200 V384", "p"))
          + tur(70, 160, "Okur", "son 20 fiyat<br>haberler<br>kendi portföyü", TURUNCU) + tur(363, 160, "Modele sorar", "Claude, GPT...<br>kullanıcının yazdığı stratejiyle", SIYAH)
          + tur(656, 160, "Karar", 'al, sat veya bekle<br>gerekçesiyle <code style="font-size:18px">agent_decision</code>', PEMBE)
          + tur(949, 160, "Emir", 'Ayşe’nin emriyle aynı tablo: <code style="font-size:18px">trade_order</code>', YESIL)
          + k(440, 458, "sonraki tur", f"width:400px;text-align:center;font-size:23px;font-weight:700;color:{PEMBE}")
          + "".join(k(70 + i * 385, 535, f'<b style="color:{r}">{a}</b><br>{b}', "width:360px;font-size:22px;line-height:1.4") for i, (a, b, r) in enumerate(
              (("Momentum", "Yükseleni al, düşünce sat.", PEMBE), ("Haberci", "Olumlu haberi olanı al.", TURUNCU), ("Temkinli", "Az al, nakdin yarısını koru.", MAVI))))))

# 12 Yarışma: competitor_equity tablosundaki örnek kayıtlar (db/seed/ornek_veri.sql)
YARIS = (("Momentum", "+%34,26", PEMBE, 7, (10000, 10184, 11280, 11256, 12139, 11675, 12268, 13426)),
         ("Haberci", "+%8,20", TURUNCU, 4, (10000, 10082, 9906, 9990, 9838, 10084, 10642, 10820)),
         ("Zeynep", "+%5,98", GRI, 4, (10000, 10246, 9912, 9828, 10442, 10598, 10598, 10598)),
         ("Temkinli", "+%4,15", MAVI, 4, (10000, 10045, 10078, 9964, 10186, 10047, 10284, 10415)))
etiket_y = {"Momentum": 152, "Haberci": 388, "Zeynep": 420, "Temkinli": 452}
S.append(("", "<h2>Ajan yarışması</h2>"
          + zemin("".join(f'<path d="M70,{y:.0f} H700" stroke="{SOLUK}" stroke-width="2"/>' for y in (170 + 320 * (1 - (v - 9500) / 4000) for v in (10000, 11000, 12000, 13000)))
                  + "".join(f'<polyline points="{cizgi(d, 70, 90, 9500, 13500, 170, 320)}" fill="none" stroke="{r}" stroke-width="{w}" stroke-linejoin="round"/>' for _, _, r, w, d in reversed(YARIS)))
          + "".join(k(716, etiket_y[ad], f"{ad} {g}", f"font-size:23px;font-weight:700;color:{r};white-space:nowrap") for ad, g, r, _, _ in YARIS)
          + k(70, 505, "Ocak 2025", f"font-size:19px;color:{GRI}") + k(600, 505, "Nisan 2025", f"width:120px;font-size:19px;color:{GRI}")
          + k(930, 218, "Momentum’un kararları", f"font-size:22px;font-weight:700;color:{PEMBE}")
          + k(930, 256, "“Yükseliş sürüyor, pozisyonu artırıyorum.”<br><br>“Zirveden dönüş başladı, azaltıyorum.”", "width:290px;font-size:21px;line-height:1.4")
          + k(70, 570, "3 ajan, 18 karar, 1 insan", "font-size:28px;font-weight:700")
          + k(70, 612, "Örnek veri: ajan kararlarını ve sonuçları gösterim için biz girdik.", f"font-size:20px;color:{GRI}")))

# 13 Kapanış
S.append(("kapak", zemin(mumlar(760, 150, 440, 420, 10, 21))
          + k(70, 120, "Sorular?", "font-size:84px;font-weight:700")
          + k(74, 290, "Ara Rapor 1<br>Ara Rapor 2<br>Final Raporu", "font-size:30px;line-height:1.6")
          + k(74, 500, "github.com/alitalhq/tradeoff", "font:600 27px Menlo,monospace;color:#ffe08a")))

govde = "".join(f'<section class="{s}">{ic}' + ("" if s else f'<div class="no">{i}</div>') + "</section>" for i, (s, ic) in enumerate(S, 1))
kaynak = HERE / "sunum.html"
kaynak.write_text(f'<!DOCTYPE html><html lang="tr"><meta charset="utf-8"><title>Tradeoff</title><style>{CSS}</style>{govde}</html>')
subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--allow-file-access-from-files",
                f"--print-to-pdf={HERE / 'sunum.pdf'}", f"file://{kaynak}"], check=True, stderr=subprocess.DEVNULL)
kaynak.unlink()
