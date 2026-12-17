import { apiRequest } from "../api.js";
import { closeModal, openModal, renderEmpty, renderError, renderLoading, statusBadge } from "../components/ui.js";
import { currentMonthISO, escapeHtml, showToast } from "../state.js";

let forecastChart = null;

export async function renderForecastPage(container) {
  container.innerHTML = renderLoading("Running 3-month AI occupancy forecast...");

  try {
    const [forecast, plans, buildings] = await Promise.all([
      apiRequest("/ai/forecast"),
      apiRequest("/ai/hiring-plans"),
      apiRequest("/properties/buildings"),
    ]);

    const bldOpts = `<option value="">Auto-assign / Mixed</option>` +
      buildings.map((b) => `<option value="${b.id}">${escapeHtml(b.code)} · ${escapeHtml(b.name)}</option>`).join("");

    container.innerHTML = `
      <div class="space-y-6">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 class="text-2xl font-bold text-slate-900">AI 3-Month Occupancy Forecast</h1>
            <p class="text-sm text-slate-500">Projected demand combining active contract end dates and upcoming hiring plans.</p>
          </div>
          <button id="add-plan-btn" class="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">+ Add Hiring Plan</button>
        </div>

        <div class="bg-indigo-50 border border-indigo-200 rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <p class="text-xs font-bold uppercase tracking-wider text-indigo-700">Forecast Insight (${escapeHtml(forecast.engine_used)})</p>
            <p class="text-sm font-medium text-indigo-950 mt-0.5">${escapeHtml(forecast.summary)}</p>
          </div>
        </div>

        <div class="bg-white border border-slate-200 rounded-2xl p-6">
          <h2 class="text-base font-semibold text-slate-900 mb-4">Projected Occupancy % & Bed Demand</h2>
          <div class="h-72 relative">
            <canvas id="forecast-chart"></canvas>
          </div>
        </div>

        <div class="bg-white border border-slate-200 rounded-2xl overflow-hidden">
          <div class="px-6 py-4 border-b border-slate-200">
            <h2 class="text-base font-semibold text-slate-900">Month-by-Month Projection</h2>
          </div>
          <div class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead class="bg-slate-50 border-b border-slate-200 text-left text-xs font-semibold text-slate-500">
                <tr>
                  <th class="px-4 py-3">Month</th>
                  <th class="px-4 py-3">Usable Beds</th>
                  <th class="px-4 py-3">Committed Staff</th>
                  <th class="px-4 py-3">Check-Outs</th>
                  <th class="px-4 py-3">New Hires</th>
                  <th class="px-4 py-3">Projected Occupied</th>
                  <th class="px-4 py-3">Occupancy %</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100">
                ${forecast.months.map((m) => `
                  <tr>
                    <td class="px-4 py-3 font-semibold text-slate-900">${escapeHtml(m.month)} ${m.is_baseline ? `<span class="text-xs font-normal text-slate-500">(Current)</span>` : ""}</td>
                    <td class="px-4 py-3">${m.usable_beds}</td>
                    <td class="px-4 py-3">${m.committed_residents}</td>
                    <td class="px-4 py-3 text-amber-700">-${m.scheduled_checkouts}</td>
                    <td class="px-4 py-3 text-indigo-700">+${m.planned_new_hires}</td>
                    <td class="px-4 py-3 font-semibold">${m.projected_occupied}</td>
                    <td class="px-4 py-3">
                      <span class="font-bold ${m.shortage_risk ? "text-rose-600" : "text-emerald-700"}">${m.projected_occupancy_pct}%</span>
                      ${m.shortage_risk ? statusBadge("Urgent") : ""}
                    </td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="bg-white border border-slate-200 rounded-2xl p-6">
          <h2 class="text-base font-semibold text-slate-900 mb-3">Planned Hiring Intake</h2>
          ${plans.length === 0
            ? renderEmpty("No hiring plans added", "Add planned onboarding headcount to factor new arrivals into the 3-month forecast.")
            : `
              <div class="divide-y divide-slate-100">
                ${plans.map((p) => `
                  <div class="py-3 flex items-center justify-between gap-3">
                    <div>
                      <p class="text-sm font-semibold text-slate-900">${escapeHtml(p.target_month)} · +${p.headcount} ${escapeHtml(p.department)} (${escapeHtml(p.gender)})</p>
                      <p class="text-xs text-slate-500">${escapeHtml(p.notes || "No notes")}</p>
                    </div>
                    <button class="del-plan-btn px-3 py-1 rounded-lg border border-rose-200 text-xs font-medium text-rose-700 hover:bg-rose-50" data-id="${p.id}">Remove</button>
                  </div>
                `).join("")}
              </div>
            `}
        </div>
      </div>
    `;

    const ctx = document.getElementById("forecast-chart");
    if (ctx && window.Chart) {
      if (forecastChart) forecastChart.destroy();
      forecastChart = new window.Chart(ctx, {
        type: "line",
        data: {
          labels: forecast.months.map((m) => m.month),
          datasets: [
            {
              label: "Projected Occupancy %",
              data: forecast.months.map((m) => m.projected_occupancy_pct),
              borderColor: "#4f46e5",
              backgroundColor: "rgba(79, 70, 229, 0.12)",
              fill: true,
              tension: 0.3,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true, suggestedMax: 110 } },
        },
      });
    }

    document.querySelectorAll(".del-plan-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await apiRequest(`/ai/hiring-plans/${btn.dataset.id}`, { method: "DELETE" });
          showToast("Hiring plan removed", "info");
          renderForecastPage(container);
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });

    document.getElementById("add-plan-btn")?.addEventListener("click", () => {
      openModal("Add Hiring Intake Plan", `
        <form id="plan-form" class="space-y-3">
          <div class="grid grid-cols-2 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Target Month</label><input name="target_month" type="month" required value="${currentMonthISO()}" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Headcount</label><input name="headcount" type="number" min="1" required value="5" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Department</label><input name="department" required value="Engineering" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Gender</label><select name="gender" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"><option>Any</option><option>Male</option><option>Female</option></select></div>
          </div>
          <div><label class="block text-xs font-semibold mb-1">Preferred Building</label><select name="preferred_building_id" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm">${bldOpts}</select></div>
          <div><label class="block text-xs font-semibold mb-1">Notes</label><input name="notes" placeholder="Project wave / shift details" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          <button class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Save Plan</button>
        </form>
      `);
      document.getElementById("plan-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const body = {
          target_month: fd.get("target_month"),
          headcount: Number(fd.get("headcount")),
          department: fd.get("department"),
          gender: fd.get("gender"),
          preferred_building_id: fd.get("preferred_building_id") ? Number(fd.get("preferred_building_id")) : null,
          notes: fd.get("notes") || "",
        };
        try {
          await apiRequest("/ai/hiring-plans", { method: "POST", body });
          closeModal();
          showToast("Hiring plan added", "success");
          renderForecastPage(container);
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  } catch (err) {
    container.innerHTML = renderError(err.message, "retry-forecast");
    document.getElementById("retry-forecast")?.addEventListener("click", () => renderForecastPage(container));
  }
}
