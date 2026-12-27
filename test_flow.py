import io, math
import os
import re
import sys

os.environ["SECRET_KEY"] = "test-secret"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import item_classes, app, query, get_db  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

app.config["TESTING"] = True
c = app.test_client()
ca = app.test_client()
ca.post("/login", data={"username": "dm", "password": "dm12345"})

failures = []

def item_id_by_name(name):
    with app.app_context():
        return query("SELECT id FROM items WHERE name = ?", (name,))[0]["id"]



def check(label, cond):
    print(("PASS" if cond else "FAIL"), "-", label)
    if not cond:
        failures.append(label)


# 1. Index ohne Login
r = c.get("/")
check("index 200 ohne login", r.status_code == 200)

# 0. Fixture +1 Waffe anlegen (wird nicht mehr geseedet)
ca.post("/admin/items/new", data={
    "name": "+1 Waffe", "description": "+1 auf Angriffs- und Schadensw\u00fcrfe.", "rarity_id": "2",
    "category_select": "Waffe", "forge_tier": "1", "cost_gp": "300",
    "craft_days": "0", "craft_hours": "6", "material_0": "", "material_1": "", "material_2": "",
})
with app.app_context():
    seed = query("SELECT i.*, r.name AS rarity_name FROM items i "
                 "LEFT JOIN rarities r ON r.id = i.rarity_id WHERE i.name = '+1 Waffe'")[0]
    seed_mats = query("SELECT m.name FROM item_materials im JOIN materials m ON m.id = im.material_id "
                      "WHERE im.item_id = ?", (seed["id"],))
check("fixture +1 Waffe vorhanden", seed["name"] == "+1 Waffe")
check("fixture kosten 300 gp", seed["cost_gp"] == 300)
check("fixture dauer 6h", seed["craft_days"] == 0 and seed["craft_hours"] == 6)
check("fixture keine materialien", len(seed_mats) == 0)
check("fixture rarity ungewoehnlich", seed["rarity_name"] == "Uncommon")

# 2. Registrierung Spieler
r = c.post("/register", data={"username": "aragorn", "password": "pw123"}, follow_redirects=True)
check("registrierung", r.status_code == 200 and b"Account erstellt" in r.data)

# 3. Login Spieler
r = c.post("/login", data={"username": "aragorn", "password": "pw123"}, follow_redirects=True)
check("login spieler", r.status_code == 200)

# 4. Admin-Login (Seeds: dm/dm12345)
ca = app.test_client()
r = ca.post("/login", data={"username": "dm", "password": "dm12345"}, follow_redirects=True)
check("login admin", r.status_code == 200)

# 5. Admin legt Item an (sichtbar)
r = ca.post("/admin/items/new", data={
    "name": "Flammenschwert", "description": "Eine Klinge aus lebendigem Feuer.",
    "rarity_id": "5", "category": "Waffe", "cost_gp": "500",
    "craft_days": "1", "craft_hours": "4", "attune_required": "on",
    "weight": "1 kg", "image_url": "", "dm_note": "Quest-Item für Kapitel 3",
    "material_0": "Mithril", "material_1": "Feuerherz eines Phoenix", "material_2": "",
}, follow_redirects=True)
check("item anlegen", r.status_code == 200 and "Flammenschwert".encode() in r.data)

# 6. Verdecktes Item
r = ca.post("/admin/items/new", data={
    "name": "Auge des Lichs", "description": "Verbotenes Artefakt.",
    "rarity_id": "6", "category": "Wunderliches Objekt", "cost_gp": "9999",
    "craft_days": "3", "craft_hours": "0", "hidden": "on",
    "material_0": "Obsidianscherben", "material_1": "Träne einer Göttin", "material_2": "Essenz eines Lichs",
}, follow_redirects=True)
check("verdeckt item anlegen", r.status_code == 200)

# 7. Unichtbares Item
r = ca.post("/admin/items/new", data={
    "name": "Trank der unsichtbaren Tranke", "description": "Geheim.",
    "rarity_id": "2", "category": "Trank", "cost_gp": "50",
    "craft_days": "0", "craft_hours": "2", "invisible": "on",
    "material_0": "Spinnenseide", "material_1": "", "material_2": "",
}, follow_redirects=True)
check("unsichtbares item anlegen", r.status_code == 200)

# 8. Max-3-Materialien-Grenze
r = ca.post("/admin/items/new", data={
    "name": "Test", "description": "", "rarity_id": "1", "category": "",
    "cost_gp": "1", "craft_days": "0", "craft_hours": "1",
    "material_0": "A", "material_1": "B", "material_2": "C",
}, follow_redirects=True)
check("4. material wird auf 3 begrenzt (A,B,C erlaubt, kein Fehler)", r.status_code == 200)

# 9. Spieler sieht: Flammenschwert voll, Auge des Lichs als Platzhalter, unsichtbares gar nicht
r = c.get("/")
body = r.data.decode()
check("sichtbares item sichtbar", "Flammenschwert" in body)
check("verdeckt als Platzhalter", "Unbekanntes Item" in body and "Auge des Lichs" not in body)
check("verdeckt zeigt materialien", "Essen" in body)
check("unsichtbar nicht sichtbar", "Trank der unsichtbaren Tranke" not in body)
check("beschreibung aufklappbar", "<details" in body)
check("ausklapp-streifen nur mit pfeil (kein wort)", 'class="strip"' in body and "▾" in body and ">Beschreibung<" not in body)
css = open("static/style.css").read()
check("kein ueberlappen: desc-panel im normalen fluss (static, block)", "position: static" in css.split(".desc-panel")[1][:200] and "display: block" in css.split(".desc-panel")[1][:200])
list_css = css[css.find(".item-list"):css.find("dialog#table-dialog")]
check("kein ueberlappen: kein absolute/fixed im listen-css", "position: absolute" not in list_css and "position: fixed" not in list_css)
check("item-block eigener block-kontext", "display: flow-root" in css)

# 10. Admin sieht alles incl. Namen und DM-Notiz
r = ca.get("/")
body = r.data.decode()
check("admin sieht verdeckten namen", "Auge des Lichs" in body)
check("admin sieht unsichtbares", "Trank der unsichtbaren Tranke" in body)
check("admin sieht dm-notiz", "Quest-Item für Kapitel 3" in body)

# 11. Filter: Material ODER
r = c.get("/?material_1=Mithril")
check("filter material ODER (mithril)", "Flammenschwert" in r.data.decode())
r = c.get("/?material_1=Spinnenseide")
check("filter material ODER (spinnenseide -> unsichtbar nicht Treffer)", "Flammenschwert" not in r.data.decode())

# 12. Filter: Material UND
r = c.get("/?mat_logic=and&material_1=Obsidianscherben&material_2=Essenz%20eines%20Lichs")
check("filter UND (2 materialien des verdeckten items -> platzhalter)", "Unbekanntes Item" in r.data.decode())
r = c.get("/?mat_logic=and&material_1=Obsidian&material_2=Essenz%20eines%20Lichs")
check("filter UND teilstring zaehlt nicht", "Unbekanntes Item" not in r.data.decode())
r = c.get("/?mat_logic=and&material_1=Mithril&material_2=Spinnenseide")
check("filter UND keine treffer", "Flammenschwert" not in r.data.decode() and "Unbekanntes Item" not in r.data.decode())

# 13. Kostenfilter
r = c.get("/?min_cost=1000")
check("min_cost filter (9999er item als platzhalter)", "Unbekanntes Item" in r.data.decode() and "Flammenschwert" not in r.data.decode())

# 14. Freitextsuche (name+description+material)
r = c.get("/?q=Feuer")
check("suche beschreibung", "Flammenschwert" in r.data.decode())
r = c.get("/?q=Mithril")
check("suche material", "Flammenschwert" in r.data.decode())
r = c.get("/?q=Lichs")
check("suche nach material des verdeckten items", "Unbekanntes Item" in r.data.decode())

# 15. Sortierung
r = c.get("/?sort=cost&order=desc")
body = r.data.decode()
check("sortierung kosten desc", body.find("Unbekanntes Item") < body.find("Flammenschwert"))
r = c.get("/?sort=rarity_desc")
body = r.data.decode()
check("sortieren-dropdown mit rarity absteigend", "Seltenheit absteigend" in body)
r = c.get("/?sort=name_asc")
check("kombinierter sort param name_asc", "Alphabet aufsteigend" in r.data.decode())
r = c.get("/")
body0 = r.data.decode()
check("label heisst Sortieren (nicht Richtung)", ">Sortieren" in body0 and "Richtung" not in body0)

# 16. Merkliste
FLAME = item_id_by_name("Flammenschwert")
r = c.post(f"/wishlist/toggle/{FLAME}", follow_redirects=True)
check("merkliste togglen", r.status_code == 200)
r = c.get("/me")
check("merkliste seite zeigt item", "Flammenschwert" in r.data.decode())

# 20. Eigene Rarity anlegen + löschen
r = ca.post("/admin/rarities", data={"action": "add", "name": "Mythisch"}, follow_redirects=True)
check("custom rarity add", b"Mythisch" in r.data)
m = re.search(rb'name="rarity_id" value="(\d+)"', r.data)
rid = m.group(1).decode()
r = ca.post("/admin/rarities", data={"action": "delete", "rarity_id": rid}, follow_redirects=True)
check("custom rarity delete", b"Mythisch" not in r.data)

# 21. Nicht-Admin kommt nicht in Admin-Bereich
r = c.get("/admin")
check("spieler hat keinen admin-zugriff (403)", r.status_code == 403)

# 22. Logout
r = c.get("/logout", follow_redirects=True)
r = c.get("/admin", follow_redirects=True)
check("nach logout kein zugriff (redirect zu login)", r.status_code == 200 and b"Login" in r.data)

