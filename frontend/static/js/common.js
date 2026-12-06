/* Shared frontend helpers: theme switching, CSRF-aware fetch, escaping, alerts, badges */
(function () {
  function syncChartTheme(theme) {
    if (typeof Chart === "undefined") return;
    const isDark = theme === "dark";
    Chart.defaults.color = isDark ? "#cbd5e1" : "#334155";
    Chart.defaults.borderColor = isDark ? "rgba(148, 163, 184, 0.16)" : "rgba(15, 23, 42, 0.08)";
    Object.values(Chart.instances || {}).forEach((inst) => {
      if (inst && typeof inst.update === "function") inst.update();
    });
  }

  function applyTheme(theme) {
    const normalized = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", normalized);
    try {
      localStorage.setItem("theme", normalized);
    } catch (_) {
      // ignore storage failure
    }
    const btn = document.getElementById("themeToggleBtn");
    if (btn) {
      btn.innerHTML = normalized === "dark" ? "&#9728; Light Mode" : "&#9790; Dark Mode";
      btn.setAttribute("aria-pressed", String(normalized === "dark"));
    }
    syncChartTheme(normalized);
  }

  function initThemeToggle() {
    let saved = "light";
    try {
      saved = localStorage.getItem("theme") || "light";
    } catch (_) {
      saved = "light";
    }
    applyTheme(saved);
    const btn = document.getElementById("themeToggleBtn");
    if (btn && !btn.dataset.boundTheme) {
      btn.dataset.boundTheme = "true";
      btn.addEventListener("click", () => {
        const current = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
        applyTheme(current === "dark" ? "light" : "dark");
      });
    }
  }

  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  function setCsrfToken(token) {
    const meta = document.querySelector('meta[name="csrf-token"]');
    if (meta && token) meta.setAttribute("content", token);
  }

  async function apiFetch(url, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = Object.assign({}, options.headers || {});
    if (method !== "GET" && method !== "HEAD") {
      headers["X-CSRF-Token"] = getCsrfToken();
      if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
      }
    }
    const resp = await fetch(url, Object.assign({}, options, { headers, credentials: "same-origin" }));
    const contentType = resp.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await resp.json() : await resp.text();
    if (!resp.ok) {
      const msg = (data && data.error) ? data.error : `Request failed (${resp.status})`;
      const err = new Error(msg);
      err.status = resp.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  function escapeHtml(val) {
    if (val === null || val === undefined) return "";
    return String(val)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function showBanner(containerId, message, type = "info") {
    const el = document.getElementById(containerId);
    if (!el) return;
    el.className = `alert alert-${type}`;
    el.textContent = message;
    el.classList.remove("hidden");
    setTimeout(() => {
      if (type === "success") el.classList.add("hidden");
    }, 4500);
  }

  function riskBadgeHtml(category) {
    if (category === "High Risk") return '<span class="badge badge-high">High Risk</span>';
    if (category === "Moderate Risk") return '<span class="badge badge-moderate">Moderate Risk</span>';
    if (category === "Low Risk") return '<span class="badge badge-low">Low Risk</span>';
    return '<span class="badge badge-neutral">Not Computed</span>';
  }

  async function logoutUser() {
    try {
      const res = await apiFetch("/api/auth/logout", { method: "POST" });
      window.location.href = res.redirect_url || "/login";
    } catch (_) {
      window.location.href = "/login";
    }
  }

  function bindCommonShellEvents() {
    initThemeToggle();

    const logoutBtn = document.getElementById("logoutBtn");
    if (logoutBtn) logoutBtn.addEventListener("click", logoutUser);

    const menuBtn = document.getElementById("mobileMenuBtn");
    const sidebar = document.getElementById("sidebar");
    if (menuBtn && sidebar) {
      menuBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
    }

    const pwdForm = document.getElementById("changePasswordForm");
    if (pwdForm) {
      pwdForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const alertEl = document.getElementById("passwordAlert");
        try {
          const res = await apiFetch("/api/auth/change-password", {
            method: "POST",
            body: JSON.stringify({
              current_password: document.getElementById("currentPassword").value,
              new_password: document.getElementById("newPassword").value,
            }),
          });
          if (alertEl) {
            alertEl.className = "alert alert-success";
            alertEl.textContent = res.message;
            alertEl.classList.remove("hidden");
          }
          pwdForm.reset();
        } catch (err) {
          if (alertEl) {
            alertEl.className = "alert alert-error";
            alertEl.textContent = err.message;
            alertEl.classList.remove("hidden");
          }
        }
      });
    }
  }

  window.AppCommon = {
    applyTheme,
    initThemeToggle,
    getCsrfToken,
    setCsrfToken,
    apiFetch,
    escapeHtml,
    showBanner,
    riskBadgeHtml,
    logoutUser,
    bindCommonShellEvents,
  };
})();
