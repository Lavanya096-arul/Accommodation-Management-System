import { getStoredUser, getToken } from "./api.js";
import { bindShellEvents, renderShell } from "./components/layout.js";
import { closeModal } from "./components/ui.js";
import { renderAllocationsPage } from "./pages/allocations.js";
import { renderBillingPage } from "./pages/billing.js";
import { renderDashboardPage } from "./pages/dashboard.js";
import { renderForecastPage } from "./pages/forecast.js";
import { renderLoginPage } from "./pages/login.js?v=2";
import { renderMaintenancePage } from "./pages/maintenance.js";
import { renderPropertiesPage } from "./pages/properties.js";
import { renderResidentPortalPage } from "./pages/resident_portal.js";
import { renderResidentsPage } from "./pages/residents.js";
import { renderSearchPage } from "./pages/search.js";
import { renderUsersPage } from "./pages/users.js?v=2";

const appRoot = document.getElementById("app");
let pendingRedirectHash = null;

function routeApp() {
  closeModal();
  const hash = window.location.hash || "#/dashboard";
  const token = getToken();
  const user = getStoredUser();

  if (!token || !user) {
    if (!hash.startsWith("#/login")) {
      pendingRedirectHash = hash;
    }
    renderLoginPage(appRoot, pendingRedirectHash);
    return;
  }

  // QR Maintenance Deep Link: #/qr/<token>
  if (hash.startsWith("#/qr/")) {
    const qrToken = hash.slice(5).trim();
    appRoot.innerHTML = renderShell(user, "resident-maintenance", `<div id="view-slot"></div>`);
    bindShellEvents();
    renderResidentPortalPage(document.getElementById("view-slot"), "qr", qrToken);
    return;
  }

  const route = hash.replace(/^#\/?/, "").split("?")[0] || (user.role === "resident" ? "resident" : "dashboard");

  if (route === "login") {
    window.location.hash = user.role === "resident" ? "#/resident" : "#/dashboard";
    return;
  }

  // Role guard: residents stay in resident portal routes
  if (user.role === "resident" && !route.startsWith("resident")) {
    window.location.hash = "#/resident";
    return;
  }

  // Role guard: only admin can open users page
  if (route === "users" && user.role !== "admin") {
    window.location.hash = "#/dashboard";
    return;
  }

  appRoot.innerHTML = renderShell(user, route, `<div id="view-slot"></div>`);
  bindShellEvents();
  const slot = document.getElementById("view-slot");

  switch (route) {
    case "dashboard":
      renderDashboardPage(slot);
      break;
    case "properties":
      renderPropertiesPage(slot);
      break;
    case "search":
      renderSearchPage(slot);
      break;
    case "residents":
      renderResidentsPage(slot);
      break;
    case "allocations":
      renderAllocationsPage(slot);
      break;
    case "maintenance":
      renderMaintenancePage(slot);
      break;
    case "billing":
      renderBillingPage(slot);
      break;
    case "forecast":
      renderForecastPage(slot);
      break;
    case "users":
      renderUsersPage(slot);
      break;
    case "resident":
      renderResidentPortalPage(slot, "room");
      break;
    case "resident-maintenance":
      renderResidentPortalPage(slot, "maintenance");
      break;
    case "resident-statements":
      renderResidentPortalPage(slot, "statements");
      break;
    default:
      window.location.hash = user.role === "resident" ? "#/resident" : "#/dashboard";
  }
}

window.addEventListener("hashchange", routeApp);
window.addEventListener("ams:unauthorized", () => {
  window.location.hash = "#/login";
});

routeApp();
