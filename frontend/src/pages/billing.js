import { apiRequest } from "../api.js";
import { openModal, renderEmpty, renderError, renderLoading, statusBadge } from "../components/ui.js";
import { currentMonthISO, escapeHtml, formatCurrency, showToast } from "../state.js";

export async function renderBillingPage(container) {
  let selectedMonth = currentMonthISO();

  async function load() {
    container.innerHTML = renderLoading("Loading billing & monthly statements...");
    try {
      const charges = await apiRequest(`/billing/charges?billing_month=${selectedMonth}`);
      const totalBilled = charges.reduce((acc, c) => acc + c.prorated_amount, 0);

      container.innerHTML = `
        <div class="space-y-6">
          <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h1 class="text-2xl font-bold text-slate-900">Rent & Payroll Deduction Billing</h1>
              <p class="text-sm text-slate-500">Automated partial-month proration and itemised monthly statements.</p>
            </div>
            <form id="gen-charges-form" class="flex flex-wrap items-center gap-2">
              <input id="billing-month-input" type="month" value="${selectedMonth}" class="px-3 py-2 rounded-xl border border-slate-300 bg-white text-sm" />
              <select id="charge-type-input" class="px-3 py-2 rounded-xl border border-slate-300 bg-white text-sm">
                <option>Payroll Deduction</option>
                <option>Rent</option>
              </select>
              <button type="submit" class="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Generate Charges</button>
            </form>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div class="bg-white border border-slate-200 rounded-2xl p-5">
              <p class="text-xs font-semibold text-slate-500 uppercase">Billing Month</p>
              <p class="text-2xl font-bold text-slate-900 mt-1">${escapeHtml(selectedMonth)}</p>
            </div>
            <div class="bg-white border border-slate-200 rounded-2xl p-5">
              <p class="text-xs font-semibold text-slate-500 uppercase">Line Items</p>
              <p class="text-2xl font-bold text-slate-900 mt-1">${charges.length}</p>
            </div>
            <div class="bg-white border border-slate-200 rounded-2xl p-5">
              <p class="text-xs font-semibold text-slate-500 uppercase">Total Prorated Amount</p>
              <p class="text-2xl font-bold text-indigo-600 mt-1">${formatCurrency(totalBilled)}</p>
            </div>
          </div>

          ${charges.length === 0
            ? renderEmpty(`No charges generated for ${selectedMonth}`, "Click 'Generate Charges' to compute prorated rent or payroll deductions for active allocations.")
            : `
              <div class="bg-white border border-slate-200 rounded-2xl overflow-hidden">
                <div class="overflow-x-auto">
                  <table class="w-full text-sm">
                    <thead class="bg-slate-50 border-b border-slate-200 text-left text-xs font-semibold text-slate-500">
                      <tr>
                        <th class="px-4 py-3">Resident</th>
                        <th class="px-4 py-3">Bed</th>
                        <th class="px-4 py-3">Days</th>
                        <th class="px-4 py-3">Base Rate</th>
                        <th class="px-4 py-3">Prorated</th>
                        <th class="px-4 py-3">Status</th>
                        <th class="px-4 py-3 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody class="divide-y divide-slate-100">
                      ${charges.map((c) => `
                        <tr>
                          <td class="px-4 py-3">
                            <p class="font-semibold text-slate-900">${escapeHtml(c.resident_name)}</p>
                            <p class="text-xs text-slate-500">${escapeHtml(c.employee_id)} · ${escapeHtml(c.department)}</p>
                          </td>
                          <td class="px-4 py-3 text-xs">${escapeHtml(c.bed_code)} (${escapeHtml(c.building_code)})</td>
                          <td class="px-4 py-3 text-xs text-slate-600">${c.billable_days} / ${c.days_in_month}d</td>
                          <td class="px-4 py-3">${formatCurrency(c.base_monthly_rate)}</td>
                          <td class="px-4 py-3 font-bold text-slate-900">${formatCurrency(c.prorated_amount)}</td>
                          <td class="px-4 py-3">${statusBadge(c.status)}</td>
                          <td class="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                            <button class="stmt-btn px-2.5 py-1 rounded-lg border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50" data-res-id="${c.resident_id}" data-month="${escapeHtml(c.billing_month)}">Statement</button>
                            ${c.status === "Pending" ? `<button class="mark-paid-btn px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700" data-id="${c.id}">Mark Deducted</button>` : ""}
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

      document.getElementById("billing-month-input")?.addEventListener("change", (e) => {
        selectedMonth = e.target.value || currentMonthISO();
        load();
      });

      document.getElementById("gen-charges-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        selectedMonth = document.getElementById("billing-month-input").value;
        const chargeType = document.getElementById("charge-type-input").value;
        try {
          const out = await apiRequest("/billing/generate", {
            method: "POST",
            body: { billing_month: selectedMonth, charge_type: chargeType },
          });
          showToast(`Generated/updated ${out.length} prorated charge(s) for ${selectedMonth}`, "success");
          load();
        } catch (err) {
          showToast(err.message, "error");
        }
      });

      document.querySelectorAll(".mark-paid-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            await apiRequest(`/billing/charges/${btn.dataset.id}`, { method: "PATCH", body: { status: "Deducted" } });
            showToast("Marked as Deducted", "success");
            load();
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });

      document.querySelectorAll(".stmt-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          try {
            const stmt = await apiRequest(`/billing/statements/${btn.dataset.resId}/${btn.dataset.month}`);
            openModal(`Monthly Statement · ${stmt.billing_month}`, `
              <div class="space-y-4">
                <div class="border-b border-slate-200 pb-3 flex justify-between text-xs">
                  <div>
                    <p class="font-bold text-slate-900 text-sm">${escapeHtml(stmt.resident.full_name)}</p>
                    <p class="text-slate-500">${escapeHtml(stmt.resident.employee_id)} · ${escapeHtml(stmt.resident.department)}</p>
                  </div>
                  <div class="text-right">
                    <p class="font-semibold text-slate-700">Period: ${escapeHtml(stmt.billing_month)}</p>
                    <p class="text-slate-500">${escapeHtml(stmt.resident.email)}</p>
                  </div>
                </div>
                <table class="w-full text-xs">
                  <thead>
                    <tr class="text-left text-slate-500 border-b border-slate-200">
                      <th class="pb-2">Bed</th><th class="pb-2">Type</th><th class="pb-2">Days</th><th class="pb-2 text-right">Amount</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-slate-100">
                    ${stmt.line_items.map((li) => `
                      <tr>
                        <td class="py-2 font-medium">${escapeHtml(li.bed_code)} (${escapeHtml(li.building_code)})</td>
                        <td class="py-2">${escapeHtml(li.charge_type)}</td>
                        <td class="py-2">${li.billable_days}/${li.days_in_month}</td>
                        <td class="py-2 text-right font-semibold">${formatCurrency(li.prorated_amount)}</td>
                      </tr>
                    `).join("")}
                  </tbody>
                </table>
                <div class="pt-3 border-t border-slate-200 flex items-center justify-between">
                  <span class="text-sm font-bold text-slate-900">Total Monthly Charge</span>
                  <span class="text-lg font-bold text-indigo-600">${formatCurrency(stmt.total_amount)}</span>
                </div>
                <button onclick="window.print()" class="no-print w-full py-2 rounded-xl border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50">Print Statement</button>
              </div>
            `, "max-w-lg");
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    } catch (err) {
      container.innerHTML = renderError(err.message, "retry-billing");
      document.getElementById("retry-billing")?.addEventListener("click", load);
    }
  }

  load();
}
