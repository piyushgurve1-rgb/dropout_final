(function () {
  const { apiFetch, escapeHtml, showBanner, riskBadgeHtml, bindCommonShellEvents } = window.AppCommon;

  let riskChartInstance = null;
  let progChartInstance = null;
  let allProgrammes = [];
  let allTeachers = [];
  let allStudents = [];

  function switchTab(tabName) {
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("hidden", panel.id !== `tab-${tabName}`);
    });
    const sidebar = document.getElementById("sidebar");
    if (sidebar) sidebar.classList.remove("open");
  }

  function populateProgrammeSelectors(programmes) {
    allProgrammes = programmes;
    const grouped = {};
    programmes.forEach((p) => {
      if (!grouped[p.programme_name]) grouped[p.programme_name] = [];
      if (!grouped[p.programme_name].includes(p.specialization)) {
        grouped[p.programme_name].push(p.specialization);
      }
    });

    const filterSel = document.getElementById("studentProgFilter");
    if (filterSel) {
      filterSel.innerHTML = '<option value="">All Programmes</option>' +
        Object.keys(grouped).sort().map((pr) => `<option value="${escapeHtml(pr)}">${escapeHtml(pr)}</option>`).join("");
    }

    [["stModalProg", "stModalSpec"], ["mlProg", "mlSpec"]].forEach(([pId, sId]) => {
      const pEl = document.getElementById(pId);
      const sEl = document.getElementById(sId);
      if (!pEl || !sEl) return;
      const progNames = Object.keys(grouped).sort();
      pEl.innerHTML = progNames.map((pr) => `<option value="${escapeHtml(pr)}">${escapeHtml(pr)}</option>`).join("");
      const updateSpecs = () => {
        const specs = grouped[pEl.value] || [];
        sEl.innerHTML = specs.map((sp) => `<option value="${escapeHtml(sp)}">${escapeHtml(sp)}</option>`).join("");
      };
      pEl.onchange = updateSpecs;
      updateSpecs();
    });
  }

  async function loadDashboardOverview() {
    const data = await apiFetch("/api/admin/dashboard");
    const s = data.summary;
    document.getElementById("kpiStudents").textContent = s.total_students;
    document.getElementById("kpiProgrammes").textContent = `${s.total_programmes} active specializations`;
    document.getElementById("kpiHighRisk").textContent = s.high_risk_count;
    document.getElementById("kpiModLowRisk").textContent = `${s.moderate_risk_count} / ${s.low_risk_count}`;
    document.getElementById("kpiModLowSub").textContent = `${s.total_teachers} teachers • ${s.active_users} active users`;
    document.getElementById("kpiAttCgpa").textContent = `${s.avg_attendance_pct}% / ${s.avg_cgpa}`;
    document.getElementById("kpiBacklogs").textContent = `${s.total_active_backlogs} total active backlogs`;

    document.getElementById("perfNotice").textContent = data.performance_analytics.pass_fail_notice;
    document.getElementById("perfBacklogCount").textContent = data.performance_analytics.students_with_backlogs;
    document.getElementById("perfLowAttCount").textContent = data.performance_analytics.students_below_75_attendance;
    const ms = data.model_summary;
    if (ms && ms.selected_model) {
      const auc = ms.test_metrics ? ms.test_metrics.roc_auc : "-";
      const rec = ms.test_metrics ? ms.test_metrics.recall : "-";
      document.getElementById("modelSummaryText").textContent = `${ms.selected_model} (Test ROC-AUC: ${auc}, Recall: ${rec})`;
    }

    if (typeof Chart !== "undefined") {
      const rCtx = document.getElementById("riskChart").getContext("2d");
      if (riskChartInstance) riskChartInstance.destroy();
      riskChartInstance = new Chart(rCtx, {
        type: "doughnut",
        data: {
          labels: ["Low Risk", "Moderate Risk", "High Risk"],
          datasets: [{
            data: [s.low_risk_count, s.moderate_risk_count, s.high_risk_count],
            backgroundColor: ["#10b981", "#f59e0b", "#ef4444"],
          }],
        },
        options: { responsive: true, maintainAspectRatio: false },
      });

      const pCtx = document.getElementById("programmeChart").getContext("2d");
      if (progChartInstance) progChartInstance.destroy();
      const pa = data.programme_analytics || [];
      progChartInstance = new Chart(pCtx, {
        type: "bar",
        data: {
          labels: pa.map((x) => x.programme),
          datasets: [
            { label: "High Risk", data: pa.map((x) => x.high_risk), backgroundColor: "#ef4444" },
            { label: "Moderate Risk", data: pa.map((x) => x.moderate_risk), backgroundColor: "#f59e0b" },
            { label: "Low Risk", data: pa.map((x) => x.low_risk), backgroundColor: "#10b981" },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { x: { stacked: true }, y: { stacked: true, beginAtZero: true } },
        },
      });
    }
  }

  async function loadStudents() {
    const q = encodeURIComponent(document.getElementById("studentSearchInput").value.trim());
    const prog = encodeURIComponent(document.getElementById("studentProgFilter").value);
    const risk = encodeURIComponent(document.getElementById("studentRiskFilter").value);
    const data = await apiFetch(`/api/admin/students?q=${q}&programme=${prog}&risk=${risk}`);
    allStudents = data.students || [];

    const tbody = document.getElementById("studentsTableBody");
    if (!allStudents.length) {
      tbody.innerHTML = '<tr><td colspan="10">No matching students found.</td></tr>';
    } else {
      tbody.innerHTML = allStudents.map((st) => {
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
            <td>${escapeHtml((st.assigned_teachers || []).join(", ") || "Unassigned")}</td>
            <td>
              <button class="btn btn-secondary btn-sm" data-edit-student="${st.id}">Edit</button>
              <button class="btn btn-danger btn-sm" data-del-student="${st.id}" data-name="${escapeHtml(st.full_name)}">Delete</button>
            </td>
          </tr>`;
      }).join("");
    }

    const assignSel = document.getElementById("assignStudentSelect");
    if (assignSel) {
      assignSel.innerHTML = allStudents.map(
        (st) => `<option value="${st.id}">${escapeHtml(st.student_id)} — ${escapeHtml(st.full_name)} (${escapeHtml(st.programme)})</option>`
      ).join("");
    }

    const noticeSel = document.getElementById("noticeStudentSelect");
    if (noticeSel) {
      noticeSel.innerHTML = '<option value="">All Students (College-wide)</option>' +
        allStudents.map(
          (st) => `<option value="${st.id}">${escapeHtml(st.student_id)} — ${escapeHtml(st.full_name)}</option>`
        ).join("");
    }
  }

  async function loadTeachers() {
    const data = await apiFetch("/api/admin/teachers");
    allTeachers = data.teachers || [];
    const tbody = document.getElementById("teachersTableBody");
    tbody.innerHTML = allTeachers.length
      ? allTeachers.map((t) => `
        <tr>
          <td><strong>${escapeHtml(t.employee_id)}</strong></td>
          <td>${escapeHtml(t.full_name)}</td>
          <td>${escapeHtml(t.email)} (${escapeHtml(t.username)})</td>
          <td>${escapeHtml(t.department)}</td>
          <td>${escapeHtml(t.designation)}</td>
          <td>${t.assigned_student_count}</td>
          <td>
            <button class="btn btn-secondary btn-sm" data-toggle-scope="${t.id}" data-current="${t.can_view_all_students}">
              ${t.can_view_all_students ? "All Students" : "Assigned Only"}
            </button>
          </td>
          <td>${t.is_active ? '<span class="badge badge-low">Active</span>' : '<span class="badge badge-high">Inactive</span>'}</td>
          <td><button class="btn btn-danger btn-sm" data-del-teacher="${t.id}">Delete</button></td>
        </tr>`).join("")
      : '<tr><td colspan="9">No teachers found.</td></tr>';

    const teacherOpts = allTeachers.map(
      (t) => `<option value="${t.id}">${escapeHtml(t.full_name)} (${escapeHtml(t.employee_id)})</option>`
    ).join("");
    const assignSel = document.getElementById("assignTeacherSelect");
    if (assignSel) assignSel.innerHTML = teacherOpts;
    const modalTeacherSel = document.getElementById("stModalTeacher");
    if (modalTeacherSel) modalTeacherSel.innerHTML = '<option value="">-- None --</option>' + teacherOpts;
  }

  async function loadProgrammes() {
    const data = await apiFetch("/api/admin/programmes");
    populateProgrammeSelectors(data.programmes || []);
    const tbody = document.getElementById("programmesTableBody");
    tbody.innerHTML = (data.programmes || []).map((p) => `
      <tr>
        <td><strong>${escapeHtml(p.programme_name)}</strong></td>
        <td>${escapeHtml(p.specialization)}</td>
        <td>${escapeHtml(p.branch_code)}</td>
        <td>${p.duration_years} yrs</td>
        <td>${p.is_active ? '<span class="badge badge-low">Active</span>' : '<span class="badge badge-neutral">Inactive</span>'}</td>
        <td><button class="btn btn-danger btn-sm" data-del-prog="${p.id}">Delete</button></td>
      </tr>`).join("");
  }

  async function loadAssignments() {
    const data = await apiFetch("/api/admin/assignments");
    const tbody = document.getElementById("assignmentsTableBody");
    tbody.innerHTML = (data.assignments || []).map((a) => `
      <tr>
        <td>${escapeHtml(a.teacher_name)}</td>
        <td>${escapeHtml(a.employee_id)}</td>
        <td>${escapeHtml(a.student_id)}</td>
        <td>${escapeHtml(a.student_name)}</td>
        <td>${escapeHtml(a.programme)}</td>
        <td><button class="btn btn-danger btn-sm" data-del-assign="${a.id}">Unassign</button></td>
      </tr>`).join("") || '<tr><td colspan="6">No mentor assignments yet.</td></tr>';
  }

  async function loadUsers() {
    const q = encodeURIComponent((document.getElementById("userSearchInput")?.value || "").trim());
    const role = encodeURIComponent(document.getElementById("userRoleFilter")?.value || "");
    const data = await apiFetch(`/api/admin/users?q=${q}&role=${role}`);
    const tbody = document.getElementById("usersTableBody");
    const users = data.users || [];
    tbody.innerHTML = users.length
      ? users.map((u) => `
        <tr>
          <td><code>${escapeHtml(u.username)}</code></td>
          <td>${escapeHtml(u.full_name)}</td>
          <td>${escapeHtml(u.role)}</td>
          <td>${u.is_active ? '<span class="badge badge-low">Active</span>' : '<span class="badge badge-high">Disabled</span>'}</td>
          <td>
            <button class="btn btn-secondary btn-sm" data-toggle-user="${u.id}" data-next="${!u.is_active}">
              ${u.is_active ? "Disable" : "Enable"}
            </button>
          </td>
        </tr>`).join("")
      : '<tr><td colspan="5">No matching user accounts found.</td></tr>';
  }

  function openStudentModal(studentObj = null) {
    const form = document.getElementById("studentForm");
    const errEl = document.getElementById("studentModalError");
    errEl.classList.add("hidden");
    form.reset();

    if (studentObj) {
      document.getElementById("studentModalTitle").textContent = `Edit Student: ${studentObj.student_id}`;
      document.getElementById("editStudentDbId").value = studentObj.id;
      const merged = Object.assign({}, studentObj, studentObj.academic || {});
      Object.entries(merged).forEach(([k, v]) => {
        const input = form.elements.namedItem(k);
        if (input && v !== null && v !== undefined) {
          input.value = v;
          if (k === "programme") input.dispatchEvent(new Event("change"));
        }
      });
      if (merged.specialization && form.elements.namedItem("specialization")) {
        form.elements.namedItem("specialization").value = merged.specialization;
      }
    } else {
      document.getElementById("studentModalTitle").textContent = "Register New Student";
      document.getElementById("editStudentDbId").value = "";
    }
    document.getElementById("studentModal").classList.remove("hidden");
  }

  function bindEvents() {
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    document.getElementById("refreshStudentsBtn").addEventListener("click", loadStudents);
    document.getElementById("refreshUsersBtn")?.addEventListener("click", loadUsers);
    document.getElementById("userRoleFilter")?.addEventListener("change", loadUsers);
    document.getElementById("openAddStudentBtn").addEventListener("click", () => openStudentModal(null));
    document.getElementById("closeStudentModalBtn").addEventListener("click", () => document.getElementById("studentModal").classList.add("hidden"));
    document.getElementById("cancelStudentModalBtn").addEventListener("click", () => document.getElementById("studentModal").classList.add("hidden"));

    document.getElementById("openAddTeacherBtn").addEventListener("click", () => {
      document.getElementById("teacherModalError").classList.add("hidden");
      document.getElementById("teacherModal").classList.remove("hidden");
    });
    document.getElementById("closeTeacherModalBtn").addEventListener("click", () => {
      document.getElementById("teacherModal").classList.add("hidden");
    });

    document.getElementById("studentForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const formData = Object.fromEntries(new FormData(e.target).entries());
      const editId = document.getElementById("editStudentDbId").value;
      const errEl = document.getElementById("studentModalError");
      try {
        if (editId) {
          await apiFetch(`/api/admin/students/${editId}`, { method: "PUT", body: JSON.stringify(formData) });
          showBanner("adminAlert", "Student record updated successfully.", "success");
        } else {
          await apiFetch("/api/admin/students", { method: "POST", body: JSON.stringify(formData) });
          showBanner("adminAlert", "Student registered and risk evaluated.", "success");
        }
        document.getElementById("studentModal").classList.add("hidden");
        await Promise.all([loadStudents(), loadDashboardOverview(), loadAssignments(), loadUsers()]);
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove("hidden");
      }
    });

    document.getElementById("teacherForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const payload = Object.fromEntries(new FormData(e.target).entries());
      const errEl = document.getElementById("teacherModalError");
      try {
        await apiFetch("/api/admin/teachers", { method: "POST", body: JSON.stringify(payload) });
        document.getElementById("teacherModal").classList.add("hidden");
        e.target.reset();
        showBanner("adminAlert", "Teacher account created.", "success");
        await Promise.all([loadTeachers(), loadDashboardOverview(), loadUsers()]);
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove("hidden");
      }
    });

    document.getElementById("assignmentForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await apiFetch("/api/admin/assignments", {
          method: "POST",
          body: JSON.stringify({
            teacher_id: document.getElementById("assignTeacherSelect").value,
            student_db_id: document.getElementById("assignStudentSelect").value,
          }),
        });
        showBanner("adminAlert", "Mentor assignment saved.", "success");
        await Promise.all([loadAssignments(), loadStudents(), loadTeachers()]);
      } catch (err) {
        showBanner("adminAlert", err.message, "error");
      }
    });

    document.getElementById("programmeForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await apiFetch("/api/admin/programmes", {
          method: "POST",
          body: JSON.stringify({
            programme_name: document.getElementById("progName").value,
            specialization: document.getElementById("progSpec").value,
            branch_code: document.getElementById("progCode").value,
            duration_years: document.getElementById("progDuration").value,
          }),
        });
        e.target.reset();
        showBanner("adminAlert", "Programme added.", "success");
        await loadProgrammes();
      } catch (err) {
        showBanner("adminAlert", err.message, "error");
      }
    });

    document.getElementById("noticeForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const studentVal = document.getElementById("noticeStudentSelect")?.value || "";
        await apiFetch("/api/admin/notices", {
          method: "POST",
          body: JSON.stringify({
            student_db_id: studentVal || null,
            title: document.getElementById("noticeTitle").value,
            message: document.getElementById("noticeMessage").value,
          }),
        });
        e.target.reset();
        showBanner("adminAlert", "Academic notice published to student portal.", "success");
      } catch (err) {
        showBanner("adminAlert", err.message, "error");
      }
    });

    const adminProfileForm = document.getElementById("adminProfileForm");
    if (adminProfileForm) {
      adminProfileForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          const res = await apiFetch("/api/admin/profile", {
            method: "PATCH",
            body: JSON.stringify({
              full_name: document.getElementById("adminFullName").value.trim(),
              email: document.getElementById("adminEmail").value.trim(),
            }),
          });
          const chip = document.querySelector(".user-chip");
          if (chip && res.user?.full_name) chip.textContent = res.user.full_name;
          showBanner("profileAlert", "Admin profile updated successfully.", "success");
          await loadUsers();
        } catch (err) {
          showBanner("profileAlert", err.message, "error");
        }
      });
    }

    document.getElementById("mlPredictForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const payload = Object.fromEntries(new FormData(e.target).entries());
      const resBox = document.getElementById("mlPredictResult");
      try {
        const [dropRes, perfRes] = await Promise.all([
          apiFetch("/api/ml/predict-dropout", { method: "POST", body: JSON.stringify(payload) }),
          apiFetch("/api/ml/predict-performance", { method: "POST", body: JSON.stringify(payload) }),
        ]);
        const factorsHtml = (dropRes.contributing_factors || []).map(
          (f) => `<li><strong>${escapeHtml(f.feature)}</strong> (${f.value}, median ${f.baseline_median}): delta ${f.probability_delta > 0 ? "+" : ""}${(f.probability_delta * 100).toFixed(1)}% (${escapeHtml(f.direction)})</li>`
        ).join("") || "<li>No single factor shifted probability above threshold.</li>";
        const intHtml = (dropRes.suggested_interventions || []).map((x) => `<li>${escapeHtml(x)}</li>`).join("");
        resBox.innerHTML = `
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem;">
            <div><strong>Dropout Probability:</strong> ${dropRes.dropout_probability_pct}% &nbsp; ${riskBadgeHtml(dropRes.risk_category)}</div>
            <div><strong>Estimated SGPA:</strong> ${perfRes.sgpa_prediction_available ? perfRes.predicted_current_sem_sgpa : "N/A"} &nbsp; <span class="badge badge-neutral">Pass/Fail: Unavailable</span></div>
          </div>
          <p style="font-size:0.82rem; color:var(--slate-500); margin-top:0.5rem;">${escapeHtml(dropRes.causation_disclaimer)}</p>
          <div class="grid-2" style="margin-top:0.75rem; margin-bottom:0;">
            <div><strong>Contributing Factors:</strong><ul style="padding-left:1.2rem; font-size:0.86rem;">${factorsHtml}</ul></div>
            <div><strong>Suggested Interventions:</strong><ul style="padding-left:1.2rem; font-size:0.86rem;">${intHtml}</ul></div>
          </div>`;
        resBox.classList.remove("hidden");
      } catch (err) {
        showBanner("adminAlert", err.message, "error");
      }
    });

    // Delegated table click handlers
    document.body.addEventListener("click", async (e) => {
      const target = e.target;
      if (target.dataset.editStudent) {
        const st = allStudents.find((x) => String(x.id) === target.dataset.editStudent);
        if (st) openStudentModal(st);
      } else if (target.dataset.delStudent) {
        if (!confirm(`Delete student ${target.dataset.name}? This cannot be undone.`)) return;
        await apiFetch(`/api/admin/students/${target.dataset.delStudent}`, { method: "DELETE" });
        showBanner("adminAlert", "Student record deleted.", "success");
        await Promise.all([loadStudents(), loadDashboardOverview(), loadAssignments(), loadUsers()]);
      } else if (target.dataset.delTeacher) {
        if (!confirm("Delete this teacher account?")) return;
        await apiFetch(`/api/admin/teachers/${target.dataset.delTeacher}`, { method: "DELETE" });
        showBanner("adminAlert", "Teacher deleted.", "success");
        await Promise.all([loadTeachers(), loadAssignments(), loadDashboardOverview(), loadUsers()]);
      } else if (target.dataset.toggleScope) {
        const nextVal = target.dataset.current !== "true";
        await apiFetch(`/api/admin/teachers/${target.dataset.toggleScope}`, {
          method: "PUT",
          body: JSON.stringify({ can_view_all_students: nextVal }),
        });
        await loadTeachers();
      } else if (target.dataset.delProg) {
        if (!confirm("Delete this programme specialization?")) return;
        await apiFetch(`/api/admin/programmes/${target.dataset.delProg}`, { method: "DELETE" });
        await loadProgrammes();
      } else if (target.dataset.delAssign) {
        await apiFetch(`/api/admin/assignments/${target.dataset.delAssign}`, { method: "DELETE" });
        await Promise.all([loadAssignments(), loadStudents(), loadTeachers()]);
      } else if (target.dataset.toggleUser) {
        try {
          await apiFetch(`/api/admin/users/${target.dataset.toggleUser}/status`, {
            method: "PATCH",
            body: JSON.stringify({ is_active: target.dataset.next === "true" }),
          });
          await loadUsers();
        } catch (err) {
          showBanner("adminAlert", err.message, "error");
        }
      }
    });
  }

  document.addEventListener("DOMContentLoaded", async () => {
    bindCommonShellEvents();
    bindEvents();
    try {
      await Promise.all([
        loadProgrammes(),
        loadTeachers(),
        loadStudents(),
        loadAssignments(),
        loadUsers(),
        loadDashboardOverview(),
      ]);
    } catch (err) {
      showBanner("adminAlert", err.message, "error");
    }
  });
})();
