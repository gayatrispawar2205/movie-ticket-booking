// CineSeat AI - booking page logic
const state = {
  movies: [], showId: null, layout: null, booked: new Set(),
  selected: [], recs: [], activeRec: null,
};
const $ = (id) => document.getElementById(id);

async function api(path, options = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.message || `Request failed (${res.status})`);
  return data;
}

function toast(msg, ok = true) {
  const el = $("toast");
  el.className = `toast align-items-center border-0 text-white ${ok ? "bg-success" : "bg-danger"}`;
  $("toast-body").textContent = msg;
  bootstrap.Toast.getOrCreateInstance(el, { delay: 3500 }).show();
}

function prefs() {
  return {
    group_size: Number($("group").value),
    zone: $("zone").value,
    max_price: $("budget").value ? Number($("budget").value) : null,
    prefer_center: $("center").checked,
    prefer_aisle: $("aisle").checked,
  };
}

function zoneOf(row) {
  for (const [z, rows] of Object.entries(state.layout.zones)) if (rows.includes(row)) return z;
}
function priceOf(seat) { return state.layout.prices[zoneOf(seat[0])]; }

// ---------- movies & shows ----------
async function loadMovies() {
  state.movies = await api("/api/movies");
  $("movie").innerHTML = state.movies
    .map((m) => `<option value="${m.id}">${m.title} · ${m.language} · ${m.rating}</option>`).join("");
  renderShows();
}

function renderShows() {
  const movie = state.movies.find((m) => m.id === $("movie").value);
  $("shows").innerHTML = movie.shows
    .map((s) => `<button class="btn btn-sm btn-outline-primary show-btn" data-id="${s.id}">${s.time} · ${s.screen}</button>`)
    .join("");
  document.querySelectorAll(".show-btn").forEach((b) => b.addEventListener("click", () => selectShow(b.dataset.id)));
  selectShow(movie.shows[0].id);
}

async function selectShow(showId) {
  state.showId = showId;
  document.querySelectorAll(".show-btn").forEach((b) => b.classList.toggle("active", b.dataset.id === showId));
  clearSelection();
  await refreshSeats();
}

async function refreshSeats() {
  const data = await api(`/api/shows/${state.showId}/seats`);
  state.layout = data.layout;
  state.booked = new Set(data.booked);
  const movie = state.movies.find((m) => m.id === data.show.movie_id);
  const free = data.layout.rows.length * data.layout.seats_per_row - data.booked.length;
  $("show-title").textContent = `3. ${movie.title} · ${data.show.time} · ${free} seats free`;
  renderSeatMap();
}

// ---------- seat map ----------
function renderSeatMap() {
  const { rows, seats_per_row, sections } = state.layout;
  const aisleAfter = new Set(sections.slice(0, -1).map((s) => s[1]));
  const suggested = new Set(state.activeRec ? state.activeRec.seats : []);
  const map = $("seatmap");
  map.innerHTML = "";
  rows.forEach((row) => {
    const r = document.createElement("div");
    r.className = "seat-row";
    r.innerHTML = `<span class="row-label">${row}</span>`;
    for (let n = 1; n <= seats_per_row; n++) {
      const id = `${row}${n}`;
      const b = document.createElement("button");
      b.className = `seat zone-${zoneOf(row)}`;
      b.textContent = n;
      b.title = `${id} · ₹${priceOf(id)}`;
      b.setAttribute("aria-label", `Seat ${id}`);
      if (state.booked.has(id)) { b.classList.add("booked"); b.disabled = true; }
      else {
        if (state.selected.includes(id)) b.classList.add("selected");
        else if (suggested.has(id)) b.classList.add("suggested");
        b.addEventListener("click", () => toggleSeat(id));
      }
      r.appendChild(b);
      if (aisleAfter.has(n)) r.insertAdjacentHTML("beforeend", '<span class="aisle-gap"></span>');
    }
    r.insertAdjacentHTML("beforeend", `<span class="row-label">${row}</span>`);
    map.appendChild(r);
  });
  updateSelectionBar();
}

function toggleSeat(id) {
  state.activeRec = null;
  document.querySelectorAll(".rec-card").forEach((c) => c.classList.remove("active"));
  if (state.selected.includes(id)) state.selected = state.selected.filter((s) => s !== id);
  else if (state.selected.length >= 6) return toast("You can book at most 6 seats at once", false);
  else state.selected.push(id);
  renderSeatMap();
}

function clearSelection() {
  state.selected = []; state.activeRec = null; state.recs = [];
  $("recs").innerHTML = "";
}

function updateSelectionBar() {
  const total = state.selected.reduce((s, id) => s + priceOf(id), 0);
  $("selection").textContent = state.selected.length
    ? `${state.selected.join(", ")} · ₹${total}` : "No seats selected";
  $("btn-book").disabled = state.selected.length === 0;
}

