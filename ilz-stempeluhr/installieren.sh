#!/bin/bash
# Einrichtung der ILZ-Stempeluhr auf dem Raspberry Pi (Raspberry Pi OS mit Desktop)
# Aufruf im Ordner der Stempeluhr:  bash installieren.sh
set -e
ORDNER="$(cd "$(dirname "$0")" && pwd)"
BENUTZER="$(whoami)"

echo "1/4 Pakete installieren ..."
sudo apt-get update -q
sudo apt-get install -y -q python3-flask chromium-browser unclutter || sudo apt-get install -y -q python3-flask chromium unclutter

echo "2/4 Programm als Dienst einrichten (startet automatisch beim Hochfahren) ..."
sudo tee /etc/systemd/system/ilz-stempeluhr.service > /dev/null <<EOF
[Unit]
Description=ILZ-Stempeluhr
After=network.target

[Service]
User=$BENUTZER
WorkingDirectory=$ORDNER
ExecStart=/usr/bin/python3 $ORDNER/app.py
Restart=always

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now ilz-stempeluhr.service

echo "3/4 Browser im Vollbild beim Start öffnen ..."
BROWSER="$(command -v chromium-browser || command -v chromium)"
mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/ilz-stempeluhr.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=ILZ-Stempeluhr
Exec=sh -c "sleep 8; unclutter -idle 1 & $BROWSER --kiosk --noerrdialogs --disable-infobars --incognito --autoplay-policy=no-user-gesture-required http://127.0.0.1:5000"
EOF
# Neuere Pi-OS-Versionen (labwc) nutzen eine eigene Autostart-Datei
if [ -d "$HOME/.config/labwc" ] || command -v labwc > /dev/null; then
  mkdir -p "$HOME/.config/labwc"
  grep -q ilz "$HOME/.config/labwc/autostart" 2>/dev/null || \
    echo "sh -c 'sleep 8; $BROWSER --kiosk --noerrdialogs --disable-infobars --incognito --autoplay-policy=no-user-gesture-required http://127.0.0.1:5000' & # ilz" >> "$HOME/.config/labwc/autostart"
fi

echo "4/4 Täglichen Bericht um 17:00 Uhr (Di, Mi, Do) einrichten ..."
( crontab -l 2>/dev/null | grep -v "bericht.py" ; \
  echo "0 17 * * 2-4 cd $ORDNER && /usr/bin/python3 bericht.py >> $ORDNER/bericht.log 2>&1" ) | crontab -

echo
echo "Fertig. Jetzt noch:"
echo "  - config.ini öffnen und Mail-Zugangsdaten eintragen"
echo "  - schueler.csv mit den echten Kartennummern füllen"
echo "  - Testmail:  cd $ORDNER && python3 bericht.py --immer"
echo "  - Neustart:  sudo reboot"