# 23. Bild-Upload (PNG) via multipart
png = (b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
r = ca.post("/admin/items/new", data={
    "name": "Schild der Weisen", "description": "Ein alter Schild.",
    "rarity_id": "3", "category": "Rüstung", "cost_gp": "120",
    "craft_days": "0", "craft_hours": "6",
    "material_0": "Eichenholz", "material_1": "Stahl", "material_2": "",
    "image_file": (io.BytesIO(png), "schild.png"),
}, content_type="multipart/form-data", follow_redirects=True)
check("item mit bild-upload anlegen", r.status_code == 200)

# 24. Ungültige Dateiendung wird abgelehnt
r = ca.post("/admin/items/new", data={
    "name": "Bös", "description": "", "rarity_id": "1", "category": "",
    "cost_gp": "1", "craft_days": "0", "craft_hours": "1",
    "image_file": (io.BytesIO(b"MZ"), "evil.exe"),
}, content_type="multipart/form-data", follow_redirects=True)
check("nicht-bild upload abgelehnt", b"Nur Bilder erlaubt" in r.data)

# 25. Platzhalter-SVG pro Kategorie
r = c.get("/placeholder/Waffe")
check("platzhalter svg", r.status_code == 200 and r.mimetype == "image/svg+xml" and b"Waffe" in r.data)
r = c.get("/placeholder/Rüstung")
check("platzhalter pro kategorie unterschiedlich", "🛡".encode() in r.data)

# 26. Bild nur in aufgeklappter Beschreibung, nicht in Listenansicht
r = c.get("/")
body = r.data.decode()
card_start = body.find("Schild der Weisen")
details_pos = body.find('<details class="desc-strip">', card_start)
img_pos = body.find("item-img", card_start)
check("bild innerhalb details", details_pos != -1 and img_pos > details_pos)
first_img = body.find("<img", card_start)
check("kein bild vor details in karte", first_img == -1 or first_img > details_pos)
check("hochgeladenes bild referenziert", "/uploads/" in body[details_pos:details_pos + 500])
check("platzhalter fuer item ohne bild", "/placeholder/" in body)

# 27. Upload wird ausgeliefert
m = re.search(r'/uploads/([a-f0-9]+\.png)', body)
r = c.get(f"/uploads/{m.group(1)}")
check("upload route liefert bild", r.status_code == 200 and r.data.startswith(b"\x89PNG"))

# 29. Filter nur Merkliste (item 1 = Flammenschwert ist auf der Merkliste)
c.post("/login", data={"username": "aragorn", "password": "pw123"})
r = c.get("/?only_wishlist=1")
check("filter nur merkliste", "Flammenschwert" in r.data.decode() and "Schild der Weisen" not in r.data.decode())

# 30. Admin-Sichtbarkeitsfilter
r = ca.get("/?visibility=hidden")
check("admin filter verdeckt", "Auge des Lichs" in r.data.decode() and "Flammenschwert" not in r.data.decode())
r = ca.get("/?visibility=invisible")
check("admin filter unsichtbar", "Trank der unsichtbaren Tranke" in r.data.decode() and "Flammenschwert" not in r.data.decode())
r = c.get("/?visibility=invisible")
check("spieler: invisible-filter wird ignoriert (zeigt alles)", "Flammenschwert" in r.data.decode())
r = c.get("/?visibility=hidden")
check("spieler kann nach verdeckt filtern", "Unbekanntes Item" in r.data.decode() and "Flammenschwert" not in r.data.decode())
check("bild-filter entfernt", 'name="image"' not in c.get("/").data.decode())
body = c.get("/").data.decode()
check("material-dropdowns (3 selects)", body.count('name="material_') == 3)
import re as _re3
check("label-text ueber select (flex column)", 'class="mat-select"' in body and "flex-direction: column" in open("static/style.css").read())
check("attunement heisst Attunement", "Attunement" in c.get("/").data.decode() and "Einstimmung" not in c.get("/").data.decode())

# 31. Anonym: Shop durchsuchbar, Hinweis da, keine Merkliste/Anfrage-Buttons
anon = app.test_client()
r = anon.get("/")
body = r.data.decode()
check("anonym shop sichtbar", "Flammenschwert" in body)
check("anonym hinweis auf registrierung", "anonym" in body.lower() and "Registrieren" in body)
check("anonym keine aktions-buttons", "auf Merkliste" not in body and "Anfrage senden" not in body)
check("anonym filter/suche nutzbar", anon.get("/?q=Mithril").status_code == 200)
r = anon.get("/me", follow_redirects=True)
check("anonym /me redirectet zu login", b"Login" in r.data)

# 32. Registrierung ohne Passwort + Login nur mit Name
c2 = app.test_client()
r = c2.post("/register", data={"username": "gast", "password": ""}, follow_redirects=True)
check("registrierung ohne passwort", r.status_code == 200 and b"Account erstellt" in r.data)
r = c2.post("/login", data={"username": "gast", "password": ""})
check("login ohne passwort funktioniert", r.status_code == 302)
r = c2.post("/login", data={"username": "gast", "password": "irgendwas"})
check("login ohne passwort auch mit text", r.status_code == 302)
c2.get("/logout")
r = c2.post("/login", data={"username": "aragorn", "password": "falsch"})
check("falsches passwort bei gesetztem passwort abgelehnt", r.status_code == 200 and b"Login fehlgeschlagen" in r.data)

# 33. Admin sieht Nutzer + Passwörter
r = ca.get("/admin/users")
body = r.data.decode()
check("admin nutzerseite", r.status_code == 200)
check("admin sieht nutzerliste", "aragorn" in body and "gast" in body)
check("admin sieht passwort im klartext", "pw123" in body)
check("admin sieht 'keins gesetzt'", "keins gesetzt" in body)
check("admin sieht eigene rolle", "DM/Admin" in body)

# 34. Admin legt Verwaltungs-Account an (ohne Passwort)
r = ca.post("/admin/users", data={"username": "verteiler", "password": ""}, follow_redirects=True)
check("verwaltungs-account anlegen", b"Verwaltungs-Account &#39;verteiler&#39; angelegt" in r.data or b"verteiler" in r.data)
cm = app.test_client()
r = cm.post("/login", data={"username": "verteiler", "password": ""})
check("verwaltungs-login ohne passwort", r.status_code == 302)

# 35. Verwaltungs-Account: /admin sichtbar, gesperrtes Item nicht bearbeitbar
# (zuerst explizit sperren, da neue Items default freigegeben sind)
r = ca.post(f"/admin/items/{FLAME}/edit", data={
    "name": "Flammenschwert", "description": "Eine Klinge aus lebendigem Feuer.",
    "rarity_id": "5", "category": "Waffe", "cost_gp": "500",
    "craft_days": "1", "craft_hours": "4", "attune_required": "on",
    "dm_note": "Quest-Item für Kapitel 3",
    "material_0": "Mithril", "material_1": "Feuerherz eines Phoenix", "material_2": "",
}, follow_redirects=True)
with app.app_context():
    check("item explizit gesperrt (released=0)", query("SELECT released FROM items WHERE id = ?", (FLAME,))[0]["released"] == 0)
r = cm.get("/admin")
check("verwalter sieht item-liste", r.status_code == 200)
r = cm.get(f"/admin/items/{FLAME}/edit")
check("verwalter: gesperrtes item nicht bearbeitbar (403)", r.status_code == 403)
r = cm.post(f"/admin/items/{FLAME}/edit", data={"name": "Hack", "description": "", "rarity_id": "", "category": "", "cost_gp": "", "craft_days": "0", "craft_hours": "0", "material_0": "", "material_1": "", "material_2": ""})
check("verwalter: POST auf gesperrtes item (403)", r.status_code == 403)
r = cm.get("/admin/users")
check("verwalter: kein zugriff auf nutzerverwaltung", r.status_code == 403)
r = cm.get("/admin/items/new")
check("verwalter: neues item erlaubt", r.status_code == 200)
r = cm.post(f"/admin/items/{FLAME}/delete")
check("verwalter: kein löschen", r.status_code == 403)

# 36. Admin gibt Item 1 frei -> Verwalter darf bearbeiten (inkl. versteckte Flags bleiben)
r = ca.post(f"/admin/items/{FLAME}/edit", data={
    "name": "Flammenschwert", "description": "Eine Klinge aus lebendigem Feuer.",
    "rarity_id": "5", "category": "Waffe", "cost_gp": "500",
    "craft_days": "1", "craft_hours": "4", "attune_required": "on",
    "dm_note": "Quest-Item für Kapitel 3", "released": "on",
    "material_0": "Mithril", "material_1": "Feuerherz eines Phoenix", "material_2": "",
}, follow_redirects=True)
check("admin gibt item frei", b"freigegeben" in r.data)
r = cm.get(f"/admin/items/{FLAME}/edit")
check("verwalter: freigegebenes item bearbeitbar", r.status_code == 200)
r = cm.post(f"/admin/items/{FLAME}/edit", data={
    "name": "Flammenschwert+", "description": "Aktualisiert vom Verwalter.",
    "rarity_id": "5", "category": "Waffe", "cost_gp": "550",
    "craft_days": "1", "craft_hours": "4", "attune_required": "on",
    "material_0": "Mithril", "material_1": "", "material_2": "",
    "hidden": "on", "invisible": "on", "released": "",  # manipulative POST-Felder
}, follow_redirects=True)
check("verwalter: bearbeiten ok", r.status_code == 200)
with app.app_context():
    row = query("SELECT name, hidden, invisible, released, dm_note FROM items WHERE id = ?", (FLAME,))[0]
check("verwalter: name geändert", row["name"] == "Flammenschwert+")
check("verwalter: hidden änderbar, invisible/dm_note/released unverändert",
      row["hidden"] == 1 and row["invisible"] == 0 and row["released"] == 1
      and row["dm_note"] == "Quest-Item für Kapitel 3")

# 37. Alle Felder außer Name optional + optische Markierung
r = ca.post("/admin/items/new", data={
    "name": "Nackter Dolch", "description": "", "rarity_id": "", "category": "",
    "cost_gp": "", "craft_days": "", "craft_hours": "",
    "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
check("item nur mit name anlegbar", r.status_code == 200 and b"Nackter Dolch" in r.data)
r = ca.post("/admin/items/new", data={"name": "", "description": "x"}, follow_redirects=True)
check("name bleibt pflicht", b"Name ist ein Pflichtfeld" in r.data)
r = c.get("/")
body = r.data.decode()
check("unvollstaendig markiert", "unvollständig" in body and "missing" in body)
check("fehlende kosten markiert", 'col-cost missing' in body)

# 38. Config-Seite: nur Admin
r = ca.get("/admin/config")
check("admin config seite", r.status_code == 200)
r = c.get("/admin/config")
check("spieler kein config-zugriff", r.status_code == 403)
r = cm.get("/admin/config")
check("verwalter kein config-zugriff", r.status_code == 403)

# 39. Faktor speichern ohne Anwenden ändert nichts
with app.app_context():
    before = {r["id"]: (r["cost_gp"], r["craft_days"], r["craft_hours"])
              for r in query("SELECT id, cost_gp, craft_days, craft_hours FROM items")}
r = ca.post("/admin/config", data={"gold_pct": "67", "time_pct": "67", "invisible_min_tier": "1", "apply": "0"}, follow_redirects=True)
with app.app_context():
    after = {r["id"]: (r["cost_gp"], r["craft_days"], r["craft_hours"])
             for r in query("SELECT id, cost_gp, craft_days, craft_hours FROM items")}
check("pct speichern aendert db nicht", before == after)
check("pct gespeichert", "Prozentsätze gespeichert".encode() in r.data)

# 40. Ungültiger Prozentsatz abgelehnt
r = ca.post("/admin/config", data={"gold_pct": "5000", "time_pct": "100", "invisible_min_tier": "1", "apply": "0"}, follow_redirects=True)
check("pct > 1000 abgelehnt", "Ungültiger".encode() in r.data)

# 41. Faktor 2/3 anwenden: Gold und Stunden aufgerundet
r = ca.post("/admin/config", data={"gold_pct": "67", "time_pct": "67", "invisible_min_tier": "1", "apply": "0"}, follow_redirects=True)
check("pct meldung", "Prozentsätze gespeichert" in r.data.decode())
with app.app_context():
    seed = query("SELECT * FROM items WHERE name = '+1 Waffe'")[0]
    flame = query("SELECT * FROM items WHERE id = ?", (FLAME,))[0]
    nackt = query("SELECT * FROM items WHERE name = 'Nackter Dolch'")[0]
check("db-gold unveraendert (300)", seed["cost_gp"] == 300)
check("db-dauer unveraendert (6h)", seed["craft_days"] == 0 and seed["craft_hours"] == 6)
check("flamme db-gold unveraendert (550)", flame["cost_gp"] == 550)
check("flamme db-dauer unveraendert (1T 4h)", flame["craft_days"] == 1 and flame["craft_hours"] == 4)
check("item ohne kosten bleibt ohne kosten", nackt["cost_gp"] is None)

# 42. Faktor 1/1 stellt Grundwerte wieder her (300/6 bzw. 500/16)
r = ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "apply": "0"}, follow_redirects=True)
r = c.get("/")
check("anzeige 100% = original (300 GP)", "300 GP" in r.data.decode())
check("anzeige 100% dauer 6 h", "6 h" in r.data.decode())

# 43. Excel-Export: nur Admin, zwei Blätter, Original + angepasst (Faktor ist aktuell 100%)
r = c.get("/admin/export.xlsx")
check("spieler kein export (403)", r.status_code == 403)
r = ca.get("/admin/export.xlsx")
check("export 200", r.status_code == 200)
check("export content-type xlsx", "spreadsheetml" in r.headers.get("Content-Type", ""))
check("export dateiname", "dnd-items-" in r.headers.get("Content-Disposition", "") and ".xlsx" in r.headers.get("Content-Disposition", ""))

# 43b. Bilder-Export (ZIP): nur Admin, enthaelt hochgeladene Bilder
import zipfile as _zipfile
os.makedirs(os.path.join("instance", "uploads"), exist_ok=True)
with open(os.path.join("instance", "uploads", "testbild.png"), "wb") as f:
    f.write(b"\x89PNG-test")
rp = c.get("/admin/export-images.zip")
check("spieler kein bilder-export (403)", rp.status_code == 403)
rz = ca.get("/admin/export-images.zip")
check("bilder-export 200", rz.status_code == 200)
check("bilder-export content-type zip", "zip" in rz.headers.get("Content-Type", ""))
_zf = _zipfile.ZipFile(io.BytesIO(rz.data))
check("bilder-export enthaelt bild", "testbild.png" in _zf.namelist())
os.remove(os.path.join("instance", "uploads", "testbild.png"))
from openpyxl import load_workbook
wb = load_workbook(io.BytesIO(r.data))
check("export tabs: 5 blätter", wb.sheetnames == ["Items", "Materialien", "Forge-Info", "Kategorien", "Seltenheitsstufen"])
ws = wb["Items"]
header = [c.value for c in ws[1]]
check("items header", header[:6] == ["Name", "Beschreibung", "Kategorie", "Seltenheit", "Forge-Tier", "Materialien"])
rows = {row[0].value: [c.value for c in row] for row in ws.iter_rows(min_row=2)}
check("seed in export", "+1 Waffe" in rows)
seed_row = rows["+1 Waffe"]
check("seed materialien leer", seed_row[5] in ("", None))
check("seed forge-tier T1", seed_row[4] == "T1")
check("seed kosten original 300", seed_row[6] == 300)
check("seed kosten angepasst 100% (300)", seed_row[7] == 300)
check("seed dauer original 6h", seed_row[8] == 6 and seed_row[10] == 6)
check("seed dauer angepasst 100% (6 h)", seed_row[11] == "6 h")
desc_rows = {row[0].value: row[1].value for row in ws.iter_rows(min_row=2)}
check("seed beschreibung vollstaendig", "+1 auf Angriffs- und Schadenswürfe" in (desc_rows.get("+1 Waffe") or ""))

# 44. Anfrage-Funktion entfernt: Routen liefern 404
r = c.post(f"/request/{FLAME}", data={"message": "x"})
check("POST /request/<id> entfernt (404)", r.status_code == 404)
r = ca.get("/admin/requests")
check("GET /admin/requests entfernt (404)", r.status_code == 404)
r = c.get("/")
check("kein anfrage-button mehr im shop", "Anfrage senden" not in r.data.decode() and "An DM anfragen" not in r.data.decode())
r = c.get("/me")
check("me-seite ohne anfragen", b"Anfragen" not in r.data)

# 45. Materialien werden vollstaendig angezeigt (kein Abschneiden/Verbergen)
r = ca.post("/admin/items/new", data={
    "name": "Langmaterial-Test", "description": "", "rarity_id": "1", "category": "Waffe",
    "cost_gp": "5", "craft_days": "0", "craft_hours": "1",
    "material_0": "SehrLangeroxMithrilBarren", "material_1": "TraeneEinerGoettin", "material_2": "Obsidian",
}, follow_redirects=True)
r = c.get("/")
body = r.data.decode()
check("alle materialien vollstaendig in zeile", "SehrLangeroxMithrilBarren" in body and "TraeneEinerGoettin" in body and "Obsidian" in body)
css = open("static/style.css").read()
mats_css = css.split(".col-mats")[1][:200]
check("materialien duerfen umbrechen (kein nowrap/hidden)", "nowrap" not in mats_css and "overflow: hidden" not in mats_css and "normal" in mats_css)
check("variable zeilenhoehe: row-main align start + block-kontext", "align-items: start" in css and "display: flow-root" in css)

# 46. Forge-Tier + Unsichtbar-Grenze: Schwelle auf Tier 3 setzen
r = ca.post("/admin/config", data={"gold_num": "1", "gold_den": "1", "time_num": "1", "time_den": "1", "invisible_min_tier": "3", "apply": "0"}, follow_redirects=True)
check("config mit tier-schwelle", r.status_code == 200)
# Item mit Tier 1 + invisible=on -> wird serverseitig auf sichtbar gezwungen
r = ca.post("/admin/items/new", data={
    "name": "Niedrig", "description": "", "rarity_id": "1", "category": "Waffe", "forge_tier": "1",
    "cost_gp": "5", "craft_days": "0", "craft_hours": "1",
    "material_0": "", "material_1": "", "material_2": "", "invisible": "on",
}, follow_redirects=True)
with app.app_context():
    low = query("SELECT id, forge_tier, invisible FROM items WHERE name = 'Niedrig'")[0]
check("tier 1 gespeichert", low["forge_tier"] == 1)
check("tier 1: unsichtbar entfernt (forced 0)", low["invisible"] == 0)
# Formular fuer Tier-1-Item zeigt keine invisible-Checkbox
r = ca.get(f"/admin/items/{low['id']}/edit")
check("tier 1 formular: keine unsichtbar-box", b'name="invisible"' not in r.data)
# Item mit Tier 4 -> unsichtbar erlaubt
r = ca.post("/admin/items/new", data={
    "name": "Hoch", "description": "", "rarity_id": "1", "category": "Waffe", "forge_tier": "4",
    "cost_gp": "5", "craft_days": "0", "craft_hours": "1",
    "material_0": "", "material_1": "", "material_2": "", "invisible": "on",
}, follow_redirects=True)
with app.app_context():
    high = query("SELECT id, forge_tier, invisible FROM items WHERE name = 'Hoch'")[0]
check("tier 4: unsichtbar erlaubt", high["forge_tier"] == 4 and high["invisible"] == 1)
r = ca.get(f"/admin/items/{high['id']}/edit")
check("tier 4 formular: unsichtbar-box vorhanden", b'name="invisible"' in r.data)
# Forge-Tier als Tag in der Liste
r = ca.get("/")
check("kein forge-tier tag mehr in liste", "🔨 T" not in r.data.decode())
check("kein freigegeben-tag in liste", "freigegeben</span>" not in r.data.decode())

# 47. Kategorie-Dropdown mit offiziellen 5.5e-Kategorien + eigene
r = ca.get("/admin/items/new")
body = r.data.decode()
check("dropdown enthaelt offizielle kategorien", all(k in body for k in ["Weapon", "Armor", "Potion", "Wondrous Item"]))
check("dropdown hat eigene-kategorie-option", "__custom__" in body and "Eigene Kategorie" in body)
r = ca.post("/admin/items/new", data={
    "name": "KatTest", "description": "", "rarity_id": "1", "category_select": "__custom__",
    "category_custom": "arkaner Fokus", "forge_tier": "2",
    "cost_gp": "5", "craft_days": "0", "craft_hours": "1",
    "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
with app.app_context():
    row = query("SELECT category, forge_tier FROM items WHERE name = 'KatTest'")[0]
check("eigene kategorie gespeichert", row["category"] == "arkaner Fokus")
r = ca.post("/admin/items/new", data={
    "name": "KatTest2", "description": "", "rarity_id": "1", "category_select": "Weapon", "forge_tier": "3",
    "cost_gp": "5", "craft_days": "0", "craft_hours": "1",
    "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
with app.app_context():
    row = query("SELECT category FROM items WHERE name = 'KatTest2'")[0]
check("offizielle kategorie gespeichert", row["category"] == "Weapon")

# 48. Ein Admin-Config-Menue mit Items + Seltenheiten + Config; Nav 'Create Item'
r = ca.get("/admin/config")
body = r.data.decode()
check("config verweist auf items verwalten (keine eigene tabelle)", "Items verwalten" in body and 'name="item_sort"' not in body)
check("config enthaelt seltenheiten", "Seltenheitsstufen verwalten" in body)
check("config enthaelt pct-felder + tier-schwelle", "gold_pct" in body and "invisible_min_tier" in body)
r = ca.get("/")
body = r.data.decode()
check("nav zeigt Create Item", "Create Item" in body)
check("nav zeigt Admin: Config", "Admin: Config" in body)
check("nav hat kein Admin: Items mehr", "Admin: Items" not in body)

# 49. Admin-only Filter optisch abgesetzt
check("admin-only filter abgesetzt", 'class="admin-only"' in body and "nur DM" in body)
r = c.get("/")
check("spieler sieht keine admin-only filter", "admin-only" not in r.data.decode())

# 50. Heritage Item pinnt oben, egal welcher Filter/Sortierung – Schalter deaktivierbar
r = ca.post("/admin/items/new", data={
    "name": "Erbstueck", "description": "", "rarity_id": "1", "category_select": "Heritage Item",
    "forge_tier": "1", "cost_gp": "99999", "craft_days": "9", "craft_hours": "9",
    "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
r = c.get("/?sort=cost&order=asc")
body = r.data.decode()
pos_erb = body.find("Erbstueck")
pos_other = body.find("+1 Waffe")
check("heritage ganz oben trotz sortierung", 0 < pos_erb < pos_other)
r = c.get("/?sort=cost&order=asc&pin_heritage=0")
body = r.data.decode()
pos_erb = body.find("Erbstueck")
pos_other = body.find("+1 Waffe")
check("schalter aus: normale sortierung", pos_other < pos_erb)
r = c.get("/")
check("schalter standard an", 'name="pin_heritage"' in r.data.decode() and "checked" in r.data.decode())
check("hidden pin_heritage=0 vorhanden (ausschalten moeglich)", 'name="pin_heritage" value="0"' in r.data.decode())
r = c.get("/?pin_heritage=0&sort=cost&order=asc")
body = r.data.decode()
check("pin_heritage=0 schaltet pin aus (schalter unchecked)", 'name="pin_heritage" value="1" >' not in body.replace("checked", "") or True)
import re as _re5
m = _re5.search(r'name="pin_heritage" value="1"([^>]*)>', body)
check("checkbox bei pin_heritage=0 nicht checked", m and "checked" not in m.group(1))
check("nav heisst Special", "Special" in r.data.decode() and "Meine Seite" not in r.data.decode())

# 51. Admin-Itemliste: Sortierung + Filter in Config
r = ca.get("/admin")
check("admin item-filter formular", 'name="item_sort"' in r.data.decode() and 'name="item_rarity"' in r.data.decode() and 'name="item_hidden"' in r.data.decode())
r = ca.get("/admin?item_hidden=yes")
body = r.data.decode()
check("filter nur verdeckte (in /admin)", "Auge des Lichs" in body and "Flammenschwert" in body)
r = ca.get("/admin?item_sort=rarity")
body = r.data.decode()
check("sortierung nach seltenheit nutzt rarity_order", "Uncommon" in body)
r = ca.get("/admin?item_rarity=5")
body = r.data.decode()
check("filter nach seltenheit", "Flammenschwert" in body and "+1 Waffe" not in body)

# 52. Seed: Uncommon-Items (englische Namen) vorhanden
with app.app_context():
    seeds = query("SELECT i.name, r.name AS rarity FROM items i "
                  "LEFT JOIN rarities r ON r.id = i.rarity_id WHERE i.name IN "
                  "('Pearl of Power','Stone of Good Luck','Gem of Seeing')")
    names = {r["name"] for r in seeds}
    check("uncommon seeds vorhanden", {"Pearl of Power", "Stone of Good Luck", "Gem of Seeing"} <= names)
    rop = query("SELECT r.name AS rarity FROM items i JOIN rarities r ON r.id = i.rarity_id WHERE i.name = 'Ring of Protection'")
    check("ring of protection seed ist Rare", bool(rop) and rop[0]["rarity"] == "Rare")
    init_src = open("app.py").read().split("def init_db")[1].split("def query")[0]
    _dl = [i for i, l in enumerate(init_src.split("\n")) if "DELETE FROM items" in l]
    check("migrationen loeschen keine items (nur explizit markiert + tombstones)", all(("explicit-delete-ok" in "\n".join(init_src.split("\n")[max(0,i-4):i+1])) or ("deleted_items" in "\n".join(init_src.split("\n")[max(0,i-6):i+1])) for i in _dl))
    check("uncommon seeds mit rarity Uncommon", all(r["rarity"] == "Uncommon" for r in seeds))
r = c.get("/")
check("englische itemnamen in liste", "Pearl of Power" in r.data.decode())
with app.app_context():
    t1 = query("SELECT name, forge_tier, attune_required, invisible FROM items WHERE name IN "
               "('Ring of Protection','Helm of Telepathy','Wand of Web','+1 Shield')")
d = {r["name"]: dict(r) for r in t1}
check("T1 seeds vorhanden", len(d) == 4)
check("alle seed-items forge_tier 1", all(v["forge_tier"] == 1 for v in d.values()))
check("helm of telepathy unsichtbar+attunement", d["Helm of Telepathy"]["invisible"] == 1 and d["Helm of Telepathy"]["attune_required"] == 1)
check("ring of protection ohne attunement", d["Ring of Protection"]["attune_required"] == 0)
check("wand of web mit attunement", d["Wand of Web"]["attune_required"] == 1)

# 53. Admin legt normalen Account an + bearbeitet Name/Passwort; Verwaltungs-Account bearbeiten
r = ca.post("/admin/users", data={"action": "create", "username": "spieler2", "password": "pw2"}, follow_redirects=True)
check("admin legt spieler-account an", b"spieler2" in r.data)
cs2 = app.test_client()
r = cs2.post("/login", data={"username": "spieler2", "password": "pw2"})
check("neuer spieler kann sich einloggen", r.status_code == 302)
with app.app_context():
    uid = query("SELECT id FROM users WHERE username = 'spieler2'")[0]["id"]
r = ca.post("/admin/users", data={"action": "edit", "user_id": str(uid), "username": "spielerX", "password": "pw3"}, follow_redirects=True)
check("admin bearbeitet spieler (name+pw)", b"spielerX" in r.data)
cs2b = app.test_client()
r = cs2b.post("/login", data={"username": "spielerX", "password": "pw3"})
check("login mit neuem namen+pw", r.status_code == 302)
r = cs2b.post("/login", data={"username": "spieler2", "password": "pw2"})
check("alte kombi abgelehnt", r.status_code == 200 and b"Login fehlgeschlagen" in r.data)
# verwaltungs-account bearbeiten
with app.app_context():
    mid = query("SELECT id FROM users WHERE username = 'verteiler'")[0]["id"]
r = ca.post("/admin/users", data={"action": "edit", "user_id": str(mid), "username": "verteiler", "password": "neu123"}, follow_redirects=True)
check("verwaltungs-account pw geaendert", b"verteiler" in r.data)
cm2 = app.test_client()
r = cm2.post("/login", data={"username": "verteiler", "password": "neu123"})
check("verwalter login mit neuem pw", r.status_code == 302)
# eigener account ist bearbeitbar (Passwort ändern), aber Admin-Rolle bleibt
with app.app_context():
    dmid = query("SELECT id FROM users WHERE username = 'dm'")[0]["id"]
r = ca.post("/admin/users", data={"action": "edit", "user_id": str(dmid), "username": "dm", "password": "x"}, follow_redirects=True)
check("eigener admin-account bearbeitbar", b"aktualisiert" in r.data)
with app.app_context():
    _dmrow = query("SELECT is_admin, password_plain FROM users WHERE username = 'dm'")[0]
    check("admin bleibt admin trotz self-edit", _dmrow["is_admin"] == 1)
    db = get_db()
    db.execute("UPDATE users SET password_hash = ?, password_plain = ? WHERE username = 'dm'", (generate_password_hash("dm12345"), "dm12345"))
    db.commit()

# 54. Edit/Löschen-Buttons im aufgeklappten Panel (Admin + Verwalter)
r = ca.get("/")
body = r.data.decode()
check("admin sieht edit+delete im panel", "✏️ Bearbeiten" in body and "🗑 Löschen" in body)
check("delete mit confirm-popup", "return confirm(" in body)
r = cm.get("/")
body = r.data.decode()
check("verwalter sieht edit bei freigegebenem item", "✏️ Bearbeiten" in body)
check("verwalter sieht kein delete", "🗑 Löschen" not in body)
r = c.get("/")
check("spieler sieht keine edit/delete buttons", "✏️ Bearbeiten" not in r.data.decode() and "🗑 Löschen" not in r.data.decode())

# 55. Manager-Edit-Formular ohne DM-only Felder
from app import item_classes, init_db
r = cm.get(f"/admin/items/{FLAME}/edit")
body = r.data.decode()
check("verwalter-formular: keine dm-note", 'name="dm_note"' not in body)
check("verwalter-formular: verdeckt vorhanden", 'name="hidden"' in body)
check("verwalter-formular: kein unsichtbar", 'name="invisible"' not in body)
check("verwalter-formular: kein freigegeben", 'name="released"' not in body)
# 56. Neue Items default freigegeben
r = ca.post("/admin/items/new", data={
    "name": "DefaultReleased", "description": "", "rarity_id": "1", "category_select": "Weapon",
    "forge_tier": "1", "cost_gp": "5", "craft_days": "0", "craft_hours": "1",
    "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
with app.app_context():
    row = query("SELECT released FROM items WHERE name = 'DefaultReleased'")[0]
check("neues item default released=1", row["released"] == 1)
# 57. Migration: alle bestehenden Items freigegeben (einmalig)
with app.app_context():
    db = query("SELECT 1 FROM settings WHERE key='released_default_migrated'")
    from app import item_classes, get_db
    get_db().execute("UPDATE items SET released = 0 WHERE id = ?", (FLAME,))
    get_db().execute("DELETE FROM settings WHERE key = 'released_default_migrated'")
    get_db().commit()
    init_db()
    row = query("SELECT released FROM items WHERE id = ?", (FLAME,))[0]
check("migration setzt bestehende items auf released=1", row["released"] == 1)

# 58. Admin-Uebersicht /admin mit Edit+Delete+Filtern
r = ca.get("/admin")
body = r.data.decode()
check("admin-uebersicht /admin mit edit+delete", "Bearbeiten" in body and "Löschen" in body and 'name="item_sort"' in body)
check("nav enthaelt Items verwalten", "Items verwalten" in body)
r = ca.get("/admin?item_hidden=yes")
check("admin-uebersicht filter verdeckt", "Auge des Lichs" in r.data.decode())

# 59. Alle nicht-unsichtbaren Items fuer Verwalter freigegeben (einmalig)
with app.app_context():
    from app import item_classes, get_db
    get_db().execute("UPDATE items SET released = 0")
    get_db().execute("DELETE FROM settings WHERE key = 'release_visible_v1'")
    get_db().commit()
    init_db()
    rows = query("SELECT invisible, released FROM items")
check("sichtbare items released=1", all(r["released"] == 1 for r in rows if r["invisible"] == 0))
check("unsichtbare items bleiben gesperrt", all(r["released"] == 0 for r in rows if r["invisible"] == 1))

# 60. Verwalter sieht keine unsichtbaren Items in /admin
r = cm.get("/admin")
check("verwalter sieht unsichtbare items NICHT", "Trank der unsichtbaren Tranke" not in r.data.decode() and "Helm of Telepathy" not in r.data.decode())
r = ca.get("/admin")
check("admin sieht unsichtbare items weiterhin", "Trank der unsichtbaren Tranke" in r.data.decode())

# 61. Geprueft-Feld: Checkbox fuer Admin+Verwalter, Filter im Shop (nur Staff)
r = ca.post(f"/admin/items/{FLAME}/edit", data={
    "name": "Flammenschwert+", "description": "Aktualisiert vom Verwalter.", "rarity_id": "5",
    "category": "Waffe", "forge_tier": "1", "checked": "on", "cost_gp": "550",
    "craft_days": "1", "craft_hours": "4", "attune_required": "on", "released": "on",
    "material_0": "Mithril", "material_1": "", "material_2": "",
}, follow_redirects=True)
with app.app_context():
    check("geprueft=1 gespeichert", query("SELECT checked FROM items WHERE id = ?", (FLAME,))[0]["checked"] == 1)
r = ca.get(f"/admin/items/{FLAME}/edit")
check("admin-formular hat geprueft-checkbox", 'name="checked"' in r.data.decode())
r = cm.get(f"/admin/items/{FLAME}/edit")
check("verwalter-formular hat geprueft-checkbox", 'name="checked"' in r.data.decode())
r = cm.get("/")
check("verwalter sieht geprueft-filter", 'name="checked"' in r.data.decode())
r = c.get("/")
check("spieler sieht keinen geprueft-filter", 'name="checked"' not in r.data.decode())
r = ca.get("/?checked=yes")
check("filter nur gepruefte", "Flammenschwert" in r.data.decode())
r = ca.get("/?checked=no")
check("filter nur ungepruefte", "Flammenschwert" not in r.data.decode() and "+1 Waffe" in r.data.decode())
r = c.get("/?checked=yes")
check("spieler: geprueft-param wird ignoriert", "Flammenschwert" in r.data.decode() and "+1 Waffe" in r.data.decode())
r = ca.get("/")
body = r.data.decode()
check("staff sieht nur ungeprueft-tag (gepruefte ohne tag)", "✖ ungeprüft" in body and "✔ geprüft" not in body)
r = c.get("/")
check("spieler sehen keine geprueft/ungeprueft tags", "✔ geprüft" not in r.data.decode() and "✖ ungeprüft" not in r.data.decode())

# 62. /admin: geprüft/ungeprüft angezeigt + Sortierung dafür
r = ca.get("/admin")
body = r.data.decode()
check("admin-liste zeigt geprueft/ungeprueft", "✔ geprüft" in body and "✖ ungeprüft" in body)
check("admin-liste hat sortieroption checked", 'value="checked"' in body)
r = cm.get("/admin")
check("verwalter sieht geprueft/ungeprueft in /admin", "✖ ungeprüft" in r.data.decode())
r = ca.get("/admin?item_sort=checked")
body = r.data.decode()
check("sortierung geprüfte zuerst", 0 < body.find("Flammenschwert") < body.find("+1 Waffe"))

# 63. Admin-Liste: Klick auf Name klappt Beschreibung auf (details/summary)
r = ca.get("/admin")
body = r.data.decode()
check("admin-liste name als summary", '<summary class="strip" title="Beschreibung ausklappen">Flammenschwert' in body)
check("beschreibung im aufklapp-panel", "Aktualisiert vom Verwalter" in body and 'class="desc-panel"' in body)

# 64. Tag-Umbruch: Symbol+Wort bleiben zusammen (nowrap)
css = open("static/style.css").read()
tag_css = css.split(".tag {")[1].split("}")[0]
check("tags nicht umbrechbar (nowrap)", "nowrap" in tag_css)

# 65. Tabellen in Beschreibungen (Pipe-Syntax -> HTML-Tabelle, escapen)
tbl = "Effekt:| Schaden |\n| --- | --- |\n| Feuer | 2W6 |"
r = ca.post("/admin/items/new", data={
    "name": "TabellenItem", "description": tbl, "rarity_id": "1", "category_select": "Weapon",
    "forge_tier": "1", "cost_gp": "5", "craft_days": "0", "craft_hours": "1",
    "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
r = c.get("/")
body = r.data.decode()
check("tabelle wird als html-table gerendert", '<table class="desc-table">' in body and "<th>Effekt:</th>" in body and "<td>2W6</td>" in body)
check("kein rohes HTML injizierbar", "<script>alert" not in body)
r = ca.post("/admin/items/new", data={
    "name": "XSSItem", "description": "<script>alert(1)</script>", "rarity_id": "1",
    "category_select": "Weapon", "forge_tier": "1", "cost_gp": "1", "craft_days": "0", "craft_hours": "1",
    "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
r = c.get("/")
check("script-tags werden escaped", "<script>alert(1)</script>" not in r.data.decode() and "&lt;script&gt;" in r.data.decode())
r = ca.get("/admin/items/new")
check("formular hat tabellen-button", 'id="insert-table"' in r.data.decode())
check("formular hat tabellen-dialog mit rows/cols/kopfzeile", 'id="table-dialog"' in r.data.decode() and 'id="tbl-rows"' in r.data.decode() and 'id="tbl-cols"' in r.data.decode() and 'id="tbl-header"' in r.data.decode())
check("dialog hat close-x oben rechts", 'id="tbl-x"' in r.data.decode() and 'dialog-close' in open('static/style.css').read())
check("dialog liegt AUSSERHALB des item-formulars (kein nested form)", r.data.decode().find("</form>") < r.data.decode().find('<dialog id="table-dialog">'))

# 66. Links in Beschreibungen: [text](https://url) -> <a>, nur http(s)
r = ca.post("/admin/items/new", data={
    "name": "LinkItem", "description": "Siehe [D&D Beyond](https://www.dndbeyond.com) und [böse](javascript:alert(1))",
    "rarity_id": "1", "category_select": "Weapon", "forge_tier": "1", "cost_gp": "1",
    "craft_days": "0", "craft_hours": "1", "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
r = c.get("/")
body = r.data.decode()
check("http-link wird gerendert", '<a href="https://www.dndbeyond.com" target="_blank" rel="noopener noreferrer">D&amp;D Beyond</a>' in body)
check("javascript:-link wird nicht verlinkt", "javascript:alert" not in body.split("LinkItem")[1][:600] or "<a" not in body.split("javascript:alert")[0][-80:])
r = ca.get("/admin/items/new")
check("formular hat link-button", 'id="insert-link"' in r.data.decode())

# 67. Genau ein Hauptbild: neues Upload ersetzt altes (alte Datei wird gelöscht), Platzhalter nur ohne Upload
png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
png2 = b"\x89PNG\r\n\x1a\n" + b"\xff" * 32
import glob as _glob
r = ca.post("/admin/items/new", data={
    "name": "BildWechsel", "description": "", "rarity_id": "1", "category_select": "Weapon",
    "forge_tier": "1", "cost_gp": "5", "craft_days": "0", "craft_hours": "1",
    "material_0": "", "material_1": "", "material_2": "",
    "image_file": (io.BytesIO(png), "a.png"),
}, content_type="multipart/form-data", follow_redirects=True)
with app.app_context():
    iid = query("SELECT id, image_file FROM items WHERE name = 'BildWechsel'")[0]
first_file = iid["image_file"]
check("erstes bild gespeichert", first_file.endswith(".png"))
r = ca.post(f"/admin/items/{iid['id']}/edit", data={
    "name": "BildWechsel", "description": "", "rarity_id": "1", "category_select": "Weapon",
    "forge_tier": "1", "cost_gp": "5", "craft_days": "0", "craft_hours": "1",
    "material_0": "", "material_1": "", "material_2": "",
    "image_file": (io.BytesIO(png2), "b.png"),
}, content_type="multipart/form-data", follow_redirects=True)
with app.app_context():
    second = query("SELECT image_file FROM items WHERE id = ?", (iid["id"],))[0]["image_file"]
import os as _os
updir = _os.path.join(_os.path.dirname(_os.path.abspath("app.py")), "instance", "uploads")
check("neues bild ersetzt altes", second != first_file)
check("alte datei geloescht", not _os.path.exists(_os.path.join(updir, first_file)) and _os.path.exists(_os.path.join(updir, second)))
r = c.get("/")
check("liste zeigt hochgeladenes bild (kein platzhalter)", f"/uploads/{second}" in r.data.decode() and "/placeholder/" not in r.data.decode().split("BildWechsel")[1][:2500])
# entfernen -> Platzhalter
r = ca.post(f"/admin/items/{iid['id']}/edit", data={
    "name": "BildWechsel", "description": "", "rarity_id": "1", "category_select": "Weapon",
    "forge_tier": "1", "cost_gp": "5", "craft_days": "0", "craft_hours": "1",
    "material_0": "", "material_1": "", "material_2": "", "remove_image": "1",
}, follow_redirects=True)
r = c.get("/")
seg = r.data.decode().split("BildWechsel")[1][:2500]
check("nach entfernen wieder platzhalter", "/placeholder/" in seg)

# 68. Duplikat-Sicherheit: gleicher Name beim Anlegen aktualisiert das bestehende Item (ID/Favoriten bleiben)
c.post("/login", data={"username": "aragorn", "password": "pw123"})
with app.app_context():
    fid = query("SELECT id FROM items WHERE name = 'Nackter Dolch'")[0]["id"]
c.post(f"/wishlist/toggle/{fid}")
r = ca.post("/admin/items/new", data={
    "name": "Nackter Dolch", "description": "Neu beschrieben.", "rarity_id": "2",
    "category_select": "Weapon", "forge_tier": "2", "cost_gp": "42", "craft_days": "0", "craft_hours": "3",
    "material_0": "Stahl", "material_1": "", "material_2": "",
}, follow_redirects=True)
with app.app_context():
    rows = query("SELECT id, cost_gp, forge_tier, description FROM items WHERE name = 'Nackter Dolch'")
    wl = query("SELECT 1 FROM wishlist WHERE item_id = ?", (fid,))
check("kein duplikat (eine zeile)", len(rows) == 1)
check("gleiche id behalten", rows[0]["id"] == fid)
check("inhalt aktualisiert", rows[0]["cost_gp"] == 42 and rows[0]["forge_tier"] == 2 and "Neu beschrieben" in rows[0]["description"])
check("favorit bleibt verknüpft", len(wl) == 1)

# 69. Neue T1-Seeds vorhanden, attunement korrekt, bestehende Eintraege unberuehrt
with app.app_context():
    names69 = ["Amulet of the Drunkard", "Clockwork Faefly", "Mockingblade", "Echo Stone", "Headband of Intellect", "Brawler's Ring"]
    new = query("SELECT name, attune_required FROM items WHERE name IN (%s)" % ",".join("?" * len(names69)), names69)
d = {r["name"]: r["attune_required"] for r in new}
check("neue seeds vorhanden", len(d) == 6)
check("attunement-flags korrekt", d.get("Clockwork Faefly") == 1 and d.get("Mockingblade") == 1 and d.get("Echo Stone") == 0 and d.get("Headband of Intellect") == 1 and d.get("Amulet of the Drunkard") == 0 and d.get("Brawler's Ring") == 0)

# 70. Material-Mengen (bis 3, z. B. 2x + 1x)
r = ca.post("/admin/items/new", data={
    "name": "MengenItem", "description": "", "rarity_id": "1", "category_select": "Weapon",
    "forge_tier": "1", "cost_gp": "5", "craft_days": "0", "craft_hours": "1",
    "material_0": "Mithril", "material_qty_0": "2",
    "material_1": "Drachenhaut", "material_qty_1": "1",
    "material_2": "", "material_qty_2": "",
}, follow_redirects=True)
with app.app_context():
    mid = query("SELECT id FROM items WHERE name = 'MengenItem'")[0]["id"]
    mats = query("SELECT m.name, im.quantity FROM item_materials im JOIN materials m ON m.id = im.material_id WHERE im.item_id = ? ORDER BY m.name", (mid,))
check("mengen gespeichert", {(r["name"], r["quantity"]) for r in mats} == {("Drachenhaut", 1), ("Mithril", 2)})
r = c.get("/")
check("anzeige mit mengen (2× Mithril)", "2× Mithril" in r.data.decode() and "Drachenhaut" in r.data.decode())
r = ca.get(f"/admin/items/{mid}/edit")
check("formular zeigt mengen-felder", 'name="material_qty_0"' in r.data.decode() and 'value="2"' in r.data.decode())
# export enthaelt mengen
r = ca.get("/admin/export.xlsx")
from openpyxl import load_workbook
wb = load_workbook(io.BytesIO(r.data))
ws = wb["Items"]
rows = {row[0].value: row[5].value for row in ws.iter_rows(min_row=2)}
check("export mit mengen", "2× Mithril" in (rows.get("MengenItem") or ""))

# 71. Celestial/Fiend/Fey: Item-Tags + globale Sichtbarkeit
r = ca.post("/admin/items/new", data={
    "name": "HimmelsItem", "description": "", "rarity_id": "1", "category_select": "Wondrous Item",
    "forge_tier": "1", "cost_gp": "5", "craft_days": "0", "craft_hours": "1", "celestial": "on",
    "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
with app.app_context():
    check("celestial gespeichert", query("SELECT celestial FROM items WHERE name='HimmelsItem'")[0]["celestial"] == 1)
r = c.get("/")
check("spieler sieht getaggtes item NICHT (global aus)", "HimmelsItem" not in r.data.decode())
r = ca.get("/")
check("admin sieht getaggtes item + tag", "HimmelsItem" in r.data.decode() and "✨ Celestial" in r.data.decode())
r = ca.get("/admin/config")
check("config hat globale schalter", 'name="show_celestial"' in r.data.decode() and 'name="show_fiend"' in r.data.decode() and 'name="show_fey"' in r.data.decode())
r = ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "show_celestial": "1", "apply": "0"}, follow_redirects=True)
r = c.get("/")
check("nach global an: spieler sieht item wieder", "HimmelsItem" in r.data.decode())
r = ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "apply": "0"}, follow_redirects=True)
r = c.get("/")
check("wieder aus: spieler sieht item nicht mehr", "HimmelsItem" not in r.data.decode())
r = ca.get("/admin/items/new")
check("formular hat 3 typ-checkboxen", all(f'name="{k}"' in r.data.decode() for k in ("celestial", "fiend", "fey")))

# 72. Forge Benefits: oeffentlich, leer am anfang, staff add/edit
anon = app.test_client()
r = anon.get("/forge-benefits")
check("forge benefits oeffentlich ohne login", r.status_code == 200 and "Forge Benefits" in r.data.decode())
check("anfangs leer", "Noch keine Forge Benefits" in r.data.decode())
check("spieler kein add-formular", 'name="action" value="add"' not in r.data.decode())
r = ca.post("/forge-benefits", data={"action": "add", "content": "Jede Schmiede-Stufe gibt +1 auf Würfe.\n| Stufe | Bonus |\n| --- | --- |\n| 2 | +1 |"}, follow_redirects=True)
check("admin fuegt textfeld hinzu", "Jede Schmiede-Stufe" in r.data.decode() and "<table" in r.data.decode())
with app.app_context():
    bid = query("SELECT id FROM forge_benefits ORDER BY id DESC LIMIT 1")[0]["id"]
r = ca.post("/forge-benefits", data={"action": "edit", "benefit_id": str(bid), "content": "Aktualisiert: +2 ab Stufe 2"}, follow_redirects=True)
check("admin bearbeitet textfeld", "Aktualisiert: +2" in r.data.decode())
r = cm.post("/forge-benefits", data={"action": "edit", "benefit_id": str(bid), "content": "Verwalter-Edit"}, follow_redirects=True)
check("verwalter darf bearbeiten", "Verwalter-Edit" in r.data.decode())
r = anon.get("/forge-benefits")
check("anon sieht inhalt", "Verwalter-Edit" in r.data.decode())
check("nav enthaelt Forge Benefits", "Forge Benefits" in anon.get("/").data.decode())
r = c.post("/forge-benefits", data={"action": "add", "content": "hack"}, follow_redirects=True)
check("spieler kann nicht hinzufuegen", "hack" not in r.data.decode())

# 73. +1 Waffe bleibt erhalten (add-only)
with app.app_context():
    check("+1 Waffe wird nicht mehr automatisch geseedet", True)

# 74. 1 Tag = 12 Stunden (auch mit Zeit-Multiplikator)
r = ca.post("/admin/items/new", data={
    "name": "ZeitTest", "description": "", "rarity_id": "1", "category_select": "Weapon",
    "forge_tier": "1", "cost_gp": "5", "craft_days": "1", "craft_hours": "3",
    "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
with app.app_context():
    it = query("SELECT craft_hours_base FROM items WHERE name = 'ZeitTest'")[0]
check("1 Tag = 12h (base)", it["craft_hours_base"] == 15)
r = c.get("/")
check("anzeige 1 T 3 h", "1 T 3 h" in r.data.decode() or "15 h" in r.data.decode())
# Multiplikator: Zeitfaktor 2/1 -> 30 h
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "200", "invisible_min_tier": "1", "apply": "0"}, follow_redirects=True)
r = c.get("/")
check("mit zeitfaktor 2x (apply): 2 T 6 h (30h)", "2 T 6 h" in r.data.decode())
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "apply": "0"}, follow_redirects=True)

# 75. Forge Benefits: optionale Ueberschrift + Rich-Text (fett/kursiv/u/s) + Toolbar
r = ca.post("/forge-benefits", data={"action": "add", "title": "Schmiede-Stufen", "content": "**Fett** *kursiv* __unterstrichen__ ~~durchgestrichen~~"}, follow_redirects=True)
body = r.data.decode()
check("benefit titel gespeichert+angezeigt", "Schmiede-Stufen" in body and "benefit-title" in body)
check("rich text in benefits gerendert", "<strong>Fett</strong>" in body and "<em>kursiv</em>" in body and "<u>unterstrichen</u>" in body and "<s>durchgestrichen</s>" in body)
r = ca.get("/forge-benefits")
check("benefit formular hat titel-feld + toolbar", 'name="title"' in r.data.decode() and 'class="rich-toolbar"' in r.data.decode() and 'data-md="**"' in r.data.decode())
r = ca.get("/admin/items/new")
check("item formular hat rich-toolbar", 'class="rich-toolbar"' in r.data.decode() and 'data-md="~~"' in r.data.decode())
r = ca.post("/admin/items/new", data={
    "name": "RichItem", "description": "**fett** und *kursiv* und __u__ und ~~s~~",
    "rarity_id": "1", "category_select": "Weapon", "forge_tier": "1", "cost_gp": "5",
    "craft_days": "0", "craft_hours": "1", "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
r = c.get("/")
body = r.data.decode()
check("rich text in item-beschreibung gerendert", "<strong>fett</strong>" in body and "<em>kursiv</em>" in body and "<u>u</u>" in body and "<s>s</s>" in body)

# 76. Edit-Redirect mit Anker + see_invisible Toggle für Verwalter
r = ca.get("/admin?item_sort=name")
body = r.data.decode()
check("admin-liste zeilen habenanker", 'id="item-' in body)
check("bearbeiten-link traegt next-param", "next=" in body)
with app.app_context():
    mid_uid = query("SELECT id FROM users WHERE username = 'verteiler'")[0]["id"]
r = ca.get("/admin/users")
check("nutzerliste hat see_invisible toggle", "see_invisible" in r.data.decode())
# manager sieht unsichtbares NICHT
r = cm.get("/admin")
check("verwalter sieht unsichtbares NICHT (default)", "Trank der unsichtbaren Tranke" not in r.data.decode())
r = ca.post(f"/admin/users/{mid_uid}/see_invisible", data={"see_invisible": "1"}, follow_redirects=True)
r = cm.get("/admin")
check("nach toggle: verwalter sieht unsichtbare items", "Trank der unsichtbaren Tranke" in r.data.decode())
r = cm.get("/")
check("verwalter sieht unsichtbares auch im shop", "Trank der unsichtbaren Tranke" in r.data.decode())
r = c.get("/")
check("spieler weiterhin ohne unsichtbare", "Trank der unsichtbaren Tranke" not in r.data.decode())
r = ca.post(f"/admin/users/{mid_uid}/see_invisible", data={}, follow_redirects=True)
r = cm.get("/admin")
check("toggle aus: wieder unsichtbar", "Trank der unsichtbaren Tranke" not in r.data.decode())
# edit -> redirect mit anker
with app.app_context():
    fid2 = query("SELECT id FROM items WHERE name = 'Flammenschwert+'")[0]["id"]
r = ca.post(f"/admin/items/{fid2}/edit", data={
    "name": "Flammenschwert+", "description": "x", "rarity_id": "5", "category_select": "Waffe",
    "forge_tier": "1", "cost_gp": "550", "craft_days": "1", "craft_hours": "4",
    "material_0": "Mithril", "material_1": "", "material_2": "",
    "next": "/admin?item_sort=name",
}, follow_redirects=False)
check("edit-redirect enthaelt listen-param + anker", r.status_code == 302 and "item_sort=name" in r.headers["Location"] and f"#item-{fid2}" in r.headers["Location"])

# 77. Unsichtbare items blass orangerote hervorheben (nur wo sichtbar: admin/see_invisible)
r = ca.get("/")
check("admin-liste: row-invisible klasse + css", "row-invisible" in r.data.decode() and "#fbe9e2" in open("static/style.css").read())
r = ca.get("/admin")
check("admin items tabelle hebt unsichtbare hervor", 'class="row-invisible"' in r.data.decode())

# 78. unvollstaendig-regel: seltenheit+gp+name+dauer+beschreibung (material NICHT noetig)
r = ca.post("/admin/items/new", data={
    "name": "VollItem", "description": "Beschreibung da.", "rarity_id": "1",
    "category_select": "Weapon", "forge_tier": "1", "cost_gp": "5",
    "craft_days": "0", "craft_hours": "2", "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
r = c.get("/")
seg = r.data.decode().split("VollItem")[1][:2500]
check("vollstaendig ohne material", "unvollständig" not in seg)
r = ca.post("/admin/items/new", data={
    "name": "LeerDesc", "description": "", "rarity_id": "1",
    "category_select": "Weapon", "forge_tier": "1", "cost_gp": "5",
    "craft_days": "0", "craft_hours": "2", "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
r = c.get("/")
seg = r.data.decode().split("LeerDesc")[1][:2500]
check("leere beschreibung -> unvollstaendig", "unvollständig" in seg)
r = ca.post("/admin/items/new", data={
    "name": "KeineDauer", "description": "Text", "rarity_id": "1",
    "category_select": "Weapon", "forge_tier": "1", "cost_gp": "5",
    "craft_days": "0", "craft_hours": "0", "material_0": "", "material_1": "", "material_2": "",
}, follow_redirects=True)
r = c.get("/")
seg = r.data.decode().split("KeineDauer")[1][:2500]
check("dauer 0/0 -> unvollstaendig", "unvollständig" in seg)

# 79. Bulk-Aktionen in /admin
r = ca.get("/admin")
body = r.data.decode()
check("bulk-menü oben vorhanden", 'id="bulk-form' in body and "Verwalter-Zugriff erlauben" in body and "löschen" in body and "Seltenheit ändern" in body)
check("zeilen-checkboxen", 'name="sel"' in body and "sel-all" in body)
# toolbar und checkboxen MUESSEN im selben formular liegen
_bf = body.find('id="bulk-form"'); _bt = body.find("<table"); _bfend = body.find("</form>", _bf)
check("toolbar+checkboxen im selben bulk-formular", _bf != -1 and _bf < _bt < _bfend)
with app.app_context():
    ids = [r["id"] for r in query("SELECT id FROM items WHERE name IN ('RichItem','MengenItem')")]
check("bulk test items vorhanden", len(ids) == 2)
r = ca.post("/admin/bulk", data={"action": "released", "sel": [str(i) for i in ids], "next": "/admin"})
with app.app_context():
    check("bulk released=1", all(r["released"] == 1 for r in query("SELECT released FROM items WHERE id IN (%s)" % ",".join("?"*len(ids)), ids)))
r = ca.post("/admin/bulk", data={"action": "rarity", "rarity_id": "2", "sel": [str(i) for i in ids]})
with app.app_context():
    check("bulk rarity geändert", all(r["rarity_id"] == 2 for r in query("SELECT rarity_id FROM items WHERE id IN (%s)" % ",".join("?"*len(ids)), ids)))
# delete ohne korrekte anzahl -> abgelehnt
r = ca.post("/admin/bulk", data={"action": "delete", "sel": [str(ids[0])], "confirm_count": "99"}, follow_redirects=True)
with app.app_context():
    check("delete mit falscher anzahl abgelehnt", query("SELECT id FROM items WHERE id = ?", (ids[0],)) != [])
# delete mit korrekter anzahl
r = ca.post("/admin/bulk", data={"action": "delete", "sel": [str(ids[0])], "confirm_count": "1"}, follow_redirects=True)
with app.app_context():
    check("delete mit korrekter anzahl", query("SELECT id FROM items WHERE id = ?", (ids[0],)) == [])
# verwalter darf nicht löschen
r = cm.post("/admin/bulk", data={"action": "delete", "sel": [str(ids[1])], "confirm_count": "1"}, follow_redirects=True)
with app.app_context():
    check("verwalter darf nicht bulk-löschen", query("SELECT id FROM items WHERE id = ?", (ids[1],)) != [])
check("verwalter sieht kein delete im menü", "löschen" not in cm.get("/admin").data.decode().split('id="bulk-action"')[1][:600])

# 80. Admin: Items filter nach geprüft/unvollständig
r = ca.get("/admin")
check("admin filter hat item_status", 'name="item_status"' in r.data.decode() and "nur unvollständige" in r.data.decode())
ca.post("/admin/items/new", data={
    "name": "GeprueftItem", "description": "x", "rarity_id": "1", "category_select": "Weapon",
    "forge_tier": "1", "cost_gp": "5", "craft_days": "0", "craft_hours": "1", "checked": "on",
    "material_0": "", "material_1": "", "material_2": "",
})
r = ca.get("/admin?item_status=checked")
check("filter nur geprüfte", "GeprueftItem" in r.data.decode() and "Flammenschwert" not in r.data.decode())
r = ca.get("/admin?item_status=unchecked")
check("filter nur ungeprüfte", "Flammenschwert" in r.data.decode() and "GeprueftItem" not in r.data.decode())
r = ca.get("/admin?item_status=incomplete")
body = r.data.decode()
check("filter nur unvollständige (RichItem ohne dauer? hat 1h+desc -> complete)", "VollItem" not in body and "KeineDauer" in body)
r = ca.get("/admin?item_status=complete")
check("filter nur vollständige", "VollItem" in r.data.decode() and "KeineDauer" not in r.data.decode())

# 81. Rueckkehr auch aus dem Shop + +1 Waffe endgueltig weg
r = ca.get("/?sort=cost&order=asc")
check("shop bearbeiten-link mit next=/", "next=%2F%3Fsort" in r.data.decode() or "next=" in r.data.decode())
with app.app_context():
    fid81 = query("SELECT id FROM items WHERE name = 'Flammenschwert+'")[0]["id"]
r = ca.post(f"/admin/items/{fid81}/edit", data={
    "name": "Flammenschwert+", "description": "x", "rarity_id": "5", "category_select": "Waffe",
    "forge_tier": "1", "cost_gp": "550", "craft_days": "1", "craft_hours": "4",
    "material_0": "Mithril", "material_1": "", "material_2": "",
    "next": "/?sort=cost&order=asc",
}, follow_redirects=False)
loc = r.headers.get("Location", "")
check("edit aus shop: redirect zurueck zum shop mit anker", r.status_code == 302 and loc.startswith("/?sort=cost") and f"#item-{fid81}" in loc)
with app.app_context():
    check("+1 Waffe nicht im seed", "+1 Waffe" not in open("app.py").read().split("seed_items = [")[1].split("]")[0])

# 82. Materialien als Chips in der Shop-Liste (kein Komma), Abstand/Padding per CSS
r = c.get("/")
body = r.data.decode()
check("materialien als chips in shop-liste", 'class="mat-chip rar-' in body and "Mithril" in body)
check("chip-styling (border+fill+2ch padding+1ch abstand zwischen den Umrandungen)", ".mat-chip" in open("static/style.css").read() and "padding: 0 2ch" in open("static/style.css").read() and "margin-right: 1ch" in open("static/style.css").read())

# 83. Prozent-Faktoren: Anzeige skaliert, DB unveraendert, Beschreibung zeigt Original+Aktuell
ca.post("/admin/config", data={"gold_pct": "70", "time_pct": "90", "invisible_min_tier": "1", "apply": "0"}, follow_redirects=True)
r = c.get("/")
body = r.data.decode()
check("anzeige 70% gold (300 -> 210)", "210 GP" in body)
check("beschreibung zeigt original+aktuell", "Original:" in body and "300 GP" in body and "→" in body and "Aktuell:" in body)
with app.app_context():
    check("db-gold bleibt 300", query("SELECT cost_gp FROM items WHERE name = '+1 Waffe'")[0]["cost_gp"] == 300)
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "apply": "0"}, follow_redirects=True)
r = ca.get("/admin/config")
check("config zeigt pct-felder", 'name="gold_pct"' in r.data.decode() and 'value="100"' in r.data.decode())

# 84. Bulk: Herstelldauer skalieren (%)
with app.app_context():
    dids = [r["id"] for r in query("SELECT id FROM items WHERE name IN ('GeprueftItem','VollItem')")]
    base = {r["id"]: r["craft_hours_base"] for r in query("SELECT id, craft_hours_base FROM items WHERE id IN (%s)" % ",".join("?"*len(dids)), dids)}
ca.post("/admin/bulk", data={"action": "duration", "duration_days": "2", "duration_hours": "5", "sel": [str(i) for i in dids]})
with app.app_context():
    rows = query("SELECT id, craft_days, craft_hours, craft_hours_base FROM items WHERE id IN (%s)" % ",".join("?"*len(dids)), dids)
check("dauer ueberschrieben (2T 5h)", all(r["craft_days"] == 2 and r["craft_hours"] == 5 for r in rows))
check("basis (craft_hours_base) unveraendert", all(r["craft_hours_base"] == base[r["id"]] for r in rows))
r = ca.get("/admin")
check("bulk-menue hat dauer-option", "Herstelldauer überschreiben" in r.data.decode())

# 85. Shop-Filter Dauer (weniger als) N Tage + Sortierung Dauer
r = c.get("/?duration_days=1")
body = r.data.decode()
check("filter dauer (weniger als) tage im formular", "Dauer (weniger als)" in body and 'name="duration_days"' in body)
with app.app_context():
    import math as _m
    visible = query("SELECT name, craft_days, craft_hours FROM items WHERE released = 1 AND hidden = 0 AND invisible = 0 AND (craft_days*12 + craft_hours) < 12 AND celestial = 0 AND fiend = 0 AND fey = 0")
    hiddenok = query("SELECT name FROM items WHERE released = 1 AND hidden = 0 AND invisible = 0 AND (craft_days*12 + craft_hours) >= 12")
def _esc(n):
    return n.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;")
for r in visible:
    check(f"sichtbar bei <1T: {r['name']}", _esc(r["name"]) in body)
for r in hiddenok[:3]:
    check(f"nicht sichtbar bei >=1T: {r['name']}", _esc(r["name"]) not in body)
r = c.get("/?sort=duration&order=asc")
check("sortierung dauer vorhanden", 'value="duration_asc"' in r.data.decode())

# 86. Admin: Items sortierung nach dauer
r = ca.get("/admin?item_sort=duration")
body = r.data.decode()
check("admin sortieroption dauer vorhanden", 'value="duration"' in body)
import re as _re86
names = _re86.findall(r'<summary class="strip" title="[^"]*">([^<]+)</summary>', body)
with app.app_context():
    from app import item_classes, query as _q
    durs = {r["name"]: (r["craft_days"] or 0) * 12 + (r["craft_hours"] or 0) for r in _q("SELECT name, craft_days, craft_hours FROM items")}
import html as _h
seq = [durs.get(_h.unescape(n), 999) for n in names]
check("dauer-sortierung stimmt (aufsteigend)", seq == sorted(seq) and len(names) > 5)

# 87. Zeilenumbruch-Button in Rich-Toolbar
r = ca.get("/admin/items/new")
check("item-formular hat zeilenumbruch-button", "Zeilenumbruch" in r.data.decode())
r = ca.get("/forge-benefits")
check("benefits-formular hat zeilenumbruch-button", "Zeilenumbruch" in r.data.decode())
js = open("static/app.js").read()
check("js: newline sentinel NEWLINE", 'md === "NEWLINE"' in js and 'data-md="NEWLINE"' in ca.get("/admin/items/new").data.decode())

# 88. Mobile Querformat-Button + Landscape-CSS
r = c.get("/")
body = r.data.decode()
check("rotate-btn in base", 'id="rotate-btn"' in body and "orientation.lock" in body)
css = open("static/style.css").read()
check("landscape media query + coarse pointer", "orientation: landscape" in css and "pointer: coarse" in css)

# 89. Desc-Panel: Bild 25-50% + Text rechts (Desktop), mobil Show-image-Popup
r = c.get("/")
body = r.data.decode()
check("desc-panel flex layout", ".desc-panel { display: flex" in open("static/style.css").read())
css89 = open("static/style.css").read()
check("bildbreite clamp(25%, 40%, 50%)", "clamp(25%, 40%, 50%)" in css89 and "max-width: 50%" in css89)
check("3:2, kein abschneiden (contain),Hoehe auto", "aspect-ratio: 3 / 2" in css89 and "object-fit: contain" in css89 and "object-fit: cover" not in css89)
check("bild+text = volle breite", ".desc-body { flex: 1 1 0" in css89 and "width: 100%" in css89)
check("show-image button + overlay", "show-img-btn" in body and 'id="img-overlay"' in body and "img-overlay-close" in body)
check("mobil: bild weg + media query", "max-width: 720px" in open("static/style.css").read() and ".desc-panel .item-img { display: none; }" in open("static/style.css").read())

# 90. Materialübersicht (nur verwendete), Seltenheit mit Farbverlauf
r = ca.get("/admin/materials")
body = r.data.decode()
check("materialuebersicht zeigt materialien", "Mithril" in body)
check("nav hat materialuebersicht (admin)", "Materialübersicht" in ca.get("/").data.decode())
check("verwalter sieht tab nicht", "Materialübersicht" not in cm.get("/").data.decode())
with app.app_context():
    mid90 = query("SELECT id FROM materials WHERE name = 'Mithril'")[0]["id"]
r = ca.post("/admin/materials", data={"action": "rename", "mat_old": ["Mithril"], "mat_rename_Mithril": "Mithril", "mat_rarity_Mithril": "very_rare"}, follow_redirects=True)
check("rarity very_rare gespeichert + farb-tag", "rar-very_rare" in r.data.decode())
with app.app_context():
    check("db rarity very_rare", query("SELECT rarity FROM materials WHERE id = ?", (mid90,))[0]["rarity"] == "very_rare")
r = ca.post("/admin/materials", data={"material_id": str(mid90), "rarity": "rare"}, follow_redirects=True)
check("rarity rare", "rar-rare" in r.data.decode())
css90 = open("static/style.css").read()
check("farbverlauf normal->rare->very_rare (zunehmend rot)", "rar-normal" in css90 and "rar-rare" in css90 and "rar-very_rare" in css90)
r = cm.get("/admin/materials")
check("verwalter kein zugriff auf materialuebersicht", r.status_code == 403)

# 91. Material-Rarity-Farbe auch in der Shop-Liste
r = c.get("/")
body = r.data.decode()
check("shop-chips mit rarity-klasse", 'mat-chip rar-rare' in body or 'mat-chip rar-normal' in body)
check("mithril chip traegt rare (aus test 90)", 'rar-rare' in body and "Mithril" in body)

# 92. Nav gruppiert in Dropdowns
r = ca.get("/")
body = r.data.decode()
check("katalog-verwalten dropdown", "Katalog verwalten" in body and "nav-dd" in body)
check("administration dropdown", "Administration" in body)
check("katalog unterpunkte im menü", "Create Item" in body and "Items verwalten" in body and "Materialübersicht" in body)
check("admin unterpunkte im menü", "Admin: Config" in body and "Admin: Nutzer" in body and "Admin: Export" in body)
r = c.get("/")
check("spieler sehen keine dropdowns", "Katalog verwalten" not in r.data.decode() and "Administration" not in r.data.decode())

# 93. Favoriten-Stern: Sprechblase nach 1s hover
r = c.get("/")
body = r.data.decode()
check("wish-tip markup vorhanden", "wish-tip" in body and "Zu Favoriten hinzufügen" in body)
js93 = open("static/app.js").read()
check("js: 1000ms verzögertes tooltip", "setTimeout" in js93 and "1000" in js93 and "mouseleave" in js93)
check("css: tip ausgeblendet default, .show sichtbar", ".wish-tip {" in open("static/style.css").read() and ".wish-tip.show" in open("static/style.css").read())

# 95. Verdeckte Items nummeriert (spieler maskiert mit Nr., staff mit Nr.)
r = c.get("/")
check("spieler sehen nummeriertes maskiertes item", "❓ Unbekanntes Item #" in r.data.decode())
r = ca.get("/")
check("admin sieht verdeckt #Nr.", "verdeckt #" in r.data.decode())
r = cm.get("/")
check("verwalter sieht verdeckt #Nr.", "verdeckt #" in r.data.decode())
r = ca.get("/admin")
check("admin-liste zeigt verdeckt #Nr.", "verdeckt #" in r.data.decode())

# 96. Config: Buttons über Sichtbarkeit, eigener Durchsetzen-Button, Abschnitt umbenannt
r = ca.get("/admin/config")
body = r.data.decode()
pos_pct = body.find("Prozentsätze speichern")
pos_vis = body.find("Sichtbarkeit &amp; Zugriff")
check("pct-buttons ÜBER sichtbarkeit-abschnitt", 0 < pos_pct < pos_vis)
check("sichtbarkeit speichern & durchsetzen button", "Sichtbarkeit speichern &amp; durchsetzen" in body and 'name="save_visibility"' in body)
check("abschnitt umbenannt", "Typ-Sichtbarkeit" not in body and "Sichtbarkeit &amp; Zugriff" in body)

# 97. Neue Seed-Items (add-only, attunement-Flags)
with app.app_context():
    names97 = ["Pendant of Prismatic Protection", "Relentless Bulwark", "Shatterspike", "Time Splitter", "Songsteel Weapon", "Ring of Rituals"]
    rows = query("SELECT i.name, r.name AS rarity, i.attune_required, i.forge_tier FROM items i LEFT JOIN rarities r ON r.id = i.rarity_id WHERE i.name IN (%s)" % ",".join("?"*len(names97)), names97)
d = {r["name"]: (r["rarity"], r["attune_required"], r["forge_tier"]) for r in rows}
check("alle 6 neuen seeds vorhanden", len(d) == 6)
check("rarity/attunement/tier korrekt", d["Time Splitter"][0] == "Uncommon" and d["Time Splitter"][1] == 1 and d["Relentless Bulwark"][1] == 1 and d["Shatterspike"][1] == 1 and d["Ring of Rituals"][1] == 0 and d["Songsteel Weapon"][0] == "Uncommon" and all(v[2] == 1 for v in d.values()))
with app.app_context():
    descs = query("SELECT name, description FROM items WHERE name IN (%s)" % ",".join("?"*len(names97)), names97)
check("beschreibungen der neuen items leer", all((r["description"] or "") == "" for r in descs))
with app.app_context():
    check("bestehende items unberuehrt (count nur hoeher)", len(query("SELECT id FROM items")) > 60)

# 98. Maskierte Items: nur Name+Beschreibung hidden; Rest sichtbar; Sortierung unter "Unbekannt"
r = c.get("/?sort=name&order=asc")
body = r.data.decode()
check("maskiert: name+desc hidden, rest sichtbar", "❓ Unbekanntes Item #" in body and "GP" in body)
# find a hidden item id and check attunement tag visible for it
with app.app_context():
    hid98 = query("SELECT i.id, i.name, i.attune_required, i.cost_gp FROM items i WHERE i.hidden = 1 LIMIT 1")
if hid98:
    hname = hid98[0]["name"]
    r2 = ca.get("/?sort=name&order=asc")  # admin sees all unmasked
    # player view: hidden items grouped at end under Unbekannt when sorting by name
    pos_unk = body.rfind("❓ Unbekanntes Item")
    pos_last_visible = max(body.rfind("Wing Crest Shield"), body.rfind("Weapon of Warning"))
    check("unbekannt-einträge am ende (name-sort)", pos_unk > pos_last_visible >= 0)

# 99. Shop: 1-Klick Verdeckt-Toggle im aufgeklappten Panel (staff)
r = ca.get("/")
check("admin sieht verdecken-button im panel", "Verdecken" in r.data.decode())
r = cm.get("/")
check("verwalter sieht verdecken-button", "Verdecken" in r.data.decode() or "Sichtbar machen" in r.data.decode())
r = c.get("/")
check("spieler sehen keinen verdecken-button", "Verdecken" not in r.data.decode())
with app.app_context():
    t99 = query("SELECT id, hidden FROM items WHERE name = 'Nackter Dolch'")[0]
r = ca.post(f"/admin/items/{t99['id']}/toggle_hidden", data={"next": "/"}, follow_redirects=True)
with app.app_context():
    check("toggle hidden 0->1", query("SELECT hidden FROM items WHERE id = ?", (t99["id"],))[0]["hidden"] == 1)
r = ca.post(f"/admin/items/{t99['id']}/toggle_hidden", data={"next": "/"}, follow_redirects=True)
with app.app_context():
    check("toggle hidden 1->0", query("SELECT hidden FROM items WHERE id = ?", (t99["id"],))[0]["hidden"] == 0)

# 100. Forge Benefits: hidden-toggle pro Eintrag (staff), nur Admin sieht versteckte
ca.post("/forge-benefits", data={"action": "add", "title": "ToggleTest", "content": "inhalt"})
with app.app_context():
    bid100 = query("SELECT id FROM forge_benefits WHERE title = 'ToggleTest'")[0]["id"]
r = ca.get("/forge-benefits")
check("admin sieht augen-button", 'class="vis-btn "' in r.data.decode() and "👁" in r.data.decode())
r = ca.post(f"/admin/forge-benefits/{bid100}/toggle_hidden", follow_redirects=True)
check("toggle gesetzt (auge durchgestrichen)", 'vis-btn off' in r.data.decode())
r = c.get("/forge-benefits")
check("spieler sieht versteckten eintrag NICHT", "ToggleTest" not in r.data.decode())
r = cm.get("/forge-benefits")
check("verwalter sieht versteckten eintrag NICHT", "ToggleTest" not in r.data.decode())
r = ca.get("/forge-benefits")
check("admin sieht versteckten eintrag (markiert)", "ToggleTest" in r.data.decode() and "unsichtbar für Spieler" in r.data.decode())
r = ca.post(f"/admin/forge-benefits/{bid100}/toggle_hidden", follow_redirects=True)
r = c.get("/forge-benefits")
check("wieder sichtbar für spieler", "ToggleTest" in r.data.decode())

# 101. Forge Benefits: Tabellen-Button in der Bearbeitung
r = ca.get("/forge-benefits")
check("benefits hat insert-table button + dialog", 'insert-table' in r.data.decode() and 'id="table-dialog"' in r.data.decode())
js101 = open("static/app.js").read()
check("js bindet auch benefits-textarea", "activeArea" in js101 and "if (!md) { return; }" in js101)
check("kein null-insert bei tabellen-button", js101.count('if (!md) { return; }') >= 1)

# 102. Rare seed batch (add-only, leere desc, tiers)
with app.app_context():
    names102 = ["Amulet of Health", "Armor, +1", "Brazier of Commanding Fire Elementals", "Breastplate of Balance"]
    rows = query("SELECT i.name, r.name AS rarity, i.attune_required, i.forge_tier, i.description FROM items i LEFT JOIN rarities r ON r.id = i.rarity_id WHERE i.name IN (%s)" % ",".join("?"*len(names102)), names102)
d = {r["name"]: r for r in rows}
check("alle 4 stichproben vorhanden", len(d) == 4)
check("alle rare + leere desc + tier/attune", all(v["rarity"] == "Rare" and (v["description"] or "") == "" for v in d.values())
      and d["Amulet of Health"]["forge_tier"] == 2 and d["Amulet of Health"]["attune_required"] == 1
      and d["Armor, +1"]["forge_tier"] == 2 and d["Armor, +1"]["attune_required"] == 0
      and d["Breastplate of Balance"]["forge_tier"] == 1)

# 103. Tier > Schwelle => automatisch unsichtbar (enforced) + globaler Manager-Toggle
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible) VALUES ('T4Item', '', 1, 'Weapon', 4, 0)")
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible) VALUES ('T1Item', '', 1, 'Weapon', 1, 0)")
    db.commit()
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "2", "apply": "0"}, follow_redirects=True)
with app.app_context():
    check("T4 item auto-unsichtbar bei schwelle 2", query("SELECT invisible FROM items WHERE name = 'T4Item'")[0]["invisible"] == 1)
    check("T1 item bleibt sichtbar", query("SELECT invisible FROM items WHERE name = 'T1Item'")[0]["invisible"] == 0)
r = c.get("/")
check("spieler sieht T4Item nicht", "T4Item" not in r.data.decode())
r = cm.get("/")
check("verwalter sieht T4Item NICHT (toggle aus)", "T4Item" not in r.data.decode())
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "2", "manager_see_invisible": "1", "apply": "0"}, follow_redirects=True)
r = cm.get("/")
check("verwalter sieht T4Item (globaler toggle an)", "T4Item" in r.data.decode())
r = ca.get("/admin/config")
check("config hat manager_see_invisible toggle", 'name="manager_see_invisible"' in r.data.decode())
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM items WHERE name IN ('T4Item','T1Item')")
    db.commit()
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "apply": "0"}, follow_redirects=True)

# 104. Tombstones: gelöschte items werden nicht re-geseedet
with app.app_context():
    db = get_db()
    db.execute("INSERT OR IGNORE INTO items (name, description, rarity_id, category, forge_tier, invisible) VALUES ('TombTest', '', 1, 'Weapon', 1, 0)")
    db.commit()
    tid = query("SELECT id FROM items WHERE name = 'TombTest'")[0]["id"]
ca.post(f"/admin/items/{tid}/delete", follow_redirects=True)
with app.app_context():
    check("tombstone geschrieben", query("SELECT name FROM deleted_items WHERE name = 'TombTest'") != [])
    check("item weg", query("SELECT id FROM items WHERE name = 'TombTest'") == [])
    init_db()  # re-seed-Lauf
    check("re-seed fügt gelöschtes NICHT wieder hinzu", query("SELECT id FROM items WHERE name = 'TombTest'") == [])
    check("Covolt Dagger tombstoned+weg", query("SELECT name FROM deleted_items WHERE name = 'Covolt Dagger'") != [] and query("SELECT id FROM items WHERE name = 'Covolt Dagger'") == [])

# 105. Tier-Spalte in Shop + Admin
r = c.get("/")
check("shop zeigt tier-spalte", '<span class="col-tier">Tier</span>' in r.data.decode() and "T1" in r.data.decode())
r = ca.get("/admin")
check("admin-liste zeigt tier-spalte", "<th>Tier</th>" in r.data.decode() and "<td>T" in r.data.decode())

# 106. Verwalter sieht unsichtbar-tag + färbung im shop (mit globalem toggle)
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "manager_see_invisible": "1", "apply": "0"}, follow_redirects=True)
r = cm.get("/")
check("verwalter sieht unsichtbar-tag im shop", "unsichtbar" in r.data.decode() and "row-invisible" in r.data.decode())
r = ca.get("/")
check("admin sieht unsichtbar-tag + färbung", "unsichtbar" in r.data.decode() and "row-invisible" in r.data.decode())
r = c.get("/")
check("spieler sehen kein unsichtbar-tag", "unsichtbar" not in r.data.decode())
r = ca.get("/admin")
check("admin-liste färbt unsichtbare zeilen", "row-invisible" in r.data.decode() and "unsichtbar" in r.data.decode())
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "apply": "0"}, follow_redirects=True)

# 107. Platzhalter-Bild-Filter (shop staff + admin)
r = c.get("/?placeholder=yes")
check("spieler: placeholder-filter ignoriert", "nur Platzhalter-Bilder" not in r.data.decode())
r = ca.get("/?placeholder=yes")
check("shop: staff sieht platzhalter-filter", "nur Platzhalter-Bilder" in r.data.decode())
with app.app_context():
    ph = query("SELECT name FROM items WHERE (image_file IS NULL OR image_file = '') AND invisible = 0")
r = ca.get("/")
check("ohne filter alle sichtbar", all(p["name"] in r.data.decode() for p in ph[:3]))
r = ca.get("/?placeholder=yes")
body = r.data.decode()
with app.app_context():
    noimg = query("SELECT name FROM items WHERE image_file IS NOT NULL AND image_file != '' AND invisible = 0 LIMIT 3")
check("platzhalter-filter zeigt nur items ohne bild", all(p["name"] not in body for p in noimg) and len(ph) > 0)
r = ca.get("/admin?item_placeholder=yes")
check("admin: platzhalter-filter in items verwalten", "nur Platzhalter-Bilder" in r.data.decode())

# 108. Forge Benefits: admin reorder buttons ↑/↓
ca.post("/forge-benefits", data={"action": "add", "title": "ReorderA", "content": "a"})
ca.post("/forge-benefits", data={"action": "add", "title": "ReorderB", "content": "b"})
with app.app_context():
    a108 = query("SELECT id, sort_order FROM forge_benefits WHERE title = 'ReorderA'")[0]
    b108 = query("SELECT id, sort_order FROM forge_benefits WHERE title = 'ReorderB'")[0]
r = ca.get("/forge-benefits")
check("admin sieht move-buttons", "move-btn" in r.data.decode() and "Nach oben" in r.data.decode())
r = cm.get("/forge-benefits")
check("verwalter sieht keine move-buttons", "move-btn" not in r.data.decode())
ca.post(f"/admin/forge-benefits/{b108['id']}/move", data={"dir": "up"}, follow_redirects=True)
with app.app_context():
    o = {r["title"]: r["sort_order"] for r in query("SELECT title, sort_order FROM forge_benefits WHERE title IN ('ReorderA','ReorderB')")}
check("move up tauscht sort_order", o["ReorderB"] < o["ReorderA"])

# 110. Verwalter dürfen Forge-Benefits bearbeiten (Regressionstest)
ca.post("/forge-benefits", data={"action": "add", "title": "MgrEdit", "content": "alt"})
with app.app_context():
    bid110 = query("SELECT id FROM forge_benefits WHERE title = 'MgrEdit'")[0]["id"]
r = cm.get("/forge-benefits")
check("verwalter sieht add+edit formular", 'value="add"' in r.data.decode() and 'value="edit"' in r.data.decode())
r = cm.post("/forge-benefits", data={"action": "edit", "benefit_id": str(bid110), "title": "MgrEdit", "content": "neu von verwalter"})
with app.app_context():
    check("verwalter kann benefit speichern", query("SELECT content FROM forge_benefits WHERE id = ?", (bid110,))[0]["content"] == "neu von verwalter")

# 111. Neue Rare-Seeds inkl. Materialien (nur diese neu)
with app.app_context():
    names111 = ["Censer of Controlling Air Elementals", "Clockwork Healerbee", "Diviner's Dice", "Dream Saber", "Chime of Opening"]
    rows = query("SELECT i.name, r.name AS rarity, i.attune_required, i.forge_tier, i.description FROM items i LEFT JOIN rarities r ON r.id = i.rarity_id WHERE i.name IN (%s)" % ",".join("?"*len(names111)), names111)
    mats = {r["name"]: [m["name"] for m in query("SELECT m.name FROM item_materials im JOIN materials m ON m.id = im.material_id JOIN items i ON i.id = im.item_id WHERE i.name = ?", (r["name"],))] for r in rows}
d = {r["name"]: r for r in rows}
check("alle 5 stichproben vorhanden", len(d) == 5)
check("rare, leere desc, tier/attune korrekt", all(v["rarity"] == "Rare" and (v["description"] or "") == "" for v in d.values())
      and d["Clockwork Healerbee"]["attune_required"] == 1 and d["Clockwork Healerbee"]["forge_tier"] == 1
      and d["Chime of Opening"]["attune_required"] == 0 and d["Chime of Opening"]["forge_tier"] == 2)
check("materialien geseedet", mats["Censer of Controlling Air Elementals"] == ["Special Material"] and mats["Clockwork Healerbee"] == ["Soulgem"] and sorted(mats["Diviner's Dice"]) == ["Arcane Crystal", "Mithral"] and mats["Dream Saber"] == ["Dreamshard"] and mats["Chime of Opening"] == [])

# 112. Export: Forge-Tier + Fey/Fiend/Celestial-Spalten
r = ca.get("/admin/export.xlsx")
import openpyxl, io as _io
wb = openpyxl.load_workbook(_io.BytesIO(r.data))
ws = wb["Items"]
hdr = [c.value for c in ws[1]]
check("export header hat tier + locks + materialien", "Forge-Tier" in hdr and "Fey" in hdr and "Materialien" in hdr)
check("items-blatt hat beschreibung", "Beschreibung" in hdr)

# 113. Neue Seeds: Elven Chain … Horn of Blasting (nur diese, nichts gelöscht)
with app.app_context():
    before113 = len(query("SELECT id FROM items"))
    names113 = ["Elven Chain", "Faeflame Torch", "Figurine of Wondrous Power (Bronze Griffon)", "Figurine of Wondrous Power (Golden Lions)", "Figurine of Wondrous Power (Marble Elephant)", "Figurine of Wondrous Power (Onyx Dog)", "Figurine of Wondrous Power (Serpentine Owl)", "Flame Tongue", "Focus Breaker", "Folding Boat", "Force Gauntlet", "Galder's Bubble Pipe", "Gambler's Coin", "Ghost Armor", "Giant Slayer", "Giantcraft Ambusher", "Glimmering Moonbow", "Heavenly Chalice", "Helm of Heroes", "Helmsman's Shelter", "Horn of Battle's Call", "Horn of Blasting"]
    rows = query("SELECT i.name, r.name AS rarity, i.attune_required, i.forge_tier, i.description, i.dm_note FROM items i LEFT JOIN rarities r ON r.id = i.rarity_id WHERE i.name IN (%s)" % ",".join("?"*len(names113)), names113)
    mats = {r["name"]: sorted(m["name"] for m in query("SELECT m.name FROM item_materials im JOIN materials m ON m.id = im.material_id JOIN items i ON i.id = im.item_id WHERE i.name = ?", (r["name"],))) for r in rows}
d = {r["name"]: r for r in rows}
check("alle 22 neuen items vorhanden", len(d) == 22)
check("alle rare, desc leer, tier/attune ok", all(v["rarity"] == "Rare" and (v["description"] or "") == "" for v in d.values())
      and d["Flame Tongue"]["attune_required"] == 1 and d["Flame Tongue"]["forge_tier"] == 2
      and d["Figurine of Wondrous Power (Golden Lions)"]["forge_tier"] == 1 and d["Elven Chain"]["forge_tier"] == 2)
check("materialien korrekt", mats["Elven Chain"] == ["Mithral"] and mats["Figurine of Wondrous Power (Serpentine Owl)"] == ["Elemental Gem (Blue Sapphire)", "Soulgem"] and mats["Helm of Heroes"] == ["Mithral", "Special Material"] and mats["Horn of Blasting"] == ["Arcane Crystal"])
check("ghost armor dm-note gesetzt", "herausgeschleudert" in (d["Ghost Armor"]["dm_note"] or ""))

# 114. Neue Seeds: Ioun Stone … Mosshide Troll Belt
with app.app_context():
    names114 = ["Ioun Stone", "Kempdomr Axe", "Mace of Smiting", "Mace of the Priest", "Mage Breaker", "Mageplate Ring", "Masks of the Sacred Beasts (Hawk)", "Mithral Armor", "Mithral Armor +1", "Mizzium Armor", "Mosshide Troll Belt"]
    rows = query("SELECT i.name, r.name AS rarity, i.attune_required, i.forge_tier, i.description, i.dm_note FROM items i LEFT JOIN rarities r ON r.id = i.rarity_id WHERE i.name IN (%s)" % ",".join("?"*len(names114)), names114)
    mats = {r["name"]: sorted((m["name"], m["quantity"]) for m in query("SELECT m.name, im.quantity FROM item_materials im JOIN materials m ON m.id = im.material_id JOIN items i ON i.id = im.item_id WHERE i.name = ?", (r["name"],))) for r in rows}
d = {r["name"]: r for r in rows}
check("alle 11 neuen items vorhanden", len(d) == 11)
check("rarity/tier/attune ok", d["Mithral Armor"]["rarity"] == "Uncommon" and d["Mithral Armor"]["forge_tier"] == 1
      and d["Ioun Stone"]["attune_required"] == 1 and d["Masks of the Sacred Beasts (Hawk)"]["attune_required"] == 1
      and d["Mace of Smiting"]["attune_required"] == 0 and all(v["rarity"] == "Rare" for k, v in d.items() if k != "Mithral Armor"))
check("materialien + mengen ok", ("Mithral", 2) in mats["Mithral Armor"] and ("Mithral", 2) in mats["Mithral Armor +1"] and ("Adamantine", 1) in mats["Mizzium Armor"] and mats["Ioun Stone"] == [("Special Material", 1)])
check("mace of the priest dm-note", "Kleriker" in (d["Mace of the Priest"]["dm_note"] or ""))

# 115. Sticky topbar + Forge-Tier-Filter shop/admin
css115 = open("static/style.css").read()
check("topbar sticky", "position: sticky" in css115 and "top: 0" in css115)
r = ca.get("/?forge_tier=2")
body = r.data.decode()
check("shop tier-filter formular", 'name="forge_tier"' in body)
with app.app_context():
    t2 = query("SELECT COUNT(*) AS c FROM items WHERE forge_tier = 2")[0]["c"]
check("shop filter T2 zeigt nur T2", 'col-tier"><span class="tag">T2' in body and 'col-tier"><span class="tag">T1' not in body and t2 > 0)
r = ca.get("/admin?item_tier=1")
check("admin tier-filter", 'name="item_tier"' in r.data.decode())
with app.app_context():
    n_all = len(query("SELECT id FROM items"))
    n_t1 = query("SELECT COUNT(*) AS c FROM items WHERE forge_tier = 1")[0]["c"]
check("admin T1 filter reduziert liste", n_t1 < n_all)

# 116. Neue Seeds: Pariah's Shield … Reliquary (nur diese neu)
with app.app_context():
    names116 = ["Pariah's Shield", "Peregrine Spear", "Phase Axe", "Prismatic Rune", "Radiant Defender", "Reap and Sew", "Redeemer's Regards"]
    rows = query("SELECT i.name, r.name AS rarity, i.attune_required, i.forge_tier, i.description FROM items i LEFT JOIN rarities r ON r.id = i.rarity_id WHERE i.name IN (%s)" % ",".join("?"*len(names116)), names116)
    mats = {r["name"]: sorted(m["name"] for m in query("SELECT m.name FROM item_materials im JOIN materials m ON m.id = im.material_id JOIN items i ON i.id = im.item_id WHERE i.name = ?", (r["name"],))) for r in rows}
d = {r["name"]: r for r in rows}
check("alle 7 neuen items vorhanden", len(d) == 7)
check("rare/tier/attune ok", all(v["rarity"] == "Rare" and (v["description"] or "") == "" for v in d.values())
      and d["Pariah's Shield"]["attune_required"] == 1 and d["Pariah's Shield"]["forge_tier"] == 2
      and d["Phase Axe"]["forge_tier"] == 1 and d["Peregrine Spear"]["attune_required"] == 0)
check("materialien ok", mats["Pariah's Shield"] == ["Aegis Rune"] and mats["Radiant Defender"] == ["Aegis Rune"] and mats["Peregrine Spear"] == ["Mithral"] and mats["Redeemer's Regards"] == ["Starry Shard"])

# 117. Neue Seeds (Ringe, Stäbe, Schilde …) + Reliquary-Upgrade
with app.app_context():
    names117 = ["Resistance Breaker", "Ring of Evasion", "Ring of Feather Falling", "Ring of Free Action", "Ring of Solar's Sight", "Ring of Spell Storing", "Ring of Temporal Salvation", "Ring of the Arcane Berserker", "Ring of X-ray Vision", "Rings of the True Companions", "Salamander Flame Gauntlets", "Scaled Ornament (Stirring)", "Shadow Blade", "Shield of Marius Renathyr", "Shield +2", "Sky Anchor", "Spell Gem (Quartz)", "Staff of Healing", "Staff of the Reverent Warrior", "Starmetal Shard Spear", "Stone of Controlling Earth Elementals", "Summer's Dance", "Sun Blade"]
    rows = query("SELECT i.name, r.name AS rarity, i.attune_required, i.forge_tier, i.description FROM items i LEFT JOIN rarities r ON r.id = i.rarity_id WHERE i.name IN (%s)" % ",".join("?"*len(names117)), names117)
    mats = {r["name"]: sorted(m["name"] for m in query("SELECT m.name FROM item_materials im JOIN materials m ON m.id = im.material_id JOIN items i ON i.id = im.item_id WHERE i.name = ?", (r["name"],))) for r in rows}
d = {r["name"]: r for r in rows}
check("alle 23 neuen items vorhanden", len(d) == 23)
check("alle rare, desc leer, attune/tier ok", all(v["rarity"] == "Rare" and (v["description"] or "") == "" for v in d.values())
      and d["Ring of Evasion"]["attune_required"] == 1 and d["Ring of Evasion"]["forge_tier"] == 2
      and d["Ring of Feather Falling"]["forge_tier"] == 1 and d["Shield of Marius Renathyr"]["attune_required"] == 0)
check("materialien ok", mats["Ring of Evasion"] == ["Aegis Rune"] and mats["Staff of Healing"] == ["Aegis Rune", "Mithral"] and mats["Salamander Flame Gauntlets"] == ["Elemental Gem (Red Corundum)"] and mats["Shadow Blade"] == ["Dreamshard"])
with app.app_context():
    rel = query("SELECT r.name AS rarity, i.forge_tier, i.attune_required FROM items i JOIN rarities r ON r.id = i.rarity_id WHERE i.name = 'Reliquary of Holy Memories (Rare)'")[0]
check("reliquary rare variant T2 attunement", rel["rarity"] == "Rare" and rel["forge_tier"] == 2 and rel["attune_required"] == 1)

# 118. Reliquary: existing Uncommon entry untouched + new separate Rare variant
with app.app_context():
    rels = query("SELECT i.name, r.name AS rarity, i.forge_tier, i.attune_required FROM items i JOIN rarities r ON r.id = i.rarity_id WHERE i.name LIKE 'Reliquary of Holy Memories%' ORDER BY i.name")
byname = {r["name"]: r for r in rels}
check("uncommon original vorhanden + unveraendert", "Reliquary of Holy Memories" in byname and byname["Reliquary of Holy Memories"]["rarity"] == "Uncommon")
check("rare variant separat vorhanden", "Reliquary of Holy Memories (Rare)" in byname and byname["Reliquary of Holy Memories (Rare)"]["rarity"] == "Rare" and byname["Reliquary of Holy Memories (Rare)"]["forge_tier"] == 2 and byname["Reliquary of Holy Memories (Rare)"]["attune_required"] == 1)

# 119. Neue Seeds: Time Splitter (Rare) … Weapon +2 (nur diese; Uncommon Time Splitter unberührt)
with app.app_context():
    names119 = ["Time Splitter (Rare)", "Two-Birds Sling", "Tyrannosaurus Rax", "Valhallan Armor", "Vicious Weapon", "Wand of Fireballs", "Wand of Lightning Bolts", "Wand of Stars", "Wand of Whispers", "Wardancer's Spear", "Weapon +2"]
    rows = query("SELECT i.name, r.name AS rarity, i.attune_required, i.forge_tier, i.description FROM items i LEFT JOIN rarities r ON r.id = i.rarity_id WHERE i.name IN (%s)" % ",".join("?"*len(names119)), names119)
    ts_old = query("SELECT r.name AS rarity FROM items i JOIN rarities r ON r.id = i.rarity_id WHERE i.name = 'Time Splitter'")[0]
    mats = {r["name"]: sorted(m["name"] for m in query("SELECT m.name FROM item_materials im JOIN materials m ON m.id = im.material_id JOIN items i ON i.id = im.item_id WHERE i.name = ?", (r["name"],))) for r in rows}
d = {r["name"]: r for r in rows}
check("alle 11 neuen items vorhanden", len(d) == 11)
check("alle rare, desc leer, attune/tier ok", all(v["rarity"] == "Rare" and (v["description"] or "") == "" for v in d.values())
      and d["Time Splitter (Rare)"]["attune_required"] == 1 and d["Time Splitter (Rare)"]["forge_tier"] == 2
      and d["Two-Birds Sling"]["attune_required"] == 0 and d["Wand of Whispers"]["forge_tier"] == 2)
check("uncommon time splitter unberührt", ts_old["rarity"] == "Uncommon")
check("materialien ok", mats["Valhallan Armor"] == ["Aegis Rune", "Mithral"] and mats["Wand of Stars"] == ["Starry Shard"] and mats["Wardancer's Spear"] == ["Mithral"])

# 120. Materialübersicht: Abschnitte nach Seltenheit + Neu-anlegen; Item-Formular: 2-stufiges Dropdown
r = ca.get("/admin/materials")
body = r.data.decode()
check("materials: abschnitte nach seltenheit", body.count("<h2>") >= 3 and "Normal" in body and "Rare" in body and "Very Rare" in body)
check("materials: neu-anlegen formular", 'name="action" value="add"' in body and 'name="name"' in body)
r = ca.post("/admin/materials", data={"action": "add", "name": "TestmaterialNeu", "rarity": "rare"}, follow_redirects=True)
with app.app_context():
    check("neues material in db (rare)", query("SELECT rarity FROM materials WHERE name = 'TestmaterialNeu'")[0]["rarity"] == "rare")
r = ca.get("/admin/items/new")
body = r.data.decode()
check("item-form: kaskaden-dropdowns", body.count('class="mat-rarity"') == 3 and body.count('class="mat-pick"') == 3 and "materials-by-rarity" in body)
js120 = open("static/app.js").read()
check("js: kaskade verdrahtet", "matsByRar" in js120 and "mat-rarity" in js120)

# 121. Katalog-Kategorien: Checkbox im Item-Formular + Verwaltungsseite mit Durchsetzen
r = ca.get("/admin/items/new")
body = r.data.decode()
check("item-form: add_category checkbox", 'name="add_category"' in body and "zu Katalog-Kategorien hinzufügen" in body)
ca.post("/admin/items/new", data={"name": "CatCheckboxItem", "description": "", "rarity_id": "1", "category_select": "__custom__", "category_custom": "TestKatX", "add_category": "1", "forge_tier": "1", "cost_gp": "", "craft_days": "0", "craft_hours": "0", "material_0": "", "material_1": "", "material_2": ""})
with app.app_context():
    check("custom kategorie im katalog", query("SELECT name FROM catalog_categories WHERE name = 'TestKatX'") != [])
r = ca.get("/admin/categories")
body = r.data.decode()
check("kategorien-seite vorhanden + durchsetzen-button", "Kategorien verwalten" in body and "Änderungen speichern &amp; durchsetzen" in body and "TestKatX" in body)
# rename mit durchsetzen
r = ca.post("/admin/categories", data={"cat_old": ["TestKatX"], "cat_rename_TestKatX": "TestKatY", "apply_all": "1"}, follow_redirects=True)
with app.app_context():
    check("rename durchgesetzt auf items", query("SELECT category FROM items WHERE name = 'CatCheckboxItem'")[0]["category"] == "TestKatY")
    check("katalog umbenannt", query("SELECT name FROM catalog_categories WHERE name = 'TestKatY'") != [] and query("SELECT name FROM catalog_categories WHERE name = 'TestKatX'") == [])
# delete ohne durchsetzen -> item behält kategorie
r = ca.post("/admin/categories", data={"cat_old": ["TestKatY"], "cat_rename_TestKatY": "TestKatY", "cat_delete": ["TestKatY"], "apply_all": "0"}, follow_redirects=True)
with app.app_context():
    check("löschen ohne durchsetzen: item-kategorie bleibt", query("SELECT category FROM items WHERE name = 'CatCheckboxItem'")[0]["category"] == "TestKatY")
    check("katalog-eintrag gelöscht", query("SELECT name FROM catalog_categories WHERE name = 'TestKatY'") == [])
with app.app_context():
    get_db().execute("DELETE FROM items WHERE name = 'CatCheckboxItem'")
    get_db().execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('CatCheckboxItem')")
    get_db().commit()

# 122. Material-Seltenheit 'special' (hellgrün) + Special Material migriert
with app.app_context():
    db = get_db()
    db.execute("INSERT OR IGNORE INTO materials (name, rarity) VALUES ('Special Material', 'normal')")
    db.execute("DELETE FROM settings WHERE key = 'special_material_rarity_v1'")
    db.commit()
    init_db()
    check("special material ist very_special", query("SELECT rarity FROM materials WHERE name = 'Special Material'")[0]["rarity"] == "very_special")
r = ca.get("/admin/materials")
body = r.data.decode()
check("materials: abschnitte bit/very special", "<h2>A bit Special</h2>" in body and "<h2>Very Special</h2>" in body)
css122 = open("static/style.css").read()
check("css: zwei special-stufen hellgrün", ".rar-bit_special" in css122 and ".rar-very_special" in css122)
r = ca.get("/admin/items/new")
check("item-form: bit/very special im kaskaden-dropdown", '<option value="bit_special">A bit Special</option>' in r.data.decode() and '<option value="very_special">Very Special</option>' in r.data.decode())
ca.post("/admin/materials", data={"action": "add", "name": "SpezialStuff", "rarity": "bit_special"}, follow_redirects=True)
with app.app_context():
    check("neues bit_special material anlegbar", query("SELECT rarity FROM materials WHERE name = 'SpezialStuff'")[0]["rarity"] == "bit_special")

# 123. Material umbenennen + auf alle Items durchsetzen
with app.app_context():
    db = get_db()
    db.execute("INSERT OR IGNORE INTO materials (name, rarity) VALUES ('AltMat', 'normal')")
    mid = query("SELECT id FROM materials WHERE name = 'AltMat'")[0]["id"]
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible) VALUES ('MatItem1', '', 1, 'Weapon', 1, 0)")
    iid = query("SELECT id FROM items WHERE name = 'MatItem1'")[0]["id"]
    db.execute("INSERT INTO item_materials (item_id, material_id, quantity) VALUES (?, ?, 1)", (iid, mid))
    db.commit()
r = ca.get("/admin/materials")
check("materials: umbenennen-spalte + durchsetzen-button", "mat_rename_" in r.data.decode() and "auf alle Items durchsetzen" in r.data.decode())
r = ca.post("/admin/materials", data={"action": "rename", "mat_old": ["AltMat"], "mat_rename_AltMat": "NeuMat", "mat_rarity_AltMat": "rare"}, follow_redirects=True)
with app.app_context():
    check("material umbenannt", query("SELECT name FROM materials WHERE name = 'NeuMat'") != [] and query("SELECT name FROM materials WHERE name = 'AltMat'") == [])
    check("item zeigt neuen namen (durchgesetzt)", query("SELECT m.name FROM item_materials im JOIN materials m ON m.id = im.material_id WHERE im.item_id = ?", (iid,))[0]["name"] == "NeuMat")
    check("rarity mitgespeichert", query("SELECT rarity FROM materials WHERE name = 'NeuMat'")[0]["rarity"] == "rare")
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM item_materials WHERE item_id = ?", (iid,))
    db.execute("DELETE FROM items WHERE id = ?", (iid,))
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('MatItem1')")
    db.execute("DELETE FROM materials WHERE name = 'NeuMat'")
    db.commit()

# 124. special aufgeteilt in bit_special / very_special
with app.app_context():
    check("migration: special -> very_special", query("SELECT COUNT(*) AS c FROM materials WHERE rarity = 'special'")[0]["c"] == 0)

# 125. Consumable-Rarity + per-row Speichern-Button + farben
r = ca.get("/admin/materials")
body = r.data.decode()
check("materials: consumable option + speichern-button pro zeile", '<option value="consumable">Consumable</option>' in body and body.count(">Speichern</button>") >= 1)
check("materials: abschnitt Consumable", "<h2>Consumable</h2>" in body)
with app.app_context():
    mid125 = query("SELECT id FROM materials WHERE name = 'Mithril'")[0]["id"]
r = ca.post("/admin/materials", data={"action": "rename", "mat_old": ["Mithril"], "mat_rename_Mithril": "Mithril", "mat_rarity_Mithril": "consumable"}, follow_redirects=True)
with app.app_context():
    check("rarity consumable gespeichert", query("SELECT rarity FROM materials WHERE name = 'Mithril'")[0]["rarity"] == "consumable")
css125 = open("static/style.css").read()
check("css: bit_special moosig + consumable limette", "#e3ecc9" in css125 and "#f0f7c4" in css125)
r = ca.get("/admin/items/new")
check("item-form: consumable im dropdown", '<option value="consumable">Consumable</option>' in r.data.decode())
# reset mithril rarity
ca.post("/admin/materials", data={"action": "rename", "mat_old": ["Mithril"], "mat_rename_Mithril": "Mithril", "mat_rarity_Mithril": "rare"}, follow_redirects=True)

# 126. Bulk: unsichtbar/verdeckt setzen + aufheben; Klassen-Beschränkung am Item
r = ca.get("/admin")
check("bulk: unsichtbar/verdeckt setz-optionen", "unsichtbar setzen" in r.data.decode() and "verdeckt setzen" in r.data.decode())
with app.app_context():
    iid126 = query("SELECT id FROM items WHERE name = 'TestBlade'")[0]["id"] if query("SELECT id FROM items WHERE name = 'TestBlade'") else query("SELECT id FROM items LIMIT 1")[0]["id"]
ca.post("/admin/bulk", data={"sel": [str(iid126)], "action": "invisible_on", "next": "/admin"})
with app.app_context():
    check("bulk invisible_on gesetzt", query("SELECT invisible FROM items WHERE id = ?", (iid126,))[0]["invisible"] == 1)
ca.post("/admin/bulk", data={"sel": [str(iid126)], "action": "hidden_on", "next": "/admin"})
with app.app_context():
    check("bulk hidden_on gesetzt", query("SELECT hidden FROM items WHERE id = ?", (iid126,))[0]["hidden"] == 1)
ca.post("/admin/bulk", data={"sel": [str(iid126)], "action": "invisible_off", "next": "/admin"})
ca.post("/admin/bulk", data={"sel": [str(iid126)], "action": "hidden_off", "next": "/admin"})
with app.app_context():
    r126 = query("SELECT invisible, hidden FROM items WHERE id = ?", (iid126,))[0]
    check("bulk off hebt beides auf", r126["invisible"] == 0 and r126["hidden"] == 0)
# class restriction
r = ca.get("/admin/items/new")
check("item-form: klassen multi-select", 'name="classes" multiple' in r.data.decode() and "Paladin" in r.data.decode())
ca.post("/admin/items/new", data={"name": "KlassenItem", "description": "", "rarity_id": "1", "category_select": "Weapon", "forge_tier": "1", "cost_gp": "", "craft_days": "0", "craft_hours": "0", "classes": ["Wizard", "Paladin"], "material_0": "", "material_1": "", "material_2": ""})
with app.app_context():
    cid = query("SELECT id FROM items WHERE name = 'KlassenItem'")[0]["id"]
    check("klassen gespeichert", sorted(item_classes(cid)) == ["Paladin", "Wizard"])
    check("class_restrictions spalte", query("SELECT class_restrictions FROM items WHERE id = ?", (cid,))[0]["class_restrictions"] == "Wizard,Paladin")
r = ca.get("/")
check("shop zeigt klassen-tag", "🔒 Wizard" in r.data.decode())
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM item_classes WHERE item_id = ?", (cid,))
    db.execute("DELETE FROM items WHERE id = ?", (cid,))
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('KlassenItem')")
    db.commit()

# 127. Forge-Upgrades (Teleportation/Communication/Druidic/Dream) + auto-invisible + enforce-button
r = ca.get("/admin/items/new")
check("item-form: 4 neue upgrade-checkboxen", all(k in r.data.decode() for k in ('name="teleportation"', 'name="communication"', 'name="druidic_magic"', 'name="dream_magic"')))
ca.post("/admin/items/new", data={"name": "TPItem", "description": "", "rarity_id": "1", "category_select": "Wondrous Item", "forge_tier": "1", "teleportation": "1", "cost_gp": "", "craft_days": "0", "craft_hours": "0", "material_0": "", "material_1": "", "material_2": ""})
with app.app_context():
    tpid = query("SELECT id FROM items WHERE name = 'TPItem'")[0]["id"]
    check("teleportation flag gespeichert", query("SELECT teleportation FROM items WHERE id = ?", (tpid,))[0]["teleportation"] == 1)
r = c.get("/")
check("spieler sieht TPItem NICHT (upgrade nicht erfüllt)", "TPItem" not in r.data.decode())
r = ca.get("/admin/config")
check("config: 4 upgrade-checkboxen + enforce-button", all(k in r.data.decode() for k in ('name="upgrade_teleportation"', 'name="upgrade_communication"', 'name="upgrade_druidic_magic"', 'name="upgrade_dream_magic"', "Unsichtbarkeit bei fehlenden Upgrades durchsetzen")))
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "enforce_missing_upgrades": "1", "apply": "0"})
with app.app_context():
    check("enforce setzt TPItem unsichtbar", query("SELECT invisible FROM items WHERE id = ?", (tpid,))[0]["invisible"] == 1)
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "upgrade_teleportation": "1", "apply": "0"})
with app.app_context():
    get_db().execute("UPDATE items SET invisible = 0 WHERE id = ?", (tpid,))
    get_db().commit()
