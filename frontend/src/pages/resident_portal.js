import { apiRequest } from "../api.js";
import { renderEmpty, renderError, renderLoading, statusBadge } from "../components/ui.js";
import { escapeHtml, formatCurrency, formatDate, showToast } from "../state.js";

export async function renderResidentPortalPage(container, tab = "room", qrToken = null) {
  container.innerHTML = renderLoading("Loading your resident portal...");

  try {
    if (qrToken) {
      const roomInfo = await apiRequest(`/properties/qr/${qrToken}`);
      const bedOpts = `<option value="">Whole Room</option>` +
        roomInfo.beds.map((b) => `<option value="${b.id}">${escapeHtml(b.bed_code)} (${escapeHtml(b.label)})</option>`).join("");

      container.innerHTML = `
        <div class="max-w-lg mx-auto space-y-5">
          <div class="bg-indigo-600 text-white rounded-2xl p-5">
            <p class="text-xs font-semibold uppercase tracking-wider text-indigo-100">Room QR Maintenance</p>
            <h1 class="text-xl font-bold mt-1">${escapeHtml(roomInfo.building_code)} · Room ${escapeHtml(roomInfo.room_number)}</h1>
            <p class="text-xs text-indigo-100 mt-0.5">${escapeHtml(roomInfo.building_name)} · ${escapeHtml(roomInfo.floor_label)} · ${escapeHtml(roomInfo.room_type)}</p>
          </div>

          <form id="qr-maint-form" class="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
            <div><label class="block text-xs font-semibold mb-1">Bed (Optional)</label><select name="bed_id" class="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm">${bedOpts}</select></div>
            <div><label class="block text-xs font-semibold mb-1">Issue Title</label><input name="title" required placeholder="e.g. AC leaking water" class="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm" /></div>
            <div class="grid grid-cols-2 gap-3">
              <div><label class="block text-xs font-semibold mb-1">Category</label><select name="category" class="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm"><option>Plumbing</option><option>Electrical</option><option>HVAC</option><option>Furniture</option><option>Cleaning</option><option>General</option></select></div>
              <div><label class="block text-xs font-semibold mb-1">Priority</label><select name="priority" class="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm"><option>Medium</option><option>Low</option><option>High</option><option>Urgent</option></select></div>
            </div>
            <div><label class="block text-xs font-semibold mb-1">Details</label><textarea name="description" required rows="3" placeholder="Describe what needs fixing..." class="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm"></textarea></div>
            <button type="submit" class="w-full py-3 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Submit QR Maintenance Request</button>
          </form>
        </div>
      `;

      document.getElementById("qr-maint-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await apiRequest("/maintenance", {
            method: "POST",
            body: {
              room_id: roomInfo.room_id,
              bed_id: fd.get("bed_id") ? Number(fd.get("bed_id")) : null,
              title: fd.get("title"),
              description: fd.get("description"),
              category: fd.get("category"),
              priority: fd.get("priority"),
              source: "QR",
            },
          });
          showToast("QR maintenance ticket submitted!", "success");
          window.location.hash = "#/resident-maintenance";
        } catch (err) {
          showToast(err.message, "error");
        }
      });
      return;
    }

    const [residents, allocations, tickets, charges] = await Promise.all([
      apiRequest("/residents"),
      apiRequest("/allocations"),
      apiRequest("/maintenance"),
      apiRequest("/billing/charges"),
    ]);

    const profile = residents[0] || null;
    const activeAlloc = allocations.find((a) => a.status === "Checked In" || a.status === "Reserved") || allocations[0] || null;

    if (tab === "maintenance") {
      container.innerHTML = `
        <div class="max-w-2xl mx-auto space-y-5">
          <div>
            <h1 class="text-xl font-bold text-slate-900">My Maintenance Requests</h1>
            <p class="text-xs text-slate-500">Report a room issue and track technician assignment in real time.</p>
          </div>

          ${activeAlloc ? `
            <form id="res-ticket-form" class="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
              <p class="text-xs font-semibold text-indigo-700">Raising ticket for ${escapeHtml(activeAlloc.building_code)} · Room ${escapeHtml(activeAlloc.room_number)} (${escapeHtml(activeAlloc.bed_code)})</p>
              <input name="title" required placeholder="Short issue summary (e.g. Door lock stiff)" class="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm" />
              <div class="grid grid-cols-2 gap-3">
                <select name="category" class="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm"><option>General</option><option>Plumbing</option><option>Electrical</option><option>HVAC</option><option>Furniture</option><option>Cleaning</option></select>
                <select name="priority" class="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm"><option>Medium</option><option>Low</option><option>High</option><option>Urgent</option></select>
              </div>
              <textarea name="description" required rows="2" placeholder="Describe the issue..." class="w-full px-3 py-2.5 rounded-xl border border-slate-300 text-sm"></textarea>
              <button class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Submit Request</button>
            </form>
          ` : renderEmpty("No active room assigned", "Once allocated to a room, you can log maintenance requests directly here.")}

          <div class="space-y-3">
            ${tickets.length === 0
              ? renderEmpty("No maintenance requests yet", "You haven't raised any tickets.")
              : tickets.map((t) => `
                <div class="bg-white border border-slate-200 rounded-2xl p-4 space-y-1.5">
                  <div class="flex items-center justify-between gap-2">
                    <p class="font-semibold text-sm text-slate-900">${escapeHtml(t.title)}</p>
                    ${statusBadge(t.status)}
                  </div>
                  <p class="text-xs text-slate-600">${escapeHtml(t.description)}</p>
                  <p class="text-xs text-slate-500">Room ${escapeHtml(t.room_number)} · Tech: ${escapeHtml(t.technician_name || "Awaiting assignment")} · ${formatDate(t.created_at)}</p>
                </div>
              `).join("")}
          </div>
        </div>
      `;

      document.getElementById("res-ticket-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await apiRequest("/maintenance", {
            method: "POST",
            body: {
              room_id: activeAlloc.room_id,
              bed_id: activeAlloc.bed_id,
              title: fd.get("title"),
              description: fd.get("description"),
              category: fd.get("category"),
              priority: fd.get("priority"),
              source: "Portal",
            },
          });
          showToast("Request submitted", "success");
          renderResidentPortalPage(container, "maintenance");
        } catch (err) {
          showToast(err.message, "error");
        }
      });
      return;
    }

    if (tab === "statements") {
      container.innerHTML = `
        <div class="max-w-2xl mx-auto space-y-5">
          <div>
            <h1 class="text-xl font-bold text-slate-900">My Monthly Statements</h1>
            <p class="text-xs text-slate-500">Itemised accommodation rent & payroll deduction charges.</p>
          </div>
          ${charges.length === 0
            ? renderEmpty("No monthly statements yet", "Your monthly accommodation charges will appear here once generated.")
            : charges.map((c) => `
              <div class="bg-white border border-slate-200 rounded-2xl p-4 flex items-center justify-between gap-3">
                <div>
                  <p class="font-bold text-slate-900">${escapeHtml(c.billing_month)} · ${escapeHtml(c.charge_type)}</p>
                  <p class="text-xs text-slate-500">${escapeHtml(c.bed_code)} (${escapeHtml(c.building_code)}) · ${c.billable_days}/${c.days_in_month} days</p>
                  <p class="text-xs text-slate-400">${escapeHtml(c.notes)}</p>
                </div>
                <div class="text-right space-y-1">
                  <p class="text-lg font-bold text-indigo-600">${formatCurrency(c.prorated_amount)}</p>
                  ${statusBadge(c.status)}
                </div>
              </div>
            `).join("")}
        </div>
      `;
      return;
    }

    // Default: "room" tab
    container.innerHTML = `
      <div class="max-w-2xl mx-auto space-y-5">
        ${!profile
          ? renderEmpty("No linked employee profile", "Your user account is active, but an Accommodation Manager hasn't linked an employee profile to your email yet.")
          : `
            <div class="bg-gradient-to-br from-indigo-600 to-slate-900 text-white rounded-3xl p-6 shadow-lg">
              <p class="text-xs uppercase tracking-wider text-indigo-200 font-semibold">${escapeHtml(profile.employee_id)} · ${escapeHtml(profile.department)}</p>
              <h1 class="text-2xl font-bold mt-1">${escapeHtml(profile.full_name)}</h1>
              <p class="text-xs text-indigo-100 mt-1">Shift: ${escapeHtml(profile.shift_timing)} · Contract: ${formatDate(profile.contract_start)} &rarr; ${formatDate(profile.contract_end)}</p>
            </div>

            ${!activeAlloc
              ? renderEmpty("No active bed allocation", "Your manager will assign your room & bed shortly.")
              : `
                <div class="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
                  <div class="flex items-center justify-between">
                    <h2 class="text-base font-bold text-slate-900">Current Accommodation</h2>
                    ${statusBadge(activeAlloc.status)}
                  </div>
                  <div class="grid grid-cols-2 gap-3 text-sm">
                    <div class="p-3 rounded-xl bg-slate-50"><p class="text-xs text-slate-500">Building</p><p class="font-semibold">${escapeHtml(activeAlloc.building_code)} · ${escapeHtml(activeAlloc.building_name)}</p></div>
                    <div class="p-3 rounded-xl bg-slate-50"><p class="text-xs text-slate-500">Room & Bed</p><p class="font-semibold">Room ${escapeHtml(activeAlloc.room_number)} · ${escapeHtml(activeAlloc.bed_code)}</p></div>
                    <div class="p-3 rounded-xl bg-slate-50"><p class="text-xs text-slate-500">Check-In Date</p><p class="font-semibold">${formatDate(activeAlloc.check_in_date || activeAlloc.start_date)}</p></div>
                    <div class="p-3 rounded-xl bg-slate-50"><p class="text-xs text-slate-500">Monthly Rate</p><p class="font-semibold">${formatCurrency(activeAlloc.monthly_rate)}</p></div>
                  </div>
                </div>

                <div class="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
                  <h2 class="text-base font-bold text-slate-900">Handover Inventory</h2>
                  ${activeAlloc.handovers.length === 0
                    ? `<p class="text-xs text-slate-500">No handover records logged yet.</p>`
                    : activeAlloc.handovers.map((h) => `
                      <div class="p-3 rounded-xl bg-slate-50 text-xs space-y-1.5">
                        <div class="flex justify-between font-semibold"><span>${escapeHtml(h.handover_type)} (${formatDate(h.handover_date)})</span><span>Keys: ${h.keys_count}</span></div>
                        <div class="flex flex-wrap gap-1.5">
                          ${h.furniture_items.map((fi) => `<span class="px-2 py-0.5 rounded bg-white border border-slate-200">${escapeHtml(fi.item)}: ${escapeHtml(fi.condition)}</span>`).join("")}
                        </div>
                      </div>
                    `).join("")}
                </div>
              `}
          `}
      </div>
    `;
  } catch (err) {
    container.innerHTML = renderError(err.message);
  }
}
