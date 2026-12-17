import { apiRequest } from "../api.js";
import { closeModal, openModal, renderError, renderLoading, statusBadge } from "../components/ui.js";
import { escapeHtml, showToast } from "../state.js";

export async function renderUsersPage(container) {
  container.innerHTML = renderLoading("Loading users & technicians...");

  try {
    const [users, techs] = await Promise.all([
      apiRequest("/auth/users"),
      apiRequest("/maintenance/technicians"),
    ]);

    container.innerHTML = `
      <div class="space-y-6">
        <div>
          <h1 class="text-2xl font-bold text-slate-900">Admin · Users & Technicians</h1>
          <p class="text-sm text-slate-500">Manage role-based access control and facility maintenance technicians.</p>
        </div>

        <div class="bg-white border border-slate-200 rounded-2xl overflow-hidden">
          <div class="px-6 py-4 border-b border-slate-200">
            <h2 class="text-base font-semibold text-slate-900">User Accounts (${users.length})</h2>
          </div>
          <div class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead class="bg-slate-50 border-b border-slate-200 text-left text-xs font-semibold text-slate-500">
                <tr>
                  <th class="px-4 py-3">Name</th>
                  <th class="px-4 py-3">Email</th>
                  <th class="px-4 py-3">Role</th>
                  <th class="px-4 py-3">Status</th>
                  <th class="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-100">
                ${users.map((u) => `
                  <tr>
                    <td class="px-4 py-3 font-semibold text-slate-900">${escapeHtml(u.full_name)}</td>
                    <td class="px-4 py-3 text-slate-600">${escapeHtml(u.email)}</td>
                    <td class="px-4 py-3 capitalize font-medium text-indigo-700">${escapeHtml(u.role)}</td>
                    <td class="px-4 py-3">${statusBadge(u.is_active ? "Active" : "Closed")}</td>
                    <td class="px-4 py-3 text-right">
                      <div class="inline-flex items-center gap-2">
                        <select class="role-select px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs" data-user-id="${u.id}">
                          <option value="admin" ${u.role === "admin" ? "selected" : ""}>admin</option>
                          <option value="manager" ${u.role === "manager" ? "selected" : ""}>manager</option>
                          <option value="resident" ${u.role === "resident" ? "selected" : ""}>resident</option>
                        </select>
                        <button type="button" class="reset-pwd-btn px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-50" data-user-id="${u.id}" data-user-email="${escapeHtml(u.email)}">Reset Password</button>
                      </div>
                    </td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="bg-white border border-slate-200 rounded-2xl p-6">
          <div class="flex items-center justify-between mb-4">
            <h2 class="text-base font-semibold text-slate-900">Maintenance Technicians (${techs.length})</h2>
            <button id="add-tech-btn" class="px-3.5 py-2 rounded-xl bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700">+ Add Technician</button>
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            ${techs.map((t) => `
              <div class="p-4 rounded-xl border border-slate-200">
                <p class="font-semibold text-slate-900">${escapeHtml(t.name)}</p>
                <p class="text-xs text-slate-500">${escapeHtml(t.specialty)} · ${escapeHtml(t.phone || "No phone")}</p>
              </div>
            `).join("")}
          </div>
        </div>
      </div>
    `;

    document.querySelectorAll(".role-select").forEach((sel) => {
      sel.addEventListener("change", async () => {
        try {
          await apiRequest(`/auth/users/${sel.dataset.userId}`, {
            method: "PATCH",
            body: { role: sel.value },
          });
          showToast("User role updated", "success");
          renderUsersPage(container);
        } catch (err) {
          showToast(err.message, "error");
          renderUsersPage(container);
        }
      });
    });

    document.querySelectorAll(".reset-pwd-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const userId = btn.dataset.userId;
        const userEmail = btn.dataset.userEmail;
        openModal(`Reset Password · ${userEmail}`, `
          <form id="admin-reset-pwd-form" class="space-y-3">
            <div>
              <label class="block text-xs font-semibold mb-1">New Password</label>
              <input name="new_password" type="password" required minlength="8" placeholder="••••••••" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" />
              <p class="text-[11px] text-slate-500 mt-1">8+ chars with uppercase, lowercase, and a number.</p>
            </div>
            <button class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Save New Password</button>
          </form>
        `);
        document.getElementById("admin-reset-pwd-form")?.addEventListener("submit", async (e) => {
          e.preventDefault();
          const newPassword = String(new FormData(e.target).get("new_password") || "");
          try {
            await apiRequest(`/auth/users/${userId}/password`, {
              method: "PATCH",
              body: { new_password: newPassword },
            });
            closeModal();
            showToast(`Password reset for ${userEmail}`, "success");
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    });

    document.getElementById("add-tech-btn")?.addEventListener("click", () => {
      openModal("Add Maintenance Technician", `
        <form id="tech-form" class="space-y-3">
          <div><label class="block text-xs font-semibold mb-1">Name</label><input name="name" required class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          <div><label class="block text-xs font-semibold mb-1">Specialty</label><input name="specialty" required value="General" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          <div><label class="block text-xs font-semibold mb-1">Phone</label><input name="phone" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          <button class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Save Technician</button>
        </form>
      `);
      document.getElementById("tech-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await apiRequest("/maintenance/technicians", {
            method: "POST",
            body: Object.fromEntries(new FormData(e.target).entries()),
          });
          closeModal();
          showToast("Technician added", "success");
          renderUsersPage(container);
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  } catch (err) {
    container.innerHTML = renderError(err.message, "retry-users");
    document.getElementById("retry-users")?.addEventListener("click", () => renderUsersPage(container));
  }
}
