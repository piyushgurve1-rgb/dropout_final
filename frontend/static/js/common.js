/* Shared frontend helpers: CSRF-aware fetch, escaping, alerts, confirmations, CSV export */
(function () {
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
