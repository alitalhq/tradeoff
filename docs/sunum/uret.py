"""Slaytları üretir: python3 docs/sunum/uret.py"""
import os
import subprocess
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

CSS = """
@page { size: 1280px 720px; margin: 0 }
* { box-sizing: border-box }
body { margin: 0; font-family: Arial, Helvetica, sans-serif; color: #000; font-size: 25px; line-height: 1.45 }
section { width: 1280px; height: 720px; position: relative; overflow: hidden; background: #fff; padding: 46px 70px; break-after: page }
h1 { font-size: 60px; margin: 0 0 14px } h2 { font-size: 36px; margin: 0 0 26px } h3 { font-size: 24px; margin: 22px 0 8px }
p { margin: 0 0 14px } ul { margin: 0; padding-left: 30px } li { margin: 0 0 10px }
pre { font: 19px/1.45 Menlo, Consolas, monospace; margin: 0 }
table { border-collapse: collapse; font-size: 22px } td, th { border: 1px solid #000; padding: 6px 14px; text-align: left }
td.s, th.s { text-align: right }
.iki { display: flex; gap: 50px } .iki > div { flex: 1 }
.no { position: absolute; right: 40px; bottom: 24px; font-size: 17px }
"""


def tablo(basliklar, satirlar, sag=()):
    def satir(etiket, hucreler):
        return "<tr>" + "".join(
            f'<{etiket}{" class=s" if i in sag else ""}>{h}</{etiket}>' for i, h in enumerate(hucreler)) + "</tr>"
    return "<table>" + satir("th", basliklar) + "".join(satir("td", s) for s in satirlar) + "</table>"


def kod(metin):
    return f"<pre>{escape(metin)}</pre>"


