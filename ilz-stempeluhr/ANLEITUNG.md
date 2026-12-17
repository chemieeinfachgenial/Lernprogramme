# ILZ-Stempeluhr – Anleitung

## Was man braucht
- Raspberry Pi 4 oder 5 mit Raspberry Pi OS (mit Desktop)
- Bildschirm (z. B. offizielles 7"-Display oder kleiner HDMI-Monitor)
- USB-RFID-Leser 13,56 MHz (Mifare), der „wie eine Tastatur“ arbeitet
- Netzwerk (Schulnetz/WLAN) für den Mailversand
- optional: kleiner Lautsprecher für den Piepton

## Einrichten
1. Ordner `ilz-stempeluhr` auf den Pi kopieren (z. B. nach `/home/pi/`).
2. Terminal öffnen, in den Ordner wechseln, `bash installieren.sh` ausführen.
3. `config.ini` öffnen: Mail-Server, Benutzer, Passwort, Empfänger eintragen.
   Schuljahresbeginn prüfen (ab da werden Fehlstunden gezählt).
4. `schueler.csv` füllen (siehe unten).
5. Testmail: `python3 bericht.py --immer`
6. `sudo reboot` – danach startet die Stempeluhr von selbst im Vollbild.

## Schülerliste `schueler.csv`
Mit Excel bearbeiten und als **CSV (Trennzeichen-getrennt)** speichern:

    Kartennummer;Name;Klasse
    0012345678;Muster, Max;8a

**Kartennummer herausfinden:** Karte auflegen. Ist sie unbekannt, zeigt der
Bildschirm die gelesene Nummer an. Genau diese Nummer in die Liste eintragen.
Führende Nullen sind egal. Änderungen gelten sofort, ohne Neustart.

## So funktioniert es
- 1. Auflegen am Tag → **angemeldet** (grüner Bildschirm, Piepton hoch)
- 2. Auflegen → **abgemeldet** (blauer Bildschirm, mit Minutenzahl)
- Zweimal kurz hintereinander (10 Sekunden) wird ignoriert.
- Unbekannte Karte → roter Bildschirm mit Kartennummer.

## Der Bericht (Di, Mi, Do um 17 Uhr)
1. **Heute:** wer war da (an, ab, Dauer), wer fehlt
2. **Diese Woche:** Di/Mi/Do mit Datum, da oder fehlt, Fehlstunden der Woche
3. **Fehlstunden gesamt** seit Schuljahresbeginn mit allen Fehlterminen
4. Alles zusätzlich als CSV-Anhang für Excel

Regeln: Wer an einem ILZ-Tag gar nicht angemeldet war, bekommt 2 Fehlstunden.
Ein ILZ-Tag zählt nur, wenn an dem Tag überhaupt jemand gestempelt hat
(Ferien, Feiertage, Ausfall zählen also nicht). Tage, Stunden und Uhrzeit
lassen sich in `config.ini` bzw. per `crontab -e` ändern.

## Admin-Ansicht
Von jedem Rechner im Schulnetz: `http://<IP-des-Pi>:5000/admin`, PIN aus `config.ini`
(bitte ändern). Zeigt, wer gerade angemeldet ist, den Tagesbericht, die Woche,
die Fehlstunden mit Datum und die Schülerliste. Knöpfe: CSV herunterladen,
Bericht sofort per Mail senden. Stempeln geht nur am Pi selbst.
Die Admin-Ansicht ist nur aus dem Schulnetz erreichbar (private Adressen, kein
Internet). Enger einstellen über `erlaubte_netze` in `config.ini`.

## Dateien
- `app.py` – Programm (Anmelden/Abmelden)
- `static/index.html` – Bildschirm-Oberfläche
- `admin.py` – Admin-Ansicht
- `bericht.py` – Tagesbericht per Mail (`--test` erzeugt nur eine Vorschau)
- `stempel.db` – alle Stempelungen (wird automatisch angelegt, regelmäßig sichern)

## Datenschutz
Es werden Namen und Anwesenheitszeiten gespeichert. Vorher kurz mit
Schulleitung und Datenschutzbeauftragtem abstimmen; Daten am Schuljahresende löschen.
