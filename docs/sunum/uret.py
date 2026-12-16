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
        "asset": TURUNCU, "agent_decision": PEMBE, "agent_lesson": PEMBE}

CSS = f"""
@page {{ size: 1280px 720px; margin: 0 }}
* {{ box-sizing: border-box }}
body {{ margin: 0; font-family: "Avenir Next", "Segoe UI", Arial, sans-serif; color: {SIYAH}; -webkit-print-color-adjust: exact }}
section {{ width: 1280px; height: 720px; position: relative; overflow: hidden; background: #fff; break-after: page }}
section.kapak {{ background: {YESIL}; color: #fff }}
section.koyu {{ background: #18212f }}
h1 {{ font-size: 104px; margin: 0; line-height: 1 }}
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
        f'<path d="M0,0 L10,5 L0,10 z" fill="{renk}"/></marker>' for ad, renk in (("s", SIYAH),))
    return f'<svg class="zemin" width="1280" height="720"><defs>{oklar}</defs>{icerik}</svg>'


def ok(d, ad="s", kalin=4):
    renk = {"s": SIYAH, "k": KIRMIZI, "p": PEMBE}[ad]
    return f'<path d="{d}" fill="none" stroke="{renk}" stroke-width="{kalin}" marker-end="url(#ok{ad})"/>'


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


ADIMLAR = ("Kayıt", "Hesap", "Alış", "Satış", "Sıralama")
EKRAN, VURGU = "#18212f", "#ffe28a"


def serit(aktif):
    """Üstteki adım şeridi: hikâyenin neresindeyiz."""
    o = ""
    for i, ad in enumerate(ADIMLAR):
        acik = i == aktif
        o += k(70 + i * 232, 34, f"{i + 1}. {ad}", f"width:222px;height:42px;line-height:42px;text-align:center;font-size:21px;font-weight:700;"
                                                    f"background:{YESIL if acik else '#eaeef0'};color:{'#fff' if acik else GRI}")
    return o


def hikaye(aktif, baslik, ekran, veritabani, not_=""):
    """Solda Deniz'in gördüğü ekran, sağda veritabanında olan."""
    S.append(("", serit(aktif) + k(70, 100, baslik, "font-size:40px;font-weight:700")
              + k(70, 176, "Deniz’in ekranı", f"font-size:22px;font-weight:700;color:{GRI}")
              + k(500, 176, "Veritabanı", f"font-size:22px;font-weight:700;color:{GRI}")
              + k(70, 214, ekran, f"width:370px;height:370px;background:{EKRAN};color:#fff;padding:26px 28px")
              + veritabani + (k(500, 606, not_, "width:710px;font-size:24px;font-weight:600") if not_ else "")))


def kayit(y, tablo, sutunlar, x=500):
    """Tablo satırı. sutunlar: (ad, değer, genişlik[, vurgulu])"""
    renk, w = RENK[tablo], sum(c[2] for c in sutunlar)
    o = k(x, y, tablo, f"width:{w}px;background:{renk};color:#fff;font:600 20px/38px Menlo,monospace;padding:0 14px")
    cx = x
    for ad, deger, gen, *v in sutunlar:
        o += k(cx, y + 38, f'<div style="font:15px/20px Menlo,monospace;color:{GRI}">{ad}</div><div style="font-size:23px;font-weight:600;white-space:nowrap">{deger}</div>',
               f"width:{gen}px;height:70px;padding:9px 14px;border-bottom:3px solid {renk};background:{VURGU if v and v[0] else '#f5f7f8'}")
        cx += gen
    return o


def alan(ad, deger):
    return (f'<div style="font-size:17px;color:#a9b6c6">{ad}</div><div style="background:#273347;font-size:21px;padding:7px 12px;margin:3px 0 13px">{deger}</div>')


def dugme(yazi, renk=YESIL):
    return f'<div style="background:{renk};font-size:23px;font-weight:700;text-align:center;padding:11px;margin-top:8px">{yazi}</div>'


