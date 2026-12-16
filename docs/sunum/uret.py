"""Slaytları üretir: sunum.html → sunum.pdf (başsız Chrome ile).   python3 docs/sunum/uret.py"""
import os
import random
import subprocess
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
INK, BG, GREEN, RED, AMBER, GREY = "#17223b", "#e9edf2", "#0f8a63", "#c8443a", "#b7791f", "#5c6880"

CSS = f"""
@page {{ size: 1280px 720px; margin: 0 }}
* {{ box-sizing: border-box }}
body {{ margin: 0; font-family: "Avenir Next", "Segoe UI", sans-serif; color: {INK}; -webkit-print-color-adjust: exact }}
section {{ width: 1280px; height: 720px; position: relative; overflow: hidden; background: {BG}; padding: 66px 86px; break-after: page }}
section.koyu {{ background: {INK}; color: #f2f5f9 }}
h1 {{ font-size: 84px; line-height: 1; margin: 0; font-weight: 700 }}
h2 {{ font-size: 42px; line-height: 1.15; margin: 0; font-weight: 700 }}
.no {{ position: absolute; right: 86px; bottom: 38px; font: 15px Menlo, monospace; color: {GREY} }}
.kart {{ background: #fff; border-radius: 12px; padding: 24px 26px }}
.ad {{ font-weight: 700; font-size: 24px }}
.kucuk {{ font-size: 20px; line-height: 1.4; color: {GREY} }}
pre, code {{ font-family: Menlo, monospace }}
pre {{ margin: 0; font-size: 17px; line-height: 1.5; white-space: pre }}
.yesil {{ color: {GREEN} }} .kirmizi {{ color: {RED} }} .amber {{ color: {AMBER} }}
.sira {{ display: flex; gap: 26px }}
.demo {{ position: absolute; left: 86px; bottom: 34px; background: {INK}; color: #fff; font: 16px Menlo, monospace; padding: 8px 14px; border-radius: 7px }}
.demo b {{ color: #67d3a6; font-weight: 400 }}
table {{ border-collapse: collapse; font-size: 20px }}
td, th {{ padding: 9px 16px; text-align: left; border-bottom: 1px solid #dde3ea }} th {{ color: {GREY}; font-weight: 600; font-size: 17px }}
td.s, th.s {{ text-align: right; font-variant-numeric: tabular-nums }}
.abs {{ position: absolute }}
"""


def mumlar(x, y, w, h, n=17, seed=8):
    """Kapak ve kapanıştaki mum grafiği."""
    r, p, o = random.Random(seed), 0.25, []
    adim = w / n
    for i in range(n):
        yeni = min(0.93, max(0.08, p + r.uniform(-0.10, 0.145)))
        ust, alt = max(p, yeni) + r.uniform(0.01, 0.06), min(p, yeni) - r.uniform(0.01, 0.06)
        renk = "#3fbf8f" if yeni >= p else "#e0675c"
        cx = x + adim * (i + 0.5)
        o.append(f'<path d="M{cx:.1f},{y + h * (1 - ust):.1f} V{y + h * (1 - alt):.1f}" stroke="{renk}" stroke-width="2.5"/>'
                 f'<rect x="{cx - adim * 0.32:.1f}" y="{y + h * (1 - max(p, yeni)):.1f}" width="{adim * 0.64:.1f}" '
                 f'height="{max(4, h * abs(yeni - p)):.1f}" rx="2" fill="{renk}"/>')
        p = yeni
    return f'<svg class="abs" style="left:0;top:0" width="1280" height="720">{"".join(o)}</svg>'


def svg(icerik):
    return (f'<svg class="abs" style="left:0;top:0" width="1280" height="720"><defs><marker id="ok" viewBox="0 0 10 10" refX="9" refY="5" '
            f'markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{GREY}"/></marker></defs>{icerik}</svg>')


def ok(d):
    return f'<path d="{d}" fill="none" stroke="{GREY}" stroke-width="2" marker-end="url(#ok)"/>'


def tablo_kutu(x, y, ad, satirlar, w=196, vurgu=False):
    s = "".join(f'<div style="display:flex;justify-content:space-between"><span>{a}</span><span class="amber">{k}</span></div>'
                for a, k in satirlar)
    renk = GREEN if vurgu else INK
    return (f'<div class="abs" style="left:{x}px;top:{y}px;width:{w}px;background:#fff;border-radius:9px;overflow:hidden">'
            f'<div style="background:{renk};color:#fff;font:600 18px Menlo,monospace;padding:8px 12px">{ad}</div>'
            f'<div style="font:15px/1.6 Menlo,monospace;padding:8px 12px 10px">{s}</div></div>')


