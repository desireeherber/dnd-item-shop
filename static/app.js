document.addEventListener("DOMContentLoaded", function () {
  var catSelect = document.getElementById("category_select");
  var catCustom = document.getElementById("category_custom");
  if (catSelect && catCustom) {
    var sync = function () {
      catCustom.style.display = catSelect.value === "__custom__" ? "block" : "none";
    };
    catSelect.addEventListener("change", sync);
    sync();
  }

  var desc = document.getElementById("description") || document.querySelector(".rich-area");
  var insBtns = document.querySelectorAll(".insert-table, #insert-table");
  var dlg = document.getElementById("table-dialog");
  if (insBtns.length && desc && dlg) {
    var lastPos = 0;
    var activeArea = desc;
    var track = function (e) {
      if (e && e.target && e.target.classList.contains("rich-area")) { activeArea = e.target; }
      lastPos = activeArea.selectionStart;
    };
    document.querySelectorAll(".rich-area").forEach(function (a) {
      a.addEventListener("click", track);
      a.addEventListener("keyup", track);
      a.addEventListener("select", track);
      a.addEventListener("focus", track);
    });
    insBtns.forEach(function (insBtn) {
      insBtn.addEventListener("click", function () {
        lastPos = activeArea.selectionStart;
        if (dlg.showModal) { dlg.showModal(); }
      });
    });
    var okBtn = document.getElementById("tbl-ok");
    if (okBtn) {
      okBtn.addEventListener("click", function () {
        var rows = Math.max(1, Math.min(50, parseInt(document.getElementById("tbl-rows").value, 10) || 3));
        var cols = Math.max(1, Math.min(10, parseInt(document.getElementById("tbl-cols").value, 10) || 2));
        var header = document.getElementById("tbl-header").checked;
        var line = function (n) {
          var cells = [];
          for (var i = 0; i < cols; i++) { cells.push((header && n === 0 ? "Spalte " : "Zelle ") + (i + 1)); }
          return "| " + cells.join(" | ") + " |";
        };
        var sep = "| " + Array.from({ length: cols }, function () { return "---"; }).join(" | ") + " |";
        var tpl = "\n" + line(0) + "\n" + sep + "\n";
        for (var r = 1; r < rows; r++) { tpl += line(r) + "\n"; }
        activeArea.value = activeArea.value.slice(0, lastPos) + tpl + activeArea.value.slice(lastPos);
        activeArea.focus();
        activeArea.selectionStart = activeArea.selectionEnd = lastPos + tpl.length;
        dlg.close();
      });
    }
  }

  var linkBtn = document.getElementById("insert-link");
  if (linkBtn && desc) {
    linkBtn.addEventListener("click", function () {
      var start = desc.selectionStart, end = desc.selectionEnd;
      var sel = desc.value.slice(start, end);
      if (!sel) { return; }
      var url = prompt("Link-URL (https://…):", "https://");
      if (!url || !/^https?:\/\//i.test(url)) { return; }
      desc.value = desc.value.slice(0, start) + "[" + sel + "](" + url + ")" + desc.value.slice(end);
      desc.focus();
    });
  }

  document.querySelectorAll(".rich-area").forEach(function (ta) {
    var bar = ta.closest("label") ? ta.closest("label").querySelector(".rich-toolbar") : ta.parentElement.querySelector(".rich-toolbar");
    if (!bar) { bar = ta.previousElementSibling; }
    if (!bar || !bar.classList.contains("rich-toolbar")) { return; }
    bar.querySelectorAll(".rich-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var md = btn.getAttribute("data-md");
        if (!md) { return; }
        var start = ta.selectionStart, end = ta.selectionEnd;
        var sel = ta.value.slice(start, end);
        if (md === "NEWLINE") {
          ta.value = ta.value.slice(0, start) + "\n" + ta.value.slice(end);
          ta.focus();
          ta.selectionStart = ta.selectionEnd = start + 1;
          return;
        }
        ta.value = ta.value.slice(0, start) + md + sel + md + ta.value.slice(end);
        ta.focus();
        ta.selectionStart = start + md.length;
        ta.selectionEnd = start + md.length + sel.length;
      });
    });
  });

  // Eigene Kategorie: Checkbox zum Katalog-Hinzufügen einblenden
  var catSel = document.getElementById("category_select");
  var catCustom = document.getElementById("category_custom");
  var addWrap = document.getElementById("add_category_wrap");
  if (catSel && catCustom && addWrap) {
    var syncCat = function () {
      var show = catSel.value === "__custom__";
      catCustom.style.display = show ? "" : "none";
      addWrap.style.display = show && catCustom.value.trim() !== "" ? "" : "none";
    };
    catSel.addEventListener("change", syncCat);
    catCustom.addEventListener("input", syncCat);
    syncCat();
  }

  // „Andere…": Freitextfeld für eigene Klasse ein-/ausblenden und mitsenden
  var classSel = document.querySelector('select[name="classes"][multiple]');
  var classCustom = document.getElementById("class_custom");
  if (classSel && classCustom) {
    var syncCustom = function () {
      var has = Array.prototype.some.call(classSel.options, function (o) { return o.value === "__custom__" && o.selected; });
      classCustom.style.display = has ? "" : "none";
      if (!has) { classCustom.value = ""; }
    };
    classSel.addEventListener("change", syncCustom);
    syncCustom();
    classSel.closest("form").addEventListener("submit", function () {
      if (classCustom.value.trim()) {
        var o = document.createElement("option");
        o.value = classCustom.value.trim(); o.textContent = classCustom.value.trim(); o.selected = true;
        classSel.appendChild(o);
      }
    });
  }

  // Mehrfachauswahl: erneutes Anklicken einer ausgewählten Klasse hebt die Auswahl auf
  document.querySelectorAll('select[multiple] option').forEach(function (opt) {
    opt.addEventListener("mousedown", function (e) {
      opt.selected = !opt.selected;
      e.preventDefault();
      opt.closest("select").dispatchEvent(new Event("change"));
    });
  });

  // 2-stufiges Material-Dropdown (Seltenheit -> Material)
  var matsByRar = {};
  var dataEl = document.getElementById("materials-by-rarity");
  if (dataEl) { try { matsByRar = JSON.parse(dataEl.textContent); } catch (e) { matsByRar = {}; } }
  document.querySelectorAll(".mat-row").forEach(function (row) {
    var rarSel = row.querySelector(".mat-rarity");
    var pick = row.querySelector(".mat-pick");
    var nameIn = row.querySelector(".mat-name");
    if (!rarSel || !pick || !nameIn) { return; }
    var fill = function () {
      var list = matsByRar[rarSel.value] || [];
      pick.innerHTML = '<option value="">– wählen –</option>';
      list.forEach(function (n) {
        var o = document.createElement("option");
        o.value = n; o.textContent = n;
        if (n === nameIn.value) { o.selected = true; }
        pick.appendChild(o);
      });
      if (nameIn.value && list.indexOf(nameIn.value) === -1) {
        var c = document.createElement("option");
        c.value = nameIn.value; c.textContent = nameIn.value + " (frei)";
        c.selected = true;
        pick.appendChild(c);
      }
    };
    rarSel.addEventListener("change", fill);
    pick.addEventListener("change", function () { if (pick.value) { nameIn.value = pick.value; } });
    fill();
  });

  var bulkForm = document.getElementById("bulk-form");
  var countLbl = document.getElementById("bulk-count");
  var selAll = document.getElementById("sel-all");
  var raritySel = document.getElementById("bulk-rarity");
  var actionSel = document.getElementById("bulk-action");
  var updateCount = function () {
    var n = document.querySelectorAll(".sel-box:checked").length;
    if (countLbl) { countLbl.textContent = n + " ausgew\u00e4hlt"; }
    if (raritySel && actionSel) { raritySel.style.display = actionSel.value === "rarity" ? "" : "none"; }
    var durInp = document.getElementById("bulk-duration");
    if (durInp && actionSel) { durInp.style.display = actionSel.value === "duration" ? "" : "none"; }
    var npcSel = document.getElementById("bulk-npc");
    if (npcSel && actionSel) { npcSel.style.display = actionSel.value === "npc" ? "" : "none"; }
  };
  document.addEventListener("change", function (e) {
    if (e.target.classList && e.target.classList.contains("sel-box")) { updateCount(); }
    if (e.target === selAll) {
      document.querySelectorAll(".sel-box").forEach(function (b) { b.checked = selAll.checked; });
      updateCount();
    }
    if (e.target === actionSel) { updateCount(); }
  });
  if (bulkForm) {
    bulkForm.addEventListener("submit", function (e) {
      var sub = e.submitter;
      if (sub && sub.getAttribute("formaction")) { return; }
      var n = document.querySelectorAll(".sel-box:checked").length;
      if (n === 0) { e.preventDefault(); return; }
      if (actionSel && actionSel.value === "delete") {
        if (!confirm("Wirklich " + n + " Item(s) l\u00f6schen?")) { e.preventDefault(); return; }
        var inp = document.createElement("input");
        inp.type = "hidden"; inp.name = "confirm_count"; inp.value = String(n);
        bulkForm.appendChild(inp);
      }
    });
  }
  updateCount();

  document.querySelectorAll(".wish-btn").forEach(function (btn) {
    var tip = btn.parentElement.querySelector(".wish-tip");
    var timer = null;
    if (!tip) { return; }
    tip.textContent = btn.getAttribute("data-tip") || "";
    btn.addEventListener("mouseenter", function () {
      timer = setTimeout(function () {
        tip.classList.add("show");
        tip.style.whiteSpace = "nowrap";
        var w = tip.offsetWidth, h = tip.offsetHeight;
        if (h > 0 && w / h > 3 / 2) {
          var txt = tip.textContent;
          var mid = Math.ceil(txt.length / 2);
          tip.style.whiteSpace = "normal";
          tip.textContent = txt.slice(0, mid) + "\n" + txt.slice(mid);
        }
      }, 1000);
    });
    btn.addEventListener("mouseleave", function () {
      clearTimeout(timer);
      tip.classList.remove("show");
    });
  });

  var form = document.getElementById("filter-form");
  if (!form) return;

  var debounce = null;
  form.addEventListener("input", function (e) {
    if (e.target.matches("input[type=search]")) {
      clearTimeout(debounce);
      debounce = setTimeout(function () { form.submit(); }, 450);
      return;
    }
    if (e.target.matches("input[type=checkbox], input[type=radio], select")) {
      if (e.target.closest("details.filter-dd")) return;  // Mehrfachauswahl im Dropdown: nicht sofort absenden
      form.submit();
    }
  });
});

