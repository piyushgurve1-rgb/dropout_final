(function () {
  if (window.AppCommon && typeof window.AppCommon.initThemeToggle === "function") {
    window.AppCommon.initThemeToggle();
  }
  const form = document.getElementById("loginForm");
  const errorBox = document.getElementById("loginError");
  const btn = document.getElementById("loginBtn");
  const csrfMeta = document.querySelector('meta[name="csrf-token"]');

  if (!form) return;

  async function resolveFreshCsrfToken() {
    try {
      const csrfResp = await fetch("/api/auth/csrf", {
        method: "GET",
        cache: "no-store",
        credentials: "same-origin",
      });
      if (csrfResp.ok) {
        const csrfData = await csrfResp.json();
        if (csrfData && csrfData.csrf_token) {
          if (csrfMeta) csrfMeta.setAttribute("content", csrfData.csrf_token);
          const hiddenInput = form.querySelector('input[name="csrf_token"]');
          if (hiddenInput) hiddenInput.value = csrfData.csrf_token;
          return csrfData.csrf_token;
        }
      }
    } catch (_) {
      // Fall back to server-rendered meta token if fetch fails transiently.
    }
    return csrfMeta ? csrfMeta.getAttribute("content") : "";
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errorBox.classList.add("hidden");
    btn.disabled = true;
    btn.textContent = "Signing in...";

    try {
      const csrfToken = await resolveFreshCsrfToken();
      const resp = await fetch("/api/auth/login", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrfToken,
        },
        body: JSON.stringify({
          username: document.getElementById("username").value.trim(),
          password: document.getElementById("password").value,
          csrf_token: csrfToken,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || "Sign in failed.");
      }
      window.location.href = data.redirect_url || "/";
    } catch (err) {
      errorBox.textContent = err.message;
      errorBox.classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = "Sign In";
    }
  });
})();