def demo(no):
    return f'<div class="demo"><b>canlı</b>  demo.sh, slayt {no}</div>'


S = []

# 1
S.append(("koyu", mumlar(700, 130, 500, 440) + """
<div class="abs" style="left:86px;top:210px;width:600px"><h1>Tradeoff</h1>
<p style="font-size:30px;line-height:1.35;margin:26px 0 0;color:#c9d3e0">Sanal parayla alım satım.<br>Kurallarını veritabanı koruyor.</p></div>
<p class="abs" style="left:86px;bottom:52px;font-size:19px;line-height:1.5;margin:0;color:#9fb0c6">Ali Talha Yurtseven, Ahmet Bilal Yazıcıoğlu<br>BLM3001 Veritabanı Yönetim Sistemleri</p>"""))

# 2
S.append(("", """<h2>10.000 dolar sanal para, gerçek fiyatlar</h2>
<img class="abs" src="../report/img/trade.png" style="left:86px;top:156px;width:742px;border-radius:10px">
<div class="abs" style="left:872px;top:156px;width:330px">
<p class="ad" style="margin:0">Amaç parayı katlamak</p><p class="kucuk" style="margin:6px 0 30px">Altı kripto para, Binance'ten canlı fiyat</p>
<p class="ad" style="margin:0">Geçmişte de denenebilir</p><p class="kucuk" style="margin:6px 0 30px">Zaman Makinesi, yapay zekâ yarışması, karne</p>
<p class="ad" style="margin:0">ORM yok, her erişim SQL</p><p class="kucuk" style="margin:6px 0 0">PostgreSQL 16, FastAPI, React</p></div>"""))

# 3
S.append(("", """<h2>Bir alış beş tablodan geçer</h2>"""
          + svg(ok("M282,262 H312") + ok("M510,262 H540") + ok("M738,262 H768") + ok("M966,262 H996")
                + ok("M868,470 V344"))
          + tablo_kutu(86, 190, "app_user", [("id", "PK"), ("email", "UQ")])
          + tablo_kutu(314, 190, "sim_session", [("owner_user_id", "FK"), ("sim_time", "")])
          + tablo_kutu(542, 190, "portfolio", [("session_id", "FK"), ("cash", "")])
          + tablo_kutu(770, 190, "trade_order", [("portfolio_id", "FK"), ("asset_id", "FK"), ("side", ""), ("status", "")], vurgu=True)
          + tablo_kutu(998, 190, "fill", [("order_id", "FK UQ"), ("price", ""), ("quantity", "")], vurgu=True)
          + tablo_kutu(770, 472, "asset", [("symbol", "UQ"), ("sector_id", "FK")])
          + f"""<div class="abs" style="left:86px;top:424px;width:600px;display:flex;gap:44px">
<div><div style="font-size:58px;font-weight:700">32</div><div class="kucuk">tablo</div></div>
<div><div style="font-size:58px;font-weight:700">47</div><div class="kucuk">yabancı anahtar</div></div>
<div><div style="font-size:58px;font-weight:700">43</div><div class="kucuk">CHECK</div></div>
<div><div style="font-size:58px;font-weight:700">19</div><div class="kucuk">tetikleyici</div></div></div>
<p class="abs kucuk" style="left:86px;top:566px;width:610px;margin:0">Kalanlar: piyasa verisi ve haberler, yarışma, karne.</p>"""))

