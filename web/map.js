// Map of stores, puskesmas and shipments, plus the alerts panel.
// Listens to the dashboard's events from app.js.
(function () {
  "use strict";
  var COLORS = { ok: "--ok", warning: "--warning", offline: "--offline", alarm: "--alarm" };
  var LABELS = {
    ok: ["Within +2 to +8 °C", "Dalam +2 s/d +8 °C"], warning: ["Warning", "Waspada"],
    offline: ["Logger offline", "Logger mati"], alarm: ["Alarm", "Alarm"]
  };
  var RADIUS = { province: 11, district: 8, puskesmas: 6 };
  var map = null;
  var markers = {};
  var shipLayer = null;
  var shipMarkers = {};

  function esc(s) { var d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; }
  function t(en, id) { return '<span class="t-en">' + esc(en) + '</span><span class="t-id">' + esc(id) + "</span>"; }
  function color(status) { return getComputedStyle(document.documentElement).getPropertyValue(COLORS[status] || "--muted").trim(); }
  function when(iso) {
    return new Date(iso).toLocaleString(document.documentElement.dataset.lang === "id" ? "id-ID" : "en-GB",
      { weekday: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  }

  function drawMap(facilities) {
    if (!window.L) return;
    if (!map) {
      map = window.L.map("map", { scrollWheelZoom: false }).setView([-4.5, 132], 5);
      window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 13, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
      }).addTo(map);
      map.fitBounds(facilities.map(function (f) { return [f.lat, f.lon]; }), { padding: [24, 24] });
      shipLayer = window.L.layerGroup().addTo(map);
      document.getElementById("legend").innerHTML = Object.keys(LABELS).map(function (k) {
        return '<span class="status s-' + k + '">' + t(LABELS[k][0], LABELS[k][1]) + "</span>";
      }).join("") + "<span>" + t("Large: provincial store · small: puskesmas", "Besar: gudang provinsi · kecil: puskesmas") + "</span>";
    }
    facilities.forEach(function (f) {
      var c = color(f.status);
      var temps = f.temp_min == null ? "–" : f.temp_min.toFixed(1) + " – " + f.temp_max.toFixed(1) + " °C";
      var popup = "<b>" + esc(f.name) + "</b><br>" + esc(f.town) + " · " + esc(f.province) + "<br>" +
        t(f.level_label.en, f.level_label.id) + " · " + t(LABELS[f.status][0], LABELS[f.status][1]) +
        "<br>" + temps + (f.doses_at_risk ? "<br><b>" + f.doses_at_risk + "</b> " + t("doses at risk", "dosis berisiko") : "");
      if (markers[f.id]) {
        markers[f.id].setStyle({ color: c, fillColor: c }).setPopupContent(popup);
      } else {
        markers[f.id] = window.L.circleMarker([f.lat, f.lon], { radius: RADIUS[f.level] || 7, color: c, fillColor: c, fillOpacity: 0.75, weight: 2 })
          .bindPopup(popup).addTo(map)
          .on("click", function () { document.dispatchEvent(new CustomEvent("cc:select", { detail: f.id })); });
      }
    });
  }

  function shipPopup(s) {
    var c1 = function (v) { return v == null ? "–" : Number(v).toFixed(1); };
    return "<b>" + esc(s.origin.town) + " → " + esc(s.destination.town) + "</b><br>" +
      t(s.mode_label.en, s.mode_label.id) + " · " + s.doses + " " + t("doses", "dosis") + "<br>" +
      t("Left ", "Berangkat ") + esc(when(s.departed)) + " · ETA " + esc(when(s.eta)) + "<br>" +
      t("Box now ", "Suhu kotak ") + c1(s.latest && s.latest.temperature) + " °C (" + c1(s.temp_min) + " – " + c1(s.temp_max) + " °C)" +
      (s.condition === "alarm" ? "<br><b>" + t("Excursion during transport", "Penyimpangan suhu selama pengiriman") + "</b>" : "");
  }

  function drawShipments(ships) {
    var onRoad = ships.filter(function (s) { return s.status === "in_transit" || s.status === "delayed"; });
    if (map && window.L) {
      shipLayer.clearLayers();
      shipMarkers = {};
      onRoad.forEach(function (s) {
        var bad = s.condition === "alarm";
        window.L.polyline(s.path, { color: color(bad ? "alarm" : "ok"), weight: 2, dashArray: "6 6", opacity: 0.8 }).addTo(shipLayer);
        shipMarkers[s.id] = window.L.marker(s.position, {
          icon: window.L.divIcon({ className: "ship-icon" + (bad ? " alarm" : ""), html: "❄", iconSize: [22, 22] })
        }).bindPopup(shipPopup(s)).addTo(shipLayer);
      });
    }
    var list = document.getElementById("ships");
    if (!onRoad.length) {
      list.innerHTML = '<li class="empty">' + t("No shipments on the road right now.", "Tidak ada pengiriman di jalan saat ini.") + "</li>";
      return;
    }
    list.innerHTML = onRoad.map(function (s) {
      var late = s.status === "delayed" ? ' <span class="status s-warning">' + t("late", "terlambat") + "</span>" : "";
      return '<li data-ship="' + esc(s.id) + '"><b>' + esc(s.origin.town) + " → " + esc(s.destination.town) + "</b>" +
        t(s.mode_label.en, s.mode_label.id) + " · " + Math.round(s.progress * 100) + "%" + late +
        '<span class="eta">ETA ' + esc(when(s.eta)) + "</span></li>";
    }).join("");
  }

  function drawAlerts(alerts, facilities, ships) {
    var names = {}, units = {}, routes = {};
    facilities.forEach(function (f) {
      names[f.id] = f.name + " (" + f.town + ")";
      f.units.forEach(function (u) { units[u.id] = u; });
    });
    ships.forEach(function (s) { routes[s.id] = s.origin.town + " → " + s.destination.town; });
    document.getElementById("alert-count").textContent = alerts.length;
    var list = document.getElementById("alerts");
    if (!alerts.length) {
      list.innerHTML = '<li class="empty">' + t("No excursions, freeze events or offline loggers in the last 24 hours.",
        "Tidak ada penyimpangan suhu, kejadian beku, atau logger mati dalam 24 jam terakhir.") + "</li>";
      return;
    }
    list.innerHTML = alerts.slice(0, 80).map(function (a) {
      var who = a.shipment_id
        ? t("Cold box ", "Cold box ") + esc(routes[a.shipment_id] || a.shipment_id)
        : esc(names[a.facility_id] || a.facility_id) + " · " + esc(a.unit_id);
      var length = a.ongoing ? t("ongoing, " + a.minutes + " min", "berlangsung, " + a.minutes + " menit")
        : t(a.minutes + " min", a.minutes + " menit");
      var peak = a.peak == null ? "" : " · " + t("peak ", "puncak ") + a.peak.toFixed(1) + " °C";
      return '<li data-id="' + esc(a.facility_id) + '"><span class="when">' + esc(when(a.start)) + "</span>" +
        '<span><span class="tag ' + esc(a.type) + '">' + t(a.label.en, a.label.id) + "</span> <b>" + who + "</b></span>" +
        '<span class="what">' + length + peak + "</span></li>";
    }).join("");
  }

  document.getElementById("alerts").addEventListener("click", function (e) {
    var li = e.target.closest("li[data-id]");
    if (li) document.dispatchEvent(new CustomEvent("cc:select", { detail: li.dataset.id }));
  });
  document.getElementById("ships").addEventListener("click", function (e) {
    var li = e.target.closest("li[data-ship]");
    var m = li && shipMarkers[li.dataset.ship];
    if (m && map) { map.panTo(m.getLatLng()); m.openPopup(); }
  });

  document.addEventListener("cc:data", async function (e) {
    drawMap(e.detail.facilities);
    var results = await Promise.all([e.detail.api("shipments"), e.detail.api("alerts?hours=24")]);
    var ships = results[0] || [];
    drawShipments(ships);
    drawAlerts(results[1] || [], e.detail.facilities, ships);
  });

  document.addEventListener("cc:selected", function (e) {
    var m = markers[e.detail.id];
    if (m && map) { map.panTo(m.getLatLng()); m.openPopup(); }
  });
})();