def buyuk(ust, deger, alt="", renk="#fff"):
    return (f'<div style="font-size:20px;color:#a9b6c6">{ust}</div><div style="font-size:44px;font-weight:700;color:{renk};line-height:1.25">{deger}</div>'
            f'<div style="font-size:21px">{alt}</div>')


def degisim(eski, yeni):
    return f'<span style="color:#8b8468;text-decoration:line-through;font-weight:500">{eski}</span> {yeni}'


S = []

# 1 Kapak
S.append(("kapak", zemin(mumlar(640, 90, 570, 520, 13, 8)) + k(70, 190, "<h1>Tradeoff</h1>")
          + k(74, 318, "Sanal parayla alım satım", "font-size:36px")
          + k(74, 560, "Ali Talha Yurtseven<br>Ahmet Bilal Yazıcıoğlu<br>BLM3001 Veritabanı Yönetim Sistemleri", "font-size:22px;line-height:1.5")))

# Giriş: neden yaptık. Az yazı, konuşma bizde. Sayılar 2. yarışmadan (competitor_equity, agent_decision).
# DLTA, 3 Şubat - 4 Nisan 2025 günlük mumları (demo piyasası, price_bar): %30 düşüş.
DLTA = ((106.23, 106.35, 103.74, 105.07), (105.07, 105.33, 102.19, 102.34), (102.34, 103.61, 101.56, 103.17), (103.17, 104.96, 100.63, 104.80),
        (104.80, 105.13, 100.71, 101.08), (101.08, 102.21, 100.65, 101.13), (101.13, 102.79, 100.91, 101.63), (101.63, 103.24, 101.07, 101.30),
        (101.30, 101.38, 94.12, 96.17), (96.17, 97.63, 95.59, 96.92), (96.92, 97.69, 95.66, 95.98), (95.98, 97.19, 95.06, 96.15),
        (96.15, 98.90, 95.92, 98.25), (98.25, 100.29, 97.86, 99.49), (99.49, 99.79, 96.91, 98.13), (98.13, 98.49, 96.23, 96.62),
        (96.62, 98.58, 96.06, 98.46), (98.46, 98.73, 89.29, 89.45), (89.45, 89.73, 86.28, 86.34), (86.34, 86.84, 85.35, 85.84),
        (85.84, 86.68, 85.41, 85.48), (85.48, 87.36, 85.23, 87.17), (87.17, 87.86, 85.66, 85.69), (85.69, 89.78, 85.21, 89.44),
        (89.44, 90.49, 88.63, 89.78), (89.78, 90.75, 89.11, 89.20), (89.20, 89.88, 87.40, 88.83), (88.83, 89.66, 87.72, 88.28),
        (88.28, 90.63, 88.22, 90.09), (90.09, 90.39, 89.01, 89.30), (89.30, 90.59, 89.22, 89.42), (89.42, 90.03, 88.69, 89.13),
        (89.13, 90.62, 87.52, 88.48), (88.48, 88.73, 84.23, 84.53), (84.53, 85.33, 79.22, 79.52), (79.52, 79.68, 77.15, 78.56),
        (78.56, 78.87, 75.63, 76.53), (76.53, 76.58, 74.86, 74.89), (74.89, 76.33, 74.56, 75.72), (75.72, 76.01, 74.73, 75.90),
        (75.90, 76.21, 74.74, 75.02), (75.02, 75.28, 73.14, 74.76), (74.76, 76.28, 74.68, 75.83), (75.83, 76.53, 75.27, 76.13),
        (76.13, 76.67, 73.55, 74.64))


def mum_grafigi(x, y, w, h, mumlar_):
    alt, ust = min(m[2] for m in mumlar_), max(m[1] for m in mumlar_)
    py = lambda v: y + h * (ust - v) / (ust - alt)
    adim, o = w / len(mumlar_), []
    for i, (ac, yuk, dus, kap) in enumerate(mumlar_):
        renk, cx = ("#3ec28f" if kap >= ac else KIRMIZI), x + adim * (i + 0.5)
        o.append(f'<path d="M{cx:.1f},{py(yuk):.1f} V{py(dus):.1f}" stroke="{renk}" stroke-width="2.5"/>'
                 f'<rect x="{cx - adim * 0.32:.1f}" y="{py(max(ac, kap)):.1f}" width="{adim * 0.64:.1f}" height="{max(3, py(min(ac, kap)) - py(max(ac, kap))):.1f}" fill="{renk}"/>')
    return "".join(o)


