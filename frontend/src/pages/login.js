import { apiRequest, setSession } from "../api.js";
import { escapeHtml, showToast } from "../state.js";

function isStrongPassword(pwd) {
  return pwd.length >= 8 && /[A-Z]/.test(pwd) && /[a-z]/.test(pwd) && /[0-9]/.test(pwd);
}

export function renderLoginPage(root, redirectHash = null) {
  let mode = "login"; // "login" | "signup" | "forgot"
  let prefillEmail = "";
  let forgotEmail = "";
  let resetStepSent = false;
  let simulatedToken = "";
  let resetInfoMsg = "";

  function draw() {
    root.innerHTML = `
      <div class="min-h-screen bg-gradient-to-br from-slate-900 via-indigo-950 to-slate-900 flex items-center justify-center p-4">
        <div class="w-full max-w-md bg-white rounded-3xl shadow-2xl p-6 sm:p-8">
          <div class="flex items-center gap-3 mb-6">
            <div class="w-11 h-11 rounded-2xl bg-indigo-600 text-white flex items-center justify-center font-bold text-lg">HA</div>
            <div>
              <h1 class="text-xl font-bold text-slate-900">Habitoria AMS</h1>
              <p class="text-xs text-slate-500">Company Staff Accommodation System</p>
            </div>
          </div>

          ${mode === "forgot" ? `
            <div class="mb-4 flex items-center justify-between">
              <h2 class="text-base font-bold text-slate-900">Reset Password</h2>
              <button id="back-to-login" type="button" class="text-xs font-semibold text-indigo-600 hover:text-indigo-800">&larr; Back to Sign In</button>
            </div>
            <p class="text-xs text-slate-500 mb-4">Works for Admin, Manager, and Resident accounts. Enter your account email to receive a 15-minute reset code.</p>

            <div id="forgot-error" class="hidden mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium"></div>

            <form id="forgot-email-form" class="space-y-3">
              <div>
                <label class="block text-xs font-semibold text-slate-700 mb-1">Account Email Address</label>
                <input id="forgot-email" name="email" type="email" required value="${escapeHtml(forgotEmail)}" placeholder="you@company.com" class="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
              </div>
              <button id="forgot-send-btn" type="submit" class="w-full py-2.5 rounded-xl bg-indigo-600 text-white font-semibold text-sm hover:bg-indigo-700 transition">
                ${resetStepSent ? "Resend Reset Code" : "Send Reset Code"}
              </button>
            </form>

            ${resetStepSent ? `
              <div class="mt-5 pt-5 border-t border-slate-200 space-y-4">
                <div class="p-3 rounded-xl bg-indigo-50 border border-indigo-200 text-indigo-900 text-xs space-y-2">
                  <p class="font-medium">${escapeHtml(resetInfoMsg)}</p>
                  ${simulatedToken ? `
                    <div class="bg-white border border-indigo-200 rounded-lg p-2.5 space-y-1.5">
                      <div class="flex items-center justify-between gap-2">
                        <span class="text-[11px] font-semibold uppercase tracking-wider text-indigo-600">Simulated Email Reset Code</span>
                        <button id="fill-reset-token" type="button" class="px-2.5 py-1 rounded-md bg-indigo-600 text-white text-[11px] font-semibold hover:bg-indigo-700">Use This Code</button>
                      </div>
                      <p class="font-mono text-[11px] text-slate-700 break-all select-all">${escapeHtml(simulatedToken)}</p>
                    </div>
                  ` : ""}
                </div>

                <form id="reset-password-form" class="space-y-3">
                  <div>
                    <label class="block text-xs font-semibold text-slate-700 mb-1">Reset Code</label>
                    <input id="reset-token-input" name="token" required placeholder="Paste reset code here" class="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-indigo-500" />
                  </div>
                  <div>
                    <label class="block text-xs font-semibold text-slate-700 mb-1">New Password</label>
                    <input name="new_password" type="password" required minlength="8" placeholder="••••••••" class="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
                    <p class="text-[11px] text-slate-500 mt-1">Use 8+ characters with uppercase, lowercase, and a number.</p>
                  </div>
                  <div>
                    <label class="block text-xs font-semibold text-slate-700 mb-1">Confirm New Password</label>
                    <input name="confirm_password" type="password" required minlength="8" placeholder="••••••••" class="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
                  </div>
                  <button id="reset-submit-btn" type="submit" class="w-full py-2.5 rounded-xl bg-emerald-600 text-white font-semibold text-sm hover:bg-emerald-700 transition">
                    Save New Password
                  </button>
                </form>
              </div>
            ` : ""}
          ` : `
            <div class="grid grid-cols-2 bg-slate-100 p-1 rounded-xl mb-5">
              <button id="tab-login" class="py-2 rounded-lg text-sm font-semibold transition ${mode === "login" ? "bg-white text-slate-900 shadow-xs" : "text-slate-500"}">Sign In</button>
              <button id="tab-signup" class="py-2 rounded-lg text-sm font-semibold transition ${mode === "signup" ? "bg-white text-slate-900 shadow-xs" : "text-slate-500"}">Sign Up</button>
            </div>

            <div id="auth-error" class="hidden mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-medium"></div>

            <form id="auth-form" class="space-y-4">
              ${mode === "signup" ? `
                <div>
                  <label class="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
                  <input name="full_name" required minlength="2" placeholder="e.g. Tariq Al Harbi" class="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
                </div>
                <p class="text-xs text-slate-500">Employee accounts are linked by an administrator after identity verification.</p>
              ` : ""}
              <div>
                <label class="block text-xs font-semibold text-slate-700 mb-1">Email Address</label>
                <input id="auth-email" name="email" type="email" required value="${escapeHtml(prefillEmail)}" placeholder="you@company.com" class="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
              </div>
              <div>
                <div class="flex items-center justify-between mb-1">
                  <label class="block text-xs font-semibold text-slate-700">Password</label>
                  ${mode === "login" ? `<button id="forgot-link-btn" type="button" class="text-xs font-semibold text-indigo-600 hover:text-indigo-800">Forgot password?</button>` : ""}
                </div>
                <input id="auth-password" name="password" type="password" required minlength="${mode === "signup" ? 8 : 1}" placeholder="••••••••" class="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500" />
                ${mode === "signup" ? `<p class="text-[11px] text-slate-500 mt-1">Use a strong password: 8+ characters with uppercase, lowercase, and a number.</p>` : ""}
              </div>
              <button id="auth-submit-btn" type="submit" class="w-full py-2.5 rounded-xl bg-indigo-600 text-white font-semibold text-sm hover:bg-indigo-700 transition">
                ${mode === "login" ? "Sign In" : "Create Resident Account"}
              </button>
            </form>

            ${mode === "login" ? `
              <div class="mt-6 pt-5 border-t border-slate-200">
                <p class="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2.5">Quick Demo Accounts</p>
                <div class="grid grid-cols-3 gap-2">
                  <button type="button" data-email="admin@accom.com" class="demo-btn px-2.5 py-2 rounded-xl border border-slate-200 hover:border-indigo-400 hover:bg-indigo-50/50 text-xs font-medium text-slate-700">Admin email</button>
                  <button type="button" data-email="manager@accom.com" class="demo-btn px-2.5 py-2 rounded-xl border border-slate-200 hover:border-indigo-400 hover:bg-indigo-50/50 text-xs font-medium text-slate-700">Manager email</button>
                  <button type="button" data-email="omar.hassan@company.com" class="demo-btn px-2.5 py-2 rounded-xl border border-slate-200 hover:border-indigo-400 hover:bg-indigo-50/50 text-xs font-medium text-slate-700">Resident email</button>
                </div>
              </div>
            ` : ""}
          `}
        </div>
      </div>
    `;

    if (mode === "forgot") {
      document.getElementById("back-to-login")?.addEventListener("click", () => {
        mode = "login";
        resetStepSent = false;
        simulatedToken = "";
        resetInfoMsg = "";
        draw();
      });

      document.getElementById("forgot-email-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const errBox = document.getElementById("forgot-error");
        const btn = document.getElementById("forgot-send-btn");
        errBox.classList.add("hidden");
        forgotEmail = String(new FormData(e.target).get("email") || "").trim();
        btn.disabled = true;
        btn.textContent = "Checking email...";
        try {
          const data = await apiRequest("/auth/forgot-password", {
            method: "POST",
            body: { email: forgotEmail },
          });
          resetStepSent = true;
          simulatedToken = data.reset_token || "";
          resetInfoMsg = data.message || "If an active account exists, a reset code was sent.";
          showToast(simulatedToken ? "Reset code ready (simulated email)" : "Reset instructions sent", "info");
          draw();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
          btn.disabled = false;
          btn.textContent = resetStepSent ? "Resend Reset Code" : "Send Reset Code";
        }
      });

      document.getElementById("fill-reset-token")?.addEventListener("click", () => {
        const input = document.getElementById("reset-token-input");
        if (input && simulatedToken) {
          input.value = simulatedToken;
        }
      });

      document.getElementById("reset-password-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const errBox = document.getElementById("forgot-error");
        const btn = document.getElementById("reset-submit-btn");
        errBox.classList.add("hidden");
        const fd = new FormData(e.target);
        const token = String(fd.get("token") || "").trim();
        const newPassword = String(fd.get("new_password") || "");
        const confirmPassword = String(fd.get("confirm_password") || "");

        if (!isStrongPassword(newPassword)) {
          errBox.textContent = "Please use a strong password (8+ chars with uppercase, lowercase, and a number).";
          errBox.classList.remove("hidden");
          return;
        }
        if (newPassword !== confirmPassword) {
          errBox.textContent = "Passwords do not match.";
          errBox.classList.remove("hidden");
          return;
        }

        btn.disabled = true;
        btn.textContent = "Saving...";
        try {
          await apiRequest("/auth/reset-password", {
            method: "POST",
            body: { token, new_password: newPassword },
          });
          showToast("Password updated! Sign in with your new password.", "success");
          prefillEmail = forgotEmail;
          mode = "login";
          resetStepSent = false;
          simulatedToken = "";
          resetInfoMsg = "";
          draw();
        } catch (err) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
          btn.disabled = false;
          btn.textContent = "Save New Password";
        }
      });
      return;
    }

    document.getElementById("tab-login")?.addEventListener("click", () => { mode = "login"; draw(); });
    document.getElementById("tab-signup")?.addEventListener("click", () => { mode = "signup"; draw(); });
    document.getElementById("forgot-link-btn")?.addEventListener("click", () => {
      forgotEmail = String(document.getElementById("auth-email")?.value || "").trim();
      mode = "forgot";
      resetStepSent = false;
      simulatedToken = "";
      resetInfoMsg = "";
      draw();
    });

    document.querySelectorAll(".demo-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.getElementById("auth-email").value = btn.dataset.email;
        document.getElementById("auth-password").focus();
      });
    });

    document.getElementById("auth-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const errBox = document.getElementById("auth-error");
      const btn = document.getElementById("auth-submit-btn");
      errBox.classList.add("hidden");
      btn.disabled = true;
      btn.textContent = mode === "login" ? "Signing in..." : "Creating account...";

      const fd = new FormData(e.target);
      const body = Object.fromEntries(fd.entries());
      if (mode === "signup" && !isStrongPassword(String(body.password || ""))) {
        errBox.textContent = "Please use a strong password (8+ chars with uppercase, lowercase, and a number).";
        errBox.classList.remove("hidden");
        btn.disabled = false;
        btn.textContent = "Create Resident Account";
        return;
      }
      try {
        const endpoint = mode === "login" ? "/auth/login" : "/auth/signup";
        const data = await apiRequest(endpoint, { method: "POST", body });
        setSession(data.access_token, data.user);
        showToast(`Welcome, ${data.user.full_name}`, "success");
        if (redirectHash && !redirectHash.startsWith("#/login")) {
          if (window.location.hash === redirectHash) {
            window.dispatchEvent(new Event("hashchange"));
          } else {
            window.location.hash = redirectHash;
          }
        } else {
          window.location.hash = data.user.role === "resident" ? "#/resident" : "#/dashboard";
        }
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
        btn.disabled = false;
        btn.textContent = mode === "login" ? "Sign In" : "Create Resident Account";
      }
    });
  }

  draw();
}
