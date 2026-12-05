// CineSeat AI - analytics dashboard
const charts = {};
const BLUE = "#0d6efd";
const ZONE_COLORS = { front: "#20c997", middle: "#0d6efd", back: "#6f42c1" };

function chart(id, config) {
  if (charts[id]) charts[id].destroy();
  config.options = { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, ...config.options };
  charts[id] = new Chart(document.getElementById(id), config);
}

function kpi(label, value) {
  return `<div class="col-6 col-md-3"><div class="card shadow-sm kpi"><div class="card-body">
    <div class="label">${label}</div><div class="value">${value}</div></div></div></div>`;
}

async function load() {
  const d = await (await fetch("/api/analytics")).json();
  const s = d.summary;
  document.getElementById("kpis").innerHTML = [
    kpi("Bookings", s.bookings),
    kpi("Seats sold", s.seats_sold),
    kpi("Revenue", `₹${s.revenue.toLocaleString("en-IN")}`),
    kpi("Overall occupancy", `${s.overall_occupancy_pct}%`),
    kpi("Avg group size", s.avg_group_size),
    kpi("AI-assisted bookings", `${s.ai_assisted_pct}%`),
    kpi("Aisle seats", `${s.aisle_seat_pct}%`),
    kpi("Cancelled", s.cancelled),
  ].join("");

  chart("c-occ", {
    type: "bar",
    data: { labels: d.occupancy_by_show.map((o) => o.label),
      datasets: [{ data: d.occupancy_by_show.map((o) => o.occupancy_pct), backgroundColor: BLUE, borderRadius: 4 }] },
    options: { indexAxis: "y", scales: { x: { max: 100, title: { display: true, text: "% of 140 seats" } } } },
  });

  const zones = ["front", "middle", "back"];
  chart("c-zone", {
    type: "doughnut",
    data: { labels: zones, datasets: [{ data: zones.map((z) => d.bookings_by_zone[z] || 0), backgroundColor: zones.map((z) => ZONE_COLORS[z]) }] },
    options: { plugins: { legend: { display: true, position: "bottom" } } },
  });

  chart("c-row", {
    type: "bar",
    data: { labels: Object.keys(d.bookings_by_row), datasets: [{ data: Object.values(d.bookings_by_row), backgroundColor: BLUE, borderRadius: 4 }] },
  });

  chart("c-group", {
    type: "bar",
    data: { labels: Object.keys(d.group_sizes).map((g) => `${g} seat${g === "1" ? "" : "s"}`),
      datasets: [{ data: Object.values(d.group_sizes), backgroundColor: "#6f42c1", borderRadius: 4 }] },
  });

  const srcLabels = { manual: "Picked manually", recommended: "Picked a recommendation", auto: "AI auto-booked" };
  const srcColors = { manual: "#adb5bd", recommended: "#ffc107", auto: "#198754" };
  const srcKeys = Object.keys(srcLabels);
  chart("c-source", {
    type: "doughnut",
    data: { labels: srcKeys.map((k) => srcLabels[k]),
      datasets: [{ data: srcKeys.map((k) => d.booking_sources[k] || 0), backgroundColor: srcKeys.map((k) => srcColors[k]) }] },
    options: { plugins: { legend: { display: true, position: "bottom" } } },
  });

  // Heatmap table
  const heat = d.seat_heatmap;
  const max = Math.max(1, ...Object.values(heat).flat());
  const cols = heat[Object.keys(heat)[0]].length;
  let html = "<tr><th></th>" + Array.from({ length: cols }, (_, i) => `<th>${i + 1}</th>`).join("") + "</tr>";
  for (const [row, vals] of Object.entries(heat)) {
    html += `<tr><th>${row}</th>` + vals.map((v, i) => {
      const a = v / max;
      return `<td title="${row}${i + 1}: ${v}" style="background: rgba(13,110,253,${0.08 + 0.92 * a}); color:${a > 0.5 ? "#fff" : "#333"}">${v || ""}</td>`;
    }).join("") + "</tr>";
  }
  document.getElementById("heat").innerHTML = html;
}

document.getElementById("refresh").addEventListener("click", load);
load();