# 4
S.append(("", f"""<h2>Virgüllü liste, ara tabloya dönüştü</h2>
<div class="kart abs" style="left:86px;top:172px;width:430px"><div class="ad kirmizi">Önce: haber_ham</div>
<table style="margin-top:12px;width:100%"><tr><th>id</th><th>headline</th><th>asset_ids</th></tr>
<tr><td>1</td><td>Teknoloji sek…</td><td class="kirmizi"><code>1, 2</code></td></tr><tr><td>3</td><td>Hatalı bağl…</td><td class="kirmizi"><code>1, 99</code></td></tr></table></div>
{svg(ok("M530,290 H616"))}
<div class="kart abs" style="left:632px;top:172px;width:270px"><div class="ad yesil">news</div>
<table style="margin-top:12px;width:100%"><tr><th>id</th><th>headline</th></tr><tr><td>1</td><td>Teknoloji…</td></tr><tr><td>3</td><td>Hatalı bağl…</td></tr></table></div>
<div class="kart abs" style="left:924px;top:172px;width:270px"><div class="ad yesil">news_asset</div>
<table style="margin-top:12px;width:100%"><tr><th>news_id</th><th>asset_id</th></tr><tr><td>1</td><td>1</td></tr><tr><td>1</td><td>2</td></tr><tr><td>3</td><td>1</td></tr></table></div>
<p class="abs kucuk" style="left:86px;top:418px;width:470px;margin:0;font-size:19px">99 numaralı hisse yok, ama metin olduğu için yazılabiliyordu. Yabancı anahtar artık bunu reddediyor.</p>
<div class="abs sira" style="left:86px;top:520px;width:1108px">
{"".join(f'<div class="kart" style="flex:1;padding:16px 18px"><div class="ad">{a}</div><div class="kucuk" style="font-size:18px">{b}</div></div>' for a, b in
         [("1NF", "haber ↔ hisse"), ("2NF", "fiyat, model"), ("3NF", "sektör, borsa"), ("BCNF", "ajan, yarışma"), ("Kayıpsız", "5 örnekte fark 0"),])}</div>"""))


# 5
def kural(baslik, sql, hata, tur):
    return (f'<div class="kart" style="display:flex;align-items:center;gap:30px;padding:20px 26px"><div style="width:280px"><div class="ad">{baslik}</div>'
            f'<div class="kucuk" style="font-size:18px">{tur}</div></div><pre style="flex:1">{escape(sql)}\n<span class="kirmizi">{escape(hata)}</span></pre></div>')


S.append(("", f"""<h2>Kuralı bozan yazma reddedilir</h2>
<div class="abs" style="left:86px;top:160px;width:1108px;display:flex;flex-direction:column;gap:20px">
{kural("İşlem değiştirilemez", "UPDATE fill SET price = 1 WHERE id = 1;", "ERROR: fill_is_immutable", "tetikleyici")}
{kural("Saat geri alınamaz", "UPDATE sim_session SET sim_time = sim_time - interval '1 day' …", "ERROR: clock_moved_backwards", "tetikleyici")}
{kural("Nakit eksiye düşmez", "UPDATE portfolio SET cash = -1 WHERE id = 1;", "ERROR: … check constraint portfolio_cash_check", "CHECK kısıtı")}</div>
<p class="abs kucuk" style="left:86px;top:556px;margin:0">API'yi atlayıp doğrudan veritabanına yazan da aynı hatayı alır.</p>{demo(5)}"""))


# 6
def adimlar(y, parcalar):
    o, x = [], 260
    for i, (ust, alt, renk) in enumerate(parcalar):
        o.append(f'<div class="abs kart" style="left:{x}px;top:{y}px;width:208px;height:112px;padding:18px;border-top:6px solid {renk}">'
                 f'<div class="ad" style="font-size:21px">{ust}</div><div class="kucuk" style="font-size:17px;line-height:1.3">{alt}</div></div>')
        x += 242
    return "".join(o)


oklar = "".join(ok(f"M{x},{y} H{x + 30}") for y in (226, 426) for x in (470, 712, 954))
S.append(("", f"""<h2>Alış ya tamamlanır ya hiç olmamış sayılır</h2>{svg(oklar)}
<div class="abs ad" style="left:86px;top:196px">20 adet<div class="kucuk">parası yetiyor</div></div>
{adimlar(170, [("Emir", "trade_order satırı", INK), ("Saat", "sim_time ilerler", INK), ("Gerçekleşme", "fill; nakdi tetikleyici düşürür", INK), ("COMMIT", "nakit 5.461,10", GREEN)])}
<div class="abs ad" style="left:86px;top:396px">5.000 adet<div class="kucuk">parası yetmiyor</div></div>
{adimlar(370, [("Emir", "trade_order satırı", INK), ("Gerçekleşme", "fill eklenirken nakit eksiye iner", INK), ("Hata", "CHECK (cash >= 0)", RED), ("ROLLBACK", "emir de silinir, nakit aynı", RED)])}
<p class="abs kucuk" style="left:86px;top:536px;width:1108px;margin:0">Portföy satırı <code style="font-size:18px">FOR UPDATE</code> ile kilitlenir: aynı anda gelen iki alış aynı parayı harcayamaz.</p>{demo(6)}"""))