SLAYTLAR = [
    """<div style="padding-top:200px;text-align:center"><h1>Tradeoff</h1><p>Sanal parayla alım satım uygulaması</p>
<p style="margin-top:70px">Ali Talha Yurtseven 170424526<br>Ahmet Bilal Yazıcıoğlu 170424014</p>
<p>BLM3001 Veritabanı Yönetim Sistemleri</p></div>""",

    """<h2>Proje</h2><div class="iki"><div style="flex:0 0 400px"><ul><li>10.000 dolar sanal para</li><li>Canlı kripto fiyatları</li>
<li>Alım, satım ve sıralama</li><li>Geçmiş tarihli oturumlar</li><li>PostgreSQL, FastAPI, React</li></ul></div>
<div><img src="../report/img/trade.png" style="width:690px"></div></div>""",

    """<h2>Tablolar ve ilişkiler</h2><div style="text-align:center"><img src="er.png" style="height:570px"></div>""",

    "<h2>Normalizasyon</h2>" + '<div class="iki"><div style="flex:0 0 470px"><h3 style="margin-top:0">Önce: haber_ham</h3>'
    + tablo(["id", "headline", "asset_ids"], [["1", "Teknoloji sek...", "1, 2"], ["2", "Alfa yeni...", "1"]])
    + '</div><div><h3 style="margin-top:0">news</h3>' + tablo(["id", "headline"], [["1", "Teknoloji sek..."], ["2", "Alfa yeni..."]])
    + '</div><div><h3 style="margin-top:0">news_asset</h3>' + tablo(["news_id", "asset_id"], [["1", "1"], ["1", "2"], ["2", "1"]]) + "</div></div>"
    + '<h3 style="margin-top:34px">Diğer ayrıştırmalar</h3>'
    + tablo(["Kural", "Sonuç"], [["2NF", "asset, price_bar ve llm_provider, llm_model"], ["3NF", "sector, exchange, asset"], ["BCNF", "agent, competitor"]]),

    "<h2>Kısıtlar ve tetikleyiciler</h2><h3>Gerçekleşen işlem değiştirilemez</h3>"
    + kod("UPDATE fill SET price = 1 WHERE id = 1;\nERROR:  fill_is_immutable")
    + "<h3>Oturum saati geri alınamaz</h3>"
    + kod("UPDATE sim_session SET sim_time = sim_time - interval '1 day' ...\nERROR:  clock_moved_backwards")
    + "<h3>Nakit eksiye düşemez</h3>"
    + kod("UPDATE portfolio SET cash = -1 WHERE id = 1;\nERROR:  ... violates check constraint \"portfolio_cash_check\""),

    '<h2>Transaction</h2><div class="iki"><div><h3 style="margin-top:0">20 adet alış</h3>'
    + kod("BEGIN;\nINSERT INTO trade_order ...\nUPDATE sim_session ...\nINSERT INTO fill ...\nCOMMIT;")
    + '<p style="margin-top:24px">Emir gerçekleşir, nakit düşer.</p></div><div><h3 style="margin-top:0">5.000 adet alış</h3>'
    + kod("BEGIN;\nINSERT INTO trade_order ...\nINSERT INTO fill ...\nERROR:  portfolio_cash_check\nROLLBACK")
    + '<p style="margin-top:24px">Para yetmez, emir de geri alınır.</p></div></div>',

    "<h2>INSERT, UPDATE, DELETE</h2>"
    + tablo(["Komut", "Tablo", "İşlem"], [["INSERT", "trade_order", "Limit emri verme"], ["UPDATE", "trade_order", "Bekleyen emri iptal etme"],
                                          ["INSERT", "news, news_asset", "Haber ekleme ve hisselere bağlama"], ["DELETE", "news", "Haberi bağlantılarıyla silme"]])
    + '<div style="margin-top:34px">' + kod("UPDATE trade_order o\nSET status = 'cancelled'\nFROM portfolio p JOIN app_user u ON u.id = p.user_id\n"
                                            "WHERE p.id = o.portfolio_id\n  AND u.email = 'ayse@example.com'\n  AND o.status = 'pending' ...") + "</div>",

    "<h2>JOIN, GROUP BY, HAVING</h2><p>5’ten fazla işlem yapan kullanıcılar</p>"
    + '<div class="iki"><div style="flex:0 0 570px">'
    + kod("SELECT u.display_name, count(f.id),\n       sum(f.price * f.quantity)\nFROM app_user u\nJOIN portfolio p   ON p.user_id = u.id\n"
          "JOIN trade_order o ON o.portfolio_id = p.id\nJOIN fill f        ON f.order_id = o.id\nGROUP BY u.id, u.display_name\n"
          "HAVING count(f.id) > 5\nORDER BY 3 DESC;")
    + "</div><div>" + tablo(["Kullanıcı", "İşlem", "Hacim ($)"], [["Zeynep Arslan", "9", "34.087,09"], ["Elif Şahin", "9", "22.863,41"],
                                                                 ["Ayşe Demir", "9", "21.401,58"], ["Mehmet Kaya", "7", "16.698,70"]], (1, 2)) + "</div></div>",

    '<h2>View ve saklı yordam</h2><div class="iki"><div><h3 style="margin-top:0">account_leaderboard</h3><p>Hesap değerlerini hesaplar.</p>'
    + tablo(["Sıra", "Kullanıcı", "Değer ($)"], [["1", "Zeynep Arslan", "10.135,40"], ["2", "Ayşe Demir", "10.062,58"], ["3", "Elif Şahin", "10.021,11"],
                                               ["4", "Mehmet Kaya", "9.928,83"], ["5", "Can Yıldız", "9.761,50"]], (2,))
    + '</div><div><h3 style="margin-top:0">reset_main_account</h3><p>Hesabı sıfırlar.</p>' + kod("CALL reset_main_account(4);")
    + '<ul style="margin-top:22px"><li>Açık hesabı kapatır</li><li>Bekleyen emirleri iptal eder</li><li>10.000 dolarlık yeni hesap açar</li></ul></div></div>',

    "<h2>Geçmiş tarihli oturum</h2><p>Fiyatlar oturum saatine kadar okunur.</p>"
    + kod("SELECT b.*\nFROM price_bar b\nJOIN sim_session s ON s.id = p_session_id\nWHERE b.asset_id = p_asset_id\n  AND b.bar_end <= s.sim_time ...")
    + '<div style="margin-top:30px">' + tablo(["Tablodaki gün", "Oturumun gördüğü gün"], [["522", "381"]]) + "</div>",

    """<h2>Raporlar</h2><ul><li>Ara Rapor 1</li><li>Ara Rapor 2</li><li>Final Raporu</li></ul>
<p style="margin-top:34px">github.com/alitalhq/tradeoff</p><p style="margin-top:90px;font-size:34px">Sorular</p>""",
]

govde = "".join(f'<section>{s}<div class="no">{i}</div></section>' for i, s in enumerate(SLAYTLAR, 1))
kaynak = HERE / "sunum.html"
kaynak.write_text(f'<!DOCTYPE html><html lang="tr"><meta charset="utf-8"><title>Tradeoff</title><style>{CSS}</style>{govde}</html>')
subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--allow-file-access-from-files",
                f"--print-to-pdf={HERE / 'sunum.pdf'}", f"file://{kaynak}"], check=True, stderr=subprocess.DEVNULL)
kaynak.unlink()