# G1 Neden çekiniyoruz: soru ve düşen bir hisse, gerisi konuşmada
S.append(("koyu", zemin(mum_grafigi(560, 90, 650, 540, DLTA))
          + k(70, 120, "Hiç borsada<br>işlem yaptınız mı?", "font-size:64px;font-weight:700;line-height:1.15;color:#fff")))

# G2 Risksiz alan: canlı sitenin ekranı
S.append(("", k(70, 46, "Gerçek fiyatlar, sanal para", "font-size:44px;font-weight:700")
          + k(70, 130, '<img src="ekran_trade.png" style="width:1140px;display:block">', "width:1140px;height:540px;overflow:hidden;border:2px solid #dfe3e6")))

# G3 Yapay zekâ ne kadar iyi
BATTLE = (("Gemini", "gemini-neon-4-low", 15.99, MAVI), ("Claude", "claude-opus-5-5", 10.01, TURUNCU), ("ChatGPT", "chatgpt-6.1-sol-medium", 6.65, YESIL))
BUYHOLD, OLCEK = 15.45, 34
cubuk = "".join(f'<rect x="330" y="{200 + i * 120}" width="{g * OLCEK:.0f}" height="74" fill="{r}"/>' for i, (_, _, g, r) in enumerate(BATTLE))
bh = 330 + BUYHOLD * OLCEK
S.append(("", k(70, 46, "Yapay zekâ ne kadar iyi?", "font-size:44px;font-weight:700")
          + k(70, 112, "Aynı 3 ay, aynı 6 hisse. Hisse adları, tarihler ve fiyatlar gizli.", f"font-size:24px;color:{GRI}")
          + zemin(cubuk + f'<path d="M{bh:.0f},180 V560" stroke="{SIYAH}" stroke-width="4" stroke-dasharray="10 8"/>')
          + "".join(k(70, 204 + i * 120, f'<div style="font-size:30px;font-weight:700">{a}</div><div style="font:15px Menlo,monospace;color:{GRI}">{m}</div>', "width:250px")
                    + k(330 + g * OLCEK + 16, 218 + i * 120, f"+%{g:.2f}".replace(".", ","), f"font-size:34px;font-weight:700;color:{r}")
                    for i, (a, m, g, r) in enumerate(BATTLE))
          + k(bh - 170, 572, f'<b>Hiçbir şey yapmasan: +%{BUYHOLD:.2f}</b>'.replace(".", ","), "width:340px;text-align:center;font-size:22px")))


# G4 İnsana ne katar: Claude'un 27 Ocak kararı, veritabanında durduğu gibi
def metin_hucresi(x, y, w, tablo, ad, metin):
    return k(x, y, f'<div style="font:15px/20px Menlo,monospace;color:{GRI}">{ad}</div><div style="font-size:24px;font-weight:600;line-height:1.35">{metin}</div>',
             f"width:{w}px;padding:9px 14px 12px;border-bottom:3px solid {RENK[tablo]};background:{VURGU}")


S.append(("", k(70, 46, "İnsana ne katar?", "font-size:44px;font-weight:700")
          + kayit(130, "agent_decision", (("id", "23", 90), ("competitor_id", "2", 180), ("sim_time", "2025-01-27 21:00", 290)), 70)
          + metin_hucresi(70, 238, 1140, "agent_decision", "rationale",
                          "TKR_01 was downgraded right after I bought it and is down almost 6%; the reason for the trade is gone, so cutting it. …")
          + kayit(390, "trade_order", (("id", "30", 80), ("decision_id", "23", 160, 1), ("side", "sell", 100), ("status", "filled", 130)), 70)
          + kayit(390, "agent_lesson", (("source_decision_id", "23", 250, 1),), 610)
          + metin_hucresi(610, 498, 600, "agent_lesson", "lesson", "When the news that justified a small position reverses, exit quickly instead of hoping.")))