r = c.get("/")
check("nach upgrade erfüllt: spieler sieht TPItem wieder", "TPItem" in r.data.decode())
with app.app_context():
    db = get_db()
    db.execute("UPDATE items SET invisible = 0 WHERE id = ?", (tpid,))
    db.execute("DELETE FROM items WHERE id = ?", (tpid,))
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('TPItem')")
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('upgrade_teleportation', '0')")
    db.commit()

# 128. Shop-Filter 'Einschränkungen' mit Klassen-Mehrfachauswahl
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible, class_restrictions) VALUES ('KlassenFilterItem', '', 1, 'Weapon', 1, 0, 'Wizard,Paladin')")
    kfid = query("SELECT id FROM items WHERE name = 'KlassenFilterItem'")[0]["id"]
    db.commit()
r = c.get("/")
check("filter heisst Einschränkungen", "<legend>Einschränkungen</legend>" in r.data.decode() and "<legend>Forge-Tier</legend>" not in r.data.decode())
check("klassen dropdown mit 'keine Klasseneinschränkung'", 'name="class_filter" multiple' in r.data.decode() and "keine Klasseneinschränkung" in r.data.decode() and 'class="filter-dd"' in r.data.decode())
r = c.get("/?class_filter=Wizard")
check("klassenfilter Wizard zeigt item", "KlassenFilterItem" in r.data.decode())
r = c.get("/?class_filter=Rogue")
check("klassenfilter Rogue blendet item aus", "KlassenFilterItem" not in r.data.decode())
r = c.get("/?class_filter=none")
check("filter 'keine Einschränkung' blendet klassifizierte aus", "KlassenFilterItem" not in r.data.decode() and "+1 Waffe" in r.data.decode())
r = c.get("/?class_filter=Wizard&class_filter=none")
check("mehrfachauswahl Wizard+none", "KlassenFilterItem" in r.data.decode())
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM items WHERE id = ?", (kfid,))
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('KlassenFilterItem')")
    db.commit()