# 7
def dml(ad, renk, ne, sql, sonuc):
    return (f'<div class="kart" style="flex:1;height:356px;border-top:6px solid {renk}"><div class="ad" style="color:{renk}">{ad}</div>'
            f'<div class="kucuk" style="margin:4px 0 18px;height:56px">{ne}</div><pre style="font-size:16.5px">{escape(sql)}</pre>'
            f'<div style="margin-top:18px;font-size:19px;font-weight:600">{sonuc}</div></div>')


S.append(("", f"""<h2>Ekle, değiştir, sil</h2>
<div class="abs sira" style="left:86px;top:166px;width:1108px">
{dml("INSERT", GREEN, "Ayşe, GAMA için 50 dolardan limit emri veriyor", "INSERT INTO trade_order (…)" + chr(10) + "SELECT p.id, a.id, 'buy'," + chr(10) + "  'limit', 20, 50.00," + chr(10) + "  s.sim_time" + chr(10) + "FROM app_user u JOIN …", "status: pending")}
{dml("UPDATE", AMBER, "Vazgeçiyor, emir iptal oluyor", "UPDATE trade_order o" + chr(10) + "SET status = 'cancelled'" + chr(10) + "FROM portfolio p JOIN …" + chr(10) + "WHERE …" + chr(10) + "  o.status = 'pending'", "status: cancelled")}
{dml("DELETE", RED, "Haber siliniyor, hisse bağlantıları da gidiyor", "DELETE FROM news" + chr(10) + "WHERE source = 'ornek'" + chr(10) + "  AND external_id = …" + chr(10) + chr(10) + "-- ON DELETE CASCADE", "kalan bağlantı: 0")}</div>{demo(7)}"""))

# 8
S.append(("", f"""<h2>En aktif yatırımcılar: dört tablo, tek sorgu</h2>
<div class="kart abs" style="left:86px;top:160px;width:560px;padding:22px 24px"><pre style="font-size:16.5px;line-height:1.6">SELECT u.display_name,
       <b class="yesil">count</b>(f.id),
       <b class="yesil">sum</b>(f.price * f.quantity)
FROM app_user u
<b>JOIN</b> portfolio p   ON p.user_id = u.id
<b>JOIN</b> trade_order o ON o.portfolio_id = p.id
<b>JOIN</b> fill f        ON f.order_id = o.id
<b class="amber">GROUP BY</b> u.id, u.display_name
<b class="kirmizi">HAVING</b> count(f.id) > 5
ORDER BY 3 DESC;</pre></div>
<div class="kart abs" style="left:680px;top:160px;width:514px;padding:16px 14px"><table style="width:100%"><tr><th>yatırımcı</th><th class="s">işlem</th><th class="s">hacim ($)</th></tr>
<tr><td>Zeynep Arslan</td><td class="s">9</td><td class="s">34.087,09</td></tr><tr><td>Elif Şahin</td><td class="s">9</td><td class="s">22.863,41</td></tr>
<tr><td>Ayşe Demir</td><td class="s">9</td><td class="s">21.401,58</td></tr><tr><td>Mehmet Kaya</td><td class="s">7</td><td class="s">16.698,70</td></tr>
<tr style="color:#9aa5b5;text-decoration:line-through"><td>Can Yıldız</td><td class="s">5</td><td class="s">28.836,50</td></tr></table></div>
<p class="abs kucuk" style="left:694px;top:486px;width:490px;margin:0">Can'ın hacmi ikinci sırada, ama 5 işlemi olduğu için <b class="kirmizi">HAVING</b> onu eliyor.</p>{demo(8)}"""))

