# Mithralschmiede Katalog auf einem Linux-Server installieren

Diese Anleitung funktioniert auf jedem Linux-Server mit SSH-Zugang –
z. B. einer **Oracle Cloud Always Free Ampere-VM** (ARM), einem Raspberry Pi
oder einem VPS. Getestet mit **Ubuntu 24.04**, auf Debian/others analog.

---

## 1. Voraussetzungen

- Server mit Linux (Ubuntu 24.04 empfohlen) und SSH-Zugang
- Root- oder sudo-Rechte
- Das Projekt-Repository: `https://github.com/desireeherber/dnd-item-shop`
  (Branch `vibe/dnd-item-shop-f4a558` bis der PR gemergt ist, danach `main`)

## 2. Server vorbereiten

```bash
# Einloggen
ssh ubuntu@<server-ip>

# System aktualisieren + Basis-Pakete installieren
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-pip python3-venv git ufw
```

## 3. Firewall öffnen

```bash
sudo ufw allow OpenSSH        # SSH nicht verlieren!
sudo ufw allow 8471/tcp       # App-Port
sudo ufw enable
sudo ufw status
```

> **Oracle Cloud:** Zusätzlich in der Console die **Security List** des Subnets
> öffnen: Ingress-Regel für TCP-Port **8471** von `0.0.0.0/0`.

## 4. App herunterladen und einrichten

```bash
cd ~
git clone https://github.com/desireeherber/dnd-item-shop.git
cd dnd-item-shop
git checkout vibe/dnd-item-shop-f4a558   # später: main, nach dem Merge

python3 -m venv venv
./venv/bin/pip install -r requirements.txt
```

## 5. Secrets konfigurieren

```bash
# Zufälligen Secret-Key erzeugen und Admin-Passwort setzen
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Systemd-Service anpassen (`deploy/dnd-shop.service` anpassen oder direkt das
fertige Service-File bearbeiten):

```bash
sudo cp deploy/dnd-shop.service /etc/systemd/system/
sudo nano /etc/systemd/system/dnd-shop.service
```

In der Datei eintragen:

```ini
Environment="SECRET_KEY=<der generierte hex-string>"
Environment="ADMIN_PASSWORD=<dein-dm-passwort>"
Environment="PORT=8471"
```

Pfade prüfen: `WorkingDirectory` und `ExecStart` müssen auf
`/home/ubuntu/dnd-item-shop` zeigen (bei anderem Benutzer/Pfad anpassen).

## 6. Dienst starten

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now dnd-shop
sudo systemctl status dnd-shop        # sollte "active (running)" zeigen
journalctl -u dnd-shop -f              # Live-Logs
```

## 7. Im Browser aufrufen

- URL: **`http://<server-ip>:8471`** (z. B. `http://123.45.67.89:8471`)
- Erster DM-Login: Benutzername **`dm`**, Passwort = `ADMIN_PASSWORD`
- Spieler stöbern anonym; zum Merken/Anfragen nur Name registrieren

Falls die Seite nicht lädt: `sudo ufw status`, Oracle-Security-List prüfen,
`sudo systemctl status dnd-shop` und `journalctl -u dnd-shop -n 50`.

## 8. Optional: Domain + HTTPS (empfohlen)

```bash
# Domain per A-Record auf die Server-IP zeigen lassen, dann:
sudo apt install -y nginx certbot python3-certbot-nginx
sudo nano /etc/nginx/sites-available/dnd-shop
```

Inhalt:

```nginx
server {
    listen 80;
    server_name deine-domain.de;

    location / {
        proxy_pass http://127.0.0.1:8471;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/dnd-shop /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d deine-domain.de    # HTTPS-Zertifikat holen
```

Danach ist die App unter **`https://deine-domain.de`** erreichbar.
Port 8471 kann dann in der Firewall geschlossen werden (`sudo ufw delete allow 8471/tcp`),
solange nur über nginx zugegriffen wird.

## 9. Updates einspielen – Datenbank bleibt erhalten

Die Datenbank liegt in `instance/shop.db` **außerhalb des Git-Repos**
(`instance/` steht in `.gitignore`). `git pull` überschreibt therefore
nie die Datenbank, hochgeladene Bilder (`instance/uploads/`) oder den
`SECRET_KEY` – alle Daten bleiben bei jedem Update erhalten.

```bash
cd ~/dnd-item-shop
git pull
./venv/bin/pip install -r requirements.txt
sudo systemctl restart dnd-shop
```

Schema-Änderungen (neue Spalten) werden beim Start automatisch und
rückwärtskompatibel per `ALTER TABLE` nachgezogen – bestehende Daten
bleiben unberührt. Beim Start steht der Datenbankpfad im Log:
`journalctl -u dnd-shop -n 20 | grep Datenbank`

## 10. Backups

```bash
# Datenbank + hochgeladene Bilder sichern
mkdir -p ~/backups
cp ~/dnd-item-shop/instance/shop.db ~/backups/shop-$(date +%F).db
cp -r ~/dnd-item-shop/instance/uploads ~/backups/uploads-$(date +%F)
```

Cron für tägliches Backup:

```bash
crontab -e
# täglich 03:00 Uhr:
0 3 * * * cp /home/ubuntu/dnd-item-shop/instance/shop.db /home/ubuntu/backups/shop-$(date +\%F).db
```

## 11. Nützliche Befehle

```bash
sudo systemctl status dnd-shop     # Dienst-Status
sudo systemctl restart dnd-shop    # Neustart
journalctl -u dnd-shop -n 100       # letzte 100 Logzeilen
./venv/bin/python test_flow.py     # Tests auf dem Server ausführen (im Projektverzeichnis)
```

## Hinweise

- Die Datenbank liegt in `instance/shop.db` (SQLite) – nicht ins Git committen.
- Hochgeladene Bilder liegen in `instance/uploads/`.
- Erstzugriff als DM: `dm` / `ADMIN_PASSWORD` – danach in der Admin-Nutzerübersicht einsehen/ändern.
