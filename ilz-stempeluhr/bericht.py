#!/usr/bin/env python3
"""Tagesbericht der ILZ per E-Mail.

Wird per cron an jedem ILZ-Tag (Di, Mi, Do) um 17 Uhr gestartet und schickt:
  1. Heute: wer war wann da (an, ab, Dauer)
  2. Diese Woche: pro Schüler Di/Mi/Do mit Datum – da oder fehlt
  3. Fehlstunden gesamt seit Schuljahresbeginn, mit allen Fehlterminen
  4. Alles zusätzlich als CSV-Datei für Excel

Regeln (in config.ini einstellbar):
  - ILZ ist Di, Mi, Do mit je 2 Stunden.
  - Wer an einem ILZ-Tag nicht angemeldet war, bekommt 2 Fehlstunden.
  - Ein ILZ-Tag zählt nur, wenn an dem Tag überhaupt jemand gestempelt hat.
    So zählen Ferien, Feiertage oder ein ausgefallener Tag nicht als Fehltag.

Test ohne Versand:  python3 bericht.py --test   (schreibt bericht_vorschau.html und CSV)
"""
import configparser
import csv
import html
import io
import smtplib
import sqlite3
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

ORDNER = Path(__file__).resolve().parent
DATENBANK = ORDNER / "stempel.db"
TAGNAME = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]

cfg = configparser.ConfigParser()
cfg.read(ORDNER / "config.ini", encoding="utf-8")
ILZ = cfg["ilz"] if "ilz" in cfg else {}
ILZ_WOCHENTAGE = [TAGNAME.index(t.strip()) for t in ILZ.get("tage", "Di, Mi, Do").split(",")]
STUNDEN_PRO_TAG = int(ILZ.get("stunden_pro_tag", "2"))
SCHULJAHR_START = date.fromisoformat(ILZ.get("schuljahr_start", "2026-08-01"))


def schueler_laden():
    sys.path.insert(0, str(ORDNER))
    from app import schueler_laden as laden
    return laden()


def stempel_holen(von: date, bis: date):
    con = sqlite3.connect(DATENBANK)
    try:
        con.execute("CREATE TABLE IF NOT EXISTS stempel (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                    "zeit TEXT NOT NULL, karte TEXT NOT NULL, name TEXT, klasse TEXT, art TEXT NOT NULL)")
        return con.execute(
            "SELECT zeit, karte, art FROM stempel WHERE substr(zeit,1,10) BETWEEN ? AND ? ORDER BY zeit, id",
            (von.isoformat(), bis.isoformat()),
        ).fetchall()
    finally:
        con.close()


def auswerten(zeilen):
    """-> {(karte, tag): [ {an, ab, minuten} ]}, stattgefundene ILZ-Tage, unbekannte Karten"""
    sitzungen = defaultdict(list)
    ilz_tage = set()
    unbekannt = []
    for zeit, karte, art in zeilen:
        t = datetime.strptime(zeit, "%Y-%m-%d %H:%M:%S")
        tag = t.date()
        if art == "unbekannt":
            unbekannt.append((t, karte))
            continue
        if tag.weekday() in ILZ_WOCHENTAGE:
            ilz_tage.add(tag)
        liste = sitzungen[(karte, tag)]
        if art == "an":
            liste.append({"an": t, "ab": None, "minuten": 0})
        elif art == "ab" and liste and liste[-1]["ab"] is None:
            liste[-1]["ab"] = t
            liste[-1]["minuten"] = round((t - liste[-1]["an"]).total_seconds() / 60)
    return sitzungen, ilz_tage, unbekannt


def dauer(minuten: int) -> str:
    if minuten <= 0:
        return "–"
    return f"{minuten // 60}:{minuten % 60:02d} h" if minuten >= 60 else f"{minuten} min"


def tag_kurz(t: date) -> str:
    return f"{TAGNAME[t.weekday()]} {t.strftime('%d.%m.')}"


