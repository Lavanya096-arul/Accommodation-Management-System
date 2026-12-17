import { clearSession } from "../api.js";
import { escapeHtml } from "../state.js";

const NAV_ITEMS_STAFF = [
  { route: "dashboard", label: "Dashboard", roles: ["admin", "manager"] },
  { route: "properties", label: "Buildings & Rooms", roles: ["admin", "manager"] },
  { route: "search", label: "Vacant & AI Search", roles: ["admin", "manager"] },
  { route: "residents", label: "Residents & Excel", roles: ["admin", "manager"] },
  { route: "allocations", label: "Allocations & AI", roles: ["admin", "manager"] },
  { route: "maintenance", label: "Maintenance", roles: ["admin", "manager"] },
  { route: "billing", label: "Billing & Statements", roles: ["admin", "manager"] },
  { route: "forecast", label: "AI 3-Mo Forecast", roles: ["admin", "manager"] },
  { route: "users", label: "Users & Techs", roles: ["admin"] },
];

const NAV_ITEMS_RESIDENT = [
  { route: "resident", label: "My Room" },
  { route: "resident-maintenance", label: "Maintenance" },
  { route: "resident-statements", label: "Statements" },
];

export function renderShell(user, currentRoute, contentHtml) {
  const isResident = user.role === "resident";
  const navItems = isResident
    ? NAV_ITEMS_RESIDENT
    : NAV_ITEMS_STAFF.filter((i) => i.roles.includes(user.role));

  const sidebarLinks = navItems
    .map((item) => {
      const active = currentRoute === item.route;
      return `
        <a href="#/${item.route}" class="flex items-center px-3.5 py-2.5 rounded-xl text-sm font-medium transition ${
          active
            ? "bg-indigo-600 text-white shadow-xs"
            : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
        }">
          ${escapeHtml(item.label)}
        </a>
      `;
    })
    .join("");

  const mobileTabs = navItems
    .slice(0, 5)
    .map((item) => {
      const active = currentRoute === item.route;
      return `
        <a href="#/${item.route}" class="flex-1 text-center py-2.5 px-1 text-xs font-medium ${
          active ? "text-indigo-600 border-t-2 border-indigo-600 bg-indigo-50/50" : "text-slate-500"
        }">
          ${escapeHtml(item.label.split(" ")[0])}
        </a>
      `;
    })
    .join("");

  return `
    <div class="min-h-screen flex flex-col md:flex-row">
      <!-- Desktop Sidebar -->
      <aside class="no-print hidden md:flex md:w-64 md:flex-col bg-white border-r border-slate-200 shrink-0">
        <div class="p-5 border-b border-slate-200">
          <div class="flex items-center gap-2.5">
            <div class="w-9 h-9 rounded-xl bg-indigo-600 text-white flex items-center justify-center font-bold text-sm">HA</div>
            <div>
              <p class="text-sm font-bold text-slate-900 leading-tight">Habitoria AMS</p>
              <p class="text-xs text-slate-500">Staff Accommodation</p>
            </div>
          </div>
        </div>
        <nav class="p-3 space-y-1 flex-1 overflow-y-auto">${sidebarLinks}</nav>
        <div class="p-4 border-t border-slate-200 bg-slate-50/70">
          <p class="text-xs font-semibold text-slate-800 truncate">${escapeHtml(user.full_name)}</p>
          <p class="text-xs text-slate-500 capitalize">${escapeHtml(user.role)}</p>
          <button id="logout-btn" class="mt-3 w-full py-2 px-3 rounded-xl border border-slate-300 text-xs font-medium text-slate-700 hover:bg-white">
            Sign Out
          </button>
        </div>
      </aside>

      <!-- Main Column -->
      <div class="flex-1 flex flex-col min-w-0 pb-16 md:pb-0">
        <!-- Mobile Top Bar -->
        <header class="no-print md:hidden bg-white border-b border-slate-200 px-4 py-3 flex items-center justify-between sticky top-0 z-30">
          <div class="flex items-center gap-2">
            <div class="w-8 h-8 rounded-lg bg-indigo-600 text-white flex items-center justify-center font-bold text-xs">HA</div>
            <div>
              <p class="text-sm font-bold text-slate-900">Habitoria</p>
              <p class="text-[11px] text-slate-500 capitalize">${escapeHtml(user.full_name)} · ${escapeHtml(user.role)}</p>
            </div>
          </div>
          <button id="mobile-logout-btn" class="px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700">
            Sign Out
          </button>
        </header>

        <main id="page-content" class="flex-1 p-4 md:p-8 max-w-7xl w-full mx-auto">
          ${contentHtml}
        </main>
      </div>

      <!-- Mobile Bottom Nav -->
      <nav class="no-print md:hidden fixed bottom-0 inset-x-0 bg-white border-t border-slate-200 flex z-30">
        ${mobileTabs}
      </nav>
    </div>
  `;
}

export function bindShellEvents() {
  const handleLogout = () => {
    clearSession();
    window.location.hash = "#/login";
  };
  document.getElementById("logout-btn")?.addEventListener("click", handleLogout);
  document.getElementById("mobile-logout-btn")?.addEventListener("click", handleLogout);
}
