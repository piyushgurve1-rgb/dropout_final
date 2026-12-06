(function () {
  const { apiFetch, escapeHtml, showBanner, riskBadgeHtml, bindCommonShellEvents } = window.AppCommon;

  let riskChart = null;
  let trendChart = null;
  let selectedStudentId = null;

  function switchTab(tabName) {
    document.querySelectorAll(".nav-item").forEach((btn) => btn.classList.toggle("active", btn.dataset.tab === tabName));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${tabName}`));
    const sb = document.getElementById("sidebar");
    if (sb) sb.classList.remove("open");
  }

  async function loadOverview() {
    const data = await apiFetch("/api/teacher/dashboard");
    const s = data.summary;
    document.getElementById("tKpiTotal").textContent = s.assigned_students;
    document.getElementById("tKpiDept").textContent = data.teacher.department || "Faculty Mentor";
    document.getElementById("tKpiHigh").textContent = s.high_risk;
    document.getElementById("tKpiModLow").textContent = `Moderate: ${s.moderate_risk} • Low: ${s.low_risk}`;
    document.getElementById("tKpiAttSgpa").textContent = `${s.avg_attendance_pct}% / ${s.avg_sgpa}`;
    document.getElementById("tKpiInterventions").textContent = s.open_interventions;

    if (typeof Chart !== "undefined") {
      const ctx = document.getElementById("teacherRiskChart").getContext("2d");
      if (riskChart) riskChart.destroy();
      riskChart = new Chart(ctx, {
        type: "doughnut",
        data: {
          labels: ["Low Risk", "Moderate Risk", "High Risk"],
          datasets: [{
            data: [s.low_risk, s.moderate_risk, s.high_risk],
            backgroundColor: ["#10b981", "#f59e0b", "#ef4444"],
          }],
        },
        options: { responsive: true, maintainAspectRatio: false },
      });
    }
  }

  async function loadStudents() {
    const q = encodeURIComponent(document.getElementById("tSearchInput").value.trim());
    const risk = encodeURIComponent(document.getElementById("tRiskFilter").value);
    const data = await apiFetch(`/api/teacher/students?q=${q}&risk=${risk}`);
    const tbody = document.getElementById("teacherStudentsBody");

    tbody.innerHTML = (data.students || []).map((st) => {
      const a = st.academic || {};
      const p = st.latest_prediction;
      return `
        <tr>
          <td><strong>${escapeHtml(st.student_id)}</strong></td>
          <td>${escapeHtml(st.full_name)}</td>
          <td>${escapeHtml(st.programme)} (${escapeHtml(st.specialization)})</td>
          <td>${a.attendance_pct ?? "-"}%</td>
          <td>${a.current_sem_sgpa ?? "-"} / ${a.current_cgpa ?? "-"}</td>
          <td>${a.active_backlogs ?? "-"}</td>
          <td>${riskBadgeHtml(p ? p.risk_category : "")}</td>
          <td>${p ? p.dropout_probability_pct + "%" : "-"}</td>
          <td><button class="btn btn-primary btn-sm" data-open-student="${st.id}">Inspect &amp; Update</button></td>
        </tr>`;
    }).join("") || '<tr><td colspan="9">No assigned students match this filter.</td></tr>';
  }

  function renderStudentDetail(st) {
    selectedStudentId = st.id;
    document.getElementById("detailPlaceholder").classList.add("hidden");
    document.getElementById("detailContent").classList.remove("hidden");

    document.getElementById("detailName").textContent = `${st.full_name} (${st.student_id})`;
    document.getElementById("detailMeta").textContent = `${st.branch} • Semester ${st.current_semester} • ${st.email}`;

    const pred = st.latest_prediction;
    document.getElementById("detailRiskBadge").innerHTML = riskBadgeHtml(pred ? pred.risk_category : "");
    if (pred) {
      document.getElementById("detailPredSummary").innerHTML =
        `<strong>Dropout Risk:</strong> ${pred.dropout_probability_pct}% &nbsp;|&nbsp; <strong>Estimated SGPA:</strong> ${pred.predicted_sgpa ?? "-"} &nbsp;|&nbsp; <strong>Pass/Fail:</strong> Unavailable (no labels)`;
      document.getElementById("detailDisclaimer").textContent = pred.causation_disclaimer || "";
      document.getElementById("detailFactorsList").innerHTML = (pred.contributing_factors || []).map(
        (f) => `<li><strong>${escapeHtml(f.feature)}</strong> = ${f.value} (median ${f.baseline_median}): ${f.probability_delta > 0 ? "+" : ""}${(f.probability_delta * 100).toFixed(1)}%</li>`
      ).join("") || "<li>All numeric indicators are close to baseline medians.</li>";
      document.getElementById("detailSuggestionsList").innerHTML = (pred.suggested_interventions || []).map(
        (s) => `<li>${escapeHtml(s)}</li>`
      ).join("");
    } else {
      document.getElementById("detailPredSummary").textContent = "No prediction generated yet.";
      document.getElementById("detailFactorsList").innerHTML = "";
      document.getElementById("detailSuggestionsList").innerHTML = "";
    }

    // Populate academic update form
    const rec = st.academic || {};
    const form = document.getElementById("teacherAcademicForm");
    Object.entries(rec).forEach(([k, v]) => {
      const el = form.elements.namedItem(k);
      if (el && v !== null && v !== undefined) el.value = v;
    });

    // Render interventions
    const intList = document.getElementById("interventionsList");
    intList.innerHTML = (st.intervention_notes || []).map((n) => `
      <div style="border:1px solid var(--slate-200); border-radius:8px; padding:0.75rem; background:var(--slate-50);">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:0.5rem;">
          <strong style="font-size:0.86rem;">${escapeHtml(n.category)}</strong>
          <select class="btn-sm" data-note-status="${n.id}" style="padding:0.2rem 0.4rem; border:1px solid var(--slate-300); border-radius:5px;">
            <option value="Open" ${n.status === "Open" ? "selected" : ""}>Open</option>
            <option value="In Progress" ${n.status === "In Progress" ? "selected" : ""}>In Progress</option>
            <option value="Resolved" ${n.status === "Resolved" ? "selected" : ""}>Resolved</option>
          </select>
        </div>
        <p style="font-size:0.85rem; margin:0.35rem 0;">${escapeHtml(n.note)}</p>
        ${n.action_plan ? `<p style="font-size:0.8rem; color:var(--slate-500);">Action: ${escapeHtml(n.action_plan)}</p>` : ""}
      </div>`).join("") || '<p style="font-size:0.85rem; color:var(--slate-500);">No intervention notes recorded yet.</p>';

    // Render improvement trend chart
    if (typeof Chart !== "undefined") {
      const ctx = document.getElementById("studentTrendChart").getContext("2d");
      if (trendChart) trendChart.destroy();
      const hist = st.academic_history || [];
      const pHist = st.prediction_history || [];
      const labels = hist.map((r, i) => `Update ${i + 1} (Sem ${r.semester})`);
      trendChart = new Chart(ctx, {
        type: "line",
        data: {
          labels,
          datasets: [
            { label: "Attendance (%)", data: hist.map((r) => r.attendance_pct), borderColor: "#2563eb", tension: 0.25 },
            { label: "Dropout Prob (%)", data: pHist.map((p) => p.dropout_probability_pct), borderColor: "#ef4444", tension: 0.25 },
          ],
        },
        options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, max: 100 } } },
      });
    }
  }

  async function openStudent(studentId) {
    const data = await apiFetch(`/api/teacher/students/${studentId}`);
    renderStudentDetail(data.student);
    switchTab("detail");
  }

  function bindEvents() {
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });
    document.getElementById("tFilterBtn").addEventListener("click", loadStudents);

    document.body.addEventListener("click", async (e) => {
      if (e.target.dataset.openStudent) {
        await openStudent(e.target.dataset.openStudent);
      }
    });

    document.body.addEventListener("change", async (e) => {
      if (e.target.dataset.noteStatus) {
        await apiFetch(`/api/teacher/interventions/${e.target.dataset.noteStatus}`, {
          method: "PATCH",
          body: JSON.stringify({ status: e.target.value }),
        });
        showBanner("teacherAlert", "Intervention status updated.", "success");
        await loadOverview();
      }
    });

    document.getElementById("teacherAcademicForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!selectedStudentId) return;
      const payload = Object.fromEntries(new FormData(e.target).entries());
      try {
        const res = await apiFetch(`/api/teacher/students/${selectedStudentId}/academic`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        renderStudentDetail(res.student);
        showBanner("teacherAlert", "Academic metrics updated and dropout prediction recalculated.", "success");
        await Promise.all([loadStudents(), loadOverview()]);
      } catch (err) {
        showBanner("teacherAlert", err.message, "error");
      }
    });

    document.getElementById("interventionForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!selectedStudentId) return;
      const payload = Object.fromEntries(new FormData(e.target).entries());
      try {
        await apiFetch(`/api/teacher/students/${selectedStudentId}/interventions`, {
          method: "POST",
          body: JSON.stringify(payload),
        });
        e.target.reset();
        showBanner("teacherAlert", "Intervention note saved.", "success");
        await openStudent(selectedStudentId);
        await loadOverview();
      } catch (err) {
        showBanner("teacherAlert", err.message, "error");
      }
    });

    const noticeForm = document.getElementById("teacherStudentNoticeForm");
    if (noticeForm) {
      noticeForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!selectedStudentId) return;
        const payload = Object.fromEntries(new FormData(e.target).entries());
        try {
          await apiFetch(`/api/teacher/students/${selectedStudentId}/notices`, {
            method: "POST",
            body: JSON.stringify(payload),
          });
          e.target.reset();
          showBanner("teacherNoticeStatus", "Feedback sent to student's Notices & Feedback tab.", "success");
          showBanner("teacherAlert", "Feedback sent to student portal.", "success");
        } catch (err) {
          showBanner("teacherNoticeStatus", err.message, "error");
        }
      });
    }
  }

  document.addEventListener("DOMContentLoaded", async () => {
    bindCommonShellEvents();
    bindEvents();
    try {
      await Promise.all([loadOverview(), loadStudents()]);
    } catch (err) {
      showBanner("teacherAlert", err.message, "error");
    }
  });
})();
