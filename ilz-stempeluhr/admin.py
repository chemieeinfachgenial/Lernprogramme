"""Admin-Ansicht der ILZ-Stempeluhr (im Browser unter /admin, mit PIN).

Zeigt: wer gerade angemeldet ist, den Tagesbericht, die Woche,
die Fehlstunden seit Schuljahresbeginn und die Schülerliste.
"""
import base64
import html
import sqlite3
from datetime import date, datetime
from pathlib import Path

import bericht

ORDNER = Path(__file__).resolve().parent
LOGO = base64.b64encode((ORDNER / "static" / "logo.png").read_bytes()).decode()


def gerade_da(heute: date):
    con = sqlite3.connect(ORDNER / "stempel.db")
    try:
        zeilen = con.execute(
            "SELECT karte, name, klasse, art, zeit FROM stempel WHERE substr(zeit,1,10)=? "
            "AND art != 'unbekannt' ORDER BY id", (heute.isoformat(),)).fetchall()
    except sqlite3.OperationalError:
        zeilen = []
    finally:
        con.close()
    stand = {}
    for karte, name, klasse, art, zeit in zeilen:
        stand[karte] = (name, klasse, art, zeit[11:16])
    return sorted([(k, n, z) for n, k, a, z in stand.values() if a == "an"], key=lambda x: (x[0], x[1]))


def admin_seite(heute: date, demo: bool = False) -> str:
    e = html.escape
    bericht_html, _, _ = bericht.bericht_bauen(heute, mit_logo=False)
    schueler = bericht.schueler_laden()
    da = gerade_da(heute)

    da_liste = "".join(f"<li><b>{e(n)}</b> ({e(k)}) seit {z} Uhr</li>" for k, n, z in da) \
        or "<li class='leer'>Gerade ist niemand angemeldet.</li>"
    schueler_zeilen = "".join(
        f"<tr><td>{e(nr)}</td><td>{e(s['name'])}</td><td>{e(s['klasse'])}</td></tr>"
        for nr, s in sorted(schueler.items(), key=lambda x: (x[1]["klasse"], x[1]["name"])))

    if demo:
        knoepfe = ("<a class='knopf' href='ILZ_Fehlstunden_Demo.csv' download>Übersicht als Excel (CSV)</a>"
                   "<a class='knopf zweit' href='index.html'>Zur Stempel-Ansicht</a>")
        hinweis = ("<div class='demo'><b>Demo:</b> Erfundene Schüler und Daten. "
                   "Auf dem Raspberry Pi ist diese Seite mit PIN geschützt und zeigt die echten Stempelungen.</div>")
    else:
        knoepfe = ("<a class='knopf' href='/admin/csv'>Übersicht als Excel (CSV)</a>"
                   "<a class='knopf' href='/admin/senden'>Bericht jetzt per Mail senden</a>"
                   "<a class='knopf zweit' href='/admin/abmelden'>Admin verlassen</a>")
        hinweis = ""

    return f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ILZ-Verwaltung</title>
<style>
  :root {{ --dunkelblau:#006299; --mittelblau:#009BBF; --hellblau:#0FCFD8; --hintergrund:#F4F9FB; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:Arial, "DejaVu Sans", sans-serif; background:var(--hintergrund); color:#003b5c; }}
  header {{ display:flex; align-items:center; gap:16px; padding:14px 24px; background:#fff;
           border-bottom:5px solid var(--hellblau); flex-wrap:wrap; }}
  header img {{ height:52px; }}
  header .t1 {{ font-size:14px; font-weight:700; color:var(--dunkelblau); }}
  header .t2 {{ font-size:24px; font-weight:800; color:var(--dunkelblau); }}
  header .rechts {{ margin-left:auto; color:var(--mittelblau); font-weight:700; }}
  main {{ max-width:1100px; margin:0 auto; padding:20px 16px 40px; }}
  .demo {{ background:#FFF4E5; border-left:5px solid #D9731A; padding:10px 14px; border-radius:6px; margin-bottom:16px; }}
  .knoepfe {{ display:flex; gap:10px; flex-wrap:wrap; margin-bottom:18px; }}
  .knopf {{ background:var(--dunkelblau); color:#fff; text-decoration:none; padding:9px 14px;
           border-radius:6px; font-weight:700; font-size:14px; }}
  .knopf.zweit {{ background:#fff; color:var(--dunkelblau); border:2px solid var(--dunkelblau); }}
  .karte {{ background:#fff; border-radius:10px; padding:16px 20px; margin-bottom:18px;
           box-shadow:0 1px 3px rgba(0,98,153,.12); overflow-x:auto; }}
  .karte h2 {{ margin:0 0 10px; font-size:19px; color:var(--dunkelblau); }}
  .zahlen {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:14px; margin-bottom:18px; }}
  .zahl {{ background:#fff; border-radius:10px; padding:14px 18px; box-shadow:0 1px 3px rgba(0,98,153,.12); }}
  .zahl b {{ display:block; font-size:32px; color:var(--dunkelblau); }}
  .zahl span {{ font-size:13px; color:#557; }}
  ul.da {{ margin:0; padding-left:18px; columns:2; }} ul.da li {{ margin:3px 0; }}
  .leer {{ color:#888; list-style:none; margin-left:-18px; }}
  table.liste {{ border-collapse:collapse; font-size:14px; }}
  table.liste th {{ background:var(--dunkelblau); color:#fff; padding:6px 10px; text-align:left; }}
  table.liste td {{ border-bottom:1px solid #d5e6ee; padding:5px 10px; }}
  details summary {{ cursor:pointer; font-weight:700; color:var(--dunkelblau); font-size:19px; }}
  @media (max-width:600px) {{ ul.da {{ columns:1; }} header .rechts {{ margin-left:0; }} }}
</style></head>
<body>
<header>
  <img src="data:image/png;base64,{LOGO}" alt="Logo Kopernikusschule Freigericht">
  <div><div class="t1">Kopernikusschule Freigericht</div><div class="t2">ILZ-Verwaltung</div></div>
  <div class="rechts">{bericht.TAGNAME[heute.weekday()]}, {heute.strftime('%d.%m.%Y')}</div>
</header>
<main>
  {hinweis}
  <div class="knoepfe">{knoepfe}</div>
  <div class="zahlen">
    <div class="zahl"><b>{len(da)}</b><span>gerade angemeldet</span></div>
    <div class="zahl"><b>{len(schueler)}</b><span>Schüler/innen in der Liste</span></div>
    <div class="zahl"><b>{bericht.STUNDEN_PRO_TAG}</b><span>Fehlstunden pro verpasstem ILZ-Tag</span></div>
    <div class="zahl"><b>{', '.join(bericht.TAGNAME[i] for i in bericht.ILZ_WOCHENTAGE)}</b><span>ILZ-Tage</span></div>
  </div>
  <div class="karte"><h2>Gerade angemeldet</h2><ul class="da">{da_liste}</ul></div>
  <div class="karte">{bericht_html}</div>
  <div class="karte"><details><summary>Schülerliste ({len(schueler)})</summary>
    <p style="font-size:13px;color:#555">Wird aus der Datei <b>schueler.csv</b> gelesen. Änderungen gelten sofort.</p>
    <table class="liste"><tr><th>Kartennummer</th><th>Name</th><th>Klasse</th></tr>{schueler_zeilen}</table>
  </details></div>
</main>
</body></html>"""