# 9
S.append(("", f"""<h2>View hesaplar, yordam sıfırlar</h2>{svg(ok("M600,340 H672"))}
<div class="kart abs" style="left:86px;top:160px;width:500px;height:380px"><div class="ad"><code style="font-size:21px">account_leaderboard</code></div>
<div class="kucuk" style="margin:4px 0 10px">nakit + eldeki coinlerin güncel değeri</div>
<table style="width:100%"><tr><td>1</td><td>Zeynep</td><td class="s">10.135,40</td></tr><tr><td>2</td><td>Ayşe</td><td class="s">10.062,58</td></tr><tr><td>3</td><td>Elif</td><td class="s">10.021,11</td></tr>
<tr><td>4</td><td>Mehmet</td><td class="s">9.928,83</td></tr><tr class="kirmizi" style="font-weight:700"><td>5</td><td>Can</td><td class="s">9.761,50</td></tr></table></div>
<div class="kart abs" style="left:690px;top:160px;width:504px;height:380px"><div class="ad"><code style="font-size:21px">CALL reset_main_account(4);</code></div>
<div class="kucuk" style="margin:4px 0 14px">uygulamadaki “Start over” düğmesi de bunu çağırır</div>
<div style="font-size:21px;line-height:1.35">{"".join(f'<div style="display:flex;gap:14px;margin:11px 0"><b class="yesil">{i}</b><span>{t}</span></div>' for i, t in enumerate(["Açık hesabı kapatır", "Bekleyen emirleri iptal eder", "10.000 dolarlık yeni hesap açar"], 1))}</div>
<div class="yesil" style="font-size:22px;font-weight:700;margin-top:22px">Can: 10.000,00 ile 4. sırada</div></div>{demo(9)}"""))

# 10
sol, gen = 86, 1108
gor = gen * 381 / 522
S.append(("", f"""<h2>Oturum yalnızca kendi saatine kadar görür</h2>
<svg class="abs" style="left:0;top:0" width="1280" height="720"><rect x="{sol}" y="250" width="{gor:.0f}" height="74" rx="8" fill="{GREEN}"/>
<rect x="{sol + gor + 6:.0f}" y="250" width="{gen - gor - 6:.0f}" height="74" rx="8" fill="none" stroke="{GREY}" stroke-width="2" stroke-dasharray="7 6"/>
<path d="M{sol + gor + 3:.0f},208 V344" stroke="{RED}" stroke-width="4"/></svg>
<div class="abs" style="left:110px;top:270px;color:#fff;font-size:24px;font-weight:600">381 gün görünür</div>
<div class="abs" style="left:{sol + gor + 34:.0f}px;top:270px;color:{GREY};font-size:24px;font-weight:600">141 gün gizli</div>
<div class="abs kirmizi" style="left:{sol + gor - 250:.0f}px;top:168px;width:500px;text-align:center;font-size:21px;font-weight:700">oturum saati: 17 Haziran 2025</div>
<div class="abs kucuk" style="left:86px;top:338px">Ocak 2024</div><div class="abs kucuk" style="right:86px;top:338px">Aralık 2025</div>
<div class="kart abs" style="left:86px;top:404px;width:1108px"><pre>SELECT b.* FROM price_bar b JOIN sim_session s ON s.id = p_session_id
WHERE b.asset_id = p_asset_id AND <b class="yesil">b.bar_end &lt;= s.sim_time</b> …      <span style="color:{GREY}">-- bars_as_of()</span></pre></div>
<p class="abs kucuk" style="left:86px;top:532px;width:1108px;margin:0">Uygulama fiyatları bu fonksiyondan okur. Karar, o gün bilinenle verilir.</p>{demo(10)}"""))

# 11
S.append(("koyu", mumlar(760, 150, 440, 380, seed=21) + """
<div class="abs" style="left:86px;top:150px;width:640px"><h2 style="font-size:54px">Raporlar ve kod</h2>
<div style="font-size:25px;line-height:1.75;margin-top:30px;color:#c9d3e0">Ara Rapor 1: normalizasyon<br>Ara Rapor 2: DDL ve DML<br>Final raporu</div>
<div style="font:24px Menlo,monospace;color:#67d3a6;margin-top:30px">github.com/alitalhq/tradeoff</div></div>
<div class="abs" style="left:86px;bottom:70px;font-size:44px;font-weight:700">Sorular?</div>"""))

govde = "".join(f'<section class="{k}">{ic}' + ("" if k else f'<div class="no">{i:02d} / {len(S)}</div>') + "</section>" for i, (k, ic) in enumerate(S, 1))
(HERE / "sunum.html").write_text(f'<!DOCTYPE html><html lang="tr"><meta charset="utf-8"><title>Tradeoff</title><style>{CSS}</style>{govde}</html>')
subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--allow-file-access-from-files",
                f"--print-to-pdf={HERE / 'sunum.pdf'}", f"file://{HERE / 'sunum.html'}"], check=True, stderr=subprocess.DEVNULL)
(HERE / "sunum.html").unlink()
print("sunum.pdf")
