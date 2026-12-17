import { apiRequest } from "../api.js";
import { closeModal, openModal, renderEmpty, renderError, renderLoading, statusBadge } from "../components/ui.js";
import { escapeHtml, formatDate, showToast } from "../state.js";

export async function renderMaintenancePage(container) {
  container.innerHTML = renderLoading("Loading maintenance requests...");

  try {
    const [tickets, technicians, tree] = await Promise.all([
      apiRequest("/maintenance"),
      apiRequest("/maintenance/technicians"),
      apiRequest("/properties/tree"),
    ]);

    const rooms = tree.flatMap((b) => b.floors.flatMap((f) => f.rooms.map((r) => ({ ...r, building_code: b.code }))));
    const roomOpts = rooms.map((r) => `<option value="${r.id}">${escapeHtml(r.building_code)} · Room ${escapeHtml(r.room_number)}</option>`).join("");
    const techOpts = technicians.map((t) => `<option value="${t.id}">${escapeHtml(t.name)} (${escapeHtml(t.specialty)})</option>`).join("");

    container.innerHTML = `
      <div class="space-y-6">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 class="text-2xl font-bold text-slate-900">Maintenance Dispatch & Tracking</h1>
            <p class="text-sm text-slate-500">Assign technicians to resident/QR tickets and track progress to closure.</p>
          </div>
          <button id="new-ticket-btn" class="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700">+ Log Request</button>
        </div>

        ${tickets.length === 0
          ? renderEmpty("No maintenance tickets", "Requests submitted via Resident Portal or room QR codes will appear here.")
          : `
            <div class="grid grid-cols-1 gap-4">
              ${tickets.map((t) => `
                <div class="bg-white border border-slate-200 rounded-2xl p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                  <div class="space-y-1">
                    <div class="flex flex-wrap items-center gap-2">
                      <span class="text-xs font-mono text-slate-400">#${t.id}</span>
                      <h3 class="text-base font-semibold text-slate-900">${escapeHtml(t.title)}</h3>
                      ${statusBadge(t.priority)}
                      ${statusBadge(t.status)}
                      <span class="px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 text-xs">${escapeHtml(t.source)}</span>
                    </div>
                    <p class="text-sm text-slate-600">${escapeHtml(t.description)}</p>
                    <p class="text-xs text-slate-500">
                      ${escapeHtml(t.building_code)} · Room ${escapeHtml(t.room_number)}
                      · Category: ${escapeHtml(t.category)}
                      · Raised by: ${escapeHtml(t.resident_name || "Manager")}
                      · Technician: <b>${escapeHtml(t.technician_name || "Unassigned")}</b>
                      · Created: ${formatDate(t.created_at)}
                    </p>
                    ${t.resolution_notes ? `<p class="text-xs text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-lg inline-block">Resolution: ${escapeHtml(t.resolution_notes)}</p>` : ""}
                  </div>

                  <div class="flex flex-wrap gap-2 shrink-0">
                    <button class="assign-tech-btn px-3 py-2 rounded-xl border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50" data-ticket-id="${t.id}">Assign Tech</button>
                    <button class="update-status-btn px-3 py-2 rounded-xl bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700" data-ticket-id="${t.id}" data-cur-status="${escapeHtml(t.status)}">Update Status</button>
                  </div>
                </div>
              `).join("")}
            </div>
          `}
      </div>
    `;

    document.getElementById("new-ticket-btn")?.addEventListener("click", () => {
      openModal("Create Maintenance Request", `
        <form id="ticket-form" class="space-y-3">
          <div><label class="block text-xs font-semibold mb-1">Room</label><select name="room_id" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm">${roomOpts}</select></div>
          <div><label class="block text-xs font-semibold mb-1">Title</label><input name="title" required placeholder="e.g. Water heater not working" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          <div class="grid grid-cols-2 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Category</label><select name="category" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"><option>Plumbing</option><option>Electrical</option><option>HVAC</option><option>Furniture</option><option>Cleaning</option><option>General</option></select></div>
            <div><label class="block text-xs font-semibold mb-1">Priority</label><select name="priority" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"><option>Medium</option><option>Low</option><option>High</option><option>Urgent</option></select></div>
          </div>
          <div><label class="block text-xs font-semibold mb-1">Description</label><textarea name="description" required rows="3" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"></textarea></div>
          <button class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Submit Ticket</button>
        </form>
      `);
      document.getElementById("ticket-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const body = Object.fromEntries(new FormData(e.target).entries());
        body.room_id = Number(body.room_id);
        body.source = "Manager";
        try {
          await apiRequest("/maintenance", { method: "POST", body });
          closeModal();
          showToast("Ticket logged", "success");
          renderMaintenancePage(container);
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });

    document.querySelectorAll(".assign-tech-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.ticketId;
        openModal("Assign Technician", `
          <form id="assign-form" class="space-y-3">
            <div><label class="block text-xs font-semibold mb-1">Technician</label><select name="technician_id" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm">${techOpts}</select></div>
            <button class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Assign</button>
          </form>
        `);
        document.getElementById("assign-form")?.addEventListener("submit", async (e) => {
          e.preventDefault();
          const fd = new FormData(e.target);
          try {
            await apiRequest(`/maintenance/${id}/assign`, { method: "PATCH", body: { technician_id: Number(fd.get("technician_id")) } });
            closeModal();
            showToast("Technician assigned", "success");
            renderMaintenancePage(container);
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    });

    document.querySelectorAll(".update-status-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.ticketId;
        const cur = btn.dataset.curStatus;
        openModal("Update Ticket Status", `
          <form id="status-form" class="space-y-3">
            <div><label class="block text-xs font-semibold mb-1">Status</label>
              <select name="status" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm">
                ${["Open", "Assigned", "In Progress", "Resolved", "Closed"].map((s) => `<option ${s === cur ? "selected" : ""}>${s}</option>`).join("")}
              </select>
            </div>
            <div><label class="block text-xs font-semibold mb-1">Resolution Notes</label><textarea name="resolution_notes" rows="3" placeholder="Work completed..." class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm"></textarea></div>
            <button class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Save Update</button>
          </form>
        `);
        document.getElementById("status-form")?.addEventListener("submit", async (e) => {
          e.preventDefault();
          const body = Object.fromEntries(new FormData(e.target).entries());
          try {
            await apiRequest(`/maintenance/${id}/status`, { method: "PATCH", body });
            closeModal();
            showToast("Ticket status updated", "success");
            renderMaintenancePage(container);
          } catch (err) {
            showToast(err.message, "error");
          }
        });
      });
    });
  } catch (err) {
    container.innerHTML = renderError(err.message, "retry-maint");
    document.getElementById("retry-maint")?.addEventListener("click", () => renderMaintenancePage(container));
  }
}
