#!/usr/bin/env python3
"""ILZ-Stempeluhr – Kopernikusschule Freigericht

Der USB-Kartenleser tippt die Kartennummer wie eine Tastatur in die Seite.
Die Seite schickt sie hierher, hier wird nachgeschaut, wer das ist,
und ob die Person gerade an- oder abgemeldet wird.
"""
import configparser
import ipaddress
import csv
import sqlite3
from datetime import date, datetime
from pathlib import Path

from flask import Flask, Response, jsonify, redirect, request, send_from_directory

ORDNER = Path(__file__).resolve().parent
SCHUELER_DATEI = ORDNER / "schueler.csv"
DATENBANK = ORDNER / "stempel.db"
DOPPELT_SEKUNDEN = 10  # gleiche Karte innerhalb dieser Zeit wird ignoriert

app = Flask(__name__, static_folder="static")

_cfg = configparser.ConfigParser()
_cfg.read(ORDNER / "config.ini", encoding="utf-8")
ADMIN_PIN = _cfg.get("admin", "pin", fallback="")
# Admin-Ansicht nur aus diesen Netzen (Standard: nur private Schulnetz-Adressen, kein Internet)
ERLAUBTE_NETZE = [ipaddress.ip_network(n.strip()) for n in _cfg.get(
    "admin", "erlaubte_netze", fallback="127.0.0.0/8, 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16").split(",")]


@app.before_request
def nur_schulnetz():
    if request.path.startswith("/admin"):
        try:
            ip = ipaddress.ip_address(request.remote_addr)
        except ValueError:
            return "Kein Zugriff", 403
        if not any(ip in netz for netz in ERLAUBTE_NETZE):
            return "Die ILZ-Verwaltung ist nur im Schulnetz erreichbar.", 403


def nummer_normalisieren(nr: str) -> str:
    """Leerzeichen weg, Großbuchstaben, führende Nullen weg."""
    nr = nr.strip().replace(" ", "").replace(":", "").upper()
    return nr.lstrip("0") or "0"


def schueler_laden() -> dict:
    """schueler.csv: Kartennummer;Name;Klasse (Semikolon, wie aus Excel)."""
    liste = {}
    with open(SCHUELER_DATEI, encoding="utf-8-sig", newline="") as f:
        for zeile in csv.reader(f, delimiter=";"):
            if not zeile or not zeile[0].strip() or zeile[0].lower().startswith("karten"):
                continue
            nr = nummer_normalisieren(zeile[0])
            name = zeile[1].strip() if len(zeile) > 1 else ""
            klasse = zeile[2].strip() if len(zeile) > 2 else ""
            liste[nr] = {"name": name, "klasse": klasse}
    return liste


def db():
    con = sqlite3.connect(DATENBANK)
    con.execute(
        """CREATE TABLE IF NOT EXISTS stempel (
             id INTEGER PRIMARY KEY AUTOINCREMENT,
             zeit TEXT NOT NULL,      -- 2026-12-17 10:42:05
             karte TEXT NOT NULL,
             name TEXT,
             klasse TEXT,
             art TEXT NOT NULL        -- an / ab / unbekannt
           )"""
    )
    return con


@app.route("/")
def startseite():
    return send_from_directory(ORDNER / "static", "index.html")


@app.post("/stempel")
def stempeln():
    # Stempeln nur direkt am Pi, nicht über das Netzwerk
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify(status="verboten"), 403
    roh = (request.get_json(silent=True) or {}).get("karte", "")
    karte = nummer_normalisieren(roh)
    jetzt = datetime.now()
    heute = jetzt.strftime("%Y-%m-%d")

    schueler = schueler_laden().get(karte)
    con = db()
    try:
        if schueler is None:
            con.execute(
                "INSERT INTO stempel (zeit, karte, art) VALUES (?, ?, 'unbekannt')",
                (jetzt.strftime("%Y-%m-%d %H:%M:%S"), karte),
            )
            con.commit()
            return jsonify(status="unbekannt", karte=karte)

        letzte = con.execute(
            "SELECT zeit, art FROM stempel WHERE karte = ? AND zeit LIKE ? AND art != 'unbekannt' "
            "ORDER BY id DESC LIMIT 1",
            (karte, heute + "%"),
        ).fetchone()

        # versehentlich zweimal aufgelegt
        if letzte:
            vorher = datetime.strptime(letzte[0], "%Y-%m-%d %H:%M:%S")
            if (jetzt - vorher).total_seconds() < DOPPELT_SEKUNDEN:
                return jsonify(status="doppelt", art=letzte[1], name=schueler["name"])

        art = "ab" if (letzte and letzte[1] == "an") else "an"
        con.execute(
            "INSERT INTO stempel (zeit, karte, name, klasse, art) VALUES (?, ?, ?, ?, ?)",
            (jetzt.strftime("%Y-%m-%d %H:%M:%S"), karte, schueler["name"], schueler["klasse"], art),
        )
        con.commit()

        antwort = dict(status="ok", art=art, name=schueler["name"],
                       klasse=schueler["klasse"], uhrzeit=jetzt.strftime("%H:%M"))
        if art == "ab":
            beginn = datetime.strptime(letzte[0], "%Y-%m-%d %H:%M:%S")
            antwort["minuten"] = round((jetzt - beginn).total_seconds() / 60)
        return jsonify(antwort)
    finally:
        con.close()