// ---------- recommendations ----------
async function recommend() {
  try {
    const data = await api(`/api/shows/${state.showId}/recommend`, { method: "POST", body: JSON.stringify(prefs()) });
    state.recs = data.recommendations;
    if (!state.recs.length) { $("recs").innerHTML = '<div class="alert alert-warning">No seats together are left for this group size.</div>'; return; }
    $("recs").innerHTML = `<h6 class="mb-2"><i class="bi bi-stars"></i> Top picks for you</h6><div class="row g-2">` +
      state.recs.map((r, i) => `
        <div class="col-md-6 col-xl-4"><div class="card rec-card h-100" data-i="${i}"><div class="card-body p-2">
          <div class="d-flex justify-content-between"><strong>#${r.rank} · ${r.seats.join(", ")}</strong><span>₹${r.total_price}</span></div>
          <div class="small text-muted">${r.reasons.join(" · ")}</div>
        </div></div></div>`).join("") + "</div>";
    document.querySelectorAll(".rec-card").forEach((c) => c.addEventListener("click", () => pickRec(Number(c.dataset.i))));
    pickRec(0);
  } catch (e) { toast(e.message, false); }
}

function pickRec(i) {
  state.activeRec = state.recs[i];
  state.selected = [...state.recs[i].seats];
  document.querySelectorAll(".rec-card").forEach((c) => c.classList.toggle("active", Number(c.dataset.i) === i));
  renderSeatMap();
}

// ---------- booking ----------
async function book() {
  const user = $("user").value.trim();
  if (!user) return toast("Please enter your name", false);
  const fromRec = state.activeRec && state.activeRec.seats.join() === state.selected.join();
  try {
    const { booking } = await api("/api/bookings", {
      method: "POST",
      body: JSON.stringify({
        show_id: state.showId, user, seats: state.selected, preferences: prefs(),
        source: fromRec ? "recommended" : "manual",
        recommendation_rank: fromRec ? state.activeRec.rank : null,
      }),
    });
    toast(`Booked ${booking.seats.join(", ")} · ₹${booking.total_price} (${booking.id})`);
  } catch (e) { toast(e.message, false); }
  clearSelection();
  await refreshSeats();
  loadMyBookings();
}

async function autoBook() {
  const user = $("user").value.trim();
  if (!user) return toast("Please enter your name", false);
  try {
    const { booking } = await api("/api/bookings/auto", {
      method: "POST", body: JSON.stringify({ show_id: state.showId, user, preferences: prefs() }),
    });
    toast(`AI booked ${booking.seats.join(", ")} · ₹${booking.total_price} (${booking.id})`);
  } catch (e) { toast(e.message, false); }
  clearSelection();
  await refreshSeats();
  loadMyBookings();
}

async function loadMyBookings() {
  const user = $("user").value.trim();
  if (!user) { $("my-bookings").textContent = "Enter your name to see your bookings."; return; }
  const items = (await api(`/api/bookings?user=${encodeURIComponent(user)}`)).reverse();
  if (!items.length) { $("my-bookings").textContent = "No bookings yet."; return; }
  const showLabel = (sid) => {
    for (const m of state.movies) { const s = m.shows.find((x) => x.id === sid); if (s) return `${m.title} ${s.time}`; }
    return sid;
  };
  $("my-bookings").innerHTML = items.map((b) => `
    <div class="d-flex justify-content-between align-items-center border-bottom py-1">
      <div><strong>${b.id}</strong> · ${showLabel(b.show_id)}<br>${b.seats.join(", ")} · ₹${b.total_price}
        ${b.status === "cancelled" ? '<span class="badge text-bg-secondary">cancelled</span>' : ""}</div>
      ${b.status === "confirmed" ? `<button class="btn btn-sm btn-outline-danger" data-cancel="${b.id}">Cancel</button>` : ""}
    </div>`).join("");
  document.querySelectorAll("[data-cancel]").forEach((btn) => btn.addEventListener("click", async () => {
    try { await api(`/api/bookings/${btn.dataset.cancel}`, { method: "DELETE" }); toast("Booking cancelled"); }
    catch (e) { toast(e.message, false); }
    await refreshSeats(); loadMyBookings();
  }));
}

// ---------- init ----------
document.addEventListener("DOMContentLoaded", async () => {
  $("movie").addEventListener("change", renderShows);
  $("btn-recommend").addEventListener("click", recommend);
  $("btn-auto").addEventListener("click", autoBook);
  $("btn-book").addEventListener("click", book);
  $("user").addEventListener("change", loadMyBookings);
  const health = await api("/api/health");
  $("model-badge").textContent = `recommender: ${health.recommender}`;
  await loadMovies();
});