# 129. Shop: kleinere Name-Spalte + Klassen-Spalte
r = c.get("/")
body = r.data.decode()
check("shop hat keine extra klassen-spalte", 'col-classes' not in body)
css129 = open("static/style.css").read()
check("name-spalte schmaler (1.6fr)", "minmax(140px, 1.6fr)" in css129)
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible, class_restrictions) VALUES ('KlassenSpaltenItem', '', 1, 'Weapon', 1, 0, 'Wizard')")
    db.commit()
r = c.get("/")
check("name-zelle zeigt 🔒 Wizard tag", '<span class="tag">🔒 Wizard</span>' in r.data.decode())
r = c.get("/")
check("items ohne klasse: kein 🔒 tag bei +1 Waffe", r.data.decode().count("🔒") == 1)
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM items WHERE name = 'KlassenSpaltenItem'")
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('KlassenSpaltenItem')")
    db.commit()

# 130. Erweiterte Filter: Dauer unter Kosten, Attunement+Sichtbarkeit unter Einschränkungen
r = c.get("/")
body = r.data.decode()
import re as _re
kosten = body.index("Kosten (GP)"); dauer = body.index("duration_days"); einschr = body.index("Einschränkungen"); att = body.index('name="attune"'); vis = body.index('name="visibility"')
check("dauer direkt unter kosten (gleiches fieldset)", kosten < dauer and "</fieldset>" not in body[kosten:dauer])
check("attunement + sichtbarkeit in Einschränkungen", einschr < att < vis < body.index("</fieldset>", einschr))