# 2 Yol haritası
S.append(("", k(70, 60, "Deniz 10.000 dolar sanal parayla başlıyor", "font-size:44px;font-weight:700")
          + k(70, 124, "Her tıklamada veritabanında ne oluyor?", f"font-size:28px;color:{GRI}")
          + zemin("".join(ok(f"M{x},300 H{x + 24}") for x in (276, 512, 748, 984)))
          + "".join(k(70 + i * 236, 220, f'<div style="background:{r};color:#fff;height:160px;padding:24px 18px"><div style="font-size:24px">{i + 1}</div>'
                                         f'<div style="font-size:32px;font-weight:700;line-height:1.3">{ad}</div></div>'
                                         f'<div style="font:600 18px/1.6 Menlo,monospace;color:{r};margin-top:14px">{t}</div>', "width:200px")
                    for i, (ad, t, r) in enumerate((("Kayıt", "app_user", MAVI), ("Hesap", "sim_session<br>portfolio", MOR), ("Alış", "trade_order<br>fill", YESIL),
                                                    ("Satış", "trade_order<br>fill", YESIL), ("Sıralama", "view", TURUNCU))))
          + k(70, 560, "PostgreSQL, FastAPI, React. Fiyatlar Binance’ten canlı geliyor.", "font-size:24px")))

# 3 Kayıt
hikaye(0, "Deniz kayıt oluyor",
       alan("Ad", "Deniz Aydın") + alan("E-posta", "deniz@example.com") + alan("Parola", "••••••••") + dugme("Kayıt ol"),
       kayit(214, "app_user", (("id", "6", 80), ("email", "deniz@example.com", 270), ("display_name", "Deniz Aydın", 180), ("password_hash", "$argon2id$...", 180)))
       + k(500, 366, f'<b style="color:{MAVI}">INSERT</b>: bir satır eklendi.', "font-size:26px")
       + k(500, 440, f'Aynı e-postayla ikinci kayıt:', "font-size:24px")
       + k(500, 482, "ERROR: duplicate key ... app_user_email_key", f"background:{KIRMIZI};color:#fff;font:600 19px Menlo,monospace;padding:12px 16px"),
       "E-posta UNIQUE. Parolanın kendisi değil, özeti saklanıyor.")

# 4 Hesap
hikaye(1, "Hesabı açılıyor",
       buyuk("Hesap değeri", "10.000,00 $", "Hedef: 20.000 $") + '<div style="margin-top:38px;font-size:21px;line-height:1.7;color:#c8d2df">Elinde coin yok<br>İşlem yok</div>',
       k(500, 214, f'<b style="color:{MOR}">CALL</b> open_main_account(6);', "font:24px Menlo,monospace")
       + kayit(276, "sim_session", (("id", "12", 90), ("owner_user_id", "6", 190), ("mode", "live", 140), ("status", "running", 180)))
       + kayit(420, "portfolio", (("id", "15", 90), ("session_id", "12", 190), ("cash", "10.000,00", 320, 1))),
       "Saklı yordam iki tabloyu birlikte dolduruyor.")

# 5 Alış emri
hikaye(2, "AVAX almak istiyor",
       '<div style="font-size:26px;font-weight:700;margin-bottom:18px">AVAX al</div>' + alan("Adet", "500") + alan("Nakit", "10.000,00 $") + dugme("Satın al"),
       kayit(214, "trade_order", (("id", "54", 90), ("portfolio_id", "15", 170), ("side", "buy", 110), ("quantity", "500", 130), ("status", "pending", 180, 1)))
       + kayit(390, "portfolio", (("id", "15", 90), ("cash", "10.000,00", 250))),
       "Emir yazıldı ama henüz gerçekleşmedi. Nakit aynı.")

