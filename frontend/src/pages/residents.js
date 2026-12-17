import { apiDownloadBlob, apiRequest } from "../api.js";
import { closeModal, openModal, renderEmpty, renderError, renderLoading, statusBadge } from "../components/ui.js";
import { escapeHtml, formatDate, showToast, todayISO } from "../state.js";

export async function renderResidentsPage(container) {
  container.innerHTML = renderLoading("Loading resident directory...");

  try {
    const [residents, alertsData] = await Promise.all([
      apiRequest("/residents"),
      apiRequest("/residents/expiry-alerts?within_days=60"),
    ]);

    container.innerHTML = `
      <div class="space-y-6">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 class="text-2xl font-bold text-slate-900">Residents & Document Alerts</h1>
            <p class="text-sm text-slate-500">Employee profiles, contracts, visa/ID expiry monitoring, and Excel bulk import.</p>
          </div>
          <div class="flex flex-wrap gap-2">
            <button id="download-tpl-btn" class="px-3.5 py-2 rounded-xl border border-slate-300 bg-white text-sm font-medium text-slate-700 hover:bg-slate-50">Excel Template</button>
            <button id="import-excel-btn" class="px-3.5 py-2 rounded-xl border border-indigo-300 bg-indigo-50 text-sm font-medium text-indigo-700 hover:bg-indigo-100">Bulk Import (.xlsx)</button>
            <button id="add-resident-btn" class="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700">+ Add Resident</button>
          </div>
        </div>

        ${alertsData.count > 0 ? `
          <div class="bg-amber-50 border border-amber-200 rounded-2xl p-4">
            <p class="text-sm font-semibold text-amber-900">Document Expiry Warning (${alertsData.count} alert${alertsData.count > 1 ? "s" : ""} within 60 days)</p>
            <div class="mt-2 flex flex-wrap gap-2">
              ${alertsData.alerts.map((a) => `
                <span class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white border border-amber-300 text-xs font-medium text-slate-800">
                  <span>${escapeHtml(a.full_name)} · ${escapeHtml(a.document_type)} (${a.days_remaining}d)</span>
                  ${statusBadge(a.severity)}
                </span>
              `).join("")}
            </div>
          </div>
        ` : ""}

        <div class="bg-white border border-slate-200 rounded-2xl p-4">
          <input id="resident-filter-input" placeholder="Search by name, employee ID, department..." class="w-full px-3.5 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
        </div>

        <div id="resident-table-wrap"></div>
      </div>
    `;

    function drawTable(list) {
      const wrap = document.getElementById("resident-table-wrap");
      if (list.length === 0) {
        wrap.innerHTML = renderEmpty("No residents found", "Add a resident manually or bulk-import staff from an Excel sheet.");
        return;
      }
      wrap.innerHTML = `
        <div class="bg-white border border-slate-200 rounded-2xl overflow-hidden">
          <div class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead class="bg-slate-50 border-b border-slate-200 text-left text-xs font-semibold text-slate-500">
                <tr>
                  <th class="px-4 py-3">Employee</th>
                  <th class="px-4 py-3">Department / Shift</th>
                  <th class="px-4 py-3">Nationality / Gender</th>
                  <th class="px-4 py-3">Contract Dates</th>
                  <th class="px-4 py-3">Visa / ID Expiry</th>
                  <th class="px-4 py-3">Status</th>
                  <th class="px-4 py-3">Account</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100">
                ${list.map((r) => `
                  <tr class="hover:bg-slate-50/70">
                    <td class="px-4 py-3">
                      <p class="font-semibold text-slate-900">${escapeHtml(r.full_name)}</p>
                      <p class="text-xs text-slate-500">${escapeHtml(r.employee_id)} · ${escapeHtml(r.email)}</p>
                    </td>
                    <td class="px-4 py-3">
                      <p class="text-slate-800">${escapeHtml(r.department)}</p>
                      <p class="text-xs text-slate-500">${escapeHtml(r.shift_timing)} · ${escapeHtml(r.preferred_worksite)}</p>
                    </td>
                    <td class="px-4 py-3">
                      <p class="text-slate-800">${escapeHtml(r.nationality)}</p>
                      <p class="text-xs text-slate-500">${escapeHtml(r.gender)}</p>
                    </td>
                    <td class="px-4 py-3 text-xs text-slate-600">
                      ${formatDate(r.contract_start)} &rarr; ${formatDate(r.contract_end)}
                    </td>
                    <td class="px-4 py-3 text-xs text-slate-600">
                      <div>Visa: ${formatDate(r.visa_expiry)}</div>
                      <div>ID: ${formatDate(r.id_expiry)}</div>
                    </td>
                    <td class="px-4 py-3">${statusBadge(r.status)}</td>
                    <td class="px-4 py-3">${r.user_id
                      ? `<span class="text-xs text-emerald-700">Linked</span>`
                      : `<button class="create-resident-account-btn px-2.5 py-1 rounded-lg border border-indigo-200 text-xs font-medium text-indigo-700 hover:bg-indigo-50" data-resident-id="${r.id}">Create login</button>`}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
      wrap.querySelectorAll(".create-resident-account-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          const resident = residents.find((r) => r.id === Number(btn.dataset.residentId));
          if (!resident) return;
          openModal(`Create login for ${resident.full_name}`, `
            <form id="resident-account-form" class="space-y-3">
              <p class="text-xs text-slate-600">A resident login will be created for ${escapeHtml(resident.email)}. Share the initial password securely.</p>
              <label class="block text-xs font-semibold">Initial password<input name="password" type="password" required minlength="8" class="mt-1 w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></label>
              <button class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold">Create Resident Login</button>
            </form>
          `);
          document.getElementById("resident-account-form")?.addEventListener("submit", async (e) => {
            e.preventDefault();
            const password = new FormData(e.target).get("password");
            try {
              await apiRequest(`/residents/${resident.id}/account`, { method: "POST", body: { password } });
              closeModal();
              showToast("Resident login created", "success");
              renderResidentsPage(container);
            } catch (err) {
              showToast(err.message, "error");
            }
          });
        });
      });
    }

    drawTable(residents);

    document.getElementById("resident-filter-input")?.addEventListener("input", (e) => {
      const q = e.target.value.trim().toLowerCase();
      const filtered = residents.filter((r) =>
        `${r.full_name} ${r.employee_id} ${r.department} ${r.nationality}`.toLowerCase().includes(q)
      );
      drawTable(filtered);
    });

    document.getElementById("download-tpl-btn")?.addEventListener("click", async () => {
      try {
        const blob = await apiDownloadBlob("/residents/import-template");
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "residents_import_template.xlsx";
        a.click();
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    document.getElementById("import-excel-btn")?.addEventListener("click", () => {
      openModal("Bulk Import Residents (.xlsx)", `
        <form id="excel-form" class="space-y-4">
          <p class="text-xs text-slate-600">Upload an Excel <code>.xlsx</code> file matching the template headers. Valid rows are created immediately and any invalid rows are reported line-by-line.</p>
          <input name="file" type="file" accept=".xlsx" required class="w-full text-sm file:mr-4 file:py-2 file:px-4 file:rounded-xl file:border-0 file:bg-indigo-50 file:text-indigo-700 file:font-semibold" />
          <button type="submit" class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Upload & Import</button>
          <div id="excel-report" class="hidden text-xs"></div>
        </form>
      `);
      document.getElementById("excel-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const reportBox = document.getElementById("excel-report");
        try {
          const res = await apiRequest("/residents/import-excel", { method: "POST", body: fd });
          reportBox.classList.remove("hidden");
          reportBox.innerHTML = `
            <div class="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-1">
              <p class="font-semibold text-emerald-700">Imported: ${res.imported_count} resident(s)</p>
              <p class="font-semibold ${res.failed_count > 0 ? "text-rose-700" : "text-slate-600"}">Failed: ${res.failed_count} row(s)</p>
              ${res.errors.map((er) => `<p class="text-rose-600">Row ${er.row}: ${escapeHtml(er.error)}</p>`).join("")}
            </div>
          `;
          if (res.imported_count > 0) {
            showToast(`Imported ${res.imported_count} residents`, "success");
            setTimeout(() => { closeModal(); renderResidentsPage(container); }, 1400);
          }
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });

    document.getElementById("add-resident-btn")?.addEventListener("click", () => {
      openModal("Add Resident", `
        <form id="res-form" class="space-y-3">
          <div class="grid grid-cols-2 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Employee ID</label><input name="employee_id" required placeholder="EMP-1020" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Full Name</label><input name="full_name" required class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Email</label><input name="email" type="email" required class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Phone</label><input name="phone" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          </div>
          <div class="grid grid-cols-3 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Department</label><input name="department" required value="Engineering" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Nationality</label><input name="nationality" required value="India" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Gender</label>
              <select name="gender" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"><option>Male</option><option>Female</option></select>
            </div>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Shift</label>
              <select name="shift_timing" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"><option>Day</option><option>Evening</option><option>Night</option><option>Rotating</option></select>
            </div>
            <div><label class="block text-xs font-semibold mb-1">Worksite</label><input name="preferred_worksite" value="Main Site" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Contract Start</label><input name="contract_start" type="date" required value="${todayISO()}" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Contract End</label><input name="contract_end" type="date" required class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Visa Expiry</label><input name="visa_expiry" type="date" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">ID Expiry</label><input name="id_expiry" type="date" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          </div>
          <button class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Save Resident</button>
        </form>
      `, "max-w-xl");

      document.getElementById("res-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const body = Object.fromEntries(new FormData(e.target).entries());
        if (!body.visa_expiry) delete body.visa_expiry;
        if (!body.id_expiry) delete body.id_expiry;
        try {
          await apiRequest("/residents", { method: "POST", body });
          closeModal();
          showToast("Resident created", "success");
          renderResidentsPage(container);
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  } catch (err) {
    container.innerHTML = renderError(err.message, "retry-res");
    document.getElementById("retry-res")?.addEventListener("click", () => renderResidentsPage(container));
  }
}
