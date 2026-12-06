(function () {
  const { apiFetch, escapeHtml, showBanner, bindCommonShellEvents } = window.AppCommon;

  let progressChart = null;

  function switchTab(tabName) {
    document.querySelectorAll(".nav-item").forEach((btn) => btn.classList.toggle("active", btn.dataset.tab === tabName));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${tabName}`));
    const sb = document.getElementById("sidebar");
    if (sb) sb.classList.remove("open");
  }

  async function loadStudentPortal() {
    const data = await apiFetch("/api/student/dashboard");
    const p = data.profile;
    const a = data.latest_academic || {};

    document.getElementById("sKpiAtt").textContent = a.attendance_pct !== undefined ? `${a.attendance_pct}%` : "-";
    document.getElementById("sKpiGpa").textContent = a.current_sem_sgpa !== undefined ? `${a.current_sem_sgpa} / ${a.current_cgpa}` : "-";
    document.getElementById("sKpiPrevSgpa").textContent = `Previous SGPA: ${a.previous_sem_sgpa ?? "-"}`;
    document.getElementById("sKpiMarks").textContent = a.internal_marks_pct !== undefined ? `${a.internal_marks_pct}% / ${a.assignment_completion_pct}%` : "-";
    document.getElementById("sKpiStudyHours").textContent = `Study hrs/wk: ${a.study_hours_per_week ?? "-"} • LMS days: ${a.lms_login_days_per_month ?? "-"}`;
    document.getElementById("sKpiBacklogs").textContent = a.active_backlogs ?? "-";
    document.getElementById("sKpiCleared").textContent = `Backlogs cleared: ${a.backlogs_cleared ?? 0}`;

    // Performance outlook (SGPA estimator + explicit unavailable Pass/Fail notice)
    const outlook = data.performance_outlook || {};
    document.getElementById("sOutlookBox").innerHTML = `
      <div><strong>Prototype SGPA Estimate:</strong> ${outlook.sgpa_prediction_available ? outlook.estimated_sgpa : "Unavailable"}</div>
      <div style="font-size:0.82rem; color:var(--slate-700); margin-top:0.35rem;">${escapeHtml(outlook.pass_fail_notice || "")}</div>
      ${outlook.limitations ? `<div style="font-size:0.78rem; color:var(--slate-500); margin-top:0.25rem;">${escapeHtml(outlook.limitations)}</div>` : ""}
    `;

    document.getElementById("sSuggestionsList").innerHTML = (data.improvement_suggestions || [])
      .map((s) => `<li>${escapeHtml(s)}</li>`).join("");

    // Profile & Mentors
    document.getElementById("sProfileDetails").innerHTML = `
      <div><strong>Student ID:</strong> ${escapeHtml(p.student_id)}</div>
      <div><strong>Full Name:</strong> ${escapeHtml(p.full_name)}</div>
      <div><strong>Email:</strong> ${escapeHtml(p.email)}</div>
      <div><strong>Mobile:</strong> ${escapeHtml(p.mobile_number)}</div>
      <div><strong>Programme:</strong> ${escapeHtml(p.programme)} — ${escapeHtml(p.specialization)}</div>
      <div><strong>Branch:</strong> ${escapeHtml(p.branch)}</div>
      <div><strong>Admission Year:</strong> ${escapeHtml(p.admission_year)} &bull; <strong>Semester:</strong> ${escapeHtml(p.current_semester)}</div>
    `;

    document.getElementById("sMentorsList").innerHTML = (data.mentors || []).map((m) => `
      <div style="padding:0.75rem; border:1px solid var(--slate-200); border-radius:8px; background:var(--slate-50);">
        <div><strong>${escapeHtml(m.full_name)}</strong></div>
        <div style="font-size:0.84rem; color:var(--slate-500);">${escapeHtml(m.department)}</div>
        <div style="font-size:0.84rem;">${escapeHtml(m.email)}</div>
      </div>`).join("") || '<p style="color:var(--slate-500);">No mentor assigned yet.</p>';

    // Notices
    document.getElementById("sNoticesList").innerHTML = (data.notices || []).map((n) => `
      <div style="padding:0.85rem; border:1px solid var(--slate-200); border-radius:8px; background:${n.is_read ? "var(--white)" : "var(--blue-50)"};">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:0.5rem;">
          <strong>${escapeHtml(n.title)}</strong>
          <span class="badge badge-neutral">${escapeHtml(n.notice_type)}</span>
        </div>
        <p style="font-size:0.88rem; margin:0.4rem 0;">${escapeHtml(n.message)}</p>
        ${n.is_read ? '<span style="font-size:0.78rem; color:var(--slate-500);">Read</span>' : `<button class="btn btn-secondary btn-sm" data-read-notice="${n.id}">Mark as Read</button>`}
      </div>`).join("") || '<p style="color:var(--slate-500);">No academic notices at this time.</p>';

    // Chart
    if (typeof Chart !== "undefined") {
      const hist = data.academic_history || [];
      const ctx = document.getElementById("studentProgressChart").getContext("2d");
      if (progressChart) progressChart.destroy();
      progressChart = new Chart(ctx, {
        type: "line",
        data: {
          labels: hist.map((r, i) => `Term ${i + 1} (Sem ${r.semester})`),
          datasets: [
            { label: "Attendance (%)", data: hist.map((r) => r.attendance_pct), borderColor: "#2563eb", tension: 0.25 },
            { label: "Internal Marks (%)", data: hist.map((r) => r.internal_marks_pct), borderColor: "#10b981", tension: 0.25 },
            { label: "Assignment Completion (%)", data: hist.map((r) => r.assignment_completion_pct), borderColor: "#6366f1", tension: 0.25 },
          ],
        },
        options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, max: 100 } } },
      });
    }
  }

  document.addEventListener("DOMContentLoaded", async () => {
    bindCommonShellEvents();
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });
    document.body.addEventListener("click", async (e) => {
      if (e.target.dataset.readNotice) {
        await apiFetch(`/api/student/notices/${e.target.dataset.readNotice}/read`, { method: "POST" });
        await loadStudentPortal();
      }
    });
    try {
      await loadStudentPortal();
    } catch (err) {
      showBanner("studentAlert", err.message, "error");
    }
  });
})();