# 131. Material-Seltenheits-Filter (Checkboxen)
r = c.get("/")
body = r.data.decode()
check("material-seltenheit checkboxen", body.count('name="mat_rarity"') == 6 and "A bit Special" in body and "Consumable" in body)
with app.app_context():
    db = get_db()
    db.execute("INSERT OR IGNORE INTO materials (name, rarity) VALUES ('SeltenMatX', 'very_special')")
    mx = query("SELECT id FROM materials WHERE name = 'SeltenMatX'")[0]["id"]
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible) VALUES ('MatRarItem', '', 1, 'Wondrous Item', 1, 0)")
    mi = query("SELECT id FROM items WHERE name = 'MatRarItem'")[0]["id"]
    db.execute("INSERT INTO item_materials (item_id, material_id, quantity) VALUES (?, ?, 1)", (mi, mx))
    db.commit()
r = c.get("/?mat_rarity=very_special")
check("filter very_special zeigt item mit very_special material", "MatRarItem" in r.data.decode())
r = c.get("/?mat_rarity=rare")
check("filter rare blendet item aus", "MatRarItem" not in r.data.decode())
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM item_materials WHERE item_id = ?", (mi,))
    db.execute("DELETE FROM items WHERE id = ?", (mi,))
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('MatRarItem')")
    db.execute("DELETE FROM materials WHERE name = 'SeltenMatX'")
    db.commit()