def bericht_bauen(heute: date, mit_logo: bool = True):
    montag = heute - timedelta(days=heute.weekday())
    schueler = schueler_laden()
    sitzungen, ilz_tage, unbekannt = auswerten(stempel_holen(SCHULJAHR_START, heute))
    ilz_tage_sortiert = sorted(ilz_tage)
    woche_tage = [montag + timedelta(days=i) for i in ILZ_WOCHENTAGE if montag + timedelta(days=i) <= heute]

    # ---------- pro Schüler auswerten ----------
    daten = []
    for karte, s in schueler.items():
        fehltage = [t for t in ilz_tage_sortiert if (karte, t) not in sitzungen]
        fehl_woche = [t for t in fehltage if t >= montag]
        woche = []
        for t in woche_tage:
            liste = sitzungen.get((karte, t))
            if t not in ilz_tage:
                woche.append(("keine ILZ", None))
            elif liste:
                offen = any(x["ab"] is None for x in liste)
                woche.append(("da" if not offen else "da*", sum(x["minuten"] for x in liste)))
            else:
                woche.append(("fehlt", None))
        daten.append({
            "klasse": s["klasse"], "name": s["name"], "woche": woche,
            "fehl_woche": len(fehl_woche) * STUNDEN_PRO_TAG,
            "fehl_gesamt": len(fehltage) * STUNDEN_PRO_TAG,
            "fehltage": fehltage,
        })
    daten.sort(key=lambda d: (d["klasse"], d["name"]))

    heute_zeilen = []
    for (karte, tag), liste in sitzungen.items():
        if tag == heute:
            s = schueler.get(karte, {"name": f"? (Karte {karte})", "klasse": ""})
            for sitz in liste:
                heute_zeilen.append((s["klasse"], s["name"], sitz))
    heute_zeilen.sort(key=lambda z: (z[0], z[1], z[2]["an"]))

    # ---------- HTML ----------
    e = html.escape
    TAB = "border-collapse:collapse;font-family:Arial,sans-serif;font-size:14px;margin-bottom:6px"
    TH = "background:#006299;color:#fff;padding:6px 10px;text-align:left;white-space:nowrap"
    TD = "border-bottom:1px solid #d5e6ee;padding:5px 10px;vertical-align:top"
    WARN = TD + ";color:#b35900;font-weight:bold"
    OK = TD + ";color:#1E8E4E"
    GRAU = TD + ";color:#999"

    t = [f"<div style='font-family:Arial,sans-serif;color:#003b5c'>"
         + ("<img src='cid:schullogo' alt='Logo Kopernikusschule Freigericht' style='height:60px;width:auto'>" if mit_logo else "")
         +          f"<h2 style='color:#006299;margin-bottom:4px'>ILZ-Bericht {TAGNAME[heute.weekday()]} {heute.strftime('%d.%m.%Y')}</h2>"
         f"<p style='margin-top:0;color:#009BBF'>Kopernikusschule Freigericht · Individuelle Lernzeit · "
         f"{', '.join(TAGNAME[i] for i in ILZ_WOCHENTAGE)} je {STUNDEN_PRO_TAG} Stunden</p>"]

    # 1. Heute
    fehlen_heute = [d for d in daten if heute in d["fehltage"]]
    t.append(f"<h3 style='color:#006299'>1. Heute: {len({z[1] for z in heute_zeilen})} da, {len(fehlen_heute)} fehlen</h3>")
    if heute_zeilen:
        t.append(f"<table style='{TAB}'><tr><th style='{TH}'>Klasse</th><th style='{TH}'>Name</th>"
                 f"<th style='{TH}'>an</th><th style='{TH}'>ab</th><th style='{TH}'>Dauer</th></tr>")
        for klasse, name, sitz in heute_zeilen:
            if sitz["ab"]:
                ab, d, stil = sitz["ab"].strftime("%H:%M"), dauer(sitz["minuten"]), TD
            else:
                ab, d, stil = "nicht abgemeldet", "?", WARN
            t.append(f"<tr><td style='{TD}'>{e(klasse)}</td><td style='{TD}'>{e(name)}</td>"
                     f"<td style='{TD}'>{sitz['an'].strftime('%H:%M')}</td>"
                     f"<td style='{stil}'>{ab}</td><td style='{TD}'>{d}</td></tr>")
        t.append("</table>")
    else:
        t.append("<p>Heute hat sich niemand angemeldet.</p>")
    if fehlen_heute:
        t.append("<p><b style='color:#b35900'>Heute nicht angemeldet "
                 f"(je {STUNDEN_PRO_TAG} Fehlstunden):</b> "
                 + ", ".join(f"{e(d['name'])} ({e(d['klasse'])})" for d in fehlen_heute) + "</p>")

    # 2. Woche
    t.append(f"<h3 style='color:#006299;margin-top:28px'>2. Diese Woche</h3>")
    kopf = "".join(f"<th style='{TH}'>{tag_kurz(x)}</th>" for x in woche_tage)
    t.append(f"<table style='{TAB}'><tr><th style='{TH}'>Klasse</th><th style='{TH}'>Name</th>{kopf}"
             f"<th style='{TH}'>Fehlstunden Woche</th></tr>")
    for d in daten:
        zellen = ""
        for status, minuten in d["woche"]:
            if status == "fehlt":
                zellen += f"<td style='{WARN}'>fehlt</td>"
            elif status == "keine ILZ":
                zellen += f"<td style='{GRAU}'>keine ILZ</td>"
            else:
                zellen += f"<td style='{OK}'>{status} ({dauer(minuten)})</td>" if minuten else f"<td style='{OK}'>{status}</td>"
        fs = WARN if d["fehl_woche"] else TD
        t.append(f"<tr><td style='{TD}'>{e(d['klasse'])}</td><td style='{TD}'>{e(d['name'])}</td>{zellen}"
                 f"<td style='{fs}'>{d['fehl_woche']}</td></tr>")
    t.append("</table><p style='font-size:12px;color:#555'>da* = angemeldet, aber nicht abgemeldet. "
             "„keine ILZ“ = an dem Tag hat niemand gestempelt (z. B. Feiertag, Ausfall).</p>")

    # 3. Gesamt
    t.append(f"<h3 style='color:#006299;margin-top:28px'>3. Fehlstunden gesamt seit {SCHULJAHR_START.strftime('%d.%m.%Y')}</h3>"
             f"<p style='font-size:13px;color:#555;margin-top:0'>Bisher {len(ilz_tage_sortiert)} ILZ-Tage "
             f"= {len(ilz_tage_sortiert) * STUNDEN_PRO_TAG} ILZ-Stunden.</p>")
    t.append(f"<table style='{TAB}'><tr><th style='{TH}'>Klasse</th><th style='{TH}'>Name</th>"
             f"<th style='{TH}'>Fehlstunden</th><th style='{TH}'>Fehltermine</th></tr>")
    for d in daten:
        termine = ", ".join(tag_kurz(x) for x in d["fehltage"]) or "–"
        fs = WARN if d["fehl_gesamt"] else TD
        t.append(f"<tr><td style='{TD}'>{e(d['klasse'])}</td><td style='{TD}'>{e(d['name'])}</td>"
                 f"<td style='{fs}'>{d['fehl_gesamt']}</td><td style='{TD}'>{termine}</td></tr>")
    t.append("</table>")

    if unbekannt:
        t.append("<h3 style='color:#b35900;margin-top:28px'>Unbekannte Karten</h3>"
                 "<p>Diese Karten stehen nicht in schueler.csv:</p><ul>")
        for zeit, karte in unbekannt:
            if zeit.date() >= montag:
                t.append(f"<li>{tag_kurz(zeit.date())} {zeit.strftime('%H:%M')} – Kartennummer {e(karte)}</li>")
        t.append("</ul>")
    t.append("</div>")

    # ---------- CSV für Excel ----------
    puffer = io.StringIO()
    w = csv.writer(puffer, delimiter=";")
    w.writerow(["Klasse", "Name"] + [tag_kurz(x) for x in woche_tage]
               + ["Fehlstunden Woche", "Fehlstunden gesamt", "Fehltermine"])
    for d in daten:
        w.writerow([d["klasse"], d["name"]]
                   + [s if s != "da" or not m else f"da ({m} min)" for s, m in d["woche"]]
                   + [d["fehl_woche"], d["fehl_gesamt"],
                      ", ".join(x.strftime("%d.%m.%Y") for x in d["fehltage"])])
    csv_daten = puffer.getvalue().encode("utf-8-sig")

    return "".join(t), csv_daten, f"ILZ_Fehlstunden_{heute.isoformat()}.csv"


