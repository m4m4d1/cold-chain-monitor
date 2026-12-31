// Vaccine Cold-Chain Monitor dashboard. Talks to the API; when there is no
// API (the GitHub Pages demo) it reads the same responses from data/demo.json.
(function () {
  "use strict";
  var root = document.documentElement;
  var demo = null;
  var selected = null;
  var chart = null;

  // ---- language ---------------------------------------------------------
  try {
    var saved = localStorage.getItem("lang") || ((navigator.language || "").slice(0, 2) === "id" ? "id" : "en");
    root.dataset.lang = saved;
  } catch (e) {}
  document.querySelector(".lang").addEventListener("click", function () {
    root.dataset.lang = root.dataset.lang === "en" ? "id" : "en";
    try { localStorage.setItem("lang", root.dataset.lang); } catch (e) {}
  });

  function esc(s) { var d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; }
  function t(en, id) { return '<span class="t-en">' + esc(en) + '</span><span class="t-id">' + esc(id) + "</span>"; }
  function fmt(v, digits) { return v == null ? "–" : Number(v).toFixed(digits == null ? 1 : digits); }
  function num(v) { return v == null ? "–" : Number(v).toLocaleString(root.dataset.lang === "id" ? "id-ID" : "en-GB"); }

  // ---- data -------------------------------------------------------------
  async function api(path) {
    if (!demo) {
      try {
        var res = await fetch("api/" + path);
        if (res.ok && (res.headers.get("content-type") || "").indexOf("json") !== -1) return res.json();
      } catch (e) {}
      var file = await fetch("data/demo.json");
      demo = await file.json();
      document.body.classList.add("is-demo");
    }
    return demo.api[path];
  }

  var STATUS = {
    ok: ["Within +2 to +8 °C", "Dalam +2 s/d +8 °C"], warning: ["Warning", "Waspada"],
    offline: ["Logger offline", "Logger mati"], alarm: ["Alarm", "Alarm"]
  };
  var VACCINES = {
    bcg: ["BCG", "BCG"], bopv: ["bOPV", "bOPV"], ipv: ["IPV", "IPV"], hepb: ["Hepatitis B", "Hepatitis B"],
    dpt_hb_hib: ["DPT-HB-Hib", "DPT-HB-Hib"], mr: ["MR", "MR"], pcv: ["PCV", "PCV"], td: ["Td", "Td"]
  };

  // ---- rendering --------------------------------------------------------
  function statusTag(status) {
    var l = STATUS[status] || [status, status];
    return '<span class="status s-' + esc(status) + '">' + t(l[0], l[1]) + "</span>";
  }

  function renderKpis(summary) {
    var c = summary.status_counts;
    var items = [
      ["var(--ok)", c.ok + "/" + summary.units, "Units in range", "Unit dalam rentang"],
      ["var(--warning)", c.warning, "Warning", "Waspada"],
      ["var(--alarm)", c.alarm, "Alarm", "Alarm"],
      ["var(--offline)", c.offline, "Logger offline", "Logger mati"],
      ["var(--freeze)", num(summary.doses_at_risk), "Doses at risk", "Dosis berisiko"],
      ["var(--accent)", summary.shipments_in_transit, "Shipments on the road", "Pengiriman di jalan"]
    ];
    document.getElementById("kpis").innerHTML = items.map(function (k) {
      return '<div class="kpi" style="--c:' + k[0] + '"><b>' + esc(k[1]) + "</b><span>" + t(k[2], k[3]) + "</span></div>";
    }).join("");
  }

  var ORDER = ["ok", "warning", "offline", "alarm"];

  function renderTable(facilities) {
    var rows = facilities.slice().sort(function (a, b) {
      return ORDER.indexOf(b.status) - ORDER.indexOf(a.status) || b.doses_at_risk - a.doses_at_risk;
    });
    document.getElementById("facility-rows").innerHTML = rows.map(function (f) {
      var temp = f.temp_min == null ? "–" : f.temp_min === f.temp_max ? fmt(f.temp_min) : fmt(f.temp_min) + " – " + fmt(f.temp_max);
      var out = f.temp_min != null && (f.temp_min < 2 || f.temp_max > 8);
      return '<tr data-id="' + esc(f.id) + '"' + (f.id === selected ? ' class="selected"' : "") + ">" +
        "<td><b>" + esc(f.name) + "</b><small>" + esc(f.town) + "</small></td>" +
        "<td>" + t(f.level_label.en, f.level_label.id) + "</td><td>" + statusTag(f.status) + "</td>" +
        '<td class="num">' + f.units.length + '</td><td class="num' + (out ? " bad" : "") + '">' + temp + "</td>" +
        '<td class="num' + (f.doses_at_risk ? " bad" : "") + '">' + num(f.doses_at_risk) + "</td></tr>";
    }).join("");
  }

  function renderUnits(f) {
    document.getElementById("d-units").innerHTML = f.units.map(function (u) {
      var e = u.exposure_24h;
      return '<div class="unit s-' + esc(u.status) + '"><span>' + t(u.type_label.en, u.type_label.id) + " · " + esc(u.id) + "</span>" +
        "<b>" + (u.latest ? fmt(u.latest.temperature) + " °C" : "–") + "</b> " + statusTag(u.status) +
        "<small>" + t("24 h: ", "24 jam: ") + e.minutes_heat + " min &gt; 8 °C · " + e.minutes_cold + " min &lt; 2 °C</small></div>";
    }).join("");
    var stock = document.getElementById("d-stock");
    if (!f.stock_at_risk.length) {
      stock.innerHTML = '<span class="muted">' + t("No stock at risk in the last 72 hours.", "Tidak ada stok berisiko dalam 72 jam terakhir.") + "</span>";
      return;
    }
    stock.innerHTML = f.stock_at_risk.map(function (r) {
      var v = VACCINES[r.vaccine] || [r.vaccine, r.vaccine];
      var why = r.reasons.map(function (x) {
        return x === "freeze" ? t("frozen: shake test", "beku: uji kocok") : t("heat: check VVM", "panas: periksa VVM");
      }).join(", ");
      return '<span class="chip ' + esc(r.reasons[0]) + '"><b>' + esc(v[0]) + "</b> " + num(r.doses) + " · " + why + "</span>";
    }).join("");
  }

  async function renderChart(f) {
    var series = await Promise.all(f.units.map(function (u) { return api("units/" + u.id + "/readings?hours=72&step=30"); }));
    // Line the units up on 30-minute slots; missing slots (logger offline) stay empty.
    var slots = {};
    series.forEach(function (rows) { (rows || []).forEach(function (r) { slots[Math.floor(Date.parse(r.timestamp) / 1800000)] = true; }); });
    var keys = Object.keys(slots).map(Number).sort(function (a, b) { return a - b; });
    var labels = keys.map(function (k) {
      return new Date(k * 1800000).toLocaleString(root.dataset.lang === "id" ? "id-ID" : "en-GB", { weekday: "short", hour: "2-digit", minute: "2-digit" });
    });
    var style = getComputedStyle(root);
    var css = function (v) { return style.getPropertyValue(v).trim(); };
    var palette = [css("--accent"), css("--heat"), css("--freeze"), css("--muted")];
    var datasets = [
      { label: "+8 °C", data: keys.map(function () { return 8; }), borderColor: css("--alarm"), borderDash: [5, 4], borderWidth: 1, pointRadius: 0 },
      { label: "+2 °C", data: keys.map(function () { return 2; }), borderColor: css("--accent"), borderDash: [5, 4], borderWidth: 1, pointRadius: 0,
        fill: "-1", backgroundColor: "rgba(31, 157, 107, 0.08)" }
    ];
    series.forEach(function (rows, i) {
      var byKey = {};
      (rows || []).forEach(function (r) { byKey[Math.floor(Date.parse(r.timestamp) / 1800000)] = r.temperature; });
      datasets.push({ label: f.units[i].id, data: keys.map(function (k) { return byKey[k] == null ? null : byKey[k]; }),
        borderColor: palette[i % palette.length], borderWidth: 2, pointRadius: 0, tension: 0.25, spanGaps: false });
    });
    if (chart) chart.destroy();
    chart = new window.Chart(document.getElementById("d-chart"), {
      type: "line",
      data: { labels: labels, datasets: datasets },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        interaction: { mode: "index", intersect: false },
        plugins: { legend: { labels: { boxWidth: 12, color: css("--muted") } } },
        scales: {
          x: { ticks: { maxTicksLimit: 6, color: css("--muted") }, grid: { display: false } },
          y: { title: { display: true, text: "°C" }, suggestedMin: 0, suggestedMax: 10, grid: { color: css("--line") } }
        }
      }
    });
  }

  function renderDetail(f) {
    document.getElementById("d-name").textContent = f.name;
    document.getElementById("d-where").innerHTML = esc(f.town) + " · " + esc(f.province) + " · " + t(f.level_label.en, f.level_label.id);
    document.getElementById("d-status").innerHTML = statusTag(f.status);
    document.getElementById("d-risk").textContent = num(f.doses_at_risk);
    document.getElementById("d-risk-of").innerHTML = t("of " + num(f.doses) + " doses at risk", "dari " + num(f.doses) + " dosis berisiko");
    renderUnits(f);
    renderChart(f);
  }

  // ---- wiring -----------------------------------------------------------
  var facilitiesCache = [];

  function select(id) {
    selected = id;
    var f = facilitiesCache.find(function (x) { return x.id === id; });
    if (!f) return;
    document.querySelectorAll("#facility-rows tr").forEach(function (tr) { tr.classList.toggle("selected", tr.dataset.id === id); });
    renderDetail(f);
    document.dispatchEvent(new CustomEvent("cc:selected", { detail: f }));
  }

  document.getElementById("facility-rows").addEventListener("click", function (e) {
    var tr = e.target.closest("tr");
    if (tr) select(tr.dataset.id);
  });
  document.addEventListener("cc:select", function (e) { select(e.detail); });

  async function refresh() {
    var results = await Promise.all([api("facilities"), api("summary")]);
    facilitiesCache = results[0];
    renderKpis(results[1]);
    renderTable(facilitiesCache);
    var latest = [];
    facilitiesCache.forEach(function (f) { f.units.forEach(function (u) { if (u.latest) latest.push(u.latest.timestamp); }); });
    latest = latest.sort().pop();
    document.getElementById("updated").textContent = latest ? new Date(latest).toLocaleString() : "–";
    if (!selected && results[1].worst) selected = results[1].worst.facility_id;
    select(selected);
    document.dispatchEvent(new CustomEvent("cc:data", { detail: { facilities: facilitiesCache, summary: results[1], api: api } }));
  }

  refresh();
  setInterval(function () { if (!demo) refresh(); }, 60000);
})();