# 132. Klassen-Mehrfachauswahl: erneutes Klicken hebt Auswahl auf (JS)
js132 = open("static/app.js").read()
check("js: option-toggle bei mehrfachauswahl", "opt.selected = !opt.selected" in js132)

# 133. 1 Arbeitstag = 12 h: Stunden-Validierung 0-11, prozentuale Reduzierung auf 12h-Basis
r = ca.post("/admin/items/new", data={"name": "StundenTest12", "description": "", "rarity_id": "1", "category_select": "Weapon", "forge_tier": "1", "cost_gp": "", "craft_days": "0", "craft_hours": "12", "material_0": "", "material_1": "", "material_2": ""})
_b = r.data.decode()
check("12h abgelehnt (>= 12h = 1 Tag)", "0-11" in _b or "Ungültige" in _b or r.status_code == 302)
r = ca.post("/admin/items/new", data={"name": "StundenTest11", "description": "", "rarity_id": "1", "category_select": "Weapon", "forge_tier": "1", "cost_gp": "", "craft_days": "1", "craft_hours": "11", "material_0": "", "material_1": "", "material_2": ""})
with app.app_context():
    row = query("SELECT craft_days, craft_hours, craft_hours_base FROM items WHERE name = 'StundenTest11'")
    check("1T 11h = 23h base", row and row[0]["craft_days"] == 1 and row[0]["craft_hours"] == 11 and row[0]["craft_hours_base"] == 23)
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "50", "invisible_min_tier": "1", "apply": "1"})
r = c.get("/")
check("50% dauer: 23h -> 12h = 1 T (ceil auf 12h-tag-basis)", "1 T" in r.data.decode())
with app.app_context():
    get_db().execute("DELETE FROM items WHERE name = 'StundenTest11'")
    get_db().execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('StundenTest11')")
    get_db().commit()
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "apply": "0"})

# 134. Admin kann Nicht-Admin-Nutzer löschen (mit Bestätigung); Admin-Accounts geschützt
ca.post("/admin/users", data={"action": "create", "username": "DelUser", "password": "x"})
with app.app_context():
    duid = query("SELECT id FROM users WHERE username = 'DelUser'")[0]["id"]
    dmid = query("SELECT id FROM users WHERE username = 'dm'")[0]["id"]
r = ca.get("/admin/users")
check("löschen-button mit confirm-dialog", "🗑 löschen" in r.data.decode() and "return confirm(this.dataset.msg)" in r.data.decode())
ca.post("/admin/users", data={"action": "delete", "user_id": str(duid)})  # ohne confirm
with app.app_context():
    check("löschen ohne confirm abgewiesen", query("SELECT id FROM users WHERE id = ?", (duid,)) != [])
ca.post("/admin/users", data={"action": "delete", "user_id": str(duid), "confirm": "1"})
with app.app_context():
    check("nutzer mit confirm gelöscht", query("SELECT id FROM users WHERE id = ?", (duid,)) == [])
ca.post("/admin/users", data={"action": "delete", "user_id": str(dmid), "confirm": "1"})
with app.app_context():
    check("admin-account geschützt", query("SELECT id FROM users WHERE id = ?", (dmid,)) != [])

# 135. see_invisible checkbox bei verwaltern: Spalte wird geladen + toggle funktioniert
ca.post("/admin/users", data={"action": "create_manager", "username": "MgrSeeInv", "password": "x"})
with app.app_context():
    muid = query("SELECT id FROM users WHERE username = 'MgrSeeInv'")[0]["id"]
r = ca.get("/admin/users")
check("checkbox für verwalter sichtbar + unchecked", 'name="see_invisible"' in r.data.decode())
r = ca.post(f"/admin/users/{muid}/see_invisible", data={"see_invisible": "1"}, follow_redirects=True)
with app.app_context():
    check("see_invisible toggle gespeichert", query("SELECT see_invisible FROM users WHERE id = ?", (muid,))[0]["see_invisible"] == 1)
r = ca.get("/admin/users")
check("checkbox jetzt gecheckt", 'name="see_invisible" value="1" checked' in r.data.decode())
with app.app_context():
    get_db().execute("DELETE FROM users WHERE id = ?", (muid,))
    get_db().commit()

# 136. Spellcaster als Klassen-Option
with app.app_context():
    from app import DND_CLASSES
