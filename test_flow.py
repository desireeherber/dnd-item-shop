import os
import sys

os.environ["SECRET_KEY"] = "test-secret"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import app  # noqa: E402

app.config["TESTING"] = True
c = app.test_client()

failures = []


def check(label, cond):
    print(("PASS" if cond else "FAIL"), "-", label)
    if not cond:
        failures.append(label)


# 1. Index ohne Login
r = c.get("/")
check("index 200 ohne login", r.status_code == 200)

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
check("beschreibung aufklappbar", "<details" in body and "Beschreibung" in body)

# 10. Admin sieht alles incl. Namen und DM-Notiz
r = ca.get("/")
body = r.data.decode()
check("admin sieht verdeckten namen", "Auge des Lichs" in body)
check("admin sieht unsichtbares", "Trank der unsichtbaren Tranke" in body)
check("admin sieht dm-notiz", "Quest-Item für Kapitel 3" in body)

# 11. Filter: Material ODER
r = c.get("/?material=Mithril")
check("filter material ODER (mithril)", "Flammenschwert" in r.data.decode())
r = c.get("/?material=Spinnenseide")
check("filter material ODER (spinnenseide -> unsichtbar nicht Treffer)", "Flammenschwert" not in r.data.decode())

# 12. Filter: Material UND
r = c.get("/?mat_logic=and&material=Obsidianscherben&material=Essenz%20eines%20Lichs")
check("filter UND (2 materialien des verdeckten items -> platzhalter)", "Unbekanntes Item" in r.data.decode())
r = c.get("/?mat_logic=and&material=Obsidian&material=Essenz%20eines%20Lichs")
check("filter UND teilstring zaehlt nicht", "Unbekanntes Item" not in r.data.decode())
r = c.get("/?mat_logic=and&material=Mithril&material=Spinnenseide")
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

# 16. Merkliste
r = c.post("/wishlist/toggle/1", follow_redirects=True)
check("merkliste togglen", r.status_code == 200)
r = c.get("/me")
check("merkliste seite zeigt item", "Flammenschwert" in r.data.decode())

# 17. Anfrage senden
r = c.post("/request/1", data={"message": "Bitte für meinen Paladin!"}, follow_redirects=True)
check("anfrage senden", r.status_code == 200)
r = c.post("/request/1", data={"message": "doppelt"}, follow_redirects=True)
check("doppelte offene anfrage blockiert", b"bereits eine offene Anfrage" in r.data)

# 18. Anfrage bearbeiten + stornieren
r = c.get("/me")
import re
m = re.search(rb'/request/(\d+)/edit', r.data)
req_id = m.group(1).decode()
r = c.post(f"/request/{req_id}/edit", data={"message": "Korrigiert"}, follow_redirects=True)
check("anfrage bearbeiten", b"Korrigiert" in r.data)
r = c.post(f"/request/{req_id}/cancel", follow_redirects=True)
check("anfrage stornieren", b"Noch keine Anfragen" in r.data)

# 19. Admin sieht Anfrage + setzt Status
c.post("/request/1", data={"message": "Paladin-Anfrage"})
r = ca.get("/admin/requests")
check("admin sieht anfrage", b"Paladin-Anfrage" in r.data and b"aragorn" in r.data)
m = re.search(rb'/admin/requests/(\d+)/status', r.data)
rid = m.group(1).decode()
r = ca.post(f"/admin/requests/{rid}/status", data={"status": "angenommen"}, follow_redirects=True)
check("admin setzt status", b"angenommen" in r.data)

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

print()
if failures:
    print("FAILURES:", failures)
    sys.exit(1)
print("Alle Tests bestanden.")
