# D&D Magischer-Item-Shop

Web-App für eine D&D-Gruppe: Der DM pflegt magische Items (Materialien, Kosten,
Rarity, Herstellungsdauer …), die Spieler durchsuchen und filtern, auf eine
Merkliste setzen und beim DM anfragen können.

## Funktionen
- **Shop** mit Freitextsuche (Name, Beschreibung, Materialien) und Filtern:
  Rarity, Materialien (ODER/UND umschaltbar, max. 3 pro Item), Kategorie,
  Kostenbereich, Einstimmung – plus Sortierung nach Name/Kosten/Rarity/Dauer
- **Aufklappbare Beschreibung** pro Item – das **Bild** (Upload oder URL) wird erst
  beim Aufklappen angezeigt, nicht in der Listenansicht; ohne Bild gibt es einen
  generierten **Platzhalter pro Kategorie** (z. B. 🗡️ Waffe, 🧪 Trank)
- **Zusatz-Filter**: nur Merkliste, mit/ohne Bild, für den DM Sichtbarkeit (sichtbar/verdeckt/unsichtbar)
- **Verdeckt / Unsichtbar**: verdeckte Items erscheinen Spielern als
  „Unbekanntes Item" (nur Materialliste + Kosten + Dauer), unsichtbare Items
  sieht nur der DM
- **Merkliste** und **Anfragen an den DM** (bearbeitbar/stornierbar durch den
  Spieler, Status offen/angenommen/abgelehnt durch den DM)
- **Öffentlicher Shop**: Suchen, Filtern und Stöbern funktionieren **ohne Anmeldung**;
  nur Merkliste und Anfragen brauchen einen Nutzernamen
- **Registrierung nur mit Name** – Passwort optional (leer lassen = Login nur mit Name)
- **Admin-Oberfläche**: Items anlegen/bearbeiten/löschen, eigene Rarity-Stufen
  pflegen, Anfragen einsehen und beantworten, **Nutzerübersicht mit einsehbaren
  Passwörtern** (nur für vertraute private Gruppen gedacht)
- **Verwaltungs-Accounts**: Der DM legt Accounts an, die **freigegebene** Items
  bearbeiten dürfen (pro Item ein Freigabe-Toggle durch den DM; Sperren =
  nur DM). Alle Felder außer dem Namen sind optional – fehlende Angaben
  (Rarity, Kosten, Materialien, Dauer) werden optisch markiert („unvollständig")
- DM-Notiz pro Item (nur für den DM sichtbar)

## Tech-Stack
Python 3 + Flask + SQLite (keine externe Datenbank nötig). Läuft problemlos auf
einem Linux-Server / einer Oracle Cloud Always Free Ampere-VM – siehe die
ausführliche Anleitung in `deploy/DEPLOYMENT.md` (Installation, Firewall,
Browser-Zugriff, HTTPS, Backups).

## Lokal starten
```bash
pip install -r requirements.txt
python3 app.py          # http://127.0.0.1:8471
```
Erster DM-Account: `dm` / `dm12345` (über Umgebungsvariable `ADMIN_PASSWORD` änderbar).

## Tests
```bash
python3 test_flow.py    # testet Login, Filter, Sichtbarkeit, Merkliste, Anfragen, Admin
```

## Projektstruktur
```
app.py                     # Flask-App (alle Routen)
templates/                 # Jinja-Templates
static/                    # CSS + JS
deploy/                    # systemd-Service + Oracle-Cloud-Anleitung
test_flow.py               # End-to-End-Test mit Flask-Testclient
```
