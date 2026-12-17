import { escapeHtml } from "../state.js";

export function renderLoading(label = "Loading data...") {
  return `
    <div class="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
      <div class="flex items-center gap-3 text-sm text-slate-500 font-medium">
        <span class="inline-block w-4 h-4 border-2 border-indigo-600 border-t-transparent rounded-full animate-spin"></span>
        <span>${escapeHtml(label)}</span>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div class="h-20 rounded-xl skeleton"></div>
        <div class="h-20 rounded-xl skeleton"></div>
        <div class="h-20 rounded-xl skeleton"></div>
      </div>
      <div class="h-32 rounded-xl skeleton"></div>
    </div>
  `;
}

export function renderEmpty(title, subtitle, actionHtml = "") {
  return `
    <div class="bg-white border border-dashed border-slate-300 rounded-2xl p-10 text-center">
      <div class="mx-auto w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center mb-3">
        <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" d="M20 13V6a2 2 0 00-2-2H6a2 2 0 00-2 2v7m16 0v5a2 2 0 01-2 2H6a2 2 0 01-2-2v-5m16 0h-2.586a1 1 0 00-.707.293l-2.414 2.414a1 1 0 01-.707.293h-3.172a1 1 0 01-.707-.293l-2.414-2.414A1 1 0 006.586 13H4" />
        </svg>
      </div>
      <h3 class="text-base font-semibold text-slate-800">${escapeHtml(title)}</h3>
      <p class="text-sm text-slate-500 mt-1 max-w-md mx-auto">${escapeHtml(subtitle)}</p>
      ${actionHtml ? `<div class="mt-4">${actionHtml}</div>` : ""}
    </div>
  `;
}

export function renderError(message, retryId = null) {
  return `
    <div class="bg-rose-50 border border-rose-200 rounded-2xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
      <div class="flex items-start gap-3">
        <span class="w-8 h-8 rounded-full bg-rose-100 text-rose-600 flex items-center justify-center shrink-0 font-bold">!</span>
        <div>
          <p class="text-sm font-semibold text-rose-900">Unable to load view</p>
          <p class="text-sm text-rose-700 mt-0.5">${escapeHtml(message)}</p>
        </div>
      </div>
      ${retryId ? `<button id="${retryId}" class="px-4 py-2 rounded-xl bg-rose-600 text-white text-sm font-medium hover:bg-rose-700 shrink-0">Retry</button>` : ""}
    </div>
  `;
}

export function statusBadge(status) {
  const s = String(status || "");
  const map = {
    Available: "bg-emerald-50 text-emerald-700 border-emerald-200",
    Active: "bg-emerald-50 text-emerald-700 border-emerald-200",
    "Checked In": "bg-indigo-50 text-indigo-700 border-indigo-200",
    Occupied: "bg-indigo-50 text-indigo-700 border-indigo-200",
    Reserved: "bg-amber-50 text-amber-700 border-amber-200",
    Pending: "bg-amber-50 text-amber-700 border-amber-200",
    "Under Maintenance": "bg-rose-50 text-rose-700 border-rose-200",
    Urgent: "bg-rose-50 text-rose-700 border-rose-200",
    High: "bg-orange-50 text-orange-700 border-orange-200",
    Medium: "bg-amber-50 text-amber-700 border-amber-200",
    Low: "bg-slate-100 text-slate-600 border-slate-200",
    Open: "bg-rose-50 text-rose-700 border-rose-200",
    Assigned: "bg-sky-50 text-sky-700 border-sky-200",
    "In Progress": "bg-indigo-50 text-indigo-700 border-indigo-200",
    Resolved: "bg-emerald-50 text-emerald-700 border-emerald-200",
    Closed: "bg-slate-100 text-slate-700 border-slate-200",
    Paid: "bg-emerald-50 text-emerald-700 border-emerald-200",
    Deducted: "bg-indigo-50 text-indigo-700 border-indigo-200",
    "Checked Out": "bg-slate-100 text-slate-600 border-slate-200",
    Transferred: "bg-purple-50 text-purple-700 border-purple-200",
    Expired: "bg-rose-100 text-rose-800 border-rose-300",
    Critical: "bg-rose-50 text-rose-700 border-rose-200",
    Warning: "bg-amber-50 text-amber-700 border-amber-200",
  };
  const cls = map[s] || "bg-slate-100 text-slate-700 border-slate-200";
  return `<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${cls}">${escapeHtml(s)}</span>`;
}

export function openModal(title, bodyHtml, maxWidth = "max-w-lg") {
  const root = document.getElementById("modal-root");
  if (!root) return;
  root.innerHTML = `
    <div id="modal-backdrop" class="fixed inset-0 bg-slate-900/50 backdrop-blur-xs z-40 flex items-center justify-center p-4">
      <div class="bg-white rounded-2xl shadow-2xl w-full ${maxWidth} max-h-[90vh] flex flex-col overflow-hidden">
        <div class="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
          <h3 class="text-base font-semibold text-slate-900">${escapeHtml(title)}</h3>
          <button id="modal-close-btn" class="w-8 h-8 rounded-lg hover:bg-slate-100 text-slate-500 flex items-center justify-center text-lg">&times;</button>
        </div>
        <div id="modal-body" class="p-6 overflow-y-auto">${bodyHtml}</div>
      </div>
    </div>
  `;
  document.getElementById("modal-close-btn")?.addEventListener("click", closeModal);
  document.getElementById("modal-backdrop")?.addEventListener("click", (e) => {
    if (e.target.id === "modal-backdrop") closeModal();
  });
}

export function closeModal() {
  const root = document.getElementById("modal-root");
  if (root) root.innerHTML = "";
}
