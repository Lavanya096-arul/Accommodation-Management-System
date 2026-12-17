import { apiRequest } from "../api.js";
import { renderEmpty, renderError, renderLoading, statusBadge } from "../components/ui.js";
import { escapeHtml, formatCurrency, todayISO } from "../state.js";

export async function renderSearchPage(container) {
  container.innerHTML = renderLoading("Loading search workspace...");

  try {
    const buildings = await apiRequest("/properties/buildings");
    const buildingOpts = buildings.map((b) => `<option value="${escapeHtml(b.code)}">${escapeHtml(b.code)} · ${escapeHtml(b.name)}</option>`).join("");

    container.innerHTML = `
      <div class="space-y-6">
        <div>
          <h1 class="text-2xl font-bold text-slate-900">Vacant Bed Search & AI Natural-Language Finder</h1>
          <p class="text-sm text-slate-500">Search using plain English or structured filters across buildings, room types, and gender policies.</p>
        </div>

        <!-- AI NL Search Card -->
        <div class="bg-gradient-to-br from-indigo-600 to-violet-700 rounded-2xl p-6 text-white shadow-lg">
          <p class="text-xs font-semibold uppercase tracking-wider text-indigo-100">AI Natural-Language Search</p>
          <form id="nl-search-form" class="mt-2 flex flex-col sm:flex-row gap-3">
            <input id="nl-query-input" required value="free beds in Building B for 3 people from the same team" placeholder="e.g. free beds in Building B for 3 people from the same team" class="flex-1 px-4 py-3 rounded-xl bg-white text-slate-900 text-sm focus:outline-none" />
            <button type="submit" class="px-6 py-3 rounded-xl bg-slate-900 text-white text-sm font-semibold hover:bg-slate-800 shrink-0">Ask AI Search</button>
          </form>
          <div class="mt-3 flex flex-wrap gap-2">
            <button type="button" class="nl-chip px-3 py-1 rounded-full bg-white/15 hover:bg-white/25 text-xs">free beds in Building B for 3 people from the same team</button>
            <button type="button" class="nl-chip px-3 py-1 rounded-full bg-white/15 hover:bg-white/25 text-xs">2 single beds for female staff</button>
            <button type="button" class="nl-chip px-3 py-1 rounded-full bg-white/15 hover:bg-white/25 text-xs">vacant beds near North Plant for male team</button>
          </div>
        </div>

        <!-- Structured Filter Card -->
        <div class="bg-white border border-slate-200 rounded-2xl p-5">
          <form id="filter-search-form" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end">
            <div>
              <label class="block text-xs font-semibold text-slate-600 mb-1">Building</label>
              <select name="building_code" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm">
                <option value="">All Buildings</option>${buildingOpts}
              </select>
            </div>
            <div>
              <label class="block text-xs font-semibold text-slate-600 mb-1">Room Type</label>
              <select name="room_type" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm">
                <option value="">Any Type</option><option>Single</option><option>Double</option><option>Quad</option><option>Studio</option>
              </select>
            </div>
            <div>
              <label class="block text-xs font-semibold text-slate-600 mb-1">Resident Gender</label>
              <select name="gender" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm">
                <option value="">Any Gender</option><option>Male</option><option>Female</option>
              </select>
            </div>
            <div>
              <label class="block text-xs font-semibold text-slate-600 mb-1">Start Date</label>
              <input name="start_date" type="date" value="${todayISO()}" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            </div>
            <div>
              <label class="block text-xs font-semibold text-slate-600 mb-1">End Date</label>
              <input name="end_date" type="date" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" />
            </div>
            <button type="submit" class="py-2.5 px-4 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Filter Beds</button>
          </form>
        </div>

        <div id="search-results"></div>
      </div>
    `;

    const resultsBox = document.getElementById("search-results");

    async function runStructuredSearch(params = {}) {
      resultsBox.innerHTML = renderLoading("Searching vacant beds...");
      try {
        const qs = new URLSearchParams();
        Object.entries(params).forEach(([k, v]) => { if (v) qs.set(k, v); });
        const data = await apiRequest(`/properties/vacant-beds?${qs.toString()}`);
        if (data.beds.length === 0) {
          resultsBox.innerHTML = renderEmpty("No matching vacant beds", "Try widening the date range, building, or gender filter.");
          return;
        }
        resultsBox.innerHTML = `
          <div class="bg-white border border-slate-200 rounded-2xl p-6">
            <div class="flex items-center justify-between mb-4">
              <h2 class="text-base font-semibold text-slate-900">Available Beds (${data.count})</h2>
              <a href="#/allocations" class="text-xs font-semibold text-indigo-600 hover:underline">Go to Allocations &rarr;</a>
            </div>
            <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              ${data.beds.map((b) => `
                <div class="border border-slate-200 rounded-xl p-4 space-y-1.5">
                  <div class="flex items-center justify-between">
                    <span class="font-bold text-slate-900">${escapeHtml(b.bed_code)}</span>
                    ${statusBadge(b.effective_gender_policy)}
                  </div>
                  <p class="text-xs text-slate-600">${escapeHtml(b.building_code)} (${escapeHtml(b.building_name)}) · Floor ${b.floor_number}</p>
                  <p class="text-xs text-slate-500">${escapeHtml(b.room_type)} · ${formatCurrency(b.monthly_rent)}/mo · ${b.distance_to_worksite_km} km to ${escapeHtml(b.worksite_name)}</p>
                </div>
              `).join("")}
            </div>
          </div>
        `;
      } catch (err) {
        resultsBox.innerHTML = renderError(err.message);
      }
    }

    async function runNlSearch(queryText) {
      resultsBox.innerHTML = renderLoading("Running AI natural-language search...");
      try {
        const data = await apiRequest("/ai/search", { method: "POST", body: { query: queryText } });
        resultsBox.innerHTML = `
          <div class="space-y-4">
            <div class="bg-indigo-50 border border-indigo-200 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-2 text-xs">
              <div>
                <span class="font-bold text-indigo-900">Parsed Intent (${escapeHtml(data.engine_used)}):</span>
                <span class="text-indigo-800 ml-1">
                  Building=${escapeHtml(data.parsed_intent.building_code || "Any")},
                  Need=${data.required_beds},
                  SameTeam=${data.parsed_intent.same_team},
                  Gender=${escapeHtml(data.parsed_intent.gender || "Any")},
                  Type=${escapeHtml(data.parsed_intent.room_type || "Any")}
                </span>
              </div>
              <span class="font-semibold ${data.can_fulfill_total ? "text-emerald-700" : "text-rose-700"}">
                ${data.total_matching_beds} matching bed(s) found
              </span>
            </div>

            ${data.team_room_clusters.length === 0
              ? renderEmpty("No matching rooms found", "Try another natural-language phrasing or check maintenance locks.")
              : `
                <div class="bg-white border border-slate-200 rounded-2xl p-6">
                  <h2 class="text-base font-semibold text-slate-900 mb-3">Recommended Room Clusters</h2>
                  <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                    ${data.team_room_clusters.map((rm) => `
                      <div class="border border-slate-200 rounded-xl p-4">
                        <div class="flex items-center justify-between">
                          <p class="font-bold text-slate-900">${escapeHtml(rm.building_code)} · Room ${escapeHtml(rm.room_number)} (${escapeHtml(rm.room_type)})</p>
                          <span class="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">${rm.vacant_beds.length} free bed(s)</span>
                        </div>
                        <p class="text-xs text-slate-500 mt-1">${escapeHtml(rm.building_name)} · Policy: ${escapeHtml(rm.effective_gender_policy)} · ${formatCurrency(rm.monthly_rent)}/mo</p>
                        <div class="mt-3 flex flex-wrap gap-1.5">
                          ${rm.vacant_beds.map((vb) => `<span class="px-2 py-1 rounded-lg bg-slate-100 text-xs font-medium text-slate-700">${escapeHtml(vb.bed_code)}</span>`).join("")}
                        </div>
                      </div>
                    `).join("")}
                  </div>
                </div>
              `}
          </div>
        `;
      } catch (err) {
        resultsBox.innerHTML = renderError(err.message);
      }
    }

    document.querySelectorAll(".nl-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        document.getElementById("nl-query-input").value = chip.textContent;
        runNlSearch(chip.textContent);
      });
    });

    document.getElementById("nl-search-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      runNlSearch(document.getElementById("nl-query-input").value);
    });

    document.getElementById("filter-search-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      runStructuredSearch(Object.fromEntries(new FormData(e.target).entries()));
    });

    runStructuredSearch({ start_date: todayISO() });
  } catch (err) {
    container.innerHTML = renderError(err.message);
  }
}