// Forge planner (/schmiede)
if (document.querySelector('.forge-row')) {

document.querySelectorAll(".forge-edit-btn").forEach(function (b) {
  b.addEventListener("click", function () {
    var f = document.getElementById("edit-" + b.dataset.wid);
    f.style.display = f.style.display === "none" ? "" : "none";
  });
});
document.querySelectorAll(".forge-worker").forEach(function (el) {
  var show = function () {
    var t = el.dataset.tasks || "(keine Tasks)";
    alert("Tasks von " + el.querySelector("strong").textContent + ":\n" + t);
  };
  el.addEventListener("click", function (e) { if (!e.target.closest("form") && !e.target.closest("button")) show(); });
  el.addEventListener("mouseenter", function () {
    el.title = (el.dataset.tasks || "(keine Tasks)");
  });
});
document.querySelectorAll(".forge-tile-edit").forEach(function (b) {
  b.addEventListener("click", function (e) {
    e.stopPropagation();
    var modal = document.getElementById("slot-modal");
    var slotsBox = document.getElementById("sm-slots");
    document.getElementById("sm-date").textContent = b.dataset.d + "." + b.dataset.m + "." + b.dataset.y;
    var ex = document.getElementById("sm-existing");
    var key = b.dataset.worker + "|" + b.dataset.y + "-" + b.dataset.m + "-" + b.dataset.d;
    var rows = (window.__dayTasksRaw && window.__dayTasksRaw[key]) || [];
    ex.innerHTML = "";
    if (!rows.length) { ex.innerHTML = '<span class="muted" style="font-size:0.75rem;">Noch keine Einträge an diesem Tag.</span>'; }
    rows.forEach(function (r) {
      var row = document.createElement("div");
      row.className = "sm-existing-row";
      row.innerHTML = '<span>' + r.title + ' (' + (r.h + 1) + '–' + (r.h + r.dur) + ' h)</span>' +
        '<span class="sm-existing-actions"><button type="button" class="sm-edit" title="Bearbeiten">✏️</button>' +
        '<button type="button" class="sm-del" title="Löschen">🗑</button></span>';
      row.querySelector(".sm-del").addEventListener("click", function () {
        if (confirm("Task '" + r.title + "' löschen?")) {
          document.getElementById("df-id").value = r.id;
          document.getElementById("del-form").submit();
        }
      });
      row.querySelector(".sm-edit").addEventListener("click", function () {
        selStart = r.h; selEnd = r.h + r.dur - 1; paint();
        var nt = prompt("Task-Name:", r.title);
        if (nt) {
          document.getElementById("tf-worker").value = modal.dataset.worker;
          document.getElementById("tf-y").value = modal.dataset.y;
          document.getElementById("tf-m").value = modal.dataset.m;
          document.getElementById("tf-d").value = modal.dataset.d;
          document.getElementById("tf-h").value = r.h;
          document.getElementById("tf-dur").value = r.dur;
          document.getElementById("tf-title").value = nt;
          document.getElementById("tf-sections").innerHTML = "";
          var ow = document.createElement("input"); ow.type = "hidden"; ow.name = "overwrite"; ow.value = "1";
          document.getElementById("task-form").appendChild(ow);
          document.getElementById("task-form").submit();
        }
      });
      ex.appendChild(row);
    });
    modal.dataset.worker = b.dataset.worker;
    modal.dataset.y = b.dataset.y; modal.dataset.m = b.dataset.m; modal.dataset.d = b.dataset.d;
    slotsBox.innerHTML = "";
    var selStart = null, selEnd = null, painting = false;
    for (var h = 0; h < 12; h++) {
      var c = document.createElement("div");
      c.className = "slot-modal-cell"; c.dataset.h = h;
      c.textContent = (h + 1) + " h";
      c.addEventListener("mousedown", function (ev) { painting = true; selStart = +this.dataset.h; selEnd = selStart; paint(); ev.preventDefault(); });
      c.addEventListener("mouseenter", function () { if (painting) { selEnd = +this.dataset.h; paint(); } });
      slotsBox.appendChild(c);
    }
    document.addEventListener("mouseup", function () { painting = false; }, { once: true });
    function paint() {
      var lo = Math.min(selStart, selEnd), hi = Math.max(selStart, selEnd);
      slotsBox.querySelectorAll(".slot-modal-cell").forEach(function (c) {
        var h = +c.dataset.h;
        c.classList.toggle("sel", h >= lo && h <= hi);
      });
    }
    document.getElementById("sm-ok").onclick = function () {
      if (selStart === null) { modal.style.display = "none"; return; }
      var lo = Math.min(selStart, selEnd), hi = Math.max(selStart, selEnd);
      var title = prompt("Task-Name:");
      if (!title) return;
      document.getElementById("tf-worker").value = modal.dataset.worker;
      document.getElementById("tf-y").value = modal.dataset.y;
      document.getElementById("tf-m").value = modal.dataset.m;
      document.getElementById("tf-d").value = modal.dataset.d;
      document.getElementById("tf-h").value = lo;
      document.getElementById("tf-dur").value = hi - lo + 1;
      document.getElementById("tf-title").value = title;
      document.getElementById("tf-sections").innerHTML = "";
      var ow = document.createElement("input");
      ow.type = "hidden"; ow.name = "overwrite"; ow.value = "1";
      document.getElementById("task-form").appendChild(ow);
      document.getElementById("task-form").submit();
    };
    document.getElementById("sm-cancel").onclick = function () { modal.style.display = "none"; };
    modal.style.display = "flex";
  });
});
document.querySelectorAll(".forge-slots").forEach(function (box) {
  box.addEventListener("click", function (e) {
    var slot = e.target.closest(".forge-slot");
    if (!slot) return;
    if (slot.classList.contains("forge-task")) {
      if (confirm("Task wirklich löschen?")) {
        document.getElementById("df-id").value = slot.dataset.task;
        document.getElementById("del-form").submit();
      }
      return;
    }
    var title = prompt("Task-Titel:");
    if (!title) return;
    var dur = parseInt(prompt("Dauer in Stunden (1-12):", "1"), 10);
    if (!dur || dur < 1 || dur > 12) { alert("Ungültige Dauer."); return; }
    document.getElementById("tf-worker").value = box.dataset.worker;
    document.getElementById("tf-y").value = box.dataset.y;
    document.getElementById("tf-m").value = box.dataset.m;
    document.getElementById("tf-d").value = box.dataset.d;
    document.getElementById("tf-h").value = slot.dataset.h;
    document.getElementById("tf-dur").value = dur;
    document.getElementById("tf-title").value = title;
    document.getElementById("task-form").submit();
  });
});

}
