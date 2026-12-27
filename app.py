import html as html_module
import json
import io
import math
import os
import re
import secrets
import sqlite3
import zipfile
import uuid
from datetime import datetime
from functools import wraps

from flask import (
    Flask, Response, abort, flash, g, redirect, render_template, request,
    send_file, send_from_directory, session, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

import openpyxl
from openpyxl import Workbook

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
UPLOAD_DIR = os.path.join(INSTANCE_DIR, "uploads")
os.makedirs(INSTANCE_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

DATABASE = os.path.join(INSTANCE_DIR, "shop.db")
ALLOWED_IMAGE_EXT = {"png", "jpg", "jpeg", "gif", "webp"}

app = Flask(__name__)
app.jinja_env.globals["materials_text"] = None  # set after def

secret_file = os.path.join(INSTANCE_DIR, "secret_key")
if os.environ.get("SECRET_KEY"):
    app.secret_key = os.environ["SECRET_KEY"]
elif os.path.exists(secret_file):
    with open(secret_file) as f:
        app.secret_key = f.read().strip()
else:
    key = secrets.token_hex(32)
    with open(secret_file, "w") as f:
        f.write(key)
    app.secret_key = key

OFFICIAL_RARITIES = [
    "Common", "Uncommon", "Rare", "Very Rare", "Legendary", "Artifact",
]
RARITY_MIGRATION = {
    "Gewöhnlich": "Common", "Ungewöhnlich": "Uncommon", "Selten": "Rare",
    "Sehr selten": "Very Rare", "Legendär": "Legendary", "Artefakt": "Artifact",
}

MAX_MATERIALS = 3
OFFICIAL_CATEGORIES = [
    "Ammunition", "Armor", "Potion", "Ring", "Rod", "Scroll",
    "Shield", "Staff", "Wand", "Weapon", "Wondrous Item", "Heritage Item",
]
HERITAGE_CATEGORY = "Heritage Item"


@app.template_filter("desc_html")
def desc_html(text):
    """Escape description, then render pipe-table blocks as HTML tables."""
    out = []
    in_table = False
    first_row = False
    for line in (text or "").split("\n"):
        s = line.strip()
        if "|" in s and len([c for c in s.strip("|").split("|") if True]) >= 1 and s.count("|") >= 1 and (s.startswith("|") or s.count("|") >= 2 or s.endswith("|")):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(set(c) <= set("-: ") and c for c in cells):
                continue
            if not in_table:
                out.append('<table class="desc-table">')
                in_table = True
                first_row = True
            tag = "th" if first_row else "td"
            first_row = False
            out.append("<tr>" + "".join(f"<{tag}>{html_module.escape(c)}</{tag}>" for c in cells) + "</tr>")
        else:
            if in_table:
                out.append("</table>")
                in_table = False
            out.append(html_module.escape(line))
    if in_table:
        out.append("</table>")
    result = "\n".join(out)
    result = re.sub(
        r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
        lambda m: f'<a href="{m.group(2)}" target="_blank" rel="noopener noreferrer">{m.group(1)}</a>',
        result,
    )
    result = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", result)
    result = re.sub(r"__([^_]+)__", r"<u>\1</u>", result)
    result = re.sub(r"~~([^~]+)~~", r"<s>\1</s>", result)
    result = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?![*])", r"<em>\1</em>", result)
    return result


def get_db():
    if "db" not in g:
        os.makedirs(os.path.dirname(DATABASE), exist_ok=True)
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL DEFAULT '',
            password_plain TEXT NOT NULL DEFAULT '',
            is_admin INTEGER NOT NULL DEFAULT 0,
            is_manager INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS rarities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            sort_order INTEGER NOT NULL,
            custom INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS catalog_categories (
            name TEXT PRIMARY KEY
        );
        CREATE TABLE IF NOT EXISTS materials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            rarity TEXT NOT NULL DEFAULT 'normal'
        );
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            rarity_id INTEGER REFERENCES rarities(id),
            category TEXT NOT NULL DEFAULT '',
            cost_gp INTEGER,
            craft_days INTEGER NOT NULL DEFAULT 0,
            craft_hours REAL NOT NULL DEFAULT 0,
            attune_required INTEGER NOT NULL DEFAULT 0,
            weight TEXT NOT NULL DEFAULT '',
            image_url TEXT NOT NULL DEFAULT '',
            dm_note TEXT NOT NULL DEFAULT '',
            hidden INTEGER NOT NULL DEFAULT 0,
            invisible INTEGER NOT NULL DEFAULT 0,
            image_file TEXT NOT NULL DEFAULT '',
            released INTEGER NOT NULL DEFAULT 0,
            forge_tier INTEGER NOT NULL DEFAULT 1,
            checked INTEGER NOT NULL DEFAULT 0,
            celestial INTEGER NOT NULL DEFAULT 0,
            teleportation INTEGER NOT NULL DEFAULT 0,
            communication INTEGER NOT NULL DEFAULT 0,
            druidic_magic INTEGER NOT NULL DEFAULT 0,
            dream_magic INTEGER NOT NULL DEFAULT 0,
            underworld INTEGER NOT NULL DEFAULT 0,
            fiend INTEGER NOT NULL DEFAULT 0,
            fey INTEGER NOT NULL DEFAULT 0,
            cost_gp_base INTEGER,
            craft_hours_base INTEGER,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS forge_workers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            section TEXT NOT NULL,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS forge_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            worker_id INTEGER NOT NULL REFERENCES forge_workers(id) ON DELETE CASCADE,
            y INTEGER NOT NULL, m INTEGER NOT NULL, d INTEGER NOT NULL,
            start_hour INTEGER NOT NULL, duration INTEGER NOT NULL, title TEXT NOT NULL,
            sections TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS item_classes (
            item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            class_name TEXT NOT NULL,
            PRIMARY KEY (item_id, class_name)
        );
        CREATE TABLE IF NOT EXISTS item_materials (
            item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
            quantity INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY (item_id, material_id)
        );
        CREATE TABLE IF NOT EXISTS wishlist (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            PRIMARY KEY (user_id, item_id)
        );
        CREATE TABLE IF NOT EXISTS deleted_items (
            name TEXT PRIMARY KEY
        );
        CREATE TABLE IF NOT EXISTS forge_benefits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL DEFAULT '',
            content TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL DEFAULT ''
        );
        """
    )
    cols = [r["name"] for r in db.execute("PRAGMA table_info(items)").fetchall()]
    if "class_restrictions" not in cols:
        db.execute("ALTER TABLE items ADD COLUMN class_restrictions TEXT NOT NULL DEFAULT ''")
    if "sections" not in [r["name"] for r in db.execute("PRAGMA table_info(forge_tasks)").fetchall()]:
        db.execute("ALTER TABLE forge_tasks ADD COLUMN sections TEXT NOT NULL DEFAULT ''")
    for _c in ("teleportation", "communication", "druidic_magic", "dream_magic", "underworld"):
        if _c not in cols:
            db.execute(f"ALTER TABLE items ADD COLUMN {_c} INTEGER NOT NULL DEFAULT 0")
    if "image_file" not in cols:
        db.execute("ALTER TABLE items ADD COLUMN image_file TEXT NOT NULL DEFAULT ''")
    ucols = [r["name"] for r in db.execute("PRAGMA table_info(users)").fetchall()]
    if "password_plain" not in ucols:
        db.execute("ALTER TABLE users ADD COLUMN password_plain TEXT NOT NULL DEFAULT ''")
    if "is_manager" not in ucols:
        db.execute("ALTER TABLE users ADD COLUMN is_manager INTEGER NOT NULL DEFAULT 0")
    if "released" not in cols:
        db.execute("ALTER TABLE items ADD COLUMN released INTEGER NOT NULL DEFAULT 0")
    if "forge_tier" not in cols:
        db.execute("ALTER TABLE items ADD COLUMN forge_tier INTEGER NOT NULL DEFAULT 1")
    if "checked" not in cols:
        db.execute("ALTER TABLE items ADD COLUMN checked INTEGER NOT NULL DEFAULT 0")
    for col in ("celestial", "fiend", "fey"):
        if col not in cols:
            db.execute(f"ALTER TABLE items ADD COLUMN {col} INTEGER NOT NULL DEFAULT 0")
    if not query_one("SELECT value FROM settings WHERE key = 'gold_pct'") and query_one("SELECT value FROM settings WHERE key = 'gold_factor'"):
        for old, new in (("gold_factor", "gold_pct"), ("time_factor", "time_pct")):
            try:
                n, d = query_one("SELECT value FROM settings WHERE key = ?", (old,))["value"].split("/")
                pct = round(int(n) * 100 / int(d))
            except Exception:
                pct = 100
            db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (new, str(pct)))
    m_cols = [r["name"] for r in db.execute("PRAGMA table_info(materials)").fetchall()]
    if "rarity" not in m_cols:
        db.execute("ALTER TABLE materials ADD COLUMN rarity TEXT NOT NULL DEFAULT 'normal'")
    u_cols = [r["name"] for r in db.execute("PRAGMA table_info(users)").fetchall()]
    if "see_invisible" not in u_cols:
        db.execute("ALTER TABLE users ADD COLUMN see_invisible INTEGER NOT NULL DEFAULT 0")
    fb_cols = [r["name"] for r in db.execute("PRAGMA table_info(forge_benefits)").fetchall()]
    if "hidden" not in fb_cols:
        db.execute("ALTER TABLE forge_benefits ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0")
    if "title" not in fb_cols:
        db.execute("ALTER TABLE forge_benefits ADD COLUMN title TEXT NOT NULL DEFAULT ''")
    im_cols = [r["name"] for r in db.execute("PRAGMA table_info(item_materials)").fetchall()]
    if "quantity" not in im_cols:
        db.execute("ALTER TABLE item_materials ADD COLUMN quantity INTEGER NOT NULL DEFAULT 1")
    if not query_one("SELECT value FROM settings WHERE key = 'released_default_migrated'"):
        db.execute("UPDATE items SET released = 1 WHERE released = 0")
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('released_default_migrated', '1')")
    if not query_one("SELECT value FROM settings WHERE key = 'fix_newseed_desc_rarity_v1'"):
        # explicit-change-ok: nur die soeben neu geseedeten Items (User-Request)
        _names = ['Pendant of Prismatic Protection', "Pendant of Thieves' Sight", 'Pendants of Belonging', 'Pisces Shield', 'Relentless Bulwark', 'Reliquary of Holy Memories', "Ring of Healer's Heroism", 'Ring of Rituals', 'Ring of Stolen Alacrity', 'Ring of the Diving Bird', 'Ring of the Orator', 'Rod of Retribution', "Seeker's Compass", "Shadowed Thieves' Tools", 'Shatterspike', 'Silver Eagle Studded Cuirass', "Sir Varion's Helm", "Sir Varion's Shield", 'Skymetal Shield', 'Songsteel Armor', 'Songsteel Shield', 'Songsteel Weapon', 'Spellpiercing Wand', 'Spiked Shield', 'Staff of the Dream Shepherd', "Talyard the Great's Wand of Power", 'Tether Tearer', 'Time Splitter', 'Wing Crest Shield']
        for _n in _names:
            db.execute("UPDATE items SET description = '', rarity_id = (SELECT id FROM rarities WHERE name = 'Uncommon') WHERE name = ?", (_n,))
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('fix_newseed_desc_rarity_v1', '1')")
    if not query_one("SELECT value FROM settings WHERE key = 'special_material_rarity_v1'"):
        # explicit-change-ok: "Special Material" als Seltenheit 'special' markieren
        db.execute("UPDATE materials SET rarity = 'very_special' WHERE name = 'Special Material' OR rarity = 'special'")
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('special_material_rarity_v1', '1')")
    if not query_one("SELECT value FROM settings WHERE key = 'split_special_rarity_v1'"):
        db.execute("UPDATE materials SET rarity = 'very_special' WHERE rarity = 'special'")
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('split_special_rarity_v1', '1')")
    if not query_one("SELECT value FROM settings WHERE key = 'classes_english_v1'"):
        # explicit-change-ok: German class names -> English
        for _de, _en in CLASS_DE_EN.items():
            db.execute("UPDATE item_classes SET class_name = ? WHERE class_name = ?", (_en, _de))
            db.execute("UPDATE items SET class_restrictions = REPLACE(class_restrictions, ?, ?) WHERE class_restrictions LIKE ?",
                       (_de, _en, "%" + _de + "%"))
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('classes_english_v1', '1')")
    if not query_one("SELECT value FROM settings WHERE key = 'tombstone_deleted_seeds_v1'"):
        for _n in ("Covolt Dagger", "Frozen Dagger"):
            db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES (?)", (_n,))
            db.execute("DELETE FROM items WHERE name = ?", (_n,))
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('tombstone_deleted_seeds_v1', '1')")
    if not query_one("SELECT value FROM settings WHERE key = 'explicit_delete_plus1waffe_v2'"):
        # explicit-delete-ok: vom Nutzer explizit angefordert ("+1 Waffe" aus DB entfernen)
        db.execute("DELETE FROM wishlist WHERE item_id IN (SELECT id FROM items WHERE name = '+1 Waffe')")
        db.execute("DELETE FROM item_materials WHERE item_id IN (SELECT id FROM items WHERE name = '+1 Waffe')")
        db.execute("DELETE FROM items WHERE name = '+1 Waffe'")
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('explicit_delete_plus1waffe_v2', '1')")
    if not query_one("SELECT value FROM settings WHERE key = 'release_visible_v1'"):
        db.execute("UPDATE items SET released = 1 WHERE invisible = 0")
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('release_visible_v1', '1')")
    if "cost_gp_base" not in cols:
        db.execute("ALTER TABLE items ADD COLUMN cost_gp_base INTEGER")
        db.execute("ALTER TABLE items ADD COLUMN craft_hours_base INTEGER")
        db.execute("UPDATE items SET cost_gp_base = cost_gp, "
                   "craft_hours_base = CAST(CEIL(craft_days * 12 + craft_hours) AS INTEGER)")
    for old, new in RARITY_MIGRATION.items():
        db.execute("UPDATE rarities SET name = ? WHERE name = ? AND custom = 0", (new, old))
    for i, name in enumerate(OFFICIAL_RARITIES, start=1):
        db.execute(
            "INSERT OR IGNORE INTO rarities (name, sort_order, custom) VALUES (?, ?, 0)",
            (name, i),
        )
    admin_pw = os.environ.get("ADMIN_PASSWORD", "dm12345")
    db.execute(
        "INSERT OR IGNORE INTO users (username, password_hash, password_plain, is_admin) VALUES (?, ?, ?, 1)",
        ("dm", generate_password_hash(admin_pw), admin_pw),
    )
    for key, val in (("gold_pct", "100"), ("time_pct", "100"), ("invisible_min_tier", "1"),
                     ("show_celestial", "0"), ("show_fiend", "0"), ("show_fey", "0"),
                     ("upgrade_teleportation", "0"), ("upgrade_communication", "0"),
                     ("upgrade_druidic_magic", "0"), ("upgrade_dream_magic", "0"),
                     ("manager_see_hidden", "0"), ("manager_see_invisible", "0")):
        db.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, val))
    uncommon = query_one("SELECT id FROM rarities WHERE name = 'Uncommon'")
    seed_items = [
        ("Bracers of Defense", "Sturdy bracers that grant a bonus to Armor Class while wearing no armor. (Placeholder text – edit in admin.)"),
        ("Circlet of Blasting", "A silver circlet that can channel stored force into a blast of force damage. (Placeholder text – edit in admin.)"),
        ("Gauntlets of Ogre Power", "Iron gauntlets that make the wearer's Strength score 19 while worn. (Placeholder text – edit in admin.)"),
        ("Gem of Seeing", "A cut gemstone that lets the holder see invisible creatures and objects for a limited time per day. (Placeholder text – edit in admin.)"),
        ("Gloves of Missile Snaring", "Gloves that catch and hold incoming ranged projectiles before they hit. (Placeholder text – edit in admin.)"),
        ("Goggles of Night", "Goggles that grant darkvision to the wearer while they are on. (Placeholder text – edit in admin.)"),
        ("Lantern of Revealing", "A hooded lantern whose light exposes invisible creatures and objects. (Placeholder text – edit in admin.)"),
        ("Pearl of Power", "A milky pearl that restores a spellcaster's expended spell slot when crushed. (Placeholder text – edit in admin.)"),
        ("Periapt of Health", "An amulet that makes the wearer immune to disease and poison. (Placeholder text – edit in admin.)"),
        ("Stone of Good Luck", "A small agate that grants a small bonus to rolls while carried. (Placeholder text – edit in admin.)"),
    ]
    for name, desc in seed_items:
        if not query_one("SELECT id FROM items WHERE name = ?", (name,)):
            db.execute(
                "INSERT INTO items (name, description, rarity_id, category, forge_tier) "
                "VALUES (?, ?, ?, 'Wondrous Item', 1)",
                (name, desc, uncommon["id"] if uncommon else None),
            )
    # name, description, rarity name, category, attunement, invisible
    seed_items_t1 = [
        ("+1 Shield", "A sturdy shield with a +1 bonus to Armor Class. (Placeholder text – edit in admin.)", "Uncommon", "Shield", 0, 0),
        ("Ring of Protection", "A ring that grants a +1 bonus to Armor Class and saving throws. (Placeholder text – edit in admin.)", "Rare", "Ring", 0, 0),
        ("Mithral Weapon", "A weapon forged from mithral: lightweight and never rusts. (Placeholder text – edit in admin.)", "Uncommon", "Weapon", 0, 0),
        ("Boomerang Shield", "A light shield that returns to the thrower's hand. (Placeholder text – edit in admin.)", "Uncommon", "Shield", 0, 0),
        ("Bracers of Archery", "Bracers that add a bonus to damage with ranged weapon attacks. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 1, 0),
        ("Brooch of Shielding", "A brooch that can absorb a hit as a reaction, granting resistance. (Placeholder text – edit in admin.)", "Rare", "Wondrous Item", 0, 0),
        ("Deck of Illusions", "A deck whose cards create vivid illusions when drawn. (Placeholder text – edit in admin.)", "Rare", "Wondrous Item", 0, 0),
        ("Driftglobe", "A floating globe that sheds bright light and can be commanded to move. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 0, 0),
        ("Emerald Pen", "A pen that never runs dry and can sketch ideas into being. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 0, 0),
        ("Eyes of Charming", "Spectacles that let the wearer cast charm effects. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 1, 0),
        ("Eyes of Minute Seeing", "Spectacles that grant advantage on sight checks for tiny details. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 1, 0),
        ("Eyes of the Eagle", "Spectacles that grant keen vision over long distances. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 1, 0),
        ("Figurine of Wondrous Power (Silver Raven)", "A tiny silver raven that animates into a flying mount. (Placeholder text – edit in admin.)", "Rare", "Wondrous Item", 0, 0),
        ("Finder's Goggles", "Goggles that help spot hidden doors, traps and secret marks. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 1, 0),
        ("Guardian Emblem", "A holy symbol that channels protective divine power. Requires attunement by a cleric or paladin. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 1, 0),
        ("Helm of Awareness", "A helm that prevents the wearer from being surprised. (Placeholder text – edit in admin.)", "Uncommon", "Armor", 0, 0),
        ("Helm of Telepathy", "A helm that allows telepathic communication. Requires attunement. (Placeholder text – edit in admin.)", "Rare", "Armor", 1, 1),
        ("Javelin of Lightning", "A javelin that crackles with lightning and can be thrown for a bolt. (Placeholder text – edit in admin.)", "Uncommon", "Weapon", 0, 0),
        ("Mind Sharpener", "A whetstone that keeps a spellcaster's focus razor-sharp. Requires attunement by a spellcaster. (Placeholder text – edit in admin.)", "Rare", "Wondrous Item", 1, 0),
        ("Quiver of Ehlonna", "An enchanted quiver holding many arrows in a small space. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 0, 0),
        ("Returning Weapon", "A thrown weapon that flies back to the wielder's hand. (Placeholder text – edit in admin.)", "Uncommon", "Weapon", 0, 0),
        ("Ring of Jumping", "A ring that greatly enhances the wearer's leaps. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Ring", 1, 0),
        ("Ring of Puzzler's Wit", "A ring that sharpens the wearer's mind for riddles and investigation. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Ring", 1, 0),
        ("Ring of Swimming", "A ring that lets the wearer swim at double speed. (Placeholder text – edit in admin.)", "Uncommon", "Ring", 0, 0),
        ("Ring of Water Walking", "A ring that lets the wearer walk across water. (Placeholder text – edit in admin.)", "Uncommon", "Ring", 0, 0),
        ("Scaled Ornament (Slumbering)", "An ornate bauble containing a slumbering dragon spirit. Requires attunement when awakened. (Placeholder text – edit in admin.)", "Rare", "Wondrous Item", 1, 0),
        ("Dragon's Wrath Weapon (Slumbering)", "A weapon bonded to a slumbering dragon's power. Requires attunement when awakened. (Placeholder text – edit in admin.)", "Legendary", "Weapon", 1, 0),
        ("Sending Stones", "A pair of stones that let two holders whisper to each other. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 0, 0),
        ("Serpent Scale Armor", "Light armor crafted from serpent scales. (Placeholder text – edit in admin.)", "Uncommon", "Armor", 0, 0),
        ("Spell Gem (Lapis Lazuli)", "A gem that can store a spell for later casting. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 0, 0),
        ("Spell-Refueling Ring", "A ring that restores expended spell slots. Requires attunement by a spellcaster. (Placeholder text – edit in admin.)", "Rare", "Ring", 1, 0),
        ("Wand of Magic Detection", "A wand that senses magic in its area. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Wand", 1, 0),
        ("Wand of Magic Missiles", "A wand that fires magic missiles without components. (Placeholder text – edit in admin.)", "Uncommon", "Wand", 0, 0),
        ("Wand of Secrets", "A wand that reveals hidden doors and traps. (Placeholder text – edit in admin.)", "Uncommon", "Wand", 0, 0),
        ("Wand of the War Mage", "A wand that bolsters the wielder's spell attacks. Requires attunement by a spellcaster. (Placeholder text – edit in admin.)", "Uncommon", "Wand", 1, 0),
        ("Wand of Web", "A wand that conjures thick webs. Requires attunement by a spellcaster. (Placeholder text – edit in admin.)", "Uncommon", "Wand", 1, 0),
        ("Weapon of Warning", "A weapon that alerts its wielder to danger. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Weapon", 1, 0),
        ("Amulet of the Drunkard", "An amulet favored by hearty drinkers. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 0, 0),
        ("Brawler's Ring", "A ring that boosts unarmed strikes. (Placeholder text – edit in admin.)", "Uncommon", "Ring", 0, 0),
        ("Clockwork Faefly", "A tiny clockwork creature that follows its owner. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 1, 0),
        ("Cooperative Blade", "A blade that rewards fighting alongside allies. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Weapon", 1, 0),
        ("Covolt Dagger", "A dagger tied to a raven's cunning. (Placeholder text – edit in admin.)", "Uncommon", "Weapon", 0, 0),
        ("Earrings of Eclipse", "Earrings that dim the light around the wearer. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 0, 0),
        ("Echo Stone", "A stone that repeats spoken words. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 0, 0),
        ("Familiar's Collar", "A collar that binds a familiar to its master. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 1, 0),
        ("Felling Greataxe", "A greataxe that hacks through wood and bone alike. (Placeholder text – edit in admin.)", "Uncommon", "Weapon", 0, 0),
        ("Feywatch Shield", "A shield painted with fey sigils of warding. (Placeholder text – edit in admin.)", "Uncommon", "Shield", 0, 0),
        ("Fireweaver Gloves", "Gloves that weave fire into spells. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 1, 0),
        ("Focus Circlet", "A circlet that sharpens concentration. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 1, 0),
        ("Frozen Dagger", "A dagger of ever-cold ice. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Weapon", 1, 0),
        ("Gloves of Storing", "Gloves with a small extradimensional pouch. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 0, 0),
        ("Headband of Intellect", "A headband that raises the wearer's Intellect to 19. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 1, 0),
        ("Instant Door", "A small door-shaped charm that opens a portal. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 0, 0),
        ("Life Tether Ankh", "An ankh that anchors the wearer's life force. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 0, 0),
        ("Locksmith's Bane", "A charm that frustrates lockpickers. (Placeholder text – edit in admin.)", "Uncommon", "Wondrous Item", 0, 0),
        ("Mockingblade", "A blade that mocks its wielder's misses. Requires attunement. (Placeholder text – edit in admin.)", "Uncommon", "Weapon", 1, 0),
        ("Pendant of Prismatic Protection", "", "Uncommon", "Wondrous Item", 0, 0),
        ("Pendant of Thieves' Sight", "", "Uncommon", "Wondrous Item", 0, 0),
        ("Pendants of Belonging", "", "Uncommon", "Wondrous Item", 0, 0),
        ("Pisces Shield", "", "Uncommon", "Shield", 0, 0),
        ("Reliquary of Holy Memories", "", "Uncommon", "Wondrous Item", 1, 0),
        ("Relentless Bulwark", "", "Uncommon", "Shield", 1, 0),
        ("Ring of Healer's Heroism", "", "Uncommon", "Ring", 1, 0),
        ("Ring of Rituals", "", "Uncommon", "Ring", 0, 0),
        ("Ring of Stolen Alacrity", "", "Uncommon", "Ring", 0, 0),
        ("Ring of the Diving Bird", "", "Uncommon", "Ring", 0, 0),
        ("Ring of the Orator", "", "Uncommon", "Ring", 1, 0),
        ("Rod of Retribution", "", "Uncommon", "Rod", 1, 0),
        ("Seeker's Compass", "", "Uncommon", "Wondrous Item", 0, 0),
        ("Shadowed Thieves' Tools", "", "Uncommon", "Wondrous Item", 0, 0),
        ("Shatterspike", "", "Uncommon", "Weapon", 1, 0),
        ("Silver Eagle Studded Cuirass", "", "Uncommon", "Armor", 1, 0),
        ("Sir Varion's Helm", "", "Uncommon", "Armor", 0, 0),
        ("Sir Varion's Shield", "", "Uncommon", "Shield", 1, 0),
        ("Skymetal Shield", "", "Uncommon", "Shield", 1, 0),
        ("Songsteel Armor", "", "Uncommon", "Armor", 0, 0),
        ("Songsteel Shield", "", "Uncommon", "Shield", 0, 0),
        ("Songsteel Weapon", "", "Uncommon", "Weapon", 0, 0),
        ("Spellpiercing Wand", "", "Uncommon", "Wand", 1, 0),
        ("Spiked Shield", "", "Uncommon", "Shield", 1, 0),
        ("Staff of the Dream Shepherd", "", "Uncommon", "Staff", 1, 0),
        ("Talyard the Great's Wand of Power", "", "Uncommon", "Wand", 0, 0),
        ("Tether Tearer", "", "Uncommon", "Weapon", 0, 0),
        ("Time Splitter", "", "Uncommon", "Wondrous Item", 1, 0),
        ("Wing Crest Shield", "", "Uncommon", "Shield", 1, 0),
    ]
    if not query_one("SELECT id FROM rarities WHERE name = 'Varies'"):
        db.execute("INSERT INTO rarities (name, sort_order) VALUES ('Varies', 6)")
    rarity_ids = {r["name"]: r["id"] for r in query("SELECT id, name FROM rarities")}
    for _c in OFFICIAL_CATEGORIES:
        db.execute("INSERT OR IGNORE INTO catalog_categories (name) VALUES (?)", (_c,))
    tombstones = {r["name"] for r in query("SELECT name FROM deleted_items")}
    for row in seed_items_t1:
        name, desc, rname, cat, attune, invis = row[:6]
        tier = row[6] if len(row) > 6 else 1
        if name in tombstones:
            continue
        if not query_one("SELECT id FROM items WHERE name = ?", (name,)):
            db.execute(
                "INSERT INTO items (name, description, rarity_id, category, forge_tier, "
                "attune_required, invisible) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (name, desc, rarity_ids.get(rname), cat, tier, attune, invis),
            )
    for row in seed_items_rare:
        name, desc, rname, cat, attune, tier = row[:6]
        mats = row[6] if len(row) > 6 else []
        dm_note = row[7] if len(row) > 7 else ""
        if name in tombstones:
            continue
        if not query_one("SELECT id FROM items WHERE name = ?", (name,)):
            cur = db.execute(
                "INSERT INTO items (name, description, rarity_id, category, forge_tier, "
                "attune_required, invisible, dm_note) VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
                (name, desc, rarity_ids.get(rname), cat, tier, attune, dm_note),
            )
            for m in mats:
                mname, mqty = (m if isinstance(m, tuple) else (m, 1))
                db.execute("INSERT OR IGNORE INTO materials (name) VALUES (?)", (mname,))
                mid = query_one("SELECT id FROM materials WHERE name = ?", (mname,))["id"]
                db.execute("INSERT OR IGNORE INTO item_materials (item_id, material_id, quantity) VALUES (?, ?, ?)", (cur.lastrowid, mid, mqty))
    db.commit()


seed_items_rare = [
    # (name, description, rarity, category, attune, forge_tier) – add-only, empty desc
    ("Amulet of Health", "", "Rare", "Wondrous Item", 1, 2),
    ("Amulet of Incineration", "", "Rare", "Wondrous Item", 1, 2),
    ("Amulet of Primal Wisdom", "", "Rare", "Wondrous Item", 1, 2),
    ("Arcanist Gauntlets", "", "Rare", "Wondrous Item", 1, 2),
    ("Armor, +1", "", "Rare", "Armor", 0, 2),
    ("Arrow-Catching Shield", "", "Rare", "Shield", 1, 1),
    ("Aurum and Argentum", "", "Rare", "Wondrous Item", 0, 1),
    ("Band of Fruitfulness", "", "Rare", "Ring", 1, 2),
    ("Bane Weapon", "", "Rare", "Weapon", 1, 1),
    ("Basco's Handy Bangle", "", "Rare", "Wondrous Item", 0, 2),
    ("Battering Shield", "", "Rare", "Shield", 1, 1),
    ("Beads of Meditation", "", "Rare", "Wondrous Item", 1, 1),
    ("Belt of Dwarvenkind", "", "Rare", "Wondrous Item", 1, 2),
    ("Belt of the Berserker", "", "Rare", "Wondrous Item", 1, 1),
    ("Bowl of Commanding Water Elementals", "", "Rare", "Wondrous Item", 0, 2),
    ("Bracer of Flying Daggers", "", "Rare", "Wondrous Item", 1, 1),
    ("Bracers of Celerity", "", "Rare", "Wondrous Item", 1, 1),
    ("Brazier of Commanding Fire Elementals", "", "Rare", "Wondrous Item", 0, 2),
    ("Breastplate of Balance", "", "Rare", "Armor", 1, 1),
    # (name, desc, rarity, category, attune, forge_tier[, materials])
    ("Censer of Controlling Air Elementals", "", "Rare", "Wondrous Item", 0, 2, ["Special Material"]),
    ("Chime of Opening", "", "Rare", "Wondrous Item", 0, 2),
    ("Chimeric Collar", "", "Rare", "Wondrous Item", 0, 2, ["Special Material"]),
    ("Clockwork Healerbee", "", "Rare", "Wondrous Item", 1, 1, ["Soulgem"]),
    ("Club of Unconsciousness", "", "Rare", "Weapon", 1, 1),
    ("Coldsnap", "", "Rare", "Weapon", 1, 1),
    ("Contingency Band", "", "Rare", "Ring", 0, 2),
    ("Crest of the Sacred Flame", "", "Rare", "Wondrous Item", 1, 2),
    ("Crown of the Wrath Bringer", "", "Rare", "Armor", 1, 2, ["Dreamshard"]),
    ("Dagger of Blindsight", "", "Rare", "Weapon", 1, 2),
    ("Dead Ringer", "", "Rare", "Ring", 0, 2),
    ("Death Knell", "", "Rare", "Wondrous Item", 1, 2),
    ("Devotee's Censer", "", "Rare", "Wondrous Item", 1, 1),
    ("Dimensional Shackles", "", "Rare", "Wondrous Item", 0, 2, ["Spellfyre Crystal"]),
    ("Diviner's Dice", "", "Rare", "Wondrous Item", 1, 2, ["Mithral", "Arcane Crystal"]),
    ("Dragon Slayer", "", "Rare", "Weapon", 0, 2),
    ("Dragon's Wrath Weapon", "", "Rare", "Weapon", 1, 2),
    ("Dragon-Touched Focus", "", "Rare", "Wondrous Item", 1, 2),
    ("Dream Saber", "", "Rare", "Weapon", 1, 2, ["Dreamshard"]),
    ("Elven Chain", "", "Rare", "Armor", 0, 2, ["Mithral"]),
    ("Faeflame Torch", "", "Rare", "Wondrous Item", 0, 2, ["Feygem"]),
    ("Figurine of Wondrous Power (Bronze Griffon)", "", "Rare", "Wondrous Item", 0, 2, ["Soulgem"]),
    ("Figurine of Wondrous Power (Golden Lions)", "", "Rare", "Wondrous Item", 0, 1, ["Soulgem"]),
    ("Figurine of Wondrous Power (Marble Elephant)", "", "Rare", "Wondrous Item", 0, 1, ["Soulgem"]),
    ("Figurine of Wondrous Power (Onyx Dog)", "", "Rare", "Wondrous Item", 0, 2, ["Soulgem"]),
    ("Figurine of Wondrous Power (Serpentine Owl)", "", "Rare", "Wondrous Item", 0, 2, ["Soulgem", "Elemental Gem (Blue Sapphire)"]),
    ("Flame Tongue", "", "Rare", "Weapon", 1, 2, ["Mithral", "Arcane Crystal"]),
    ("Focus Breaker", "", "Rare", "Weapon", 1, 2, ["Mithral", "Arcane Crystal"]),
    ("Folding Boat", "", "Rare", "Wondrous Item", 0, 2, ["Mithral"]),
    ("Force Gauntlet", "", "Rare", "Wondrous Item", 1, 2, ["Mithral", "Arcane Crystal"]),
    ("Galder's Bubble Pipe", "", "Rare", "Wondrous Item", 1, 1, ["Arcane Crystal"]),
    ("Gambler's Coin", "", "Rare", "Wondrous Item", 1, 1, ["Mithral"]),
    ("Ghost Armor", "", "Rare", "Armor", 1, 2, ["Mithral", "Dreamshard"],
     "Wenn du deinen Zug in einem Objekt beendest, wirst du am nächsten freien Platz herausgeschleudert."),
    ("Giant Slayer", "", "Rare", "Weapon", 0, 2, ["Mithral"]),
    ("Giantcraft Ambusher", "", "Rare", "Weapon", 1, 1),
    ("Glimmering Moonbow", "", "Rare", "Weapon", 1, 2),
    ("Heavenly Chalice", "", "Rare", "Wondrous Item", 0, 2, ["Mithral"]),
    ("Helm of Heroes", "", "Rare", "Armor", 0, 2, ["Special Material", "Mithral"]),
    ("Helmsman's Shelter", "", "Rare", "Wondrous Item", 1, 2),
    ("Horn of Battle's Call", "", "Rare", "Wondrous Item", 0, 2, ["Special Material"]),
    ("Horn of Blasting", "", "Rare", "Wondrous Item", 0, 2, ["Arcane Crystal"]),
    ("Ioun Stone", "", "Rare", "Wondrous Item", 1, 2, ["Special Material"]),
    ("Kempdomr Axe", "", "Rare", "Weapon", 1, 2),
    ("Mace of Smiting", "", "Rare", "Weapon", 0, 2, ["Adamantine"]),
    ("Mace of the Priest", "", "Rare", "Weapon", 1, 2, ["Mithral"],
     "Attunement nur für Kleriker, Druiden oder Paladine."),
    ("Mage Breaker", "", "Rare", "Weapon", 0, 2, ["Arcane Crystal", "Mithral"]),
    ("Mageplate Ring", "", "Rare", "Ring", 1, 2, ["Arcane Crystal", "Mithral"]),
    ("Masks of the Sacred Beasts (Hawk)", "", "Rare", "Wondrous Item", 1, 2),
    ("Mithral Armor", "", "Uncommon", "Armor", 0, 1, [("Mithral", 2)]),
    ("Mithral Armor +1", "", "Rare", "Armor", 0, 2, [("Mithral", 2), "Arcane Crystal"]),
    ("Mizzium Armor", "", "Rare", "Armor", 0, 2, ["Mithral", "Adamantine"]),
    ("Mosshide Troll Belt", "", "Rare", "Wondrous Item", 1, 2, ["Special Material"]),
    ("Pariah's Shield", "", "Rare", "Shield", 1, 2, ["Aegis Rune"]),
    ("Peregrine Spear", "", "Rare", "Weapon", 0, 2, ["Mithral"]),
    ("Phase Axe", "", "Rare", "Weapon", 1, 1, ["Arcane Crystal"]),
    ("Prismatic Rune", "", "Rare", "Wondrous Item", 1, 2, ["Arcane Crystal"]),
    ("Radiant Defender", "", "Rare", "Shield", 1, 2, ["Aegis Rune"]),
    ("Reap and Sew", "", "Rare", "Weapon", 1, 2, ["Arcane Crystal"]),
    ("Redeemer's Regards", "", "Rare", "Wondrous Item", 1, 2, ["Starry Shard"]),
    ("Resistance Breaker", "", "Rare", "Weapon", 1, 2),
    ("Ring of Evasion", "", "Rare", "Ring", 1, 2, ["Aegis Rune"]),
    ("Ring of Feather Falling", "", "Rare", "Ring", 1, 1, ["Arcane Crystal"]),
    ("Ring of Free Action", "", "Rare", "Ring", 1, 2, ["Aegis Rune"]),
    ("Ring of Solar's Sight", "", "Rare", "Ring", 1, 1, ["Starry Shard"]),
    ("Ring of Spell Storing", "", "Rare", "Ring", 1, 2, ["Spellfyre Crystal"]),
    ("Ring of Temporal Salvation", "", "Rare", "Ring", 1, 2, ["Aegis Rune"]),
    ("Ring of the Arcane Berserker", "", "Rare", "Ring", 1, 2, ["Spellfyre Crystal"]),
    ("Ring of X-ray Vision", "", "Rare", "Ring", 1, 2, ["Arcane Crystal"]),
    ("Rings of the True Companions", "", "Rare", "Ring", 1, 2, ["Mithral"]),
    ("Salamander Flame Gauntlets", "", "Rare", "Wondrous Item", 1, 2, ["Elemental Gem (Red Corundum)"]),
    ("Scaled Ornament (Stirring)", "", "Rare", "Wondrous Item", 1, 2),
    ("Shadow Blade", "", "Rare", "Weapon", 1, 1, ["Dreamshard"]),
    ("Shield of Marius Renathyr", "", "Rare", "Shield", 0, 2, ["Aegis Rune"]),
    ("Shield +2", "", "Rare", "Shield", 0, 2, ["Mithral"]),
    ("Sky Anchor", "", "Rare", "Wondrous Item", 0, 2, ["Mithral", "Arcane Crystal"]),
    ("Spell Gem (Quartz)", "", "Rare", "Wondrous Item", 0, 2, ["Special Material"]),
    ("Staff of Healing", "", "Rare", "Staff", 1, 2, ["Aegis Rune", "Mithral"]),
    ("Staff of the Reverent Warrior", "", "Rare", "Staff", 1, 2, ["Spellfyre Crystal"]),
    ("Starmetal Shard Spear", "", "Rare", "Weapon", 1, 2, ["Starry Shard"]),
    ("Stone of Controlling Earth Elementals", "", "Rare", "Wondrous Item", 0, 2, ["Special Material"]),
    ("Summer's Dance", "", "Rare", "Weapon", 1, 1, ["Arcane Crystal"]),
    ("Sun Blade", "", "Rare", "Weapon", 1, 2, ["Starry Shard"]),
    ("Reliquary of Holy Memories (Rare)", "", "Rare", "Wondrous Item", 1, 2),
    ("Time Splitter (Rare)", "", "Rare", "Wondrous Item", 1, 2),
    ("Two-Birds Sling", "", "Rare", "Weapon", 0, 2, ["Arcane Crystal"]),
    ("Tyrannosaurus Rax", "", "Rare", "Weapon", 1, 2, ["Mithral"]),
    ("Valhallan Armor", "", "Rare", "Armor", 1, 2, ["Mithral", "Aegis Rune"]),
    ("Vicious Weapon", "", "Rare", "Weapon", 0, 2, ["Mithral"]),
    ("Wand of Fireballs", "", "Rare", "Wand", 1, 2, ["Mithral", "Arcane Crystal"]),
    ("Wand of Lightning Bolts", "", "Rare", "Wand", 1, 2, ["Mithral", "Arcane Crystal"]),
    ("Wand of Stars", "", "Rare", "Wand", 1, 2, ["Starry Shard"]),
    ("Wand of Whispers", "", "Rare", "Wand", 1, 2, ["Dreamshard"]),
    ("Wardancer's Spear", "", "Rare", "Weapon", 0, 2, ["Mithral"]),
    ("Weapon +2", "", "Rare", "Weapon", 0, 2, ["Mithral"]),
]


def query(sql, args=()):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    return rows


def query_one(sql, args=()):
    return get_db().execute(sql, args).fetchone()


def current_user():
    uid = session.get("user_id")
    if uid is None:
        return None
    return query_one("SELECT * FROM users WHERE id = ?", (uid,))


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            flash("Bitte einloggen.", "error")
            return redirect(url_for("login", next=request.full_path))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            flash("Bitte einloggen.", "error")
            return redirect(url_for("login", next=request.full_path))
        if not user["is_admin"]:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def staff_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            flash("Bitte einloggen.", "error")
            return redirect(url_for("login", next=request.full_path))
        if not (user["is_admin"] or user["is_manager"]):
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def item_materials(item_id):
    return [
        {"name": r["name"], "quantity": r["quantity"], "rarity": r["rarity"] or "normal"}
        for r in query(
            "SELECT m.name, m.rarity, im.quantity FROM item_materials im JOIN materials m ON m.id = im.material_id "
            "WHERE im.item_id = ? ORDER BY m.name",
            (item_id,),
        )
    ]


def materials_text(materials):
    return ", ".join(
        (f"{m['quantity']}× {m['name']}" if m["quantity"] != 1 else m["name"]) for m in materials
    ) if materials else ""


app.jinja_env.globals["materials_text"] = materials_text


def duration_text(item):
    days = item["craft_days"] or 0
    hours = item["craft_hours"] or 0
    parts = []
    if days:
        parts.append(f"{days} T")
    if hours:
        h = int(hours) if float(hours).is_integer() else hours
        parts.append(f"{h} h")
    return " ".join(parts) if parts else "–"


def duration_hours(item):
    return (item["craft_days"] or 0) * 12 + (item["craft_hours"] or 0)


@app.route("/uploads/<path:filename>")
def serve_upload(filename):
    return send_from_directory(UPLOAD_DIR, filename)


PLACEHOLDER_ICONS = {
    "waffe": "🗡️", "rüstung": "🛡️", "tamer": "🐾", "trank": "🧪",
    "ring": "💍", "amulett": "📿", "stab": "🪄", "zauberstab": "🪄",
    "schriftrolle": "📜", "wunderliches objekt": "🏺", "kleinigkeit": "🎲",
}


def placeholder_svg(category):
    key = (category or "unbekannt").strip().lower()
    icon = PLACEHOLDER_ICONS.get(key, "✨")
    hue = (sum(ord(c) for c in key) * 37) % 360
    color = f"hsl({hue}, 35%, 82%)"
    color2 = f"hsl({(hue + 40) % 360}, 40%, 72%)"
    label = (category or "Unbekannt").strip()[:24] or "Unbekannt"
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="240" viewBox="0 0 400 240">'
        f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{color}"/><stop offset="1" stop-color="{color2}"/></linearGradient></defs>'
        f'<rect width="400" height="240" fill="url(#g)" rx="12"/>'
        f'<text x="200" y="130" font-size="72" text-anchor="middle">{icon}</text>'
        f'<text x="200" y="200" font-size="20" fill="#2e2a24" font-family="sans-serif" '
        f'text-anchor="middle">{label}</text></svg>'
    )
    return svg


@app.route("/placeholder/<path:category>")
def placeholder(category):
    return Response(placeholder_svg(category), mimetype="image/svg+xml")


def image_src_for(item):
    if item["image_file"]:
        return url_for("serve_upload", filename=item["image_file"])
    if item["image_url"]:
        return item["image_url"]
    return url_for("placeholder", category=item["category"] or "unbekannt")


def save_upload(file_storage):
    filename = secure_filename(file_storage.filename or "")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_IMAGE_EXT:
        raise ValueError("Nur Bilder erlaubt (png, jpg, jpeg, gif, webp).")
    name = f"{uuid.uuid4().hex}.{ext}"
    file_storage.save(os.path.join(UPLOAD_DIR, name))
    return name


def delete_upload(filename):
    if filename:
        path = os.path.join(UPLOAD_DIR, filename)
        if os.path.exists(path):
            os.remove(path)


def all_rarities():
    return query("SELECT * FROM rarities ORDER BY sort_order, name")


def all_materials():
    return [r["name"] for r in query("SELECT name FROM materials ORDER BY name")]


def materials_by_rarity():
    groups = {"normal": [], "rare": [], "very_rare": [], "bit_special": [], "very_special": [], "consumable": []}
    for r in query("SELECT name, rarity FROM materials ORDER BY name COLLATE NOCASE"):
        groups.setdefault(r["rarity"], groups["normal"]).append(r["name"])
    return groups


DND_CLASSES = ["Barbarian", "Bard", "Druid", "Warlock", "Fighter", "Cleric",
               "Wizard", "Monk", "Paladin", "Rogue", "Ranger", "Sorcerer", "Spellcaster"]
CLASS_DE_EN = {"Barbar": "Barbarian", "Barde": "Bard", "Druide": "Druid", "Hexenmeister": "Warlock",
               "Kämpfer": "Fighter", "Kleriker": "Cleric", "Magier": "Wizard", "Mönch": "Monk",
               "Schurke": "Rogue", "Waldläufer": "Ranger", "Zauberer": "Sorcerer"}


FORGE_MONTHS = ["Monat des Neubeginns", "Monat der Stille", "Monat der Winde", "Monat des Erwachens",
                "Monat der Blueten", "Monat des Schaffens", "Monat der Festivitaeten",
                "Monat der Goldenen Tage", "Monat der Allmutter", "Monat der Weinlese",
                "Monat der Stuerme", "Monat der Heimkehr"]
FORGE_WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
FORGE_DAYS_PER_MONTH = 30
FORGE_EPOCH_WEEKDAY = 6  # 499-1-1 = Sonntag
FORGE_SLOTS = 12


def forge_ord(y, m, d):
    return (y - 499) * 12 * FORGE_DAYS_PER_MONTH + (m - 1) * FORGE_DAYS_PER_MONTH + (d - 1)


def forge_date(ordinal):
    y = 499 + ordinal // (12 * FORGE_DAYS_PER_MONTH)
    rem = ordinal % (12 * FORGE_DAYS_PER_MONTH)
    m = rem // FORGE_DAYS_PER_MONTH + 1
    d = rem % FORGE_DAYS_PER_MONTH + 1
    return y, m, d


def forge_add_days(y, m, d, n):
    return forge_date(forge_ord(y, m, d) + n)


def forge_weekday(y, m, d):
    return forge_weekdays()[(FORGE_EPOCH_WEEKDAY + forge_ord(y, m, d)) % 7]


def forge_months():
    out = []
    for i in range(1, 13):
        row = query_one("SELECT value FROM settings WHERE key = ?", (f"forge_month_{i}",))
        out.append(row["value"] if row and row["value"] else FORGE_MONTHS[i - 1])
    return out


def forge_weekdays():
    out = []
    for i in range(7):
        row = query_one("SELECT value FROM settings WHERE key = ?", (f"forge_weekday_{i}",))
        out.append(row["value"] if row and row["value"] else FORGE_WEEKDAYS[i])
    return out


def forge_current_date():
    raw = query_one("SELECT value FROM settings WHERE key = 'forge_current_date'")
    try:
        y, m, d = (int(x) for x in (raw["value"] if raw else "499-6-3").split("-"))
        assert 1 <= m <= 12 and 1 <= d <= FORGE_DAYS_PER_MONTH
        return y, m, d
    except Exception:
        return 499, 6, 3


def item_classes(item_id):
    return [r["class_name"] for r in query(
        "SELECT class_name FROM item_classes WHERE item_id = ? ORDER BY class_name", (item_id,))]


def all_categories():
    names = set(OFFICIAL_CATEGORIES)
    names.update(r["name"] for r in query("SELECT name FROM catalog_categories"))
    names.update(
        r["category"]
        for r in query("SELECT DISTINCT category FROM items WHERE category != ''")
    )
    return sorted(names, key=str.casefold)


def get_item_or_404(item_id):
    item = query_one(
        "SELECT i.*, r.name AS rarity_name, r.sort_order AS rarity_order "
        "FROM items i LEFT JOIN rarities r ON r.id = i.rarity_id WHERE i.id = ?",
        (item_id,),
    )
    if item is None:
        abort(404)
    return item


@app.route("/")
def index():
    user = current_user()
    is_admin = bool(user and user["is_admin"])

    q = request.args.get("q", "").strip()
    rarity_ids = request.args.getlist("rarity", type=int)
    categories = request.args.getlist("category")
    materials = [m.strip() for m in (
        request.args.get("material_1", ""), request.args.get("material_2", ""),
        request.args.get("material_3", ""),
    ) if m.strip()]
    mat_logic = request.args.get("mat_logic", "or")
    if mat_logic not in ("and", "or"):
        mat_logic = "or"
    min_cost = request.args.get("min_cost", type=int)
    max_cost = request.args.get("max_cost", type=int)
    dur_days = request.args.get("duration_days", type=int)  # Dauer (weniger als) N Tage
    attune = request.args.get("attune", "any")
    only_wishlist = request.args.get("only_wishlist") == "1" and user is not None
    is_staff = bool(user and (user["is_admin"] or user["is_manager"]))
    staff_sees_hidden = bool(user and (user["is_admin"] or (user["is_manager"] and setting_on("manager_see_hidden"))))
    checked = request.args.get("checked", "all")
    if checked not in ("all", "yes", "no"):
        checked = "all"
    if checked != "all" and not is_staff:
        checked = "all"
    placeholder = request.args.get("placeholder") == "yes" and is_staff
    forge_tier = request.args.get("forge_tier", "")
    class_filter = [c for c in request.args.getlist("class_filter") if c in DND_CLASSES or c in ("none", "other")]
    mat_rarities = [r for r in request.args.getlist("mat_rarity") if r in ("normal", "rare", "very_rare", "bit_special", "very_special", "consumable")]
    npc_ext = [k for k in request.args.getlist("npc_ext") if k in UPGRADE_KINDS]
    visibility = request.args.get("visibility", "all")
    if visibility not in ("all", "visible", "hidden", "invisible"):
        visibility = "all"
    if visibility == "invisible" and not is_admin:
        visibility = "all"
    sort = request.args.get("sort", "name_asc")
    order = request.args.get("order", "")
    if sort.endswith("_asc") or sort.endswith("_desc"):
        order = "desc" if sort.endswith("_desc") else "asc"
        sort = sort.rsplit("_", 1)[0]
    if not order:
        order = "asc"
    if sort not in ("name", "cost", "rarity", "duration"):
        sort = "name"
    pin_heritage = request.args.get("pin_heritage", "1") == "1"

    sql = (
        "SELECT i.*, r.name AS rarity_name, r.sort_order AS rarity_order "
        "FROM items i LEFT JOIN rarities r ON r.id = i.rarity_id WHERE 1=1"
    )
    args = []

    sees_invisible = bool(user and (user["is_admin"] or user["see_invisible"]
                                    or (user["is_manager"] and setting_on("manager_see_invisible"))))
    if not sees_invisible:
        sql += " AND i.invisible = 0"
        for kind in UPGRADE_KINDS:
            if not upgrade_fulfilled(kind):
                sql += f" AND i.{kind} = 0"
    if placeholder:
        sql += " AND (i.image_file IS NULL OR i.image_file = '')"
    if forge_tier in ("1", "2", "3", "4"):
        sql += " AND i.forge_tier = ?"
        args.append(int(forge_tier))
    if npc_ext:
        sql += " AND (" + " OR ".join(f"i.{k} = 1" for k in npc_ext) + ")"
    if mat_rarities:
        sql += (" AND EXISTS (SELECT 1 FROM item_materials im2 JOIN materials m2 ON m2.id = im2.material_id "
                "WHERE im2.item_id = i.id AND m2.rarity IN (%s))" % ",".join("?" * len(mat_rarities)))
        args += mat_rarities
    if class_filter:
        _parts = []
        if "none" in class_filter:
            _parts.append("i.class_restrictions = ''")
        for _c in class_filter:
            if _c == "other":
                _std = ",".join(DND_CLASSES)
                _notstd = " AND ".join(f"(',' || i.class_restrictions || ',') NOT LIKE ?" for _ in DND_CLASSES)
                _parts.append(f"(i.class_restrictions != '' AND {_notstd})")
                args += [f"%,{c},%" for c in DND_CLASSES]
            elif _c != "none":
                _parts.append("(',' || i.class_restrictions || ',') LIKE ?")
                args.append(f"%,{_c},%")
        sql += " AND (" + " OR ".join(_parts) + ")"

    if q:
        like = f"%{q}%"
        if is_admin:
            sql += (
                " AND (i.name LIKE ? OR i.description LIKE ? OR EXISTS ("
                "SELECT 1 FROM item_materials im JOIN materials m ON m.id = im.material_id "
                "WHERE im.item_id = i.id AND m.name LIKE ?))"
            )
            args += [like, like, like]
        else:
            sql += (
                " AND ((i.hidden = 0 AND (i.name LIKE ? OR i.description LIKE ?))"
                " OR EXISTS (SELECT 1 FROM item_materials im JOIN materials m ON m.id = im.material_id "
                "WHERE im.item_id = i.id AND m.name LIKE ?))"
            )
            args += [like, like, like]

    if rarity_ids:
        sql += f" AND i.rarity_id IN ({','.join('?' * len(rarity_ids))})"
        args += rarity_ids
    if categories:
        sql += f" AND i.category IN ({','.join('?' * len(categories))})"
        args += categories
    if materials:
        if mat_logic == "and":
            for m in materials:
                sql += (
                    " AND EXISTS (SELECT 1 FROM item_materials im JOIN materials mm "
                    "ON mm.id = im.material_id WHERE im.item_id = i.id AND mm.name = ?)"
                )
                args.append(m)
        else:
            sql += (
                " AND EXISTS (SELECT 1 FROM item_materials im JOIN materials mm "
                f"ON mm.id = im.material_id WHERE im.item_id = i.id AND mm.name IN ({','.join('?' * len(materials))}))"
            )
            args += materials
    if min_cost is not None:
        sql += " AND i.cost_gp IS NOT NULL AND i.cost_gp >= ?"
        args.append(min_cost)
    if max_cost is not None:
        sql += " AND i.cost_gp IS NOT NULL AND i.cost_gp <= ?"
        args.append(max_cost)
    if dur_days:
        sql += " AND (i.craft_days * 12 + i.craft_hours) < ?"
        args.append(dur_days * 12)
    if attune == "yes":
        sql += " AND i.attune_required = 1"
    elif attune == "no":
        sql += " AND i.attune_required = 0"
    if only_wishlist:
        sql += " AND EXISTS (SELECT 1 FROM wishlist w WHERE w.user_id = ? AND w.item_id = i.id)"
        args.append(user["id"])
    if checked == "yes":
        sql += " AND i.checked = 1"
    elif checked == "no":
        sql += " AND i.checked = 0"
    if visibility == "hidden":
        sql += " AND i.hidden = 1"
    elif visibility == "invisible":
        sql += " AND i.invisible = 1"
    elif visibility == "visible":
        sql += " AND i.hidden = 0 AND i.invisible = 0"

    hidden_sort = ("CASE WHEN i.hidden = 1 AND ? = 0 THEN 'zzzUnbekannt ' || "
                   "printf('%04d', (SELECT COUNT(*) FROM items h2 WHERE h2.hidden = 1 AND h2.name COLLATE NOCASE < i.name COLLATE NOCASE)) "
                   "ELSE i.name COLLATE NOCASE END")
    sort_map = {
        "name": hidden_sort,
        "cost": "i.cost_gp",
        "rarity": "r.sort_order",
        "duration": "(i.craft_days * 12 + i.craft_hours)",
    }
    direction = "DESC" if order == "desc" else "ASC"
    pin_sql = f"CASE WHEN i.category = '{HERITAGE_CATEGORY}' THEN 0 ELSE 1 END, " if pin_heritage else ""
    name_rank = ""
    if q:
        name_rank = "(i.name LIKE ?) DESC, "
        args.append(f"%{q}%")
    if sort == "name":
        args.append(1 if staff_sees_hidden else 0)
    sql += f" ORDER BY {pin_sql}{name_rank}{sort_map.get(sort, sort_map['name'])} {direction}, i.name COLLATE NOCASE"

    items = query(sql, args)
    gold_pct = get_pct("gold_pct")
    time_pct = get_pct("time_pct")
    enriched = []
    for it in items:
        d = dict(it)
        d["materials"] = item_materials(it["id"])
        base_hours = d["craft_hours_base"] if d["craft_hours_base"] is not None else math.ceil((d["craft_days"] or 0) * 12 + (d["craft_hours"] or 0))
        d["duration_text"] = hours_text(math.ceil(base_hours * time_pct / 100))
        d["cost_gp_adj"] = math.ceil(d["cost_gp"] * gold_pct / 100) if d["cost_gp"] is not None else None
        d["cost_gp_orig"] = d["cost_gp"]
        d["duration_orig_text"] = duration_text(d)
        d["image_src"] = image_src_for(d)
        enriched.append(d)

    wishlisted = set()
    if user:
        wishlisted = {
            r["item_id"] for r in query("SELECT item_id FROM wishlist WHERE user_id = ?", (user["id"],))
        }

    hidden_nums = {
        r["id"]: n for n, r in enumerate(
            query("SELECT id FROM items WHERE hidden = 1 ORDER BY name COLLATE NOCASE, id"), start=1
        )
    }
    for d in enriched:
        d["hidden_num"] = hidden_nums.get(d["id"])

    return render_template(
        "index.html",
        items=enriched,
        rarities=all_rarities(),
        all_materials_list=all_materials(),
        materials_by_rarity=materials_by_rarity(),
        categories=all_categories(),
        wishlisted=wishlisted,
        user=user,
        is_admin=is_admin,
        MAX_MATERIALS=MAX_MATERIALS,
        filters=dict(
            q=q, rarity=rarity_ids, category=categories, material=materials,
            mat_logic=mat_logic, min_cost=request.args.get("min_cost", ""),
            max_cost=request.args.get("max_cost", ""), attune=attune,
            only_wishlist=only_wishlist, visibility=visibility, checked=checked,
            duration_days=dur_days if dur_days else "",
            staff_sees_hidden=staff_sees_hidden, sees_invisible=sees_invisible,
            placeholder=placeholder, forge_tier=forge_tier, class_filter=class_filter,
            dnd_classes=DND_CLASSES,
            is_staff=is_staff,
            sort=sort, order=order, pin_heritage=pin_heritage,
            material_1=request.args.get("material_1", ""), material_2=request.args.get("material_2", ""),
            material_3=request.args.get("material_3", ""),
        ),
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username:
            flash("Bitte einen Namen angeben.", "error")
            return redirect(url_for("register"))
        if query_one("SELECT id FROM users WHERE username = ?", (username,)):
            flash("Name bereits vergeben.", "error")
            return redirect(url_for("register"))
        db = get_db()
        db.execute(
            "INSERT INTO users (username, password_hash, password_plain) VALUES (?, ?, ?)",
            (username, generate_password_hash(password) if password else "", password),
        )
        db.commit()
        flash("Account erstellt – bitte einloggen.", "success")
        return redirect(url_for("login"))
    return render_template("register.html", user=current_user())


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        row = query_one("SELECT * FROM users WHERE username = ?", (username,))
        ok = row is not None and (
            not row["password_hash"] or check_password_hash(row["password_hash"], password)
        )
        if ok:
            session.clear()
            session["user_id"] = row["id"]
            nxt = request.args.get("next") or request.form.get("next") or ""
            if nxt and nxt.startswith("/"):
                return redirect(nxt)
            return redirect(url_for("index"))
        flash("Login fehlgeschlagen.", "error")
    return render_template("login.html", user=current_user())


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/wishlist/toggle/<int:item_id>", methods=["POST"])
@login_required
def toggle_wishlist(item_id):
    user = current_user()
    get_item_or_404(item_id)
    db = get_db()
    existing = query_one(
        "SELECT 1 FROM wishlist WHERE user_id = ? AND item_id = ?", (user["id"], item_id)
    )
    if existing:
        db.execute("DELETE FROM wishlist WHERE user_id = ? AND item_id = ?", (user["id"], item_id))
        flash("Von der Merkliste entfernt.", "success")
    else:
        db.execute("INSERT INTO wishlist (user_id, item_id) VALUES (?, ?)", (user["id"], item_id))
        flash("Zur Merkliste hinzugefügt.", "success")
    db.commit()
    return redirect(request.headers.get("Referer") or url_for("index"))


@app.route("/me")
@login_required
def my_page():
    user = current_user()
    items = query(
        "SELECT i.*, r.name AS rarity_name FROM wishlist w "
        "JOIN items i ON i.id = w.item_id LEFT JOIN rarities r ON r.id = i.rarity_id "
        "WHERE w.user_id = ? ORDER BY i.name COLLATE NOCASE",
        (user["id"],),
    )
    enriched = []
    for it in items:
        d = dict(it)
        d["materials"] = item_materials(it["id"])
        d["duration_text"] = duration_text(it)
        enriched.append(d)
    return render_template("me.html", user=user, items=enriched)


UPGRADE_KINDS = ("celestial", "fiend", "fey", "teleportation", "communication", "druidic_magic", "dream_magic", "underworld")


def upgrade_fulfilled(kind):
    if kind in ("celestial", "fiend", "fey", "underworld"):
        return global_show(kind)
    return setting_on(f"upgrade_{kind}")


def global_show(kind):
    return setting_on(f"show_{kind}")


def setting_on(key):
    row = query_one("SELECT value FROM settings WHERE key = ?", (key,))
    return bool(row and row["value"] == "1")


def enforce_invisible_tier(db=None):
    db = db or get_db()
    t = int(query_one("SELECT value FROM settings WHERE key = 'invisible_min_tier'")["value"] or 1)
    cur = db.execute("UPDATE items SET invisible = 1 WHERE forge_tier > ?", (t,))
    return cur.rowcount


def invisible_min_tier():
    row = query_one("SELECT value FROM settings WHERE key = 'invisible_min_tier'")
    try:
        return max(1, min(4, int(row["value"] if row else "1")))
    except (ValueError, TypeError):
        return 1


def parse_item_form(form, files, existing_image_file="", actor_is_admin=True,
                    existing_released=0, existing_hidden=0, existing_invisible=0, actor_is_staff=None,
                    existing_dm_note="", existing_forge_tier=1):
    name = form.get("name", "").strip()
    if not name:
        raise ValueError("Name ist ein Pflichtfeld.")
    image_file = existing_image_file
    upload = files.get("image_file")
    if upload and upload.filename:
        image_file = save_upload(upload)
    if form.get("remove_image"):
        if image_file and image_file != existing_image_file:
            delete_upload(image_file)
        elif existing_image_file:
            delete_upload(existing_image_file)
        image_file = ""
    rarity_id = form.get("rarity_id", type=int)
    cost = form.get("cost_gp", type=int)
    days = form.get("craft_days", type=int) or 0
    hours_raw = form.get("craft_hours", "").strip().replace(",", ".")
    hours = float(hours_raw) if hours_raw else 0.0
    if days < 0 or hours < 0 or hours >= 12:
        raise ValueError("Ungültige Herstellungsdauer (Stunden 0–11, Tage >= 0; 1 Arbeitstag = 12 h).")
    materials_in = []
    seen = set()
    for i in range(MAX_MATERIALS):
        m = form.get(f"material_{i}", "").strip()
        if not m:
            continue
        qty_raw = form.get(f"material_qty_{i}", "1").strip()
        try:
            qty = int(qty_raw) if qty_raw else 1
        except ValueError:
            qty = 1
        qty = max(1, min(999, qty))
        if m not in seen:
            seen.add(m)
            materials_in.append({"name": m, "quantity": qty})
    if len(materials_in) > MAX_MATERIALS:
        raise ValueError(f"Maximal {MAX_MATERIALS} Materialien erlaubt.")
    forge_tier = form.get("forge_tier", type=int) or 1
    if forge_tier not in (1, 2, 3, 4):
        forge_tier = 1
    invisible_allowed = forge_tier >= invisible_min_tier()
    force_invisible = forge_tier > invisible_min_tier()
    cat_select = form.get("category_select", "").strip()
    cat_custom = form.get("category_custom", "").strip()
    if cat_select == "__custom__":
        category = cat_custom
    elif cat_select:
        category = cat_select
    else:
        category = cat_custom or form.get("category", "").strip()
    return {
        "name": name,
        "description": form.get("description", "").strip(),
        "rarity_id": rarity_id,
        "category": category,
        "forge_tier": forge_tier,
        "invisible_allowed": invisible_allowed,
        "add_category": bool(form.get("add_category")) and bool(category),
        "classes": form.getlist("classes"),
        "teleportation": 1 if form.get("teleportation") else 0,
        "communication": 1 if form.get("communication") else 0,
        "druidic_magic": 1 if form.get("druidic_magic") else 0,
        "dream_magic": 1 if form.get("dream_magic") else 0,
        "underworld": 1 if form.get("underworld") else 0,
        "cost_gp": cost,
        "craft_days": days,
        "craft_hours": hours,
        "attune_required": 1 if form.get("attune_required") else 0,
        "weight": form.get("weight", "").strip(),
        "image_url": form.get("image_url", "").strip(),
        "dm_note": form.get("dm_note", "").strip() if actor_is_admin else existing_dm_note,
        "checked": 1 if form.get("checked") else 0,
        "celestial": 1 if form.get("celestial") else 0,
        "fiend": 1 if form.get("fiend") else 0,
        "fey": 1 if form.get("fey") else 0,
        "hidden": (1 if form.get("hidden") else 0) if (actor_is_admin or actor_is_staff) else existing_hidden,
        "invisible": ((1 if form.get("invisible") else 0) if (actor_is_admin and invisible_allowed)
                        else (existing_invisible if not actor_is_admin else 0)),
        "released": (1 if form.get("released") else 0) if actor_is_admin else existing_released,
        "image_file": image_file,
        "materials_in": materials_in,
    }


def save_item(data, item_id=None):
    classes = [c.strip()[:60] for c in data.get("classes", []) if c and c.strip() and (c in DND_CLASSES or c == "__custom__" or len(c) <= 60)]
    classes = [c for c in classes if c != "__custom__"]
    db = get_db()
    if item_id is None:
        base_hours = math.ceil(data["craft_days"] * 12 + data["craft_hours"])
        cur = db.execute(
            "INSERT INTO items (name, description, rarity_id, category, forge_tier, checked, celestial, fiend, fey, "
            "teleportation, communication, druidic_magic, dream_magic, underworld, "
            "cost_gp, craft_days, "
            "craft_hours, attune_required, weight, image_url, dm_note, hidden, invisible, image_file, released, "
            "cost_gp_base, craft_hours_base) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                data["name"], data["description"], data["rarity_id"], data["category"], data["forge_tier"],
                data["checked"], data["celestial"], data["fiend"], data["fey"],
                data["teleportation"], data["communication"], data["druidic_magic"], data["dream_magic"], data["underworld"],
                data["cost_gp"], data["craft_days"], data["craft_hours"],
                data["attune_required"], data["weight"], data["image_url"],
                data["dm_note"], data["hidden"], data["invisible"], data["image_file"],
                data["released"], data["cost_gp"], base_hours,
            ),
        )
        item_id = cur.lastrowid
    else:
        old = query_one("SELECT image_file FROM items WHERE id = ?", (item_id,))
        if old and old["image_file"] and old["image_file"] != data["image_file"]:
            delete_upload(old["image_file"])
        base_hours = math.ceil(data["craft_days"] * 12 + data["craft_hours"])
        db.execute(
            "UPDATE items SET name = ?, description = ?, rarity_id = ?, category = ?, forge_tier = ?, "
            "checked = ?, celestial = ?, fiend = ?, fey = ?, teleportation = ?, communication = ?, druidic_magic = ?, dream_magic = ?, underworld = ?, "
            "cost_gp = ?, craft_days = ?, craft_hours = ?, attune_required = ?, weight = ?, image_url = ?, "
            "dm_note = ?, hidden = ?, invisible = ?, image_file = ?, released = ?, "
            "cost_gp_base = ?, craft_hours_base = ? WHERE id = ?",
            (
                data["name"], data["description"], data["rarity_id"], data["category"], data["forge_tier"],
                data["checked"], data["celestial"], data["fiend"], data["fey"],
                data["teleportation"], data["communication"], data["druidic_magic"], data["dream_magic"], data["underworld"],
                data["cost_gp"], data["craft_days"], data["craft_hours"],
                data["attune_required"], data["weight"], data["image_url"],
                data["dm_note"], data["hidden"], data["invisible"], data["image_file"],
                data["released"], data["cost_gp"], base_hours, item_id,
            ),
        )
        db.execute("DELETE FROM item_materials WHERE item_id = ?", (item_id,))
    db.execute("DELETE FROM item_classes WHERE item_id = ?", (item_id,))
    for c in classes:
        db.execute("INSERT OR IGNORE INTO item_classes (item_id, class_name) VALUES (?, ?)", (item_id, c))
    db.execute("UPDATE items SET class_restrictions = ? WHERE id = ?", (",".join(classes), item_id))
    for m in data["materials_in"]:
        db.execute("INSERT OR IGNORE INTO materials (name) VALUES (?)", (m["name"],))
        mid = query_one("SELECT id FROM materials WHERE name = ?", (m["name"],))["id"]
        db.execute(
            "INSERT OR IGNORE INTO item_materials (item_id, material_id, quantity) VALUES (?, ?, ?)",
            (item_id, mid, m["quantity"]),
        )
    db.commit()
    return item_id


FORGE_SECTIONS = ("Schmiedemeister", "NPC-Specialist")


@app.route("/schmiede", methods=["GET", "POST"])
def forge_planner():
    db = get_db()
    user = current_user()
    if request.method == "POST":
        if not (user and (user["is_admin"] or user["is_manager"])):
            flash("Bitte als Verwalter/Admin einloggen zum Bearbeiten.", "error")
            return redirect(url_for("forge_planner", off=request.args.get("off", 0)))
        action = request.form.get("action", "")
        if action == "add_worker":
            section = request.form.get("section", "")
            name = request.form.get("name", "").strip()
            if section in FORGE_SECTIONS and name:
                mo = query_one("SELECT COALESCE(MAX(sort_order),0) AS m FROM forge_workers WHERE section = ?", (section,))["m"]
                db.execute("INSERT INTO forge_workers (section, name, description, sort_order) VALUES (?, ?, ?, ?)",
                           (section, name, request.form.get("description", "").strip(), mo + 1))
                db.commit()
                flash(f"Eintrag '{name}' angelegt.", "success")
        elif action == "edit_worker":
            wid = request.form.get("worker_id", type=int)
            name = request.form.get("name", "").strip()
            if wid and name:
                db.execute("UPDATE forge_workers SET name = ?, description = ? WHERE id = ?",
                           (name, request.form.get("description", "").strip(), wid))
                db.commit()
                flash(f"Eintrag '{name}' aktualisiert.", "success")
        elif action == "del_worker":
            wid = request.form.get("worker_id", type=int)
            if wid:
                db.execute("DELETE FROM forge_tasks WHERE worker_id = ?", (wid,))
                db.execute("DELETE FROM forge_workers WHERE id = ?", (wid,))
                db.commit()
                flash("Eintrag gelöscht.", "success")
        elif action == "add_task":
            wid = request.form.get("worker_id", type=int)
            try:
                y, m, d = int(request.form.get("y")), int(request.form.get("m")), int(request.form.get("d"))
                h = int(request.form.get("start_hour"))
                dur = int(request.form.get("duration"))
                title = request.form.get("title", "").strip()
                assert 1 <= m <= 12 and 1 <= d <= FORGE_DAYS_PER_MONTH and 0 <= h < FORGE_SLOTS and 1 <= dur <= FORGE_SLOTS - h
                assert title
                # keine Ueberlappung
                clash = query("SELECT id FROM forge_tasks WHERE worker_id = ? AND y = ? AND m = ? AND d = ? "
                              "AND start_hour < ? AND start_hour + duration > ?",
                              (wid, y, m, d, h + dur, h))
                if clash and request.form.get("overwrite") == "1":
                    db.executemany("DELETE FROM forge_tasks WHERE id = ?", [(c["id"],) for c in clash])
                elif clash:
                    names = ", ".join(f"'{c2['title']}' ({c2['start_hour']+1}–{c2['start_hour']+c2['duration']} h)"
                                      for c2 in query("SELECT title, start_hour, duration FROM forge_tasks WHERE id IN (%s)"
                                                     % ",".join("?" * len(clash)), [c["id"] for c in clash]))
                    raise ValueError(f"Überlappung: Stunden {h+1}–{h+dur} sind bereits belegt ({names}). Bitte freie Zeitslots auswählen.")
                secs = [x for x in request.form.getlist("sections") if x in FORGE_SECTIONS]
                if not secs:
                    wsec = query_one("SELECT section FROM forge_workers WHERE id = ?", (wid,))
                    secs = [wsec["section"]] if wsec else []
                db.execute("INSERT INTO forge_tasks (worker_id, y, m, d, start_hour, duration, title, sections) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                           (wid, y, m, d, h, dur, title, ",".join(secs)))
                db.commit()
                flash("Task eingetragen.", "success")
            except ValueError as ve:
                flash(str(ve), "error")
            except Exception:
                flash("Ungültige Task (Titel fehlt oder Stunden außerhalb 1–12).", "error")
        elif action == "del_task":
            tid = request.form.get("task_id", type=int)
            if tid:
                db.execute("DELETE FROM forge_tasks WHERE id = ?", (tid,))
                db.commit()
                flash("Task gelöscht.", "success")
        elif action == "set_date":
            if not user["is_admin"]:
                flash("Nur Admin darf das Datum ändern.", "error")
            else:
                try:
                    y = int(request.form.get("y")); m = int(request.form.get("m")); d = int(request.form.get("d"))
                    assert 1 <= m <= 12 and 1 <= d <= FORGE_DAYS_PER_MONTH
                    db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('forge_current_date', ?)",
                               (f"{y}-{m}-{d}",))
                    db.commit()
                    flash(f"Aktuelles Datum gesetzt: {forge_weekday(y, m, d)}, {d}. {forge_months()[m-1]} {y}.", "success")
                except Exception:
                    flash("Ungültiges Datum.", "error")
        return redirect(url_for("forge_planner", off=request.form.get("off", 0)))

    off = request.args.get("off", 0, type=int) or 0
    cy, cm, cd = forge_current_date()
    wy, wm, wd = forge_add_days(cy, cm, cd, off)
    days = [forge_add_days(wy, wm, wd, i) for i in range(7)]
    day_tasks = {}
    for (y, m, d) in days:
        rows = query("SELECT * FROM forge_tasks WHERE y = ? AND m = ? AND d = ? ORDER BY start_hour", (y, m, d))
        day_tasks[(y, m, d)] = rows
    workers = {}
    for sec in FORGE_SECTIONS:
        workers[sec] = query("SELECT * FROM forge_workers WHERE section = ? ORDER BY sort_order, id", (sec,))
    day_tasks_js = {}
    day_tasks_raw = {}
    for (y, m, d), rows in day_tasks.items():
        for r in rows:
            day_tasks_js.setdefault(f"{r['worker_id']}|{y}-{m}-{d}", []).append(
                f"{r['title']} ({r['start_hour']+1}–{r['start_hour']+r['duration']} h)")
            day_tasks_raw.setdefault(f"{r['worker_id']}|{y}-{m}-{d}", []).append(
                {"id": r["id"], "title": r["title"], "h": r["start_hour"], "dur": r["duration"]})
    day_tasks_js = json.dumps(day_tasks_js)
    day_tasks_raw = json.dumps(day_tasks_raw)
    worker_tasknames = {}
    for w in query("SELECT id FROM forge_workers"):
        worker_tasknames[w["id"]] = [r["title"] for r in query(
            "SELECT title FROM forge_tasks WHERE worker_id = ? ORDER BY y, m, d, start_hour", (w["id"],))]
    return render_template("forge.html", user=user, off=off, days=days, day_tasks=day_tasks,
                           cur=(cy, cm, cd), months=forge_months(), weekdays=forge_weekdays(),
                           slots=FORGE_SLOTS, sections=FORGE_SECTIONS, workers=workers,
                           worker_tasknames=worker_tasknames, day_tasks_js=day_tasks_js, day_tasks_raw=day_tasks_raw)


@app.route("/admin/forge-benefits/<int:bid>/move", methods=["POST"])
@admin_required
def forge_benefit_move(bid):
    direction = request.form.get("dir", "up")
    db = get_db()
    cur = query_one("SELECT id, sort_order FROM forge_benefits WHERE id = ?", (bid,))
    if not cur:
        abort(404)
    if direction == "up":
        other = query_one("SELECT id, sort_order FROM forge_benefits WHERE sort_order < ? ORDER BY sort_order DESC, id DESC LIMIT 1", (cur["sort_order"],))
    else:
        other = query_one("SELECT id, sort_order FROM forge_benefits WHERE sort_order > ? ORDER BY sort_order ASC, id ASC LIMIT 1", (cur["sort_order"],))
    if other:
        db.execute("UPDATE forge_benefits SET sort_order = ? WHERE id = ?", (other["sort_order"], cur["id"]))
        db.execute("UPDATE forge_benefits SET sort_order = ? WHERE id = ?", (cur["sort_order"], other["id"]))
        db.commit()
    return redirect(url_for("forge_benefits"))


@app.route("/forge-benefits", methods=["GET", "POST"])
def forge_benefits():
    user = current_user()
    is_staff = bool(user and (user["is_admin"] or user["is_manager"]))
    staff_sees_hidden = bool(user and (user["is_admin"] or (user["is_manager"] and setting_on("manager_see_hidden"))))
    db = get_db()
    if request.method == "POST" and is_staff:
        action = request.form.get("action", "add")
        if action == "add":
            title = request.form.get("title", "").strip()
            content = request.form.get("content", "").strip()
            if content:
                max_order = query_one("SELECT COALESCE(MAX(sort_order), 0) AS m FROM forge_benefits")["m"]
                db.execute("INSERT INTO forge_benefits (title, content, sort_order) VALUES (?, ?, ?)",
                           (title, content, max_order + 1))
                db.commit()
                flash("Textfeld hinzugefügt.", "success")
        elif action == "edit":
            bid = request.form.get("benefit_id", type=int)
            row = query_one("SELECT id FROM forge_benefits WHERE id = ?", (bid,))
            if row:
                title = request.form.get("title", "").strip()
                content = request.form.get("content", "").strip()
                db.execute("UPDATE forge_benefits SET title = ?, content = ? WHERE id = ?", (title, content, bid))
                db.commit()
                flash("Textfeld gespeichert.", "success")
        elif action == "delete":
            bid = request.form.get("benefit_id", type=int)
            db.execute("DELETE FROM forge_benefits WHERE id = ?", (bid,))
            db.commit()
            flash("Textfeld gelöscht.", "success")
        return redirect(url_for("forge_benefits"))
    sql = "SELECT * FROM forge_benefits"
    if not (user and user["is_admin"]):
        sql += " WHERE hidden = 0"
    rows = query(sql + " ORDER BY sort_order, id")
    return render_template("forge_benefits.html", user=user, is_staff=is_staff, is_admin=bool(user and user["is_admin"]),
                           benefits=[dict(r) for r in rows])


@app.route("/admin/forge-benefits/<int:bid>/toggle_hidden", methods=["POST"])
@staff_required
def forge_benefit_toggle_hidden(bid):
    db = get_db()
    row = query_one("SELECT hidden, title FROM forge_benefits WHERE id = ?", (bid,))
    if not row:
        abort(404)
    new = 0 if row["hidden"] else 1
    db.execute("UPDATE forge_benefits SET hidden = ? WHERE id = ?", (new, bid))
    db.commit()
    flash(f"Eintrag ist jetzt {'unsichtbar (nur Admin)' if new else 'sichtbar'}.", "success")
    return redirect(url_for("forge_benefits"))


@app.route("/admin/items/<int:item_id>/toggle_hidden", methods=["POST"])
@staff_required
def toggle_hidden(item_id):
    user = current_user()
    db = get_db()
    row = query_one("SELECT hidden, name FROM items WHERE id = ?", (item_id,))
    if not row:
        abort(404)
    new = 0 if row["hidden"] else 1
    db.execute("UPDATE items SET hidden = ? WHERE id = ?", (new, item_id))
    db.commit()
    flash(f"'{row['name']}' ist jetzt {'verdeckt' if new else 'sichtbar'}.", "success")
    nxt = request.form.get("next", "")
    if nxt.startswith("/") and not nxt.startswith("//"):
        sep = "&" if "?" in nxt else "?"
        return redirect(nxt + sep + f"_anchor=item-{item_id}#item-{item_id}")
    return redirect(url_for("index"))


@app.route("/admin/bulk", methods=["POST"])
@staff_required
def admin_bulk():
    user = current_user()
    ids = [int(x) for x in request.form.getlist("sel") if x.isdigit()]
    action = request.form.get("action", "")
    nxt = request.form.get("next", "")
    if not ids:
        flash("Keine Items ausgewählt.", "error")
    elif action == "released":
        db = get_db()
        db.executemany("UPDATE items SET released = 1 WHERE id = ?", [(i,) for i in ids])
        db.commit()
        flash(f"{len(ids)} Item(s) für Verwalter freigegeben.", "success")
    elif action == "rarity":
        rid = request.form.get("rarity_id", type=int)
        if rid:
            db = get_db()
            db.executemany("UPDATE items SET rarity_id = ? WHERE id = ?", [(rid, i) for i in ids])
            db.commit()
            flash(f"Seltenheit für {len(ids)} Item(s) geändert.", "success")
    elif action == "delete":
        if not user["is_admin"]:
            flash("Nur Admin darf Items löschen.", "error")
        else:
            confirm_count = request.form.get("confirm_count", type=int)
            if confirm_count != len(ids):
                flash(f"Löschen abgebrochen: {len(ids)} Item(s) ausgewählt.", "error")
            else:
                db = get_db()
                db.executemany("DELETE FROM wishlist WHERE item_id = ?", [(i,) for i in ids])
                db.executemany("DELETE FROM item_materials WHERE item_id = ?", [(i,) for i in ids])
                for i in ids:
                    _n = query_one("SELECT name FROM items WHERE id = ?", (i,))
                    if _n:
                        db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES (?)", (_n["name"],))
                db.executemany("DELETE FROM items WHERE id = ?", [(i,) for i in ids])
                db.commit()
                flash(f"{len(ids)} Item(s) gelöscht.", "success")
    elif action == "duration":
        d_days = request.form.get("duration_days", type=int)
        d_hours = request.form.get("duration_hours", type=int)
        if d_days is not None and d_hours is not None and d_days >= 0 and 0 <= d_hours < 12:
            db = get_db()
            db.executemany("UPDATE items SET craft_days = ?, craft_hours = ? WHERE id = ?",
                           [(d_days, d_hours, i) for i in ids])
            db.commit()
            flash(f"Herstelldauer bei {len(ids)} Item(s) auf {d_days} T {d_hours} h gesetzt (Basis bleibt erhalten).", "success")
        else:
            flash("Ungültige Dauer (Tage >= 0, Stunden 0–11).", "error")
    elif action == "npc":
        if not user["is_admin"]:
            flash("Nur Admin darf NPC-Erweiterungen ändern.", "error")
        else:
            npc_cols = {"fey", "fiend", "celestial", "underworld", "teleportation", "communication", "druidic_magic", "dream_magic"}
            col = request.form.get("npc_col", "")
            if col not in npc_cols:
                flash("Unbekannte NPC-Erweiterung.", "error")
            else:
                db = get_db()
                db.executemany(f"UPDATE items SET {col} = 1 WHERE id = ?", [(i,) for i in ids])
                db.commit()
                flash(f"NPC-Erweiterung '{col}' bei {len(ids)} Item(s) aktiviert.", "success")
    elif action == "invisible_on":
        if not user["is_admin"]:
            flash("Nur Admin darf 'unsichtbar' ändern.", "error")
        else:
            db = get_db()
            db.executemany("UPDATE items SET invisible = 1 WHERE id = ?", [(i,) for i in ids])
            db.commit()
            flash(f"{len(ids)} Item(s) unsichtbar gesetzt.", "success")
    elif action == "hidden_on":
        if not user["is_admin"]:
            flash("Nur Admin darf 'verdeckt' ändern.", "error")
        else:
            db = get_db()
            db.executemany("UPDATE items SET hidden = 1 WHERE id = ?", [(i,) for i in ids])
            db.commit()
            flash(f"{len(ids)} Item(s) verdeckt gesetzt.", "success")
    elif action == "invisible_off":
        if not user["is_admin"]:
            flash("Nur Admin darf 'unsichtbar' ändern.", "error")
        else:
            db = get_db()
            db.executemany("UPDATE items SET invisible = 0 WHERE id = ?", [(i,) for i in ids])
            db.commit()
            flash(f"Unsichtbarkeit bei {len(ids)} Item(s) aufgehoben.", "success")
    elif action == "hidden_off":
        if not user["is_admin"]:
            flash("Nur Admin darf 'verdeckt' ändern.", "error")
        else:
            db = get_db()
            db.executemany("UPDATE items SET hidden = 0 WHERE id = ?", [(i,) for i in ids])
            db.commit()
            flash(f"Verdeckt-Status bei {len(ids)} Item(s) aufgehoben.", "success")
    if nxt.startswith("/") and not nxt.startswith("//"):
        return redirect(nxt)
    return redirect(url_for("admin_items"))


@app.route("/admin/users/<int:uid>/see_invisible", methods=["POST"])
@admin_required
def user_toggle_invisible(uid):
    db = get_db()
    val = 1 if request.form.get("see_invisible") else 0
    db.execute("UPDATE users SET see_invisible = ? WHERE id = ?", (val, uid))
    db.commit()
    flash("Einstellung gespeichert.", "success")
    return redirect(url_for("admin_config"))


@app.route("/admin")
@staff_required
def admin_items():
    user = current_user()
    item_sort = request.args.get("item_sort", "name")
    item_rarity = request.args.get("item_rarity", type=int)
    item_hidden = request.args.get("item_hidden", "all")
    item_status = request.args.get("item_status", "all")
    item_placeholder = request.args.get("item_placeholder") == "yes"
    item_tier = request.args.get("item_tier", "")
    item_q = request.args.get("item_q", "").strip()
    sql_items = (
        "SELECT i.*, r.name AS rarity_name, r.sort_order AS rarity_order FROM items i "
        "LEFT JOIN rarities r ON r.id = i.rarity_id WHERE 1=1"
    )
    args_items = []
    if not (user["is_admin"] or user["see_invisible"]
            or (user["is_manager"] and setting_on("manager_see_invisible"))):
        sql_items += " AND i.invisible = 0"
    if item_placeholder:
        sql_items += " AND (i.image_file IS NULL OR i.image_file = '')"
    if item_tier in ("1", "2", "3", "4"):
        sql_items += " AND i.forge_tier = ?"
        args_items.append(int(item_tier))
    if item_q:
        sql_items += " AND i.name LIKE ?"
        args_items.append(f"%{item_q}%")
    if item_rarity:
        sql_items += " AND i.rarity_id = ?"
        args_items.append(item_rarity)
    if item_hidden == "yes":
        sql_items += " AND i.hidden = 1"
    elif item_hidden == "no":
        sql_items += " AND i.hidden = 0"
    if item_status == "checked":
        sql_items += " AND i.checked = 1"
    elif item_status == "unchecked":
        sql_items += " AND i.checked = 0"
    elif item_status == "incomplete":
        sql_items += (" AND (i.rarity_id IS NULL OR i.cost_gp IS NULL OR i.name IS NULL OR i.name = '' "
                      "OR (COALESCE(i.craft_days,0)=0 AND COALESCE(i.craft_hours,0)=0) "
                      "OR i.description IS NULL OR i.description = '')")
    elif item_status == "complete":
        sql_items += (" AND i.rarity_id IS NOT NULL AND i.cost_gp IS NOT NULL AND i.name IS NOT NULL AND i.name != '' "
                      "AND (COALESCE(i.craft_days,0)>0 OR COALESCE(i.craft_hours,0)>0) "
                      "AND i.description IS NOT NULL AND i.description != ''")
    sort_items = {
        "name": "i.name COLLATE NOCASE ASC",
        "rarity": "r.sort_order ASC, i.name COLLATE NOCASE",
        "hidden": "i.hidden DESC, i.name COLLATE NOCASE",
        "checked": "i.checked DESC, i.name COLLATE NOCASE",
        "duration": "(i.craft_days * 12 + i.craft_hours) ASC, i.name COLLATE NOCASE",
    }
    sql_items += " ORDER BY " + sort_items.get(item_sort, sort_items["name"])
    items = query(sql_items, args_items)
    hidden_nums = {
        r["id"]: n for n, r in enumerate(
            query("SELECT id FROM items WHERE hidden = 1 ORDER BY name COLLATE NOCASE, id"), start=1
        )
    }
    enriched = []
    for it in items:
        d = dict(it)
        d["materials"] = item_materials(it["id"])
        d["duration_text"] = duration_text(it)
        d["image_src"] = image_src_for(d)
        d["hidden_num"] = hidden_nums.get(d["id"])
        enriched.append(d)
    return render_template(
        "admin_items.html", user=user, items=enriched, is_admin=bool(user["is_admin"]),
        rarities=all_rarities(), item_sort=item_sort,
        item_rarity=item_rarity or "", item_hidden=item_hidden, item_status=item_status,
        item_placeholder=item_placeholder, item_tier=item_tier, item_q=item_q,
    )


@app.route("/admin/items/new", methods=["GET", "POST"])
@staff_required
def admin_item_new():
    db = get_db()
    if request.method == "POST":
        try:
            data = parse_item_form(request.form, request.files)
        except ValueError as e:
            flash(str(e), "error")
            return redirect(url_for("admin_item_new"))
        if "released" not in request.form:
            data["released"] = 1
        existing = query_one("SELECT id FROM items WHERE name = ?", (data["name"],))
        if data.get("add_category") and data.get("category"):
            db.execute("INSERT OR IGNORE INTO catalog_categories (name) VALUES (?)", (data["category"],))
        if existing:
            item_id = existing["id"]
            save_item(data, item_id=item_id)
            flash(f"Bestehendes Item '{data['name']}' wurde aktualisiert (keine Kopie, ID bleibt gleich).", "success")
        else:
            item_id = save_item(data)
            flash("Item angelegt.", "success")
        nxt = request.form.get("next", "")
        if nxt.startswith("/") and not nxt.startswith("//"):
            sep = "&" if "?" in nxt else "?"
            return redirect(nxt + sep + f"_anchor=item-{item_id}#item-{item_id}")
        return redirect(url_for("admin_items"))
    _u = current_user()
    return render_template(
        "admin_item_form.html", user=_u, item=None, is_admin=bool(_u["is_admin"]), is_manager=bool(_u["is_manager"]),
        rarities=all_rarities(), materials=all_materials(), materials_by_rarity=materials_by_rarity(),
        categories=OFFICIAL_CATEGORIES, custom_categories=all_categories(), dnd_classes=DND_CLASSES,
        MAX_MATERIALS=MAX_MATERIALS, invisible_min_tier=invisible_min_tier(),
        new_item_invisible_allowed=1 >= invisible_min_tier(),
    )


@app.route("/admin/items/<int:item_id>/edit", methods=["GET", "POST"])
@staff_required
def admin_item_edit(item_id):
    user = current_user()
    is_admin = bool(user["is_admin"])
    db = get_db()
    item = get_item_or_404(item_id)
    if not is_admin and not item["released"]:
        abort(403)
    if request.method == "POST":
        try:
            data = parse_item_form(
                request.form, request.files, item["image_file"],
                actor_is_admin=is_admin, actor_is_staff=True, existing_released=item["released"],
                existing_hidden=item["hidden"], existing_invisible=item["invisible"],
                existing_dm_note=item["dm_note"], existing_forge_tier=item["forge_tier"],
            )
        except ValueError as e:
            flash(str(e), "error")
            return redirect(url_for("admin_item_edit", item_id=item_id))
        if data.get("add_category") and data.get("category"):
            db.execute("INSERT OR IGNORE INTO catalog_categories (name) VALUES (?)", (data["category"],))
        save_item(data, item_id=item_id)
        flash("Änderungen gespeichert.", "success")
        nxt = request.form.get("next", "")
        if nxt.startswith("/") and not nxt.startswith("//"):
            sep = "&" if "?" in nxt else "?"
            return redirect(nxt + sep + f"_anchor=item-{item_id}#item-{item_id}")
        return redirect(url_for("admin_items"))
    d = dict(item)
    d["materials"] = item_materials(item_id)
    d["classes"] = item_classes(item_id)
    d["image_src"] = image_src_for(d)
    d["invisible_allowed"] = d["forge_tier"] >= invisible_min_tier()
    return render_template(
        "admin_item_form.html", user=user, item=d, is_admin=is_admin, is_manager=bool(user["is_manager"]),
        invisible_min_tier=invisible_min_tier(),
        rarities=all_rarities(), materials=all_materials(), materials_by_rarity=materials_by_rarity(),
        categories=OFFICIAL_CATEGORIES, custom_categories=all_categories(), dnd_classes=DND_CLASSES,
        MAX_MATERIALS=MAX_MATERIALS,
    )


@app.route("/admin/items/<int:item_id>/delete", methods=["POST"])
@admin_required
def admin_item_delete(item_id):
    get_item_or_404(item_id)
    db = get_db()
    _n = query_one("SELECT name FROM items WHERE id = ?", (item_id,))
    if _n:
        db.execute("INSERT OR IGNORE INTO deleted_items (name) VALUES (?)", (_n["name"],))
    db.execute("DELETE FROM items WHERE id = ?", (item_id,))
    db.commit()
    flash("Item gelöscht.", "success")
    return redirect(url_for("admin_items"))


def get_pct(key):
    row = query_one("SELECT value FROM settings WHERE key = ?", (key,))
    if not row:
        return 100
    try:
        return max(0, min(1000, int(row["value"])))
    except (ValueError, TypeError):
        return 100


@app.route("/admin/config", methods=["GET", "POST"])
@admin_required
def admin_config():
    if request.method == "POST":
        try:
            gold_pct = int(request.form.get("gold_pct", "100"))
            time_pct = int(request.form.get("time_pct", "100"))
            inv_tier = int(request.form.get("invisible_min_tier", "1"))
            if min(gold_pct, time_pct) < 0 or max(gold_pct, time_pct) > 1000:
                raise ValueError
            if inv_tier not in (1, 2, 3, 4):
                raise ValueError
        except ValueError:
            flash("Ungültiger Faktor – Nenner darf nicht 0 sein, Zähler >= 0.", "error")
            return redirect(url_for("admin_config"))
        db = get_db()
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('gold_pct', ?)", (str(gold_pct),))
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('time_pct', ?)", (str(time_pct),))
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('invisible_min_tier', ?)",
                   (str(inv_tier),))
        for kind in ("celestial", "fiend", "fey", "underworld"):
            db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                       (f"show_{kind}", "1" if request.form.get(f"show_{kind}") else "0"))
        for kind in ("teleportation", "communication", "druidic_magic", "dream_magic"):
            db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                       (f"upgrade_{kind}", "1" if request.form.get(f"upgrade_{kind}") else "0"))
        for i in range(1, 13):
            v = request.form.get(f"forge_month_{i}", "").strip()
            if v:
                db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (f"forge_month_{i}", v))
        for i in range(7):
            v = request.form.get(f"forge_weekday_{i}", "").strip()
            if v:
                db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (f"forge_weekday_{i}", v))
        if request.form.get("enforce_missing_upgrades") == "1" or request.form.get("save_visibility") == "1":
            _conds = " OR ".join(
                f"({k} = 1 AND (SELECT value FROM settings s WHERE s.key = ?) = '0')"
                for k in UPGRADE_KINDS)
            _keys = [f"show_{k}" if k in ("celestial", "fiend", "fey", "underworld") else f"upgrade_{k}" for k in UPGRADE_KINDS]
            _conds += " OR forge_tier > (SELECT CAST(value AS INTEGER) FROM settings s WHERE s.key = 'invisible_min_tier')"
            n = db.execute(
                f"UPDATE items SET invisible = 1 WHERE {_conds}", _keys).rowcount
            db.commit()
            flash(f"Unsichtbarkeit durchgesetzt: {n} Item(s) mit fehlenden Forge-Upgrades unsichtbar gesetzt.", "success")
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('manager_see_hidden', ?)",
                   ("1" if request.form.get("manager_see_hidden") else "0",))
        db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('manager_see_invisible', ?)",
                   ("1" if request.form.get("manager_see_invisible") else "0",))
        n_inv = enforce_invisible_tier(db)
        db.commit()
        if n_inv:
            flash(f"{n_inv} Item(s) mit Forge-Tier über der Schwelle automatisch unsichtbar gesetzt.", "success")
        db.commit()
        flash(f"Prozentsätze gespeichert: Gold {gold_pct} %, Arbeitszeit {time_pct} % "
              "(die Item-Werte in der Datenbank bleiben unverändert, nur die Anzeige wird skaliert).", "success")
        return redirect(url_for("admin_config"))
    gold_pct = get_pct("gold_pct")
    time_pct = get_pct("time_pct")
    item_sort = request.args.get("item_sort", "name")
    item_rarity = request.args.get("item_rarity", type=int)
    item_hidden = request.args.get("item_hidden", "all")
    item_status = request.args.get("item_status", "all")
    item_placeholder = request.args.get("item_placeholder") == "yes"
    item_tier = request.args.get("item_tier", "")
    item_q = request.args.get("item_q", "").strip()
    sql_items = (
        "SELECT i.*, r.name AS rarity_name, r.sort_order AS rarity_order FROM items i "
        "LEFT JOIN rarities r ON r.id = i.rarity_id WHERE 1=1"
    )
    args_items = []
    if item_rarity:
        sql_items += " AND i.rarity_id = ?"
        args_items.append(item_rarity)
    if item_hidden == "yes":
        sql_items += " AND i.hidden = 1"
    elif item_hidden == "no":
        sql_items += " AND i.hidden = 0"
    if item_status == "checked":
        sql_items += " AND i.checked = 1"
    elif item_status == "unchecked":
        sql_items += " AND i.checked = 0"
    elif item_status == "incomplete":
        sql_items += (" AND (i.rarity_id IS NULL OR i.cost_gp IS NULL OR i.name IS NULL OR i.name = '' "
                      "OR (COALESCE(i.craft_days,0)=0 AND COALESCE(i.craft_hours,0)=0) "
                      "OR i.description IS NULL OR i.description = '')")
    elif item_status == "complete":
        sql_items += (" AND i.rarity_id IS NOT NULL AND i.cost_gp IS NOT NULL AND i.name IS NOT NULL AND i.name != '' "
                      "AND (COALESCE(i.craft_days,0)>0 OR COALESCE(i.craft_hours,0)>0) "
                      "AND i.description IS NOT NULL AND i.description != ''")
    sort_items = {
        "name": "i.name COLLATE NOCASE ASC",
        "rarity": "r.sort_order ASC, i.name COLLATE NOCASE",
        "hidden": "i.hidden DESC, i.name COLLATE NOCASE",
        "checked": "i.checked DESC, i.name COLLATE NOCASE",
        "duration": "(i.craft_days * 12 + i.craft_hours) ASC, i.name COLLATE NOCASE",
    }
    sql_items += " ORDER BY " + sort_items.get(item_sort, sort_items["name"])
    items = query(sql_items, args_items)
    hidden_nums = {
        r["id"]: n for n, r in enumerate(
            query("SELECT id FROM items WHERE hidden = 1 ORDER BY name COLLATE NOCASE, id"), start=1
        )
    }
    enriched = []
    for it in items:
        d = dict(it)
        d["materials"] = item_materials(it["id"])
        d["duration_text"] = duration_text(it)
        enriched.append(d)
    return render_template(
        "admin_config.html", user=current_user(),
        gold_pct=gold_pct, time_pct=time_pct,
        invisible_min_tier=invisible_min_tier(),
        show_celestial=global_show("celestial"), show_fiend=global_show("fiend"), show_fey=global_show("fey"),
        show_underworld=global_show("underworld"),
        upgrade_teleportation=setting_on("upgrade_teleportation"),
        upgrade_communication=setting_on("upgrade_communication"),
        upgrade_druidic_magic=setting_on("upgrade_druidic_magic"),
        upgrade_dream_magic=setting_on("upgrade_dream_magic"),
        forge_month_names=forge_months(), forge_weekday_names=forge_weekdays(),
        manager_see_hidden=setting_on("manager_see_hidden"),
        manager_see_invisible=setting_on("manager_see_invisible"),
        rarities=all_rarities(), items=enriched,
        categories=OFFICIAL_CATEGORIES, custom_categories=all_categories(),
        item_sort=item_sort, item_rarity=item_rarity or "", item_hidden=item_hidden,
    )


def parse_dauer_text(text):
    """Parst Dauer-Text wie '1 T 4h', '6 h', '2 Tage', '1 Tag 5 Stunden' -> Stunden gesamt (1 Tag = 12 h)."""
    if not text:
        return 0
    t = str(text).lower()
    days = 0
    hours = 0
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:t\b|tag|tage)", t)
    if m:
        days = int(float(m.group(1).replace(",", ".")))
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*h", t)
    if m:
        hours = int(float(m.group(1).replace(",", ".")))
    return days * 12 + hours


def hours_text(total_hours):
    days, hours = divmod(int(total_hours), 12)
    parts = []
    if days:
        parts.append(f"{days} T")
    if hours:
        parts.append(f"{hours} h")
    return " ".join(parts) if parts else "0 h"


@app.route("/admin/export-images.zip")
@admin_required
def admin_export_images_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for fn in sorted(os.listdir(UPLOAD_DIR)):
            path = os.path.join(UPLOAD_DIR, fn)
            if os.path.isfile(path):
                zf.write(path, arcname=fn)
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True, download_name="item-images.zip")


@app.route("/admin/export.xlsx")
@admin_required
def admin_export_xlsx():
    gold_pct = get_pct("gold_pct")
    time_pct = get_pct("time_pct")

    wb = Workbook()

    # Tab 1: Items (alle item-spezifischen Infos)
    ws = wb.active
    ws.title = "Items"
    ws.append(["Name", "Beschreibung", "Kategorie", "Seltenheit", "Forge-Tier", "Materialien",
               "Kosten (GP, original)", "Kosten (GP, angepasst)",
               "Dauer (h, original)", "Dauer (Tage)", "Dauer (Stunden)", "Dauer (angepasst)",
               "Attunement", "Gewicht", "Fey", "Fiend", "Celestial", "City-Underground",
               "Teleportation", "Communication", "Druidic Magic", "Dream Magic",
               "Klassen", "Geprüft", "Verdeckt", "Unsichtbar", "Freigegeben", "Bild", "DM-Notiz"])
    for it in query("SELECT * FROM items ORDER BY name COLLATE NOCASE"):
        mats = materials_text(item_materials(it["id"]))
        base_cost = it["cost_gp_base"] if it["cost_gp_base"] is not None else it["cost_gp"]
        base_hours = it["craft_hours_base"] if it["craft_hours_base"] is not None else math.ceil((it["craft_days"] or 0) * 12 + (it["craft_hours"] or 0))
        adj_cost = math.ceil(base_cost * gold_pct / 100) if base_cost is not None else None
        adj_hours = math.ceil(base_hours * time_pct / 100)
        ws.append([
            it["name"], it["description"], it["category"],
            (query_one("SELECT name FROM rarities WHERE id = ?", (it["rarity_id"],)) or {"name": ""})["name"],
            f"T{it['forge_tier']}", mats,
            base_cost if base_cost is not None else "", adj_cost if adj_cost is not None else "",
            base_hours, base_hours // 12, base_hours % 12, hours_text(adj_hours),
            "Ja" if it["attune_required"] else "", it["weight"] or "",
            "Ja" if it["fey"] else "", "Ja" if it["fiend"] else "", "Ja" if it["celestial"] else "",
            "Ja" if it["underworld"] else "", "Ja" if it["teleportation"] else "",
            "Ja" if it["communication"] else "", "Ja" if it["druidic_magic"] else "", "Ja" if it["dream_magic"] else "",
            it["class_restrictions"] or "",
            "Ja" if it["checked"] else "", "Ja" if it["hidden"] else "", "Ja" if it["invisible"] else "",
            "Ja" if it["released"] else "", it["image_url"] or it["image_file"] or "", it["dm_note"] or "",
        ])

    # Tab 2: Materialien
    ws2 = wb.create_sheet("Materialien")
    ws2.append(["Name", "Seltenheit", "Verwendet in (Items)"])
    for m in query("SELECT m.*, (SELECT COUNT(*) FROM item_materials im WHERE im.material_id = m.id) AS used FROM materials m ORDER BY m.rarity, m.name COLLATE NOCASE"):
        ws2.append([m["name"], m["rarity"], m["used"]])

    # Tab 3: Forge-Info (Config + Forge Benefits)
    ws3 = wb.create_sheet("Forge-Info")
    ws3.append(["Einstellung", "Wert"])
    for k, label in [("gold_pct", "Gold-Faktor (%)"), ("time_pct", "Zeit-Faktor (%)"),
                     ("invisible_min_tier", "Unsichtbar ab Tier"),
                     ("show_celestial", "Celestial angezeigt"), ("show_fiend", "Fiend angezeigt"),
                     ("show_fey", "Fey angezeigt"), ("show_underworld", "City-Underground angezeigt"),
                     ("upgrade_teleportation", "Upgrade Teleportation"), ("upgrade_communication", "Upgrade Communication"),
                     ("upgrade_druidic_magic", "Upgrade Druidic Magic"), ("upgrade_dream_magic", "Upgrade Dream Magic"),
                     ("forge_current_date", "Aktuelles Datum")]:
        ws3.append([label, setting_on(k) if k.startswith(("show_", "upgrade_")) else (query_one("SELECT value FROM settings WHERE key = ?", (k,)) or {"value": ""})["value"]])
    ws3.append([])
    ws3.append(["Forge Benefit", "Inhalt"])
    for b in query("SELECT * FROM forge_benefits ORDER BY sort_order, id"):
        ws3.append([b["title"], b["content"]])

    # Tab 4: Kategorien
    ws4 = wb.create_sheet("Kategorien")
    ws4.append(["Kategorie", "Anzahl Items"])
    for c in query("SELECT category, COUNT(*) AS c FROM items GROUP BY category ORDER BY category COLLATE NOCASE"):
        ws4.append([c["category"], c["c"]])

    # Tab 5: Seltenheitsstufen
    ws5 = wb.create_sheet("Seltenheitsstufen")
    ws5.append(["Seltenheit", "Reihenfolge", "Anzahl Items"])
    for r in query("SELECT r.name, r.sort_order, (SELECT COUNT(*) FROM items i WHERE i.rarity_id = r.id) AS c FROM rarities r ORDER BY r.sort_order"):
        ws5.append([r["name"], r["sort_order"], r["c"]])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"dnd-items-{datetime.now():%Y%m%d-%H%M%S}.xlsx"
    return Response(
        buf.getvalue(),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


FORGE_INFO_KEYMAP = {"Gold-Faktor (%)": "gold_pct", "Zeit-Faktor (%)": "time_pct", "Unsichtbar ab Tier": "invisible_min_tier",
              "Celestial angezeigt": "show_celestial", "Fiend angezeigt": "show_fiend", "Fey angezeigt": "show_fey",
              "City-Underground angezeigt": "show_underworld", "Upgrade Teleportation": "upgrade_teleportation",
              "Upgrade Communication": "upgrade_communication", "Upgrade Druidic Magic": "upgrade_druidic_magic",
              "Upgrade Dream Magic": "upgrade_dream_magic", "Aktuelles Datum": "forge_current_date"}


def import_forge_info_rows(rows, db):
    """Importiert das Forge-Info-Blatt: Einstellungen + Forge-Benefit-Einträge.

    rows: iterable of raw tuples. Zeilen vor der Kopfzeile 'Forge Benefit' sind
    Einstellungen (Einstellung/Wert). Danach folgen Benefits; eine Zeile mit
    Wert startet einen neuen Benefit, Zeilen nur mit Text in Spalte A werden
    als weitere Inhaltszeilen an den letzten Benefit angehängt (Reassembly nach
    Copy-Paste aus der gerenderten Seite)."""
    n = 0
    header = [str(h).strip() if h else "" for h in rows[0]] if rows else []
    mode = "settings"
    current = None  # (title, content_lines)
    for r in rows[1:]:
        d = dict(zip(header, r))
        label = str(d.get("Einstellung") or d.get("Forge Benefit") or "").strip()
        val = d.get("Wert")
        if val is None:
            val = d.get("Inhalt")
        if label == "Forge Benefit" and val in (None, "", "Inhalt"):
            mode = "benefits"
            current = None
            continue
        if all(v is None or str(v).strip() == "" for v in r):
            continue
        if mode == "settings":
            if label in FORGE_INFO_KEYMAP and val not in (None, ""):
                db.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (FORGE_INFO_KEYMAP[label], str(val)))
                n += 1
        else:
            if val not in (None, ""):
                current = [label, str(val)]
                if not query_one("SELECT id FROM forge_benefits WHERE title = ? AND content = ?", (current[0], current[1])):
                    mo = query_one("SELECT COALESCE(MAX(sort_order), 0) AS m FROM forge_benefits")["m"]
                    db.execute("INSERT INTO forge_benefits (title, content, sort_order) VALUES (?, ?, ?)", (current[0], current[1], mo + 1))
                    n += 1
            elif label and current is not None:
                current[1] += "\n" + label
                db.execute("UPDATE forge_benefits SET content = ? WHERE title = ? AND content = ?",
                           (current[1], current[0], current[1].rsplit("\n", 1)[0]))
                n += 1
    return n


@app.route("/admin/import-forge-info.xlsx", methods=["POST"])
@admin_required
def admin_import_forge_info_xlsx():
    f = request.files.get("file")
    if not f or not f.filename.lower().endswith(".xlsx"):
        flash("Bitte eine .xlsx-Datei hochladen.", "error")
        return redirect(url_for("forge_benefits"))
    try:
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), data_only=True)
    except Exception:
        flash("Excel-Datei konnte nicht gelesen werden.", "error")
        return redirect(url_for("forge_benefits"))
    if "Forge-Info" not in wb.sheetnames:
        flash("Kein Blatt 'Forge-Info' in der Datei gefunden.", "error")
        return redirect(url_for("forge_benefits"))
    db = get_db()
    n = import_forge_info_rows(list(wb["Forge-Info"].iter_rows(values_only=True)), db)
    db.commit()
    flash(f"Forge-Info importiert ({n} Einträge aktualisiert).", "success")
    return redirect(url_for("forge_benefits"))


@app.route("/admin/import.xlsx", methods=["POST"])
@admin_required
def admin_import_xlsx():
    f = request.files.get("file")
    if not f or not f.filename.lower().endswith(".xlsx"):
        flash("Bitte eine .xlsx-Datei hochladen.", "error")
        return redirect(url_for("admin_config"))
    try:
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), data_only=True)
    except Exception:
        flash("Excel-Datei konnte nicht gelesen werden.", "error")
        return redirect(url_for("admin_config"))
    db = get_db()
    stats = {"items": 0, "materials": 0, "rarities": 0, "categories": 0, "forge": 0}

    def rows_of(name):
        if name not in wb.sheetnames:
            return []
        ws = wb[name]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []
        header = [str(h).strip() if h else "" for h in rows[0]]
        out = []
        for r in rows[1:]:
            if all(v is None or str(v).strip() == "" for v in r):
                continue
            out.append(dict(zip(header, r)))
        return out

    # Seltenheitsstufen
    for r in rows_of("Seltenheitsstufen"):
        name = str(r.get("Seltenheit") or "").strip()
        if not name:
            continue
        order = int(r.get("Reihenfolge") or 0)
        db.execute("INSERT OR IGNORE INTO rarities (name, sort_order, custom) VALUES (?, ?, 0)", (name, order))
        db.execute("UPDATE rarities SET sort_order = ? WHERE name = ?", (order, name))
        stats["rarities"] += 1

    # Materialien
    for r in rows_of("Materialien"):
        name = str(r.get("Name") or "").strip()
        rar = str(r.get("Seltenheit") or "normal").strip() or "normal"
        if name:
            db.execute("INSERT OR IGNORE INTO materials (name, rarity) VALUES (?, ?)", (name, rar))
            db.execute("UPDATE materials SET rarity = ? WHERE name = ?", (rar, name))
            stats["materials"] += 1

    # Forge-Info (Einstellungen + Forge Benefits, inkl. Reassembly nach Copy-Paste)
    if "Forge-Info" in wb.sheetnames:
        stats["forge"] += import_forge_info_rows(list(wb["Forge-Info"].iter_rows(values_only=True)), db)

    # Items
    for r in rows_of("Items"):
        name = str(r.get("Name") or "").strip()
        if not name:
            continue
        rar_name = str(r.get("Seltenheit") or "").strip()
        rid = query_one("SELECT id FROM rarities WHERE name = ?", (rar_name,))["id"] if rar_name else None
        tier = str(r.get("Forge-Tier") or "T1").lstrip("Tt") or "1"
        try:
            tier = int(tier)
        except ValueError:
            tier = 1
        existing = query_one("SELECT * FROM items WHERE name = ?", (name,))
        # Kosten/Dauer aus Export-Spalten
        try:
            cost = int(float(r.get("Kosten (GP, original)") or 0))
        except (TypeError, ValueError):
            cost = 0
        def _num(v):
            try:
                return int(float(v))
            except (TypeError, ValueError):
                return None
        dh = _num(r.get("Dauer (h, original)"))
        if dh is None:
            dt = _num(r.get("Dauer (Tage)")); sh = _num(r.get("Dauer (Stunden)"))
            dh = (dt or 0) * 12 + (sh or 0) if (dt is not None or sh is not None) else None
        if dh is None:
            dh = parse_dauer_text(r.get("Dauer (original)") or r.get("Dauer") or "")
        _bild = str(r.get("Bild") or "").strip()
        _bild_url = _bild if _bild.lower().startswith(("http://", "https://", "/")) else ""
        vals = {
            "cost_gp": cost, "cost_gp_base": cost,
            "craft_days": dh // 12, "craft_hours": dh % 12, "craft_hours_base": dh,
            "description": str(r.get("Beschreibung") or ""),
            "category": str(r.get("Kategorie") or "Wondrous Item"),
            "rarity_id": rid,
            "forge_tier": tier,
            "attune_required": 1 if str(r.get("Attunement") or "").strip().lower() in ("ja", "yes", "1") else 0,
            "weight": r.get("Gewicht") or 0,
            "fey": 1 if str(r.get("Fey") or "").strip().lower() in ("ja", "yes", "1") else 0,
            "fiend": 1 if str(r.get("Fiend") or "").strip().lower() in ("ja", "yes", "1") else 0,
            "celestial": 1 if str(r.get("Celestial") or "").strip().lower() in ("ja", "yes", "1") else 0,
            "underworld": 1 if str(r.get("City-Underground") or "").strip().lower() in ("ja", "yes", "1") else 0,
            "teleportation": 1 if str(r.get("Teleportation") or "").strip().lower() in ("ja", "yes", "1") else 0,
            "communication": 1 if str(r.get("Communication") or "").strip().lower() in ("ja", "yes", "1") else 0,
            "druidic_magic": 1 if str(r.get("Druidic Magic") or "").strip().lower() in ("ja", "yes", "1") else 0,
            "dream_magic": 1 if str(r.get("Dream Magic") or "").strip().lower() in ("ja", "yes", "1") else 0,
            "class_restrictions": str(r.get("Klassen") or ""),
            "checked": 1 if str(r.get("Geprüft") or "").strip().lower() in ("ja", "yes", "1") else 0,
            "hidden": 1 if str(r.get("Verdeckt") or "").strip().lower() in ("ja", "yes", "1") else 0,
            "invisible": 1 if str(r.get("Unsichtbar") or "").strip().lower() in ("ja", "yes", "1") else 0,
            "released": 1 if str(r.get("Freigegeben") or "").strip().lower() in ("ja", "yes", "1") else 0,
            "image_url": _bild_url,
            "dm_note": str(r.get("DM-Notiz") or ""),
        }
        if _bild and not _bild_url:
            vals["image_file"] = _bild
        if existing:
            cols = ", ".join(f"{k} = ?" for k in vals)
            db.execute(f"UPDATE items SET {cols} WHERE id = ?", (*vals.values(), existing["id"]))
        else:
            ins_cols = ["name"] + list(vals.keys())
            db.execute(
                f"INSERT INTO items ({', '.join(ins_cols)}) VALUES ({', '.join(['?'] * len(ins_cols))})",
                (name, *vals.values()))
        stats["items"] += 1
        stats["categories"] += 1 if vals["category"] else 0
        # Materialien verknüpfen (Format: "2× Mithril, Stahl")
        iid = query_one("SELECT id FROM items WHERE name = ?", (name,))["id"]
        db.execute("DELETE FROM item_materials WHERE item_id = ?", (iid,))
        for part in str(r.get("Materialien") or "").split(","):
            part = part.strip()
            if not part:
                continue
            mq = 1
            mname = part
            if "×" in part:
                q, mname = part.split("×", 1)
                try:
                    mq = int(q.strip())
                except ValueError:
                    mq = 1
            mname = mname.strip()
            if mname:
                db.execute("INSERT OR IGNORE INTO materials (name, rarity) VALUES (?, 'normal')", (mname,))
                mid = query_one("SELECT id FROM materials WHERE name = ?", (mname,))["id"]
                db.execute("INSERT OR IGNORE INTO item_materials (item_id, material_id, quantity) VALUES (?, ?, ?)", (iid, mid, mq))
    db.commit()
    flash(f"Importiert: {stats['items']} Items, {stats['materials']} Materialien, {stats['rarities']} Seltenheiten, {stats['forge']} Forge-Werte.", "success")
    return redirect(url_for("admin_config"))



@app.route("/admin/categories", methods=["GET", "POST"])
@admin_required
def admin_categories():
    db = get_db()
    if request.method == "POST":
        apply_all = request.form.get("apply_all") == "1"
        names = request.form.getlist("cat_name")
        dels = set(request.form.getlist("cat_delete"))
        for old in list(names):
            pass
        # rename mapping: cat_rename_<old> -> new
        for old in request.form.getlist("cat_old"):
            new = request.form.get(f"cat_rename_{old}", "").strip()
            if old in dels:
                db.execute("DELETE FROM catalog_categories WHERE name = ?", (old,))
                if apply_all:
                    db.execute("UPDATE items SET category = '' WHERE category = ?", (old,))
            elif new and new != old:
                db.execute("INSERT OR IGNORE INTO catalog_categories (name) VALUES (?)", (new,))
                db.execute("DELETE FROM catalog_categories WHERE name = ?", (old,))
                if apply_all:
                    db.execute("UPDATE items SET category = ? WHERE category = ?", (new, old))
        db.commit()
        flash("Kategorien gespeichert" + (" und auf alle Items durchgesetzt." if apply_all else "."), "success")
        return redirect(url_for("admin_categories"))
    cats = query(
        "SELECT c.name, COUNT(i.id) AS used_count FROM catalog_categories c "
        "LEFT JOIN items i ON i.category = c.name GROUP BY c.name ORDER BY c.name COLLATE NOCASE"
    )
    used = query("SELECT category, COUNT(*) AS c FROM items WHERE category != '' AND category NOT IN (SELECT name FROM catalog_categories) GROUP BY category")
    return render_template("admin_categories.html", user=current_user(),
                           categories=[dict(r) for r in cats], extra_used=[dict(r) for r in used])


@app.route("/admin/materials", methods=["GET", "POST"])
@admin_required
def admin_materials():
    db = get_db()
    if request.method == "POST":
        if request.form.get("action") == "rename":
            # Umbenennen wirkt über item_materials.material_id automatisch auf alle Items
            for old in request.form.getlist("mat_old"):
                new = request.form.get(f"mat_rename_{old}", "").strip()
                rar = request.form.get(f"mat_rarity_{old}", "")
                if rar in ("normal", "rare", "very_rare", "bit_special", "very_special", "consumable"):
                    db.execute("UPDATE materials SET rarity = ? WHERE name = ?", (rar, old))
                if new and new != old:
                    db.execute("UPDATE materials SET name = ? WHERE name = ?", (new, old))
            db.commit()
            flash("Änderungen gespeichert – Namensänderungen gelten für alle Items mit diesem Material.", "success")
            return redirect(url_for("admin_materials"))
        if request.form.get("action") == "add":
            name = request.form.get("name", "").strip()
            rar = request.form.get("rarity", "normal")
            if rar not in ("normal", "rare", "very_rare", "bit_special", "very_special", "consumable"):
                rar = "normal"
            if name:
                db.execute("INSERT OR IGNORE INTO materials (name, rarity) VALUES (?, ?)", (name, rar))
                db.commit()
                flash(f"Material '{name}' angelegt.", "success")
            return redirect(url_for("admin_materials"))
        mid = request.form.get("material_id", type=int)
        rar = request.form.get("rarity", "normal")
        if rar not in ("normal", "rare", "very_rare", "bit_special", "very_special", "consumable"):
            rar = "normal"
        db.execute("UPDATE materials SET rarity = ? WHERE id = ?", (rar, mid))
        db.commit()
        flash("Material-Seltenheit gespeichert.", "success")
        return redirect(url_for("admin_materials"))
    # alle Materialien, gruppiert nach Seltenheit
    mats = query(
        "SELECT m.id, m.name, m.rarity, COUNT(im.item_id) AS used_count "
        "FROM materials m LEFT JOIN item_materials im ON im.material_id = m.id "
        "GROUP BY m.id ORDER BY m.name COLLATE NOCASE"
    )
    groups = {"normal": [], "rare": [], "very_rare": [], "bit_special": [], "very_special": [], "consumable": []}
    for r in mats:
        groups.setdefault(r["rarity"], groups.get(r["rarity"], [])).append(dict(r)) if r["rarity"] in groups else groups.setdefault("normal", []).append(dict(r))
    return render_template("admin_materials.html", user=current_user(), groups=groups,
                           materials=[dict(r) for r in mats])


@app.route("/admin/users", methods=["GET", "POST"])
@admin_required
def admin_users():
    if request.method == "POST":
        action = request.form.get("action", "create_manager")
        db = get_db()
        if action in ("create", "create_manager"):
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            if not username:
                flash("Bitte einen Namen angeben.", "error")
                return redirect(url_for("admin_users"))
            if query_one("SELECT id FROM users WHERE username = ?", (username,)):
                flash("Name bereits vergeben.", "error")
                return redirect(url_for("admin_users"))
            db.execute(
                "INSERT INTO users (username, password_hash, password_plain, is_manager) VALUES (?, ?, ?, ?)",
                (username, generate_password_hash(password) if password else "", password,
                 1 if action == "create_manager" else 0),
            )
            db.commit()
            flash(f"Account '{username}' angelegt.", "success")
            return redirect(url_for("admin_users"))
        elif action == "delete":
            uid = request.form.get("user_id", type=int)
            row = query_one("SELECT * FROM users WHERE id = ?", (uid,))
            if row is None:
                abort(404)
            if row["is_admin"]:
                flash("Admin-Accounts können nicht gelöscht werden.", "error")
                return redirect(url_for("admin_users"))
            if uid == session.get("user_id"):
                flash("Eigenen Account kann nicht gelöscht werden.", "error")
                return redirect(url_for("admin_users"))
            if request.form.get("confirm") != "1":
                flash("Löschen nicht bestätigt.", "error")
                return redirect(url_for("admin_users"))
            db.execute("DELETE FROM wishlist WHERE user_id = ?", (uid,))
            db.execute("DELETE FROM users WHERE id = ?", (uid,))
            db.commit()
            flash(f"Account '{row['username']}' gelöscht.", "success")
            return redirect(url_for("admin_users"))
        elif action == "edit":
            uid = request.form.get("user_id", type=int)
            row = query_one("SELECT * FROM users WHERE id = ?", (uid,))
            if row is None:
                abort(404)
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            if not username:
                flash("Bitte einen Namen angeben.", "error")
                return redirect(url_for("admin_users"))
            if username != row["username"] and query_one(
                "SELECT id FROM users WHERE username = ?", (username,)
            ):
                flash("Name bereits vergeben.", "error")
                return redirect(url_for("admin_users"))
            if password:
                db.execute(
                    "UPDATE users SET username = ?, password_hash = ?, password_plain = ? WHERE id = ?",
                    (username, generate_password_hash(password), password, uid),
                )
            else:
                db.execute("UPDATE users SET username = ? WHERE id = ?", (username, uid))
            db.commit()
            flash(f"Account '{username}' aktualisiert.", "success")
            return redirect(url_for("admin_users"))
    users = query(
        "SELECT id, username, password_plain, is_admin, is_manager, see_invisible, created_at FROM users ORDER BY username"
    )
    return render_template(
        "admin_users.html", user=current_user(), users=[dict(u) for u in users],
    )


@app.route("/admin/rarities", methods=["GET", "POST"])
@admin_required
def admin_rarities():
    if request.method == "POST":
        action = request.form.get("action")
        db = get_db()
        if action == "add":
            name = request.form.get("name", "").strip()
            if name:
                max_order = query_one("SELECT COALESCE(MAX(sort_order), 0) AS m FROM rarities")["m"]
                db.execute(
                    "INSERT OR IGNORE INTO rarities (name, sort_order, custom) VALUES (?, ?, 1)",
                    (name, max_order + 1),
                )
                db.commit()
                flash("Rarity hinzugefügt.", "success")
        elif action == "delete":
            rid = request.form.get("rarity_id", type=int)
            row = query_one("SELECT custom FROM rarities WHERE id = ?", (rid,))
            if row and row["custom"]:
                db.execute("UPDATE items SET rarity_id = NULL WHERE rarity_id = ?", (rid,))
                db.execute("DELETE FROM rarities WHERE id = ?", (rid,))
                db.commit()
                flash("Eigene Rarity entfernt.", "success")
            else:
                flash("Offizielle Rarities können nicht gelöscht werden.", "error")
        return redirect(url_for("admin_rarities"))
    return render_template("admin_rarities.html", user=current_user(), rarities=all_rarities())


@app.errorhandler(403)
def forbidden(e):
    return render_template("error.html", user=current_user(), code=403,
                           message="Keine Berechtigung für diese Seite."), 403


@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", user=current_user(), code=404,
                           message="Seite nicht gefunden."), 404


with app.app_context():
    init_db()


if __name__ == "__main__":
    print(f"Datenbank: {DATABASE} (bleibt bei Updates erhalten, liegt außerhalb von Git)")
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8471)))