# 6 Gerçekleşme
hikaye(2, "Yeni fiyat geliyor, emir gerçekleşiyor",
       buyuk("AVAX", "6,00 $") + f'<div style="background:{YESIL};font-size:22px;font-weight:700;padding:12px 16px;margin:28px 0 22px">500 AVAX alındı</div>' + buyuk("Nakit", "7.000,00 $"),
       kayit(214, "fill", (("order_id", "54", 130), ("price", "6,00", 130), ("quantity", "500", 130)))
       + k(920, 250, "satır eklenir", f"font-size:24px;font-weight:700;color:{YESIL}")
       + zemin(ok("M590,330 V392") + ok("M1010,330 V392") + f'<path d="M588,330 H1012" stroke="{SIYAH}" stroke-width="4"/>')
       + k(640, 344, "tetikleyici: trg_fill_apply", f"width:330px;text-align:center;font-size:23px;font-weight:700;color:{PEMBE}")
       + kayit(400, "portfolio", (("cash", degisim("10.000", "7.000,00"), 340, 1),))
       + kayit(400, "trade_order", (("status", degisim("pending", "filled"), 340, 1),), 870),
       "Hepsi tek transaction: ya üçü birden olur ya hiçbiri.")

# 7 Para yetmezse
hikaye(2, "Parası yetmezse?",
       '<div style="font-size:26px;font-weight:700;margin-bottom:18px">AVAX al</div>' + alan("Adet", "5.000") + alan("Tutar", "30.000,00 $")
       + f'<div style="background:{KIRMIZI};font-size:22px;font-weight:700;padding:12px 16px;margin-top:16px">Nakit yetersiz</div>',
       k(500, 214, f'<pre style="font-size:21px;line-height:1.6">BEGIN;\nINSERT INTO fill ...\n<b style="color:{KIRMIZI}">ERROR: portfolio_cash_check</b>\nROLLBACK;</pre>')
       + k(930, 238, f'<b>CHECK (cash >= 0)</b><br>Nakit −23.000 olacaktı.', "width:290px;font-size:23px;line-height:1.5")
       + kayit(420, "portfolio", (("cash", "7.000,00", 220),)) + kayit(420, "trade_order", (("status", "rejected", 170, 1), ("reject_reason", "insufficient_cash", 280)), 760),
       "Nakit değişmedi, emir reddedildi.")

# 8 Satış
hikaye(3, "Fiyat yükseliyor, satıyor",
       buyuk("AVAX", "7,20 $", "6,00’dan alınmıştı") + f'<div style="background:{KIRMIZI};font-size:22px;font-weight:700;padding:12px 16px;margin:18px 0">500 AVAX satıldı</div>'
       + buyuk("Nakit", "10.600,00 $", "", "#6fe0b5"),
       kayit(214, "trade_order", (("side", "sell", 130, 1), ("quantity", "500", 130), ("status", "filled", 150)))
       + kayit(346, "fill", (("price", "7,20", 130, 1), ("quantity", "500", 130)))
       + kayit(478, "portfolio", (("cash", degisim("7.000", "10.600,00"), 410, 1),))
       + k(960, 240, f'<span style="color:{GRI}">alış</span> 500 × 6,00<br><span style="color:{GRI}">satış</span> 500 × 7,20<br><b style="font-size:38px;color:{YESIL}">+600 $</b>', "font-size:25px;line-height:1.6"),
       "Aynı tablolar, aynı tetikleyici. Bu sefer nakit artıyor.")

# 9 Sıralama
ISIMLER = (("Deniz", "10.600,00"), ("Zeynep", "10.135,40"), ("Ayşe", "10.062,58"), ("Elif", "10.021,11"), ("Mehmet", "9.928,83"), ("Can", "9.761,50"))
hikaye(4, "Birinci sıraya çıkıyor",
       "".join(f'<div style="font-size:22px;padding:10px 12px;margin-bottom:5px;{"background:" + VURGU + ";color:" + SIYAH + ";font-weight:700" if i == 0 else "background:#273347"}">'
               f'<span style="display:inline-block;width:34px">{i + 1}</span>{a}<span style="float:right">{d}</span></div>' for i, (a, d) in enumerate(ISIMLER)),
       k(500, 214, f'<pre style="font-size:21px;line-height:1.6"><b style="color:{TURUNCU}">CREATE VIEW</b> account_leaderboard <b style="color:{TURUNCU}">AS</b>\nSELECT ... nakit + coinlerin değeri\nFROM <b style="color:{MOR}">sim_session</b>\n'
                   f'JOIN <b style="color:{MAVI}">app_user</b>  ...\nJOIN <b style="color:{YESIL}">portfolio</b> ...</pre>')
       + k(500, 440, f'<pre style="font-size:21px;line-height:1.6">SELECT display_name, equity\nFROM account_leaderboard\nORDER BY equity DESC;</pre>'),
       "View veri saklamaz, her açılışta yeniden hesaplanır.")


