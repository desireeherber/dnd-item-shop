# Mithralschmiede Katalog

Web-App für eine D&D-Gruppe: Der DM pflegt magische Items (Materialien, Kosten,
Seltenheit, Herstellungsdauer …), die Spieler durchsuchen, filtern und auf eine
Merkliste setzen können.

## Funktionen
- **Shop** mit Freitextsuche (Name, Beschreibung, Materialien) und Filtern:
  Seltenheit, Materialien (ODER/UND umschaltbar, max. 3 pro Item), Kategorie,
  Kostenbereich, Einstimmung – plus Sortierung nach Name/Kosten/Seltenheit/Dauer
- **Aufklappbare Beschreibung** pro Item – inkl. **Tabellen** via Pipe-Syntax
  (`| Sp1 | Sp2 |` + Trennzeile `| --- | --- |`); Button „▦ Tabelle einfügen"
  im Formular; wird sicher escaped und als HTML-Tabelle gerendert – das **Bild** (Upload oder URL) wird erst
  beim Aufklappen angezeigt, nicht in der Listenansicht; ohne Bild gibt es einen
  generierten **Platzhalter pro Kategorie** (z. B. 🗡️ Waffe, 🧪 Trank)
- **Zusatz-Filter**: nur Merkliste, mit/ohne Bild, für den DM Sichtbarkeit (sichtbar/verdeckt/unsichtbar)
- **Forge-Tier (1–4)** pro Item (Tag 🔨 T1–T4 in der Liste); unter
  „Admin: Config" einstellbar, **ab welchem Forge-Tier „Unsichtbar" erlaubt** ist –
  darunter wird die Option entfernt und serverseitig auf sichtbar gesetzt
- **Verdeckt / Unsichtbar**: verdeckte Items erscheinen Spielern als
  „Unbekanntes Item" (nur Materialliste + Kosten + Dauer), unsichtbare Items
  sieht nur der DM
- **Favoriten** pro Spieler (früher „Meine Seite“)
- **Heritage Item** als Kategorie: wird per Schalter im Filtermenü immer ganz oben angepinnt (Standard an, abschaltbar)
- **Öffentlicher Shop**: Suchen, Filtern und Stöbern funktionieren **ohne Anmeldung**;
  nur die Merkliste braucht einen Nutzernamen
- **Registrierung nur mit Name** – Passwort optional (leer lassen = Login nur mit Name)
- **Admin-Oberfläche**: Items anlegen/bearbeiten/löschen, eigene Seltenheit-Stufen
  pflegen, **Nutzerübersicht mit einsehbaren Passwörtern** (nur für vertraute
  private Gruppen gedacht)
- **Datenbank persistiert bei Updates**: `instance/shop.db` liegt außerhalb von
  Git (siehe `.gitignore`), `git pull` löscht keine Daten
- **Verwaltungs-Accounts**: Der DM legt Accounts an, die **freigegebene** Items
  bearbeiten dürfen (pro Item ein Freigabe-Toggle durch den DM; Sperren =
  nur DM). Alle Felder außer dem Namen sind optional – fehlende Angaben
  (Seltenheit, Kosten, Materialien, Dauer) werden optisch markiert („unvollständig")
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
Beim Start werden Beispiel-Items geseedet: „+1 Waffe" sowie 16 Uncommon-Items mit
offiziellen englischen Namen (Bag of Holding, Winged Boots, …) und kurzen
Platzhalter-Beschreibungen (PHB-Texte sind urheberrechtlich geschützt und werden
nicht übernommen – Beschreibungen im Admin-Menü anpassen).

## Tests
```bash
python3 test_flow.py    # testet Login, Filter, Sichtbarkeit, Merkliste, Admin, Export
```

## Projektstruktur
```
app.py                     # Flask-App (alle Routen)
templates/                 # Jinja-Templates
static/                    # CSS + JS
deploy/                    # systemd-Service + Oracle-Cloud-Anleitung
test_flow.py               # End-to-End-Test mit Flask-Testclient
```