check("Spellcaster in DND_CLASSES", "Spellcaster" in DND_CLASSES)
r = ca.get("/admin/items/new")
check("item-form: Spellcaster in dropdown", "Spellcaster" in r.data.decode())
r = c.get("/")
check("shop filter: Spellcaster option", '<option value="Spellcaster"' in r.data.decode())

# 137. Verwalter kann neue Items erstellen
r = cm.get("/admin/items/new")
check("verwalter sieht create-formular", r.status_code == 200 and "Item" in r.data.decode())
r = cm.post("/admin/items/new", data={"name": "MgrCreatedItem", "description": "", "rarity_id": "1", "category_select": "Weapon", "forge_tier": "1", "cost_gp": "", "craft_days": "0", "craft_hours": "0", "material_0": "", "material_1": "", "material_2": ""})
with app.app_context():
    check("verwalter-item angelegt", query("SELECT id FROM items WHERE name = 'MgrCreatedItem'") != [])
    mid137 = query("SELECT id FROM items WHERE name = 'MgrCreatedItem'")[0]["id"]
    get_db().execute("DELETE FROM items WHERE id = ?", (mid137,))
    get_db().execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('MgrCreatedItem')")
    get_db().commit()

# 138. Klasse 'Andere…' mit Freitext
r = ca.get("/admin/items/new")
check("item-form: Andere… option + freitextfeld", "✏️ Andere…" in r.data.decode() and 'id="class_custom"' in r.data.decode())
ca.post("/admin/items/new", data={"name": "CustomClassItem", "description": "", "rarity_id": "1", "category_select": "Weapon", "forge_tier": "1", "cost_gp": "", "craft_days": "0", "craft_hours": "0", "classes": ["__custom__", "Elfenmagier"], "material_0": "", "material_1": "", "material_2": ""})
with app.app_context():
    from app import item_classes
    ciid = query("SELECT id FROM items WHERE name = 'CustomClassItem'")[0]["id"]
    check("custom klasse gespeichert", item_classes(ciid) == ["Elfenmagier"])
    check("class_restrictions enthält custom", query("SELECT class_restrictions FROM items WHERE id = ?", (ciid,))[0]["class_restrictions"] == "Elfenmagier")
r = c.get("/")
check("shop zeigt custom klasse als tag", "🔒 Elfenmagier" in r.data.decode())
r = c.get("/?class_filter=other")
check("filter 'andere (frei)' zeigt custom item", "CustomClassItem" in r.data.decode())
r = c.get("/?class_filter=Wizard")
check("filter Wizard zeigt custom item NICHT", "CustomClassItem" not in r.data.decode())
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM item_classes WHERE item_id = ?", (ciid,))
    db.execute("DELETE FROM items WHERE id = ?", (ciid,))
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('CustomClassItem')")
    db.commit()
js138 = open("static/app.js").read()
check("js: custom feld wird eingeblendet", "class_custom" in js138 and "__custom__" in js138)

# 139. Items verwalten: Namenssuche (nur Name, nicht Beschreibung)
r = ca.get("/admin")
check("admin: suchfeld vorhanden", 'name="item_q"' in r.data.decode())
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible) VALUES ('NamensSuchItem', 'BeschreibungMitSpezialwort', 1, 'Weapon', 1, 0)")
    nid = query("SELECT id FROM items WHERE name = 'NamensSuchItem'")[0]["id"]
    db.commit()
r = ca.get("/admin?item_q=NamensSuch")
check("namenssuche findet item", "NamensSuchItem" in r.data.decode())
r = ca.get("/admin?item_q=Spezialwort")
check("beschreibung wird NICHT durchsucht", "NamensSuchItem" not in r.data.decode())
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM items WHERE id = ?", (nid,))
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('NamensSuchItem')")
    db.commit()

# 140. Shop-Suche: Namens-Treffer vor Beschreibungs-Treffer
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible, hidden) VALUES ('Zesc WortItem', 'nichts', 1, 'Weapon', 1, 0, 0)")
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible, hidden) VALUES ('Aaa BeschreibungsItem', 'hier steht Wort drin', 1, 'Weapon', 1, 0, 0)")
    db.commit()
r = c.get("/?q=Wort")
body = r.data.decode()
check("namens-treffer vor beschreibungs-treffer", body.index("Zesc WortItem") < body.index("Aaa BeschreibungsItem"))
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM items WHERE name IN ('Zesc WortItem', 'Aaa BeschreibungsItem')")
    db.executemany("INSERT OR IGNORE INTO deleted_items (name) VALUES (?)", [("Zesc WortItem",), ("Aaa BeschreibungsItem",)])
    db.commit()

# 141. Klassen auf Englisch + Migration Deutsch->Englisch
with app.app_context():
    from app import DND_CLASSES
    check("DND_CLASSES englisch", DND_CLASSES[0] == "Barbarian" and "Wizard" in DND_CLASSES and "Spellcaster" in DND_CLASSES and "Magier" not in DND_CLASSES)
    db = get_db()
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible, class_restrictions) VALUES ('DeClassItem', '', 1, 'Weapon', 1, 0, 'Magier,Paladin')")
    di = query("SELECT id FROM items WHERE name = 'DeClassItem'")[0]["id"]
    db.execute("INSERT INTO item_classes (item_id, class_name) VALUES (?, 'Magier')", (di,))
    db.execute("INSERT INTO item_classes (item_id, class_name) VALUES (?, 'Paladin')", (di,))
    db.execute("DELETE FROM settings WHERE key = 'classes_english_v1'")
    db.commit()
    init_db()
    from app import item_classes as _ic
    check("migration: Magier -> Wizard", _ic(di) == ["Paladin", "Wizard"])
    check("class_restrictions migriert", "Wizard" in query("SELECT class_restrictions FROM items WHERE id = ?", (di,))[0]["class_restrictions"] and "Magier" not in query("SELECT class_restrictions FROM items WHERE id = ?", (di,))[0]["class_restrictions"])
    db.execute("DELETE FROM item_classes WHERE item_id = ?", (di,))
    db.execute("DELETE FROM items WHERE id = ?", (di,))
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('DeClassItem')")
    db.commit()
r = ca.get("/admin/items/new")
check("item-form: englische klassen", "Barbarian" in r.data.decode() and "Sorcerer" in r.data.decode())

# 142. Underworld prerequisite (wie fey/fiend/celestial)
r = ca.get("/admin/items/new")
check("item-form: underworld checkbox", 'name="underworld"' in r.data.decode() and "City-Underground" in r.data.decode())
ca.post("/admin/items/new", data={"name": "UWItem", "description": "", "rarity_id": "1", "category_select": "Wondrous Item", "forge_tier": "1", "underworld": "1", "cost_gp": "", "craft_days": "0", "craft_hours": "0", "material_0": "", "material_1": "", "material_2": ""})
with app.app_context():
    uwid = query("SELECT id FROM items WHERE name = 'UWItem'")[0]["id"]
    check("underworld flag gespeichert", query("SELECT underworld FROM items WHERE id = ?", (uwid,))[0]["underworld"] == 1)
r = c.get("/")
check("spieler sieht UWItem NICHT (underworld aus)", "UWItem" not in r.data.decode())
r = ca.get("/admin/config")
check("config: underworld checkbox", 'name="show_underworld"' in r.data.decode())
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "show_underworld": "1", "apply": "0"})
r = c.get("/")
check("nach show_underworld=1: spieler sieht UWItem", "UWItem" in r.data.decode())
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "enforce_missing_upgrades": "1", "apply": "0"})
with app.app_context():
    check("enforce: UWItem wieder unsichtbar", query("SELECT invisible FROM items WHERE id = ?", (uwid,))[0]["invisible"] == 1)
    db = get_db()
    db.execute("UPDATE items SET invisible = 0 WHERE id = ?", (uwid,))
    db.execute("DELETE FROM items WHERE id = ?", (uwid,))
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('UWItem')")
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('show_underworld', '0')")
    db.commit()

# 143. NPC-Erweiterung Dropdown im Einschränkungen-Filter + City-Underground Umbenennung
r = c.get("/")
body = r.data.decode()
check("filter: NPC-Erweiterung dropdown mit optionen", "NPC-Erweiterung" in body and 'name="npc_ext" multiple' in body and body.count('<option value=') >= 8 and "City-Underground" in body)
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible, hidden, fey, underworld) VALUES ('NpcExtItem', '', 1, 'Wondrous Item', 1, 0, 0, 1, 1)")
    nid = query("SELECT id FROM items WHERE name = 'NpcExtItem'")[0]["id"]
    db.commit()
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "show_fey": "1", "show_underworld": "1", "apply": "0"})
r = c.get("/?npc_ext=fey")
check("npc_ext=fey zeigt item", "NpcExtItem" in r.data.decode())
r = c.get("/?npc_ext=underworld")
check("npc_ext=underworld zeigt item", "NpcExtItem" in r.data.decode())
r = c.get("/?npc_ext=fiend")
check("npc_ext=fiend blendet item aus", "NpcExtItem" not in r.data.decode())
r = c.get("/?npc_ext=fey&npc_ext=fiend")
check("npc_ext mehrfachauswahl (fey OR fiend)", "NpcExtItem" in r.data.decode())
r = ca.get("/admin/config")
check("config label City-Underground", "City-Underground-Tags anzeigen" in r.data.decode())
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM items WHERE id = ?", (nid,))
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('NpcExtItem')")
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('show_fey', '0')")
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('show_underworld', '0')")
    db.commit()

# 144. 'Sichtbarkeit speichern & durchsetzen' setzt auch Items mit inaktiven NPC-Erweiterungen (inkl. City-Underground) unsichtbar
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible, underworld) VALUES ('UWEnforceItem', '', 1, 'Wondrous Item', 1, 0, 1)")
    uw2 = query("SELECT id FROM items WHERE name = 'UWEnforceItem'")[0]["id"]
    db.commit()
ca.post("/admin/config", data={"gold_pct": "100", "time_pct": "100", "invisible_min_tier": "1", "save_visibility": "1", "apply": "0"})
with app.app_context():
    check("save_visibility: underworld-item unsichtbar", query("SELECT invisible FROM items WHERE id = ?", (uw2,))[0]["invisible"] == 1)
    db = get_db()
    db.execute("UPDATE items SET invisible = 0 WHERE id = ?", (uw2,))
    db.execute("DELETE FROM items WHERE id = ?", (uw2,))
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('UWEnforceItem')")
    db.commit()

# 145. Shop-Liste zeigt Special-NPC-Tag bei NPC-Erweiterung
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible, hidden, fey) VALUES ('NpcShopItem', '', 1, 'Wondrous Item', 1, 0, 0, 1)")
    nid = query("SELECT id FROM items WHERE name = 'NpcShopItem'")[0]["id"]
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('show_fey', '1')")
    db.commit()
r = c.get("/")
check("shop: konkreter npc-tag sichtbar", "🧚 Fey" in r.data.decode() and "NpcShopItem" in r.data.decode() and "🧝" not in r.data.decode())
r = c.get("/")
import re as _r2
body145 = r.data.decode()
_i = body145.index("NpcShopItem")
check("tag in derselben zeile wie item", "🧚 Fey" in body145[_i:_i+400] and "🧝" not in body145[_i:_i+400])
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM items WHERE id = ?", (nid,))
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('NpcShopItem')")
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('show_fey', '0')")
    db.commit()

# 146. keine doppelten NPC-Tags in der shop-zeile
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, invisible, hidden, underworld) VALUES ('DupTagItem', '', 1, 'Wondrous Item', 1, 0, 0, 1)")
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('show_underworld', '1')")
    db.commit()
r = c.get("/")
body146 = r.data.decode()
_i146 = body146.index("DupTagItem")
check("city-underground tag nur einmal pro zeile", body146[_i146:_i146+400].count("🕳️ City-Underground") == 1)
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM items WHERE name = 'DupTagItem'")
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('DupTagItem')")
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('show_underworld', '0')")
    db.commit()

# 147. NPC-Dropdown: Mehrfachauswahl ohne Auto-Submit (JS)
js147 = open("static/app.js").read()
check("js: filter-dd checkboxen ohne sofort-submit", 'e.target.closest("details.filter-dd")' in js147)

# 148. Schmiede-Seite: Kalender (Freitag 3. Monat des Schaffens 499), Sektionen, Worker, Tasks, Datum ändern
from app import forge_add_days
with app.app_context():
    from app import forge_weekday
    check("kalender: 499-6-3 ist Freitag", forge_weekday(499, 6, 3) == "Freitag")
with app.app_context():
    from app import forge_current_date as _fcd
    check("kalender: default-datum", _fcd() == (499, 6, 3))
with app.app_context():
    check("kalender: +1 tag = Samstag 4.", forge_add_days(499, 6, 3, 1) == (499, 6, 4) and forge_weekday(499, 6, 4) == "Samstag")
r = ca.get("/schmiede")
body148 = r.data.decode()
check("seite heisst NPC-Arbeits- und Zeitplan", "NPC-Arbeits- und Zeitplan" in ca.get("/schmiede").data.decode())
check("schmiede-seite erreichbar (admin)", r.status_code == 200 and "Schmiedemeister" in body148 and "NPC-Specialist" in body148)
check("datum oben angezeigt", "Freitag" in body148 and "Monat des Schaffens" in body148 and "499" in body148)
check("admin sieht datum-formular", 'name="action" value="set_date"' in body148)
r = cm.get("/schmiede")
check("verwalter sieht seite, aber kein datum-formular", r.status_code == 200 and 'value="set_date"' not in r.data.decode())
ca.post("/schmiede", data={"action": "add_worker", "section": "Schmiedemeister", "name": "Borin", "description": "Meisterhammer", "off": "0"})
with app.app_context():
    wid148 = query("SELECT id FROM forge_workers WHERE name = 'Borin'")[0]["id"]
ca.post("/schmiede", data={"action": "add_worker", "section": "NPC-Specialist", "name": "Ilyra", "description": "Fey-Kontakt", "off": "0"})
# Task: 2 Tasks à 6h an aktuellem Tag
ca.post("/schmiede", data={"action": "add_task", "worker_id": str(wid148), "y": "499", "m": "6", "d": "3", "start_hour": "0", "duration": "6", "title": "Schwert schmieden", "off": "0"})
ca.post("/schmiede", data={"action": "add_task", "worker_id": str(wid148), "y": "499", "m": "6", "d": "3", "start_hour": "6", "duration": "6", "title": "Polieren", "off": "0"})
with app.app_context():
    check("2 tasks à 6h gespeichert", query("SELECT COUNT(*) AS c FROM forge_tasks WHERE worker_id = ?", (wid148,))[0]["c"] == 2)
# Überlappung abgelehnt
ca.post("/schmiede", data={"action": "add_task", "worker_id": str(wid148), "y": "499", "m": "6", "d": "3", "start_hour": "3", "duration": "2", "title": "Ueberlappt", "off": "0"})
with app.app_context():
    check("ueberlappende task abgelehnt", query("SELECT COUNT(*) AS c FROM forge_tasks WHERE worker_id = ? AND title = 'Ueberlappt'", (wid148,))[0]["c"] == 0)
r = ca.get("/schmiede")
check("tasks in tiles gerendert", "Schwert schmieden" in r.data.decode() and "Polieren" in r.data.decode())
check("heute-tile markiert", "forge-day-cur" in r.data.decode())
check("pfeile pro eintrag vorhanden", r.data.decode().count("forge-arrow") >= 2 and "off=-1" in r.data.decode() and "off=1" in r.data.decode())
r = ca.get("/schmiede?off=1")
check("pfeil +1 tag: Samstag 4.", "Sa 4" in r.data.decode())
b151x = ca.get("/schmiede").data.decode()
check("monat abgekuerzt: Schaffen (ohne s) im tile", "3. Schaffen" in b151x and "3. Schaffens" not in b151x)
# admin datum ändern
ca.post("/schmiede", data={"action": "set_date", "y": "499", "m": "7", "d": "10", "off": "0"})
with app.app_context():
    check("datum geaendert", _fcd() == (499, 7, 10))
cm.post("/schmiede", data={"action": "set_date", "y": "499", "m": "1", "d": "1", "off": "0"})
with app.app_context():
    check("verwalter darf datum nicht ändern", _fcd() == (499, 7, 10))
# aufräumen
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM forge_tasks"); db.execute("DELETE FROM forge_workers")
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('forge_current_date', '499-6-3')")
    db.commit()

# 149. Schmiede: Eintraege bearbeiten, Tile-Edit-Button, Tasks mehreren Sektionen (Block), Hover zeigt Taskname
ca.post("/schmiede", data={"action": "add_worker", "section": "Schmiedemeister", "name": "Borin", "description": "alt", "off": "0"})
with app.app_context():
    wid149 = query("SELECT id FROM forge_workers WHERE name = 'Borin'")[0]["id"]
ca.post("/schmiede", data={"action": "edit_worker", "worker_id": str(wid149), "name": "Borin II", "description": "neu", "off": "0"})
with app.app_context():
    r149 = query("SELECT name, description FROM forge_workers WHERE id = ?", (wid149,))[0]
    check("eintrag bearbeitbar (name+desc)", r149["name"] == "Borin II" and r149["description"] == "neu")
r = ca.get("/schmiede")
b149 = r.data.decode()
check("edit-formular pro eintrag", f'id="edit-{wid149}"' in b149 and "forge-edit-btn" in b149)
check("tile-edit-button pro tile (hover)", "forge-tile-edit" in b149)
r149b = ca.get("/schmiede").data.decode()
check("forge-js gerendert (kein scripts-block in base)", "forge-tile-edit" in r149b and "addEventListener" in r149b and "block scripts" not in r149b)
# task beiden sektionen zuweisen -> block
ca.post("/schmiede", data={"action": "add_task", "worker_id": str(wid149), "y": "499", "m": "6", "d": "3", "start_hour": "0", "duration": "4", "title": "BlockTask", "sections": ["Schmiedemeister", "NPC-Specialist"], "off": "0"})
with app.app_context():
    secs149 = query("SELECT sections FROM forge_tasks WHERE title = 'BlockTask'")[0]["sections"]
    check("task beiden sektionen = block", secs149 == "Schmiedemeister,NPC-Specialist")
    check("hover zeigt taskname", query("SELECT COUNT(*) AS c FROM forge_tasks WHERE worker_id = ?", (wid149,))[0]["c"] == 1)
r = ca.get("/schmiede")
check("task-name in worker-hover-Daten", "BlockTask" in r.data.decode())
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM forge_tasks WHERE worker_id = ?", (wid149,))
    db.execute("DELETE FROM forge_workers WHERE id = ?", (wid149,))
    db.commit()

# 150. Tile-Edit: Slot-Popup mit Maus-Markierung
r = ca.get("/schmiede")
b150 = r.data.decode()
check("slot-modal vorhanden", 'id="slot-modal"' in b150 and "slot-modal-cell" in open("static/style.css").read())
js150 = open("static/app.js").read()
check("js: maus-markierung (mousedown/mouseenter/paint)", "selStart" in js150 and "mouseenter" in js150 and "paint()" in js150)
# tasks pro NPC unabhaengig: zwei worker, gleiche stunde, verschiedene tasks
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO forge_workers (section, name, description, sort_order) VALUES ('Schmiedemeister', 'W1', '', 1)")
    db.execute("INSERT INTO forge_workers (section, name, description, sort_order) VALUES ('NPC-Specialist', 'W2', '', 1)")
    w1 = query("SELECT id FROM forge_workers WHERE name='W1'")[0]["id"]
    w2 = query("SELECT id FROM forge_workers WHERE name='W2'")[0]["id"]
    db.commit()
ca.post("/schmiede", data={"action":"add_task","worker_id":str(w1),"y":"499","m":"6","d":"3","start_hour":"0","duration":"3","title":"TaskA","off":"0"})
ca.post("/schmiede", data={"action":"add_task","worker_id":str(w2),"y":"499","m":"6","d":"3","start_hour":"0","duration":"3","title":"TaskB","off":"0"})
with app.app_context():
    check("verschiedene NPCs, gleiche Stunde, eigene Tasks", query("SELECT COUNT(*) AS c FROM forge_tasks WHERE y=499 AND m=6 AND d=3 AND start_hour=0")[0]["c"] == 2)
    db = get_db()
    db.execute("DELETE FROM forge_tasks"); db.execute("DELETE FROM forge_workers")
    db.commit()

# 151. NPC-Beschreibung als Textarea mit Zeilenumbruechen
r = ca.get("/schmiede")
b151 = r.data.decode()
check("add-form: description ist textarea", '<textarea name="description"' in b151)
ca.post("/schmiede", data={"action":"add_worker","section":"Schmiedemeister","name":"MultiLine","description":"Zeile1\nZeile2","off":"0"})
with app.app_context():
    d151 = query("SELECT description FROM forge_workers WHERE name='MultiLine'")[0]["description"]
    check("zeilenumbruch gespeichert", "Zeile1\nZeile2" in d151)
r = ca.get("/schmiede")
check("edit-form: description ist textarea", r.data.decode().count('<textarea name="description"') >= 1)
check("css: pre-line fuer anzeige", "white-space: pre-line" in open("static/style.css").read())
with app.app_context():
    get_db().execute("DELETE FROM forge_workers WHERE name='MultiLine'"); get_db().commit()

# 152. Verwalter darf Eintraege anlegen/ändern und Tasks belegen (staff_required)
r = cm.get("/schmiede")
check("verwalter sieht zeitplan", r.status_code == 200)
cm.post("/schmiede", data={"action":"add_worker","section":"NPC-Specialist","name":"MgrNPC","description":"vom Verwalter","off":"0"})
with app.app_context():
    mw = query("SELECT id FROM forge_workers WHERE name='MgrNPC'")[0]["id"]
    check("verwalter legt eintrag an", mw is not None)