# 10 Şema
def kutu(x, y, ad, w=178):
    return k(x, y, ad, f"width:{w}px;background:{RENK[ad]};color:#fff;font:600 20px/58px Menlo,monospace;text-align:center")


kareler, x = "", 70
for ad, renk, n in (("Kullanıcı", MAVI, 3), ("Oturum", MOR, 4), ("İşlem", YESIL, 4), ("Piyasa", TURUNCU, 9), ("Yarışma", PEMBE, 9), ("Karne", GRI, 3)):
    kareler += "".join(f'<rect x="{x + i * 32}" y="540" width="27" height="27" fill="{renk}"/>' for i in range(n))
    kareler += f'<text x="{x}" y="598" font-size="20" font-weight="600" fill="{renk}">{ad}</text>'
    x += n * 32 + 24
S.append(("", k(70, 46, "Deniz’in geçtiği tablolar", "font-size:44px;font-weight:700")
          + zemin("".join(f'<path d="M{a},189 H{a + 62}" stroke="{SIYAH}" stroke-width="4"/>' for a in (244, 484, 724, 964))
                  + "".join(f'<text x="{a + 6}" y="178" font-size="19" font-weight="700">1</text><text x="{a + 40}" y="178" font-size="19" font-weight="700">{n}</text>' for a, n in ((244, "N"), (484, "N"), (724, "N"), (964, "1")))
                  + f'<path d="M879,218 V320" stroke="{SIYAH}" stroke-width="4"/><text x="890" y="242" font-size="19" font-weight="700">N</text><text x="890" y="312" font-size="19" font-weight="700">1</text>' + kareler)
          + kutu(70, 160, "app_user") + kutu(310, 160, "sim_session") + kutu(550, 160, "portfolio") + kutu(790, 160, "trade_order") + kutu(1030, 160, "fill") + kutu(790, 320, "asset")
          + k(70, 290, f'<b>Normalizasyon</b><br>Emirde coinin adı değil, <code style="font-size:21px">asset_id</code> duruyor.<br>Ad tek yerde, <code style="font-size:21px">asset</code> tablosunda.', "width:620px;font-size:25px;line-height:1.55")
          + k(70, 470, "Veritabanının tamamı: 32 tablo", "font-size:28px;font-weight:700")))

# 11 Sorgu
cubuk, yazi = "", ""
for i, (ad, n, hacim) in enumerate((("Zeynep", 9, 34087.09), ("Can", 5, 28836.50), ("Elif", 9, 22863.41), ("Ayşe", 8, 20316.98), ("Mehmet", 7, 16698.70))):
    y, w, can = 170 + i * 82, hacim / 34087.09 * 400, ad == "Can"
    cubuk += f'<rect x="770" y="{y}" width="{w:.0f}" height="50" fill="{"#fff" if can else MAVI}" stroke="{KIRMIZI if can else MAVI}" stroke-width="3" stroke-dasharray="{"8 6" if can else "0"}"/>'
    yazi += k(640, y + 8, ad, "width:118px;text-align:right;font-size:24px;font-weight:600")
    yazi += k(784, y + 11, f"{int(hacim):,} $, {n} işlem".replace(",", ".", 1), f"font-size:20px;font-weight:600;color:{KIRMIZI if can else '#fff'};white-space:nowrap")
