(function () {
  "use strict";
  const LABELS = {
    no_defect: "No defect", missing_component: "Missing component", soldering_defect: "Soldering defect",
    open_track: "Broken / open track", surface_scratch: "Surface scratch", misalignment: "Component misalignment",
  };
  const COLORS = {
    no_defect: "#17895a", missing_component: "#c93a3a", soldering_defect: "#e08a1e",
    open_track: "#7a3fc4", surface_scratch: "#2f6fed", misalignment: "#0f9fb0",
  };
  const make = (id, cfg) => { const el = document.getElementById(id); return el ? new Chart(el, cfg) : null; };
  const noData = (id, show) => { const e = document.getElementById(id + "Empty"); if (e) e.classList.toggle("d-none", !show); document.getElementById(id)?.classList.toggle("d-none", show); };
  const charts = {};

  function draw(s) {
    Chart.defaults.font.family = '"Segoe UI", system-ui, sans-serif';
    const keys = Object.keys(s.by_label);
    const opts = { responsive: true, maintainAspectRatio: false };
    Object.values(charts).forEach(c => c && c.destroy());
    noData("chartDefects", keys.length === 0);
    charts.defects = keys.length ? make("chartDefects", {
      type: "doughnut",
      data: { labels: keys.map(k => LABELS[k] || k), datasets: [{ data: keys.map(k => s.by_label[k]), backgroundColor: keys.map(k => COLORS[k] || "#888") }] },
      options: { ...opts, plugins: { legend: { position: "bottom" } } },
    }) : null;

    const defectKeys = keys.filter(k => k !== "no_defect");
    noData("chartCategory", defectKeys.length === 0);
    charts.category = defectKeys.length ? make("chartCategory", {
      type: "bar",
      data: { labels: defectKeys.map(k => LABELS[k] || k), datasets: [{ label: "Inspections", data: defectKeys.map(k => s.by_label[k]), backgroundColor: defectKeys.map(k => COLORS[k] || "#888") }] },
      options: { ...opts, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
    }) : null;

    noData("chartTrend", s.trend.length === 0);
    charts.trend = s.trend.length ? make("chartTrend", {
      type: "line",
      data: { labels: s.trend.map(t => t.day), datasets: [
        { label: "Total", data: s.trend.map(t => t.total), borderColor: "#1d4a86", tension: .25 },
        { label: "Passed", data: s.trend.map(t => t.passed), borderColor: "#17895a", tension: .25 },
        { label: "Failed", data: s.trend.map(t => t.failed), borderColor: "#c93a3a", tension: .25 },
      ] },
      options: { ...opts, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } }, plugins: { legend: { position: "bottom" } } },
    }) : null;

    const pf = [s.passed, s.failed, s.review];
    noData("chartPassFail", pf.every(v => v === 0));
    charts.pf = pf.some(v => v > 0) ? make("chartPassFail", {
      type: "doughnut",
      data: { labels: ["Passed", "Failed", "Needs review"], datasets: [{ data: pf, backgroundColor: ["#17895a", "#c93a3a", "#e0a21e"] }] },
      options: { ...opts, plugins: { legend: { position: "bottom" } } },
    }) : null;

    const sev = ["Low", "Medium", "High"], sevData = sev.map(k => s.by_severity[k] || 0);
    noData("chartSeverity", sevData.every(v => v === 0));
    charts.sev = sevData.some(v => v > 0) ? make("chartSeverity", {
      type: "bar",
      data: { labels: sev, datasets: [{ label: "Failed inspections", data: sevData, backgroundColor: ["#2f6fed", "#e0a21e", "#c93a3a"] }] },
      options: { ...opts, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
    }) : null;
  }

  async function load() {
    const days = document.getElementById("days")?.value || 30;
    try {
      const r = await fetch("/api/stats?days=" + days, { headers: { Accept: "application/json" } });
      if (!r.ok) throw new Error();
      draw(await r.json());
    } catch (e) {
      document.querySelectorAll(".chart-error").forEach(el => el.classList.remove("d-none"));
    }
  }
  document.getElementById("days")?.addEventListener("change", load);
  load();
})();
