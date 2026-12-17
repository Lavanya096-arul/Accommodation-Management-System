import { apiDownloadBlob, apiRequest } from "../api.js";
import { closeModal, openModal, renderEmpty, renderError, renderLoading, statusBadge } from "../components/ui.js";
import { escapeHtml, formatCurrency, showToast } from "../state.js";

export async function renderPropertiesPage(container) {
  container.innerHTML = renderLoading("Loading buildings, floors, rooms & beds...");

  try {
    const buildings = await apiRequest("/properties/tree");

    container.innerHTML = `
      <div class="space-y-6">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 class="text-2xl font-bold text-slate-900">Buildings, Rooms & Beds</h1>
            <p class="text-sm text-slate-500">Property hierarchy, maintenance locks, and per-room maintenance QR codes.</p>
          </div>
          <div class="flex gap-2">
            <button id="add-building-btn" class="px-4 py-2 rounded-xl border border-slate-300 bg-white text-sm font-medium text-slate-700 hover:bg-slate-50">+ Building</button>
            <button id="add-room-btn" class="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700">+ Room</button>
          </div>
        </div>

        ${buildings.length === 0
          ? renderEmpty("No properties configured", "Add your first building to start managing floors, rooms, and beds.")
          : buildings.map((b) => `
            <section class="bg-white border border-slate-200 rounded-2xl overflow-hidden">
              <div class="px-6 py-4 bg-slate-50 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <div class="flex items-center gap-2">
                    <h2 class="text-lg font-bold text-slate-900">${escapeHtml(b.code)} · ${escapeHtml(b.name)}</h2>
                    <span class="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-200 text-slate-700">${escapeHtml(b.gender_policy)} Policy</span>
                  </div>
                  <p class="text-xs text-slate-500 mt-0.5">${escapeHtml(b.address)} · ${b.distance_to_worksite_km} km from ${escapeHtml(b.worksite_name)}</p>
                </div>
                <div class="text-sm font-semibold text-indigo-600">${b.occupied_beds}/${b.total_beds} beds (${b.occupancy_pct}%)</div>
              </div>

              <div class="p-6 space-y-6">
                ${b.floors.map((f) => `
                  <div>
                    <h3 class="text-xs font-bold uppercase tracking-wider text-slate-500 mb-3">${escapeHtml(f.label)}</h3>
                    <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
                      ${f.rooms.map((r) => `
                        <div class="border border-slate-200 rounded-xl p-4 flex flex-col justify-between gap-3 ${r.status === "Under Maintenance" ? "bg-rose-50/40 border-rose-200" : "bg-white"}">
                          <div>
                            <div class="flex items-start justify-between gap-2">
                              <div>
                                <p class="font-bold text-slate-900">Room ${escapeHtml(r.room_number)}</p>
                                <p class="text-xs text-slate-500">${escapeHtml(r.room_type)} · Cap ${r.capacity} · ${formatCurrency(r.monthly_rent)}/mo · ${escapeHtml(r.effective_gender_policy)}</p>
                              </div>
                              ${statusBadge(r.status)}
                            </div>
                            <p class="text-xs text-slate-500 mt-1.5">${escapeHtml(r.amenities)}</p>

                            <div class="mt-3 space-y-1.5">
                              ${r.beds.map((bed) => `
                                <div class="flex items-center justify-between text-xs px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-200">
                                  <span class="font-medium text-slate-800">${escapeHtml(bed.bed_code)}</span>
                                  ${bed.current_resident
                                    ? `<span class="text-indigo-700 font-medium truncate max-w-[150px]">${escapeHtml(bed.current_resident.full_name)}</span>`
                                    : statusBadge(bed.status)}
                                </div>
                              `).join("")}
                            </div>
                          </div>

                          <div class="pt-3 border-t border-slate-100 flex items-center justify-between gap-2">
                            <button class="qr-btn px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50" data-room-id="${r.id}" data-room-num="${escapeHtml(r.room_number)}" data-qr-token="${escapeHtml(r.qr_token)}">
                              Room QR
                            </button>
                            <button class="toggle-maint-btn px-2.5 py-1.5 rounded-lg text-xs font-medium ${r.status === "Under Maintenance" ? "bg-emerald-600 text-white hover:bg-emerald-700" : "border border-rose-200 text-rose-700 hover:bg-rose-50"}" data-room-id="${r.id}" data-next-status="${r.status === "Under Maintenance" ? "Available" : "Under Maintenance"}">
                              ${r.status === "Under Maintenance" ? "Reopen Room" : "Set Maintenance"}
                            </button>
                          </div>
                        </div>
                      `).join("")}
                    </div>
                  </div>
                `).join("")}
              </div>
            </section>
          `).join("")}
      </div>
    `;

    // Toggle maintenance lock
    document.querySelectorAll(".toggle-maint-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await apiRequest(`/properties/rooms/${btn.dataset.roomId}/status`, {
            method: "PATCH",
            body: { status: btn.dataset.nextStatus },
          });
          showToast(`Room updated to ${btn.dataset.nextStatus}`, "success");
          renderPropertiesPage(container);
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });

    // QR Modal
    document.querySelectorAll(".qr-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const { roomId, roomNum, qrToken } = btn.dataset;
        openModal(`Maintenance QR · Room ${roomNum}`, `<div class="py-8 text-center text-sm text-slate-500">Generating QR code...</div>`);
        try {
          const qrBase = window.location.origin;
          const blob = await apiDownloadBlob(`/properties/rooms/${roomId}/qr?base_url=${encodeURIComponent(qrBase)}`);
          const url = URL.createObjectURL(blob);
          const scanRoute = `#/qr/${qrToken}`;
          const isLocal = ["localhost", "127.0.0.1"].includes(window.location.hostname);
          openModal(`Maintenance QR · Room ${roomNum}`, `
            <div class="text-center space-y-4">
              <img src="${url}" alt="Room ${escapeHtml(roomNum)} QR Code" class="mx-auto w-52 h-52 border border-slate-200 rounded-xl p-2 bg-white" />
              <p class="text-xs text-slate-500">Residents can scan this QR code on mobile to open the pre-filled maintenance ticket form for Room ${escapeHtml(roomNum)}.</p>
              <p class="text-[11px] font-mono bg-slate-100 text-slate-700 px-2.5 py-1.5 rounded-lg break-all">${escapeHtml(qrBase)}/${escapeHtml(scanRoute)}</p>
              ${isLocal ? `<p class="text-[11px] text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">Tip: To scan from a phone on the same Wi-Fi, open this app using your PC's Wi-Fi IP (instead of localhost) or set <code>PUBLIC_APP_URL</code> in <code>.env</code>.</p>` : ""}
              <div class="flex justify-center gap-2">
                <a href="${url}" download="room-${escapeHtml(roomNum)}-qr.png" class="px-4 py-2 rounded-xl border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50">Download PNG</a>
                <a href="${scanRoute}" id="test-qr-link" class="px-4 py-2 rounded-xl bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700">Open Mobile QR Form</a>
              </div>
            </div>
          `);
          document.getElementById("test-qr-link")?.addEventListener("click", () => closeModal());
        } catch (err) {
          openModal("QR Error", `<p class="text-sm text-rose-600">${escapeHtml(err.message)}</p>`);
        }
      });
    });

    // Add Building Modal
    document.getElementById("add-building-btn")?.addEventListener("click", () => {
      openModal("Add Building", `
        <form id="bld-form" class="space-y-3">
          <div class="grid grid-cols-2 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Code</label><input name="code" required placeholder="BLD-D" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Gender Policy</label>
              <select name="gender_policy" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm">
                <option>Mixed</option><option>Male</option><option>Female</option>
              </select>
            </div>
          </div>
          <div><label class="block text-xs font-semibold mb-1">Name</label><input name="name" required placeholder="Cedar Court" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          <div><label class="block text-xs font-semibold mb-1">Address</label><input name="address" required placeholder="Sector 9" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          <div class="grid grid-cols-2 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Worksite Name</label><input name="worksite_name" value="Main Site" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Distance (km)</label><input name="distance_to_worksite_km" type="number" step="0.1" value="2.0" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          </div>
          <button class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Create Building</button>
        </form>
      `);
      document.getElementById("bld-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const body = Object.fromEntries(new FormData(e.target).entries());
        body.distance_to_worksite_km = Number(body.distance_to_worksite_km);
        try {
          const created = await apiRequest("/properties/buildings", { method: "POST", body });
          await apiRequest("/properties/floors", { method: "POST", body: { building_id: created.id, floor_number: 1, label: "Floor 1" } });
          closeModal();
          showToast(`Created ${created.code} with Floor 1`, "success");
          renderPropertiesPage(container);
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });

    // Add Room Modal
    document.getElementById("add-room-btn")?.addEventListener("click", () => {
      const floorOptions = buildings.flatMap((b) =>
        b.floors.map((f) => `<option value="${f.id}">${escapeHtml(b.code)} · ${escapeHtml(f.label)}</option>`)
      ).join("");
      openModal("Add Room (auto-creates beds)", `
        <form id="room-form" class="space-y-3">
          <div><label class="block text-xs font-semibold mb-1">Building & Floor</label>
            <select name="floor_id" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm">${floorOptions}</select>
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Room Number</label><input name="room_number" required placeholder="B-205" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Room Type</label>
              <select name="room_type" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm">
                <option>Double</option><option>Single</option><option>Quad</option><option>Studio</option>
              </select>
            </div>
          </div>
          <div class="grid grid-cols-3 gap-3">
            <div><label class="block text-xs font-semibold mb-1">Capacity</label><input name="capacity" type="number" min="1" max="12" value="2" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Monthly Rent</label><input name="monthly_rent" type="number" min="1" value="450" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
            <div><label class="block text-xs font-semibold mb-1">Gender Policy</label>
              <select name="gender_policy" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm">
                <option>Inherit</option><option>Male</option><option>Female</option><option>Mixed</option>
              </select>
            </div>
          </div>
          <div><label class="block text-xs font-semibold mb-1">Amenities</label><input name="amenities" value="AC, WiFi, Wardrobe, Desk" class="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm" /></div>
          <button class="w-full py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700">Create Room & Beds</button>
        </form>
      `);
      document.getElementById("room-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const body = Object.fromEntries(new FormData(e.target).entries());
        body.floor_id = Number(body.floor_id);
        body.capacity = Number(body.capacity);
        body.monthly_rent = Number(body.monthly_rent);
        try {
          const rm = await apiRequest("/properties/rooms", { method: "POST", body });
          closeModal();
          showToast(`Created Room ${rm.room_number} with ${rm.capacity} beds`, "success");
          renderPropertiesPage(container);
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  } catch (err) {
    container.innerHTML = renderError(err.message, "retry-props");
    document.getElementById("retry-props")?.addEventListener("click", () => renderPropertiesPage(container));
  }
}
