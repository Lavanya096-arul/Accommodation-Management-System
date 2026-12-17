import { apiRequest } from "../api.js";
import { renderEmpty, renderError, renderLoading, statusBadge } from "../components/ui.js";
import { escapeHtml } from "../state.js";

let occupancyChart = null;

export async function renderDashboardPage(container) {
  container.innerHTML = renderLoading("Loading accommodation dashboard...");

  try {
    const data = await apiRequest("/dashboard");
    const s = data.summary;

    container.innerHTML = `
      <div class="space-y-6">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 class="text-2xl font-bold text-slate-900">Operations Dashboard</h1>
            <p class="text-sm text-slate-500">Live occupancy, upcoming departures, open tickets, and document compliance.</p>
          </div>
          <div class="flex gap-2">
            <a href="#/search" class="px-4 py-2 rounded-xl border border-slate-300 bg-white text-sm font-medium text-slate-700 hover:bg-slate-50">AI Bed Search</a>
            <a href="#/allocations" class="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700">+ Allocate Bed</a>
          </div>
        </div>

        <!-- KPI Grid -->
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div class="bg-white border border-slate-200 rounded-2xl p-5">
            <p class="text-xs font-semibold text-slate-500 uppercase">Overall Occupancy</p>
            <p class="text-3xl font-bold text-slate-900 mt-1">${s.overall_occupancy_pct}%</p>
            <p class="text-xs text-slate-500 mt-1">${s.occupied_beds} / ${s.total_beds} beds occupied</p>
          </div>
          <div class="bg-white border border-slate-200 rounded-2xl p-5">
            <p class="text-xs font-semibold text-slate-500 uppercase">Vacant Beds</p>
            <p class="text-3xl font-bold text-emerald-600 mt-1">${s.vacant_beds}</p>
            <p class="text-xs text-slate-500 mt-1">${s.maintenance_beds} under maintenance</p>
          </div>
          <div class="bg-white border border-slate-200 rounded-2xl p-5">
            <p class="text-xs font-semibold text-slate-500 uppercase">Open Maintenance</p>
            <p class="text-3xl font-bold text-amber-600 mt-1">${s.open_maintenance_count}</p>
            <p class="text-xs text-slate-500 mt-1">Active facility requests</p>
          </div>
          <div class="bg-white border border-slate-200 rounded-2xl p-5">
            <p class="text-xs font-semibold text-slate-500 uppercase">Expiring Docs (60d)</p>
            <p class="text-3xl font-bold text-rose-600 mt-1">${s.expiring_documents_count}</p>
            <p class="text-xs text-slate-500 mt-1">${s.upcoming_checkouts_count} upcoming check-outs</p>
          </div>
        </div>

        <!-- Building Occupancy Chart + Table -->
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div class="bg-white border border-slate-200 rounded-2xl p-6">
            <h2 class="text-base font-semibold text-slate-900 mb-4">Occupancy % by Building</h2>
            <div class="h-64 relative">
              <canvas id="building-occupancy-chart"></canvas>
            </div>
          </div>

          <div class="bg-white border border-slate-200 rounded-2xl p-6">
            <h2 class="text-base font-semibold text-slate-900 mb-4">Building Breakdown</h2>
            <div class="space-y-3">
              ${data.buildings.map((b) => `
                <div class="p-3.5 rounded-xl border border-slate-200 flex items-center justify-between gap-3">
                  <div>
                    <p class="text-sm font-semibold text-slate-900">${escapeHtml(b.code)} · ${escapeHtml(b.name)}</p>
                    <p class="text-xs text-slate-500">Policy: ${escapeHtml(b.gender_policy)} · Vacant: ${b.vacant_beds} · Maint: ${b.maintenance_beds}</p>
                  </div>
                  <div class="text-right">
                    <p class="text-lg font-bold text-indigo-600">${b.occupancy_pct}%</p>
                    <p class="text-xs text-slate-500">${b.occupied_beds}/${b.total_beds} beds</p>
                  </div>
                </div>
              `).join("")}
            </div>
          </div>
        </div>

        <!-- Upcoming Check-outs & Open Maintenance -->
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div class="bg-white border border-slate-200 rounded-2xl p-6">
            <div class="flex items-center justify-between mb-4">
              <h2 class="text-base font-semibold text-slate-900">Upcoming Check-Outs (45d)</h2>
              <a href="#/allocations" class="text-xs font-semibold text-indigo-600 hover:underline">Manage &rarr;</a>
            </div>
            ${data.upcoming_checkouts.length === 0
              ? renderEmpty("No upcoming check-outs", "No allocations are scheduled to end in the next 45 days.")
              : `
                <div class="divide-y divide-slate-100">
                  ${data.upcoming_checkouts.map((c) => `
                    <div class="py-3 flex items-center justify-between gap-3">
                      <div>
                        <p class="text-sm font-semibold text-slate-800">${escapeHtml(c.resident_name)} <span class="text-xs font-normal text-slate-500">(${escapeHtml(c.employee_id)})</span></p>
                        <p class="text-xs text-slate-500">${escapeHtml(c.building_code)} · Room ${escapeHtml(c.room_number)} · Bed ${escapeHtml(c.bed_code)}</p>
                      </div>
                      <div class="text-right">
                        <p class="text-xs font-semibold text-slate-800">${escapeHtml(c.end_date)}</p>
                        <p class="text-xs text-amber-600 font-medium">${c.days_remaining}d left</p>
                      </div>
                    </div>
                  `).join("")}
                </div>
              `}
          </div>

          <div class="bg-white border border-slate-200 rounded-2xl p-6">
            <div class="flex items-center justify-between mb-4">
              <h2 class="text-base font-semibold text-slate-900">Open Maintenance Requests</h2>
              <a href="#/maintenance" class="text-xs font-semibold text-indigo-600 hover:underline">View All &rarr;</a>
            </div>
            ${data.open_maintenance.length === 0
              ? renderEmpty("All clear!", "No open maintenance requests right now.")
              : `
                <div class="divide-y divide-slate-100">
                  ${data.open_maintenance.slice(0, 6).map((t) => `
                    <div class="py-3 flex items-center justify-between gap-3">
                      <div class="min-w-0">
                        <p class="text-sm font-semibold text-slate-800 truncate">${escapeHtml(t.title)}</p>
                        <p class="text-xs text-slate-500">${escapeHtml(t.building_code)} Room ${escapeHtml(t.room_number)} · Tech: ${escapeHtml(t.technician_name)} · Via ${escapeHtml(t.source)}</p>
                      </div>
                      <div class="flex items-center gap-1.5 shrink-0">
                        ${statusBadge(t.priority)}
                        ${statusBadge(t.status)}
                      </div>
                    </div>
                  `).join("")}
                </div>
              `}
          </div>
        </div>

        <!-- Document Expiry Alerts -->
        <div class="bg-white border border-slate-200 rounded-2xl p-6">
          <div class="flex items-center justify-between mb-4">
            <div>
              <h2 class="text-base font-semibold text-slate-900">Visa & National ID Expiry Alerts</h2>
              <p class="text-xs text-slate-500">Residents with documents expiring within 60 days</p>
            </div>
            <a href="#/residents" class="text-xs font-semibold text-indigo-600 hover:underline">Resident Directory &rarr;</a>
          </div>
          ${data.document_expiry_alerts.length === 0
            ? renderEmpty("No expiring documents", "All active resident visas and IDs are valid beyond 60 days.")
            : `
              <div class="overflow-x-auto">
                <table class="w-full text-sm">
                  <thead>
                    <tr class="text-left text-xs font-semibold text-slate-500 border-b border-slate-200">
                      <th class="pb-2">Resident</th>
                      <th class="pb-2">Document</th>
                      <th class="pb-2">Number</th>
                      <th class="pb-2">Expiry Date</th>
                      <th class="pb-2 text-right">Days Left</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-slate-100">
                    ${data.document_expiry_alerts.map((a) => `
                      <tr>
                        <td class="py-2.5 font-medium text-slate-800">${escapeHtml(a.full_name)} <span class="text-xs text-slate-500">(${escapeHtml(a.employee_id)})</span></td>
                        <td class="py-2.5">${escapeHtml(a.document_type)}</td>
                        <td class="py-2.5 text-slate-500">${escapeHtml(a.document_number || "—")}</td>
                        <td class="py-2.5">${escapeHtml(a.expiry_date)}</td>
                        <td class="py-2.5 text-right font-semibold ${a.days_remaining <= 20 ? "text-rose-600" : "text-amber-600"}">${a.days_remaining}d</td>
                      </tr>
                    `).join("")}
                  </tbody>
                </table>
              </div>
            `}
        </div>
      </div>
    `;

    const ctx = document.getElementById("building-occupancy-chart");
    if (ctx && window.Chart) {
      if (occupancyChart) occupancyChart.destroy();
      occupancyChart = new window.Chart(ctx, {
        type: "bar",
        data: {
          labels: data.buildings.map((b) => b.code),
          datasets: [
            {
              label: "Occupied Beds",
              data: data.buildings.map((b) => b.occupied_beds),
              backgroundColor: "#4f46e5",
              borderRadius: 6,
            },
            {
              label: "Vacant Beds",
              data: data.buildings.map((b) => b.vacant_beds),
              backgroundColor: "#10b981",
              borderRadius: 6,
            },
            {
              label: "Maintenance",
              data: data.buildings.map((b) => b.maintenance_beds),
              backgroundColor: "#f43f5e",
              borderRadius: 6,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { x: { stacked: true }, y: { stacked: true, beginAtZero: true } },
        },
      });
    }
  } catch (err) {
    container.innerHTML = renderError(err.message, "retry-dashboard");
    document.getElementById("retry-dashboard")?.addEventListener("click", () => renderDashboardPage(container));
  }
}
