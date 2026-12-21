(function () {
  "use strict";
  const csrf = document.querySelector('meta[name="csrf"]')?.content || "";
  const $ = (s, r = document) => r.querySelector(s);

  // sidebar toggle (mobile)
  $("#navToggle")?.addEventListener("click", () => $("#sidebar").classList.toggle("open"));

  // flash auto-dismiss is intentionally not used: errors stay until read.

  // ---------------- upload page ----------------
  const form = $("#uploadForm");
  if (form) {
    const input = $("#image"), drop = $("#dropzone"), preview = $("#previewWrap"),
          img = $("#previewImg"), msg = $("#uploadMsg"), btn = $("#runBtn"), overlay = $("#overlay"),
          maxBytes = parseInt(form.dataset.maxBytes, 10);
    const OK = ["image/jpeg", "image/png"];
    const showError = (t) => { msg.textContent = t; msg.classList.remove("d-none"); };
    const clear = () => { msg.classList.add("d-none"); msg.textContent = ""; };
    function setFile(file) {
      clear(); btn.disabled = true; preview.classList.add("d-none");
      if (!file) return;
      if (!OK.includes(file.type) || !/\.(jpe?g|png)$/i.test(file.name)) return showError("Only JPG, JPEG and PNG files are allowed.");
      if (file.size > maxBytes) return showError("File is larger than " + (maxBytes / 1048576) + " MB.");
      if (file.size === 0) return showError("The file is empty.");
      const url = URL.createObjectURL(file);
      img.onload = () => { $("#previewMeta").textContent = file.name + " - " + img.naturalWidth + " x " + img.naturalHeight + " px - " + (file.size / 1024).toFixed(0) + " KB"; URL.revokeObjectURL(url); };
      img.onerror = () => { showError("This file could not be displayed as an image."); btn.disabled = true; preview.classList.add("d-none"); };
      img.src = url; preview.classList.remove("d-none"); btn.disabled = false;
    }
    input.addEventListener("change", () => setFile(input.files[0]));
    ["dragenter", "dragover"].forEach(e => drop.addEventListener(e, ev => { ev.preventDefault(); drop.classList.add("dragover"); }));
    ["dragleave", "drop"].forEach(e => drop.addEventListener(e, ev => { ev.preventDefault(); drop.classList.remove("dragover"); }));
    drop.addEventListener("drop", ev => { if (ev.dataTransfer.files.length) { input.files = ev.dataTransfer.files; setFile(input.files[0]); } });
    drop.addEventListener("keydown", ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); input.click(); } });
    form.addEventListener("submit", async ev => {
      ev.preventDefault();
      if (!input.files[0]) return showError("Choose an image first.");
      clear(); overlay.classList.add("show"); btn.disabled = true;
      try {
        const fd = new FormData(); fd.append("image", input.files[0]);
        const resp = await fetch("/api/inspect", { method: "POST", headers: { "X-CSRFToken": csrf }, body: fd });
        const data = await resp.json().catch(() => ({ error: "Unexpected server response." }));
        if (!resp.ok) throw new Error(data.error || "Inspection failed.");
        window.location.href = data.redirect;
      } catch (e) {
        overlay.classList.remove("show"); btn.disabled = false; showError(e.message);
      }
    });
  }

  // ---------------- results: image comparison ----------------
  const cmp = $("#compare");
  if (cmp) {
    const id = cmp.dataset.id, left = $("#cmpLeft"), right = $("#cmpRight"), slider = $("#cmpSlider");
    const grid = $("#cmpGrid"), wipe = $("#cmpWipe"), modes = document.getElementsByName("cmpMode");
    const src = n => "/media/" + id + "/" + n;
    function render() {
      const mode = [...modes].find(m => m.checked).value;
      $("#capL").textContent = left.selectedOptions[0].text; $("#capR").textContent = right.selectedOptions[0].text;
      $("#imgL").src = src(left.value); $("#imgR").src = src(right.value);
      $("#wipeBase").src = src(left.value); $("#wipeTop").src = src(right.value);
      grid.classList.toggle("d-none", mode !== "side"); wipe.classList.toggle("d-none", mode !== "wipe");
      slider.disabled = mode !== "wipe";
    }
    function move() { $("#wipeTopWrap").style.clipPath = "inset(0 0 0 " + slider.value + "%)"; $("#wipeHandle").style.left = slider.value + "%"; }
    [left, right, ...modes].forEach(el => el.addEventListener("change", render));
    slider.addEventListener("input", move); render(); move();
  }

  // ---------------- history: delete confirmation ----------------
  const modalEl = $("#deleteModal");
  if (modalEl) {
    modalEl.addEventListener("show.bs.modal", ev => {
      const b = ev.relatedTarget;
      $("#deleteForm").action = "/inspections/" + b.dataset.id + "/delete";
      $("#deleteName").textContent = "#" + b.dataset.id + " (" + b.dataset.name + ")";
    });
  }
})();