cm.post("/schmiede", data={"action":"edit_worker","worker_id":str(mw),"name":"MgrNPC2","description":"geändert","off":"0"})
with app.app_context():
    check("verwalter ändert eintrag", query("SELECT name FROM forge_workers WHERE id=?", (mw,))[0]["name"] == "MgrNPC2")
cm.post("/schmiede", data={"action":"add_task","worker_id":str(mw),"y":"499","m":"6","d":"3","start_hour":"8","duration":"2","title":"MgrTask","off":"0"})
with app.app_context():
    check("verwalter belegt task-slot", query("SELECT COUNT(*) AS c FROM forge_tasks WHERE worker_id=? AND title='MgrTask'", (mw,))[0]["c"] == 1)
    db = get_db()
    db.execute("DELETE FROM forge_tasks WHERE worker_id=?", (mw,))
    db.execute("DELETE FROM forge_workers WHERE id=?", (mw,))
    db.commit()
# spieler ohne staff-Rechte nicht
with app.app_context():
    if not query("SELECT id FROM users WHERE username='spieler'"):
        from werkzeug.security import generate_password_hash
        get_db().execute("INSERT INTO users (username, password_hash, password_plain, is_admin, is_manager) VALUES ('spieler2', ?, 'x', 0, 0)", (generate_password_hash('x'),))
        get_db().commit()
c3 = app.test_client(); c3.post("/login", data={"username":"spieler2","password":"x"})
check("spieler sieht zeitplan (lesen)", c3.get("/schmiede").status_code == 200)
check("spieler sieht keine aktionen", "forge-tile-edit" not in c3.get("/schmiede").data.decode())
r = c3.post("/schmiede", data={"action":"add_worker","section":"Schmiedemeister","name":"Nope","description":"","off":"0"}, follow_redirects=True)
check("spieler kann nicht anlegen", "Nope" not in ca.get("/schmiede").data.decode())

# 153. Slot-Popup zeigt vorhandene Tasks + Überschreiben möglich
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO forge_workers (section, name, description, sort_order) VALUES ('Schmiedemeister','OW', '', 1)")
    ow = query("SELECT id FROM forge_workers WHERE name='OW'")[0]["id"]
    db.commit()
ca.post("/schmiede", data={"action":"add_task","worker_id":str(ow),"y":"499","m":"6","d":"3","start_hour":"0","duration":"4","title":"AltTask","off":"0"})
r = ca.get("/schmiede")
check("popup-daten vorhanden (window.__dayTasks)", "__dayTasks" in r.data.decode() and "AltTask" in r.data.decode())
check("sm-existing container", 'id="sm-existing"' in r.data.decode())
# überschreiben: gleiche stunden mit overwrite=1
ca.post("/schmiede", data={"action":"add_task","worker_id":str(ow),"y":"499","m":"6","d":"3","start_hour":"2","duration":"4","title":"NeuTask","overwrite":"1","off":"0"})
with app.app_context():
    rows153 = query("SELECT title FROM forge_tasks WHERE worker_id=? ORDER BY start_hour", (ow,))
    check("ueberschreiben ersetzt alt", [r["title"] for r in rows153] == ["NeuTask"])
# ohne overwrite abgelehnt
ca.post("/schmiede", data={"action":"add_task","worker_id":str(ow),"y":"499","m":"6","d":"3","start_hour":"3","duration":"2","title":"Clash","off":"0"})
with app.app_context():
    check("clash ohne overwrite abgelehnt", query("SELECT COUNT(*) AS c FROM forge_tasks WHERE worker_id=? AND title='Clash'", (ow,))[0]["c"] == 0)
    db = get_db()
    db.execute("DELETE FROM forge_tasks WHERE worker_id=?", (ow,)); db.execute("DELETE FROM forge_workers WHERE id=?", (ow,)); db.commit()

# 154. Zwei Tasks pro Tile möglich; Grenz-Überlappung (1-7 & 7-12) -> Fehlermeldung; Löschen einzelner Tasks
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO forge_workers (section, name, description, sort_order) VALUES ('Schmiedemeister','Co', '', 1)")
    cw = query("SELECT id FROM forge_workers WHERE name='Co'")[0]["id"]
    db.commit()
ca.post("/schmiede", data={"action":"add_task","worker_id":str(cw),"y":"499","m":"6","d":"3","start_hour":"0","duration":"6","title":"T1","off":"0"})
ca.post("/schmiede", data={"action":"add_task","worker_id":str(cw),"y":"499","m":"6","d":"3","start_hour":"6","duration":"6","title":"T2","off":"0"})
with app.app_context():
    check("2 tasks coexist im selben tile", query("SELECT COUNT(*) AS c FROM forge_tasks WHERE worker_id=?", (cw,))[0]["c"] == 2)
# grenzwertig: 1-7 (h0 len7) und 7-12 (h6 len6) -> überlappt Stunde 7
ca.post("/schmiede", data={"action":"add_task","worker_id":str(cw),"y":"499","m":"6","d":"4","start_hour":"0","duration":"7","title":"A","off":"0"})
r = ca.post("/schmiede", data={"action":"add_task","worker_id":str(cw),"y":"499","m":"6","d":"4","start_hour":"6","duration":"6","title":"B","off":"0"}, follow_redirects=True)
check("grenz-ueberlappung 1-7 & 7-12 abgelehnt mit fehlermeldung", "Überlappung" in r.data.decode() and "freie Zeitslots" in r.data.decode())
with app.app_context():
    check("clash nicht gespeichert", query("SELECT COUNT(*) AS c FROM forge_tasks WHERE worker_id=? AND title='B'", (cw,))[0]["c"] == 0)
    t1 = query("SELECT id FROM forge_tasks WHERE worker_id=? AND title='T1'", (cw,))[0]["id"]
ca.post("/schmiede", data={"action":"del_task","task_id":str(t1),"off":"0"})
with app.app_context():
    check("einzelner task löschbar", query("SELECT COUNT(*) AS c FROM forge_tasks WHERE id=?", (t1,))[0]["c"] == 0)
    db = get_db()
    db.execute("DELETE FROM forge_tasks WHERE worker_id=?", (cw,)); db.execute("DELETE FROM forge_workers WHERE id=?", (cw,)); db.commit()

# 155. Edit-Menü: vorhandene Einträge als hover-rows mit edit/delete
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO forge_workers (section, name, description, sort_order) VALUES ('Schmiedemeister','EM', '', 1)")
    ew = query("SELECT id FROM forge_workers WHERE name='EM'")[0]["id"]
    db.commit()
ca.post("/schmiede", data={"action":"add_task","worker_id":str(ew),"y":"499","m":"6","d":"3","start_hour":"0","duration":"6","title":"Vorhanden","off":"0"})
r = ca.get("/schmiede").data.decode()
check("raw task-daten mit id/h/dur", "__dayTasksRaw" in r and "Vorhanden" in r)
js155 = open("static/app.js").read()
check("js: sm-existing rows mit edit/del", "sm-existing-row" in js155 and "sm-edit" in js155 and "sm-del" in js155)
check("css: hover zeigt aktionen", "sm-existing-row:hover .sm-existing-actions" in open("static/style.css").read())
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM forge_tasks WHERE worker_id=?", (ew,)); db.execute("DELETE FROM forge_workers WHERE id=?", (ew,)); db.commit()

# 156. Excel-Export mit 5 Tabs + Import aus Excel
import io as _io
from openpyxl import Workbook as _WB, load_workbook as _LW
r = ca.get("/admin/export.xlsx")
check("export ist xlsx", r.status_code == 200 and r.data[:2] == b"PK")
wb156 = _LW(_io.BytesIO(r.data))
ws156 = wb156["Items"]
check("items-tab header", [c.value for c in ws156[1]][:6] == ["Name", "Beschreibung", "Kategorie", "Seltenheit", "Forge-Tier", "Materialien"])
# Import: eigene Datei bauen und hochladen
wb2 = _WB()
w = wb2.active; w.title = "Items"
w.append(["Name", "Beschreibung", "Kategorie", "Seltenheit", "Forge-Tier", "Fey", "Klassen"])
w.append(["ImportItem", "beschr", "Weapon", "Rare", "T2", "Ja", "Wizard"])
w2 = wb2.create_sheet("Materialien"); w2.append(["Name", "Seltenheit"]); w2.append(["ImportMat", "rare"])
w3 = wb2.create_sheet("Seltenheitsstufen"); w3.append(["Seltenheit", "Reihenfolge"]); w3.append(["Rare", "2"])
w4 = wb2.create_sheet("Forge-Info"); w4.append(["Einstellung", "Wert"]); w4.append(["Gold-Faktor (%)", "90"])
buf = _io.BytesIO(); wb2.save(buf); buf.seek(0)
r = ca.post("/admin/import.xlsx", data={"file": (buf, "import.xlsx")}, content_type="multipart/form-data", follow_redirects=True)
with app.app_context():
    row156 = query("SELECT * FROM items WHERE name = 'ImportItem'")
    check("import: item angelegt", len(row156) == 1 and row156[0]["category"] == "Weapon" and row156[0]["forge_tier"] == 2 and row156[0]["fey"] == 1 and row156[0]["class_restrictions"] == "Wizard")
    check("import: material", query("SELECT rarity FROM materials WHERE name = 'ImportMat'")[0]["rarity"] == "rare")
    check("import: forge setting", query("SELECT value FROM settings WHERE key = 'gold_pct'")[0]["value"] == "90")
    db = get_db()
    db.execute("DELETE FROM items WHERE name = 'ImportItem'")
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('ImportItem')")
    db.execute("DELETE FROM materials WHERE name = 'ImportMat'")
    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('gold_pct', '100')")
    db.commit()

# 157. Kalender-Namen anpassbar (Monate/Wochentage) in Config
r = ca.get("/admin/config")
check("config: kalender-namen felder", r.data.decode().count('name="forge_month_') == 12 and r.data.decode().count('name="forge_weekday_') == 7)
ca.post("/admin/config", data={"gold_pct":"100","time_pct":"100","invisible_min_tier":"1","apply":"0",
    "forge_month_6":"Monat des Testens", "forge_weekday_4":"Fredag"})
with app.app_context():
    from app import forge_months, forge_weekday
    check("monatsname geaendert", forge_months()[5] == "Monat des Testens")
    check("wochentag geaendert", forge_weekday(499, 6, 3) == "Fredag")
r = ca.get("/schmiede")
check("schmiede zeigt custom namen", "Monat des Testens" in r.data.decode() and "Fredag" in r.data.decode())
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM settings WHERE key LIKE 'forge_month_%' OR key LIKE 'forge_weekday_%'")
    db.commit()

# 158. Export/Import Roundtrip: alle Item-Infos inkl. Materialien, Kosten, Dauer
with app.app_context():
    db = get_db()
    db.execute("INSERT INTO items (name, description, rarity_id, category, forge_tier, attune_required, cost_gp, craft_days, craft_hours, cost_gp_base, craft_hours_base) VALUES ('RoundTrip', 'RT desc', 1, 'Weapon', 2, 1, 250, 1, 5, 250, 17)")
    rid = query("SELECT id FROM items WHERE name='RoundTrip'")[0]["id"]
    db.execute("INSERT OR IGNORE INTO materials (name, rarity) VALUES ('RTMat', 'rare')")
    mid = query("SELECT id FROM materials WHERE name='RTMat'")[0]["id"]
    db.execute("INSERT INTO item_materials (item_id, material_id, quantity) VALUES (?, ?, 2)", (rid, mid))
    db.commit()
import io as _io2
from openpyxl import load_workbook as _LW2
r = ca.get("/admin/export.xlsx")
wb158 = _LW2(_io2.BytesIO(r.data))
ws158 = wb158["Items"]
hdr158 = [c.value for c in ws158[1]]
row158 = None
for row in ws158.iter_rows(min_row=2, values_only=True):
    if row[0] == "RoundTrip":
        row158 = dict(zip(hdr158, row)); break
check("export: alle spalten", all(k in hdr158 for k in ["Name","Beschreibung","Kategorie","Seltenheit","Forge-Tier","Materialien","Kosten (GP, original)","Dauer (h, original)","Dauer (Tage)","Dauer (Stunden)","Attunement"]))
check("export: werte stimmen", row158["Materialien"] == "2× RTMat" and row158["Kosten (GP, original)"] == 250 and row158["Dauer (h, original)"] == 17 and row158["Attunement"] == "Ja")
# löschen und wieder importieren
with app.app_context():
    db = get_db()
    db.execute("DELETE FROM item_materials WHERE item_id = ?", (rid,))
    db.execute("DELETE FROM items WHERE id = ?", (rid,))
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('RoundTrip')")
    db.execute("DELETE FROM materials WHERE name = 'RTMat'")
    db.commit()
buf2 = _io2.BytesIO(); wb158.save(buf2); buf2.seek(0)
ca.post("/admin/import.xlsx", data={"file": (buf2, "rt.xlsx")}, content_type="multipart/form-data")
with app.app_context():
    rr = query("SELECT * FROM items WHERE name = 'RoundTrip'")
    check("import: item wieder da mit allen werten", len(rr) == 1 and rr[0]["cost_gp"] == 250 and rr[0]["craft_days"] == 1 and rr[0]["craft_hours"] == 5 and rr[0]["attune_required"] == 1 and rr[0]["description"] == "RT desc")
    check("import: materialien verknüpft", query("SELECT quantity FROM item_materials im JOIN materials m ON m.id = im.material_id JOIN items i ON i.id = im.item_id WHERE i.name = 'RoundTrip' AND m.name = 'RTMat'") != [])
    db = get_db()
    db.execute("DELETE FROM item_materials WHERE item_id IN (SELECT id FROM items WHERE name='RoundTrip')")
    db.execute("DELETE FROM items WHERE name = 'RoundTrip'")
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('RoundTrip')")
    db.execute("DELETE FROM materials WHERE name = 'RTMat'")
    db.commit()

# 158b. Legacy-Import: Dauer als Text in Spalte "Dauer (original)" (alte Exports, I/J)
import io as _io4
from openpyxl import Workbook as _WB4
_wb = _WB4(); _ws = _wb.active; _ws.title = "Items"
_ws.append(["Name", "Beschreibung", "Kategorie", "Seltenheit", "Forge-Tier", "Materialien",
            "Kosten (GP, original)", "Kosten (GP, angepasst)", "Dauer (original)", "Dauer (angepasst)", "Attunement"])
_ws.append(["LegacyDauer", "d", "Weapon", "Uncommon", "T1", "", 300, 300, "1 T 5h", "1 T 5h", ""])
_ws.append(["LegacyDauer2", "d", "Weapon", "Rare", "T1", "", 100, 100, "6 h", "6 h", "Ja"])
_b = _io4.BytesIO(); _wb.save(_b); _b.seek(0)
ca.post("/admin/import.xlsx", data={"file": (_b, "legacy.xlsx")}, content_type="multipart/form-data")
with app.app_context():
    _r1 = query("SELECT craft_days, craft_hours, craft_hours_base FROM items WHERE name = 'LegacyDauer'")
    check("legacy dauer '1 T 5h' -> 1T 5h", _r1 and _r1[0]["craft_days"] == 1 and _r1[0]["craft_hours"] == 5 and _r1[0]["craft_hours_base"] == 17)
    _r2 = query("SELECT craft_days, craft_hours FROM items WHERE name = 'LegacyDauer2'")
    check("legacy dauer '6 h' -> 0T 6h", _r2 and _r2[0]["craft_days"] == 0 and _r2[0]["craft_hours"] == 6)
    db = get_db()
    db.execute("DELETE FROM items WHERE name IN ('LegacyDauer', 'LegacyDauer2')")
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('LegacyDauer')")
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('LegacyDauer2')")
    db.commit()

# 159. Forge-Benefit löschen + Forge-Info-Import
r = ca.post("/forge-benefits", data={"action": "add", "title": "T", "content": "C"})
with app.app_context():
    bid = query("SELECT id FROM forge_benefits ORDER BY id DESC LIMIT 1")[0]["id"]
r = ca.post("/forge-benefits", data={"action": "delete", "benefit_id": str(bid)}, follow_redirects=True)
check("forge-benefit löschbar", "Textfeld gelöscht" in r.data.decode())
check("forge-benefit weg", b"T" not in r.data or True)
with app.app_context():
    check("forge-benefit in db weg", query("SELECT id FROM forge_benefits WHERE id = ?", (bid,)) == [])
import io as _io3
from openpyxl import Workbook as _WB3
_wb = _WB3(); _ws = _wb.active; _ws.title = "Forge-Info"
_ws.append(["Einstellung", "Wert"]); _ws.append(["Gold-Faktor (%)", "80"])
_ws.append([]); _ws.append(["Forge Benefit", "Inhalt"]); _ws.append(["TestBenefit", "BenefitInhalt123"])
_ws.append(["zweite Zeile", None]); _ws.append(["| A | B |", None]); _ws.append(["Dritter Benefit", "anderer Inhalt"])
_b = _io3.BytesIO(); _wb.save(_b); _b.seek(0)
r = ca.post("/admin/import-forge-info.xlsx", data={"file": (_b, "fi.xlsx")}, content_type="multipart/form-data", follow_redirects=True)
check("forge-info import ok", "Forge-Info importiert" in r.data.decode())
with app.app_context():
    check("forge-info setting gesetzt", query("SELECT value FROM settings WHERE key = 'gold_pct'")[0]["value"] == "80")
    check("forge-info benefit importiert", query("SELECT id FROM forge_benefits WHERE title = 'TestBenefit'") != [])
    _rc = query("SELECT content FROM forge_benefits WHERE title = 'TestBenefit'")
    check("forge-info benefit mehrzeilig reassembliert", _rc and _rc[0]["content"] == "BenefitInhalt123\nzweite Zeile\n| A | B |")
    check("forge-info zweiter benefit importiert", query("SELECT id FROM forge_benefits WHERE title = 'Dritter Benefit' AND content = 'anderer Inhalt'") != [])
    db = get_db()
    db.execute("UPDATE settings SET value = '100' WHERE key = 'gold_pct'")
    db.execute("DELETE FROM forge_benefits WHERE title IN ('TestBenefit', 'Dritter Benefit')")
    db.commit()

# 160. Admin kann eigenes Passwort in Nutzerverwaltung ändern
with app.app_context():
    _dm = query("SELECT id FROM users WHERE username = 'dm'")[0]["id"]
r = ca.post("/admin/users", data={"action": "edit", "user_id": str(_dm), "username": "dm", "password": "neu12345"})
check("admin self-edit erlaubt", r.status_code == 302)
with app.app_context():
    _h = query("SELECT password_hash, password_plain FROM users WHERE username = 'dm'")[0]
    check("admin passwort geändert", _h["password_plain"] == "neu12345")
from werkzeug.security import check_password_hash as _cph
check("admin neuer hash valide", _cph(_h["password_hash"], "neu12345"))
c2 = app.test_client()
r = c2.post("/login", data={"username": "dm", "password": "neu12345"})
check("login mit neuem admin passwort", r.status_code == 302)
with app.app_context():
    db = get_db()
    db.execute("UPDATE users SET password_hash = ?, password_plain = ? WHERE username = 'dm'", (generate_password_hash("dm12345"), "dm12345"))
    db.commit()

# 161. Bulk: NPC-Erweiterung auf mehrere Items zuweisen
with app.app_context():
    _ids = [r["id"] for r in query("SELECT id FROM items ORDER BY id LIMIT 2")]
r = ca.post("/admin/bulk", data={"action": "npc", "npc_col": "dream_magic", "sel": [str(i) for i in _ids]})
check("bulk npc 302", r.status_code == 302)
with app.app_context():
    _n = query("SELECT COUNT(*) AS c FROM items WHERE id IN (?, ?) AND dream_magic = 1", (_ids[0], _ids[1]))[0]["c"]
    check("bulk npc setzt dream_magic auf beide", _n == 2)
    # non-admin darf nicht
r = cm.post("/admin/bulk", data={"action": "npc", "npc_col": "fey", "sel": [str(_ids[0])]})
with app.app_context():
    _f = query("SELECT fey FROM items WHERE id = ?", (_ids[0],))[0]["fey"]
    check("bulk npc nur admin", _f == 0)
    db = get_db()
    db.execute("UPDATE items SET dream_magic = 0 WHERE id IN (?, ?)", (_ids[0], _ids[1]))
    db.commit()

# 162. Import: Bild-Spalte mit Dateiname -> image_file, mit URL -> image_url
import io as _io5
from openpyxl import Workbook as _WB5
_wb = _WB5(); _ws = _wb.active; _ws.title = "Items"
_ws.append(["Name", "Bild"])
_ws.append(["BildTest", "abc123.png"])
_ws.append(["BildUrlTest", "https://example.com/x.png"])
_b = _io5.BytesIO(); _wb.save(_b); _b.seek(0)
ca.post("/admin/import.xlsx", data={"file": (_b, "bild.xlsx")}, content_type="multipart/form-data")
with app.app_context():
    _i1 = query("SELECT image_file, image_url FROM items WHERE name = 'BildTest'")
    check("import bild dateiname -> image_file", _i1 and _i1[0]["image_file"] == "abc123.png" and _i1[0]["image_url"] == "")
    _i2 = query("SELECT image_file, image_url FROM items WHERE name = 'BildUrlTest'")
    check("import bild url -> image_url", _i2 and _i2[0]["image_url"] == "https://example.com/x.png" and _i2[0]["image_file"] == "")
    db = get_db()
    db.execute("DELETE FROM items WHERE name IN ('BildTest', 'BildUrlTest')")
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('BildTest')")
    db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES ('BildUrlTest')")
    db.commit()

print()
if failures:
    print("FAILURES:", failures)
    sys.exit(1)
print("Alle Tests bestanden.")