def senden(html_text, csv_daten, csv_name, heute):
    m = cfg["mail"]
    msg = EmailMessage()
    msg["Subject"] = f"ILZ-Bericht {TAGNAME[heute.weekday()]} {heute.strftime('%d.%m.%Y')}"
    msg["From"] = m["absender"]
    msg["To"] = m["empfaenger"]
    msg.set_content("Der ILZ-Bericht ist als HTML enthalten. Die Übersicht hängt als CSV für Excel an.")
    msg.add_alternative(html_text, subtype="html")
    logo = (ORDNER / "static" / "logo.png").read_bytes()
    msg.get_payload()[1].add_related(logo, maintype="image", subtype="png", cid="<schullogo>")
    msg.add_attachment(csv_daten, maintype="text", subtype="csv", filename=csv_name)

    port = int(m.get("port", "587"))
    if port == 465:
        server = smtplib.SMTP_SSL(m["server"], port, timeout=30)
    else:
        server = smtplib.SMTP(m["server"], port, timeout=30)
        server.starttls()
    with server:
        server.login(m["benutzer"], m["passwort"])
        server.send_message(msg)


if __name__ == "__main__":
    heute = date.today()
    for arg in sys.argv[1:]:
        if arg.startswith("--datum="):
            heute = date.fromisoformat(arg.split("=", 1)[1])
    html_text, csv_daten, csv_name = bericht_bauen(heute)
    if "--test" in sys.argv:
        (ORDNER / "bericht_vorschau.html").write_text(html_text, encoding="utf-8")
        (ORDNER / csv_name).write_bytes(csv_daten)
        print("Vorschau geschrieben: bericht_vorschau.html und", csv_name)
    elif heute.weekday() in ILZ_WOCHENTAGE or "--immer" in sys.argv:
        senden(html_text, csv_daten, csv_name, heute)
        print("Bericht verschickt.")
    else:
        print("Heute ist kein ILZ-Tag, keine Mail.")