S.append(("", k(70, 46, "En aktif yatırımcılar kim?", "font-size:44px;font-weight:700") + zemin(cubuk) + yazi
          + k(70, 162, f"""<pre style="line-height:1.62">SELECT u.display_name,
       count(f.id),
       sum(f.price * f.quantity)
FROM <b style="color:{MAVI}">app_user</b> u
JOIN <b style="color:{YESIL}">portfolio</b> p   ON ...
JOIN <b style="color:{YESIL}">trade_order</b> o ON ...
JOIN <b style="color:{YESIL}">fill</b> f        ON ...
GROUP BY u.id, u.display_name
<b style="color:{KIRMIZI}">HAVING count(f.id) > 5</b>
ORDER BY 3 DESC;</pre>""")
          + k(770, 592, "Can 5 işlemde kaldığı için HAVING eliyor", f"font-size:22px;font-weight:600;color:{KIRMIZI}")))


def cizgi(degerler, x0, adim_x, alt, ust, y0, h):
    return " ".join(f"{x0 + i * adim_x:.1f},{y0 + h * (1 - (v - alt) / (ust - alt)):.1f}" for i, v in enumerate(degerler))


# 12 Ajanlar: 2. yarışmanın competitor_equity kayıtları (13 karar turu + bitiş)
YARIS = (("Gemini", "+%15,99", MAVI, 6, (10000, 10551, 10942, 10917, 10904, 10959, 11231, 10894, 10899, 10923, 11150, 11439, 11857, 11599)),
         ("Claude", "+%10,01", TURUNCU, 5, (10000, 10527, 10790, 10747, 10783, 10735, 10781, 10576, 10517, 10571, 10654, 10874, 11081, 11001)),
         ("ChatGPT", "+%6,65", YESIL, 5, (10000, 10313, 10508, 10511, 10516, 10527, 10701, 10529, 10487, 10487, 10532, 10612, 10738, 10665)))
ALT, UST, Y0, H, ADIM = 9800, 12000, 300, 260, 630 / 13
etiket_y = tuple(Y0 + H * (1 - (d[-1] - ALT) / (UST - ALT)) - 16 for *_, d in YARIS)
S.append(("", k(70, 46, "Yapay zekâ da aynı yoldan işlem yapıyor", "font-size:44px;font-weight:700")
          + zemin("".join(ok(f"M{x},157 H{x + 46}") for x in (300, 590, 880))
                  + "".join(f'<path d="M70,{Y0 + H * (1 - (v - ALT) / (UST - ALT)):.0f} H700" stroke="{SOLUK}" stroke-width="2"/>' for v in (10000, 11000, 12000))
                  + "".join(f'<polyline points="{cizgi(d, 70, ADIM, ALT, UST, Y0, H)}" fill="none" stroke="{r}" stroke-width="{w}" stroke-linejoin="round"/>' for _, _, r, w, d in reversed(YARIS)))
          + "".join(k(70 + i * 290, 136, f'<div style="background:{r};color:#fff;font-size:22px;font-weight:700;padding:8px 14px">{a}</div><div style="font-size:19px;padding:6px 2px">{b}</div>', "width:224px")
                    for i, (a, b, r) in enumerate((("Fiyatı okur", "ve haberleri", TURUNCU), ("Modele sorar", "al, sat, bekle", SIYAH), ("Gerekçesini yazar", "agent_decision", PEMBE), ("Emir verir", "trade_order", YESIL))))
          + "".join(k(716, y, f"{ad} {g}", f"font-size:23px;font-weight:700;color:{r};white-space:nowrap") for (ad, g, r, _, _), y in zip(YARIS, etiket_y))
          + k(960, 330, "“Bu hafta %15 daha yükseldi. Yükselişte %30’unu satıyorum.”", "width:250px;font-size:22px;line-height:1.4") + k(960, 436, "Claude’un son kararı", f"font-size:18px;color:{GRI}")
          + k(70, 612, "Her turdaki hesap değeri competitor_equity tablosunda: 3 ajan × 14 satır.", f"font-size:20px;color:{GRI}")))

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
