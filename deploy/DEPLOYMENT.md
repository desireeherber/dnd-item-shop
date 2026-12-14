# Deployment auf Oracle Cloud Always Free (Ampere VM)

## 1. VM anlegen (Always Free)
1. Oracle Cloud Console → Compute → Instances → Create Instance
2. Image: **Ubuntu 24.04** (aarch64)
3. Shape: **VM.Standard.A1.Flex** – bis zu 4 OCPUs und 24 GB RAM gratis wählbar
4. SSH-Key hinterlegen, Instance erstellen
5. In der **Security List** des Subnets zusätzlich Port **8080** (TCP) ingress öffnen
   (Console → Networking → Virtual Cloud Networks → Subnet → Security List)

## 2. Server einrichten
```bash
ssh ubuntu@<oeffentliche-ip>

sudo apt update && sudo apt install -y python3-pip python3-venv git

cd ~
git clone <dein-repo-url> dnd-magic-item-shop
cd dnd-magic-item-shop
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
```

## 3. Secret + Admin-Passwort setzen
In `deploy/dnd-shop.service` eintragen:
- `SECRET_KEY`: langer zufälliger String, z. B. `python3 -c "import secrets; print(secrets.token_hex(32))"`
- `ADMIN_PASSWORD`: Passwort für den DM-Account (Benutzername `dm`)

## 4. Dienst starten
```bash
sudo cp deploy/dnd-shop.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now dnd-shop
sudo systemctl status dnd-shop
```

App erreichbar unter `http://<oeffentliche-ip>:8080`

## 5. Optional: HTTPS mit eigenem Domainnamen (empfohlen)
- Domain auf die öffentliche IP zeigen lassen (A-Record)
- nginx + certbot installieren:
```bash
sudo apt install -y nginx certbot python3-certbot-nginx
sudo certbot --nginx -d deine-domain.de
```
- nginx-Proxy auf Port 8080 konfigurieren, dann ist die App unter
  `https://deine-domain.de` erreichbar.

## 6. Updates einspielen
```bash
cd ~/dnd-magic-item-shop
git pull
./venv/bin/pip install -r requirements.txt
sudo systemctl restart dnd-shop
```

## Hinweise
- Die Datenbank liegt in `instance/shop.db` (SQLite). Regelmäßig sichern, z. B.:
  `cp ~/dnd-magic-item-shop/instance/shop.db ~/shop-backup-$(date +%F).db`
- Erste Anmeldung als DM: Benutzername `dm`, Passwort aus `ADMIN_PASSWORD`.
- Spieler registrieren sich selbst über „Registrieren".