@app.get("/anwesend")
def anwesend():
    """Wie viele sind gerade angemeldet (für die Anzeige unten)."""
    heute = datetime.now().strftime("%Y-%m-%d")
    con = db()
    try:
        zeilen = con.execute(
            "SELECT karte, art FROM stempel WHERE zeit LIKE ? AND art != 'unbekannt' ORDER BY id",
            (heute + "%",),
        ).fetchall()
    finally:
        con.close()
    stand = {}
    for karte, art in zeilen:
        stand[karte] = art
    return jsonify(anzahl=sum(1 for a in stand.values() if a == "an"))


# ---------------- Admin-Ansicht ----------------
LOGIN_SEITE = """<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>ILZ-Verwaltung</title>
<style>body{font-family:Arial,sans-serif;background:#F4F9FB;display:flex;justify-content:center;
align-items:center;height:100vh;margin:0}form{background:#fff;padding:28px;border-radius:10px;
box-shadow:0 1px 4px rgba(0,98,153,.2);text-align:center}h1{color:#006299;font-size:22px}
input{font-size:22px;padding:8px;width:160px;text-align:center}button{margin-top:12px;font-size:16px;
padding:8px 18px;background:#006299;color:#fff;border:0;border-radius:6px}p{color:#c0392b}</style></head>
<body><form method="post"><h1>ILZ-Verwaltung</h1><input type="password" name="pin" placeholder="PIN"
autofocus inputmode="numeric"><br><button>Anmelden</button>{fehler}</form></body></html>"""


def admin_ok():
    return ADMIN_PIN and request.cookies.get("ilz_admin") == ADMIN_PIN


@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        if ADMIN_PIN and request.form.get("pin") == ADMIN_PIN:
            antwort = redirect("/admin")
            antwort.set_cookie("ilz_admin", ADMIN_PIN, max_age=8 * 3600, httponly=True, samesite="Strict")
            return antwort
        return LOGIN_SEITE.replace("{fehler}", "<p>PIN falsch</p>")
    if not admin_ok():
        return LOGIN_SEITE.replace("{fehler}", "")
    import admin as admin_modul
    return admin_modul.admin_seite(date.today())


@app.get("/admin/csv")
def admin_csv():
    if not admin_ok():
        return redirect("/admin")
    import bericht
    _, daten, name = bericht.bericht_bauen(date.today())
    return Response(daten, mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={name}"})


@app.get("/admin/senden")
def admin_senden():
    if not admin_ok():
        return redirect("/admin")
    import bericht
    heute = date.today()
    try:
        bericht.senden(*bericht.bericht_bauen(heute), heute)
        text = "Bericht wurde verschickt."
    except Exception as fehler:
        text = f"Senden hat nicht geklappt: {fehler}"
    return f"<p style='font-family:Arial;font-size:18px'>{text}</p><p><a href='/admin'>Zurück</a></p>"


@app.get("/admin/abmelden")
def admin_abmelden():
    antwort = redirect("/")
    antwort.delete_cookie("ilz_admin")
    return antwort


if __name__ == "__main__":
    # 0.0.0.0: Admin-Ansicht auch von anderen Rechnern im Schulnetz erreichbar
    # (http://<IP-des-Pi>:5000/admin). Stempeln geht trotzdem nur am Pi selbst.
    app.run(host="0.0.0.0", port=5000)
