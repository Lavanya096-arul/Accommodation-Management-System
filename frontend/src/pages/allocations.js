import { apiRequest } from "../api.js";
import { closeModal, openModal, renderEmpty, renderError, renderLoading, statusBadge } from "../components/ui.js";
import { escapeHtml, formatCurrency, formatDate, showToast, todayISO } from "../state.js";

export async function renderAllocationsPage(container) {
  container.innerHTML = renderLoading("Loading allocations & bed availability...");

  try {
    const [allocations, residents, vacantResp] = await Promise.all([
      apiRequest("/allocations"),
      apiRequest("/residents"),
      apiRequest("/properties/vacant-beds"),
    ]);

    const resOpts = residents
      .map((r) => `<option value="${r.id}">${escapeHtml(r.employee_id)} · ${escapeHtml(r.full_name)} (${escapeHtml(r.gender)}, ${escapeHtml(r.department)})</option>`)
      .join("");
    const bedOpts = vacantResp.beds
      .map((b) => `<option value="${b.bed_id}">${escapeHtml(b.bed_code)} · ${escapeHtml(b.building_code)} (${escapeHtml(b.effective_gender_policy)}, ${formatCurrency(b.monthly_rent)}/mo)</option>`)
      .join("");

    container.innerHTML = `
      <div class="space-y-6">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 class="text-2xl font-bold text-slate-900">Allocations, Transfers & Handovers</h1>
            <p class="text-sm text-slate-500">Assign beds with AI recommendations, check-in/out with inventory handovers, or transfer rooms.</p>
          </div>
          <button id="new-alloc-btn" class="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700">+ Assign / Recommend Bed</button>
        </div>

        ${allocations.length === 0
          ? renderEmpty("No allocations yet", "Assign a resident to an available bed to begin tracking stays and handovers.")
          : `
            <div class="bg-white border border-slate-200 rounded-2xl overflow-hidden">
              <div class="overflow-x-auto">
                <table class="w-full text-sm">
                  <thead class="bg-slate-50 border-b border-slate-200 text-left text-xs font-semibold text-slate-500">
                    <tr>
                      <th class="px-4 py-3">Resident</th>
                      <th class="px-4 py-3">Bed / Building</th>
                      <th class="px-4 py-3">Dates</th>
                      <th class="px-4 py-3">Rate</th>
                      <th class="px-4 py-3">Status</th>
                      <th class="px-4 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-slate-100">
                    ${allocations.map((a) => `
                      <tr class="hover:bg-slate-50/70">
                        <td class="px-4 py-3">
                          <p class="font-semibold text-slate-900">${escapeHtml(a.resident_name)}</p>
                          <p class="text-xs text-slate-500">${escapeHtml(a.resident_employee_id)} · ${escapeHtml(a.resident_department)}</p>
                        </td>
                        <td class="px-4 py-3">
                          <p class="font-medium text-slate-800">${escapeHtml(a.bed_code)}</p>
                          <p class="text-xs text-slate-500">${escapeHtml(a.building_code)} · ${escapeHtml(a.building_name)}</p>
                        </td>
                        <td class="px-4 py-3 text-xs text-slate-600">
                          <div>Start: ${formatDate(a.start_date)}</div>
                          <div>End: ${formatDate(a.end_date)}</div>
                        </td>
                        <td class="px-4 py-3 font-medium">${formatCurrency(a.monthly_rate)}</td>
                        <td class="px-4 py-3">${statusBadge(a.status)}</td>
                        <td class="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                          <button class="handover-view-btn px-2.5 py-1 rounded-lg border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50" data-alloc-id="${a.id}">Handovers (${a.handovers.length})</button>
                          ${a.status === "Reserved" ? `<button class="checkin-btn px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700" data-alloc-id="${a.id}">Check In</button>` : ""}
                          ${(a.status === "Checked In" || a.status === "Reserved") ? `
                            <button class="transfer-btn px-2.5 py-1 rounded-lg bg-indigo-600 text-white text-xs font-medium hover:bg-indigo-700" data-alloc-id="${a.id}">Transfer</button>
                            <button class="checkout-btn px-2.5 py-1 rounded-lg border border-rose-200 text-rose-700 text-xs font-medium hover:bg-rose-50" data-alloc-id="${a.id}">Check Out</button>
                          ` : ""}
                        </td>
                      </tr>
                    `).join("")}
                  </tbody>
                </table>
              </div>
            </div>
          `}
      </div>
    `;

    // New Allocation + AI Bed Recommender
    document.getElementById("new-alloc-btn")?.addEventListener("click", () => {
      openModal("Assign Bed & AI Recommender", `
        <form id="alloc-form" class="space-y-4">
          <div>
            <label class="block text-xs font-semibold mb-1">Resident</label>
            <div class="flex gap-2">
              <select id="alloc-res-select" name="resident_id" class="flex-1 px-3 py-2 rounded-xl border border-slate-300 text-sm">${resOpts}</select>
              <button type="button" id="ai-rec-btn" class="px-3 py-2 rounded-xl bg-violet-600 text-white text-xs font-semibold hover:bg-violet-700 shrink-0">AI Suggest Best Bed</button>
            </div>
          </div>

          <div id="ai-rec-box" class="hidden space-y-2 p-3 rounded-xl bg-violet-50 border border-violet-200"></div>

          <div>
            <label class="block text-xs font-semibold mb-1">Bed</label>
            <select id="alloc-bed-select" name="bed_id" required class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm">${bedOpts}</select>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Start Date</label><input id="alloc-start" name="start_date" type="date" required value="${todayISO()}" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">End Date (optional)</label><input id="alloc-end" name="end_date" type="date" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          </div>
          <div class="grid grid-cols-2 gap-3 items-center">
            <div><label class="block text-xs font-semibold mb-1">Keys Issued</label><input name="keys_count" type="number" value="1" min="0" max="10" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <label class="flex items-center gap-2 text-xs font-semibold text-slate-700 mt-4">
              <input type="checkbox" name="check_in_now" checked class="rounded" /> Check in immediately (record handover)
            </label>
          </div>
          <div><label class="block text-xs font-semibold mb-1">Notes</label><input name="notes" placeholder="Optional placement notes" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          <button type="submit" class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Confirm Allocation</button>
        </form>
      `, "max-w-xl");

      document.getElementById("ai-rec-btn")?.addEventListener("click", async () => {
        const resId = Number(document.getElementById("alloc-res-select").value);
        const startDate = document.getElementById("alloc-start").value || todayISO();
        const endDate = document.getElementById("alloc-end").value || null;
        const box = document.getElementById("ai-rec-box");
        box.classList.remove("hidden");
        box.innerHTML = `<p class="text-xs text-violet-700 font-medium">Scoring eligible beds by department, shift, gender policy & worksite...</p>`;
        try {
          const data = await apiRequest("/ai/recommend-bed", {
            method: "POST",
            body: { resident_id: resId, start_date: startDate, end_date: endDate, limit: 3 },
          });
          if (data.recommendations.length === 0) {
            box.innerHTML = `<p class="text-xs text-rose-700">No eligible vacant beds match this resident's policy and dates.</p>`;
            return;
          }
          box.innerHTML = `
            <p class="text-xs font-semibold text-violet-900">${escapeHtml(data.summary)}</p>
            <div class="space-y-1.5 mt-2">
              ${data.recommendations.map((rec) => `
                <button type="button" class="pick-rec-btn w-full text-left p-2.5 rounded-lg bg-white border border-violet-200 hover:border-violet-500 text-xs flex items-center justify-between gap-2" data-bed-id="${rec.bed_id}">
                  <div>
                    <span class="font-bold text-slate-900">${escapeHtml(rec.bed_code)}</span>
                    <span class="text-slate-600"> · ${escapeHtml(rec.building_code)} (${escapeHtml(rec.room_type)})</span>
                    <div class="text-[11px] text-slate-500">${escapeHtml(rec.reasons.join(" · "))}</div>
                  </div>
                  <span class="px-2 py-0.5 rounded-full bg-violet-100 text-violet-800 font-bold shrink-0">${rec.score} pts</span>
                </button>
              `).join("")}
            </div>
          `;
          box.querySelectorAll(".pick-rec-btn").forEach((b) => {
            b.addEventListener("click", () => {
              document.getElementById("alloc-bed-select").value = b.dataset.bedId;
              showToast("Selected AI recommended bed", "info");
            });
          });
        } catch (err) {
          box.innerHTML = `<p class="text-xs text-rose-700">${escapeHtml(err.message)}</p>`;
        }
      });

      document.getElementById("alloc-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const body = {
          resident_id: Number(fd.get("resident_id")),
          bed_id: Number(fd.get("bed_id")),
          start_date: fd.get("start_date"),
          end_date: fd.get("end_date") || null,
          keys_count: Number(fd.get("keys_count") || 1),
          check_in_now: fd.get("check_in_now") === "on",
          notes: fd.get("notes") || "",
        };
        try {
          await apiRequest("/allocations", { method: "POST", body });
          closeModal();
          showToast("Allocation saved", "success");
          renderAllocationsPage(container);
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });

    // View Handovers
    document.querySelectorAll(".handover-view-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const alloc = allocations.find((a) => a.id === Number(btn.dataset.allocId));
        if (!alloc) return;
        const html = alloc.handovers.length === 0
          ? `<p class="text-sm text-slate-500">No inventory handovers recorded yet for this allocation.</p>`
          : alloc.handovers.map((h) => `
            <div class="border border-slate-200 rounded-xl p-4 mb-3 space-y-2">
              <div class="flex items-center justify-between">
                <span class="font-semibold text-sm text-slate-900">${escapeHtml(h.handover_type)} Handover</span>
                <span class="text-xs text-slate-500">${formatDate(h.handover_date)}</span>
              </div>
              <p class="text-xs text-slate-600">Keys: ${h.keys_count} · Key Card: ${h.key_card_issued ? "Yes" : "No"} · By: ${escapeHtml(h.recorded_by)}</p>
              <div class="flex flex-wrap gap-1.5">
                ${h.furniture_items.map((fi) => `<span class="px-2 py-0.5 rounded-lg bg-slate-100 text-xs">${escapeHtml(fi.item)}: <b>${escapeHtml(fi.condition)}</b></span>`).join("")}
              </div>
              ${h.remarks ? `<p class="text-xs text-slate-500 italic">${escapeHtml(h.remarks)}</p>` : ""}
            </div>
          `).join("");
        openModal(`Inventory Handovers · ${alloc.resident_name}`, html);
      });
    });

    // Check-In Modal
    document.querySelectorAll(".checkin-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.allocId;
        openModal("Check-In & Inventory Handover", `
          <form id="ci-form" class="space-y-3">
            <div><label class="block text-xs font-semibold mb-1">Check-In Date</label><input name="check_in_date" type="date" required value="${todayISO()}" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Keys Count</label><input name="keys_count" type="number" value="1" min="0" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Remarks</label><input name="remarks" value="All furniture & keys handed over." class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <button class="w-full py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700">Confirm Check-In</button>
          </form>
        `);
        document.getElementById("ci-form")?.addEventListener("submit", async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            await apiRequest(`/allocations/${id}/check-in`, {
              method: "POST",
              body: {
                check_in_date: fd.get("check_in_date"),
                keys_count: Number(fd.get("keys_count")),
                remarks: fd.get("remarks"),
              },
            });
            closeModal();
            showToast("Resident checked in", "success");
            renderAllocationsPage(container);
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    });

    // Check-Out Modal
    document.querySelectorAll(".checkout-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.allocId;
        openModal("Check-Out & Handover Inspection", `
          <form id="co-form" class="space-y-3">
            <div><label class="block text-xs font-semibold mb-1">Check-Out Date</label><input name="check_out_date" type="date" required value="${todayISO()}" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Keys Returned</label><input name="keys_count" type="number" value="1" min="0" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Inspection Remarks</label><input name="remarks" value="Room inspected cleanly." class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <button class="w-full py-2.5 rounded-xl bg-rose-600 text-white text-sm font-semibold hover:bg-rose-700">Complete Check-Out</button>
          </form>
        `);
        document.getElementById("co-form")?.addEventListener("submit", async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            await apiRequest(`/allocations/${id}/check-out`, {
              method: "POST",
              body: {
                check_out_date: fd.get("check_out_date"),
                keys_count: Number(fd.get("keys_count")),
                remarks: fd.get("remarks"),
              },
            });
            closeModal();
            showToast("Check-out completed", "success");
            renderAllocationsPage(container);
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    });

    // Transfer Modal
    document.querySelectorAll(".transfer-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.allocId;
        openModal("Transfer Resident to Another Bed", `
          <form id="tr-form" class="space-y-3">
            <div><label class="block text-xs font-semibold mb-1">Target Vacant Bed</label>
              <select name="target_bed_id" required class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm">${bedOpts}</select>
            </div>
            <div><label class="block text-xs font-semibold mb-1">Transfer Effective Date</label><input name="transfer_date" type="date" required value="${todayISO()}" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Remarks</label><input name="remarks" placeholder="Reason for transfer" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <button class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Confirm Transfer</button>
          </form>
        `);
        document.getElementById("tr-form")?.addEventListener("submit", async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            await apiRequest(`/allocations/${id}/transfer`, {
              method: "POST",
              body: {
                target_bed_id: Number(fd.get("target_bed_id")),
                transfer_date: fd.get("transfer_date"),
                remarks: fd.get("remarks") || "",
              },
            });
            closeModal();
            showToast("Resident transferred", "success");
            renderAllocationsPage(container);
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    });
  } catch (err) {
    container.innerHTML = renderError(err.message, "retry-alloc");
    document.getElementById("retry-alloc")?.addEventListener("click", () => renderAllocationsPage(container));
  }
}
