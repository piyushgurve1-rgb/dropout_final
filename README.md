# Student Performance Prediction and Dropout Risk Analysis System

An academic early-warning, student performance analytics, and dropout risk monitoring web application built for Indian colleges using **Flask**, **SQLAlchemy (SQLite)**, **Scikit-learn**, **HTML5/CSS3/Vanilla JavaScript**, and **Chart.js**.

> **PROTOTYPE & DATA LIMITATION NOTICE:**
> All machine learning models and risk thresholds (`< 35%` Low Risk, `35%–65%` Moderate Risk, `> 65%` High Risk) are **initial prototype baselines** calibrated on the synthetic dataset `Indian_College_Student_Dropout_Synthetic_5000.xlsx` (5,000 simulated undergraduate records at end of Semester 2). Reported metrics reflect simulation fit only and **do not guarantee real-world prediction accuracy**. Institutional validation on historical college cohorts is required before live academic deployment.

---

## 1. Final Project Structure

```text
dropout_prediction2/
├── app.py                              # Flask application entry point
├── config.py                           # Central settings & configurable risk thresholds
├── pytest.ini                          # Pytest path configuration
├── requirements.txt                    # Python dependencies
├── .env.example                        # Environment variable template
├── .gitignore                          # Excludes .env, instance/*.db, caches
├── data/
│   └── Indian_College_Student_Dropout_Synthetic_5000.xlsx
├── ml/
│   ├── eda.py                          # Dataset audit & EDA report generation
│   ├── train_model.py                  # Stratified ML pipeline training & tuning
│   ├── evaluate_model.py               # Classification, threshold & regression metrics
│   └── predict.py                      # Input validation, risk classification & inference
├── models/
│   ├── dropout_model.joblib            # Trained preprocessing + LogisticRegression pipeline
│   ├── model_metadata.json             # Feature schema, baselines, metrics & notices
│   ├── performance_model.joblib        # Separate SGPA regression estimator (Ridge)
│   └── performance_metadata.json       # Performance estimator metadata & limitations
├── reports/
│   ├── eda_report.png                  # Multi-panel EDA visualization
│   ├── eda_summary.json                # Audited dataset statistics
│   └── model_evaluation.txt            # Model comparison & untouched test evaluation
├── backend/
│   ├── __init__.py                     # App factory, SQLite PRAGMA, CSRF, error handlers
│   ├── auth/
│   │   └── security.py                 # Session auth, RBAC decorators, CSRF validation
│   ├── models/
│   │   └── schema.py                   # SQLAlchemy ORM schema (9 tables)
│   ├── routes/
│   │   ├── auth_routes.py              # Login, logout, CSRF, me, password change
│   │   ├── admin_routes.py             # Admin dashboard, CRUD, assignments, CSV export
│   │   ├── teacher_routes.py           # Scoped teacher dashboard, academic updates, notes
│   │   ├── student_routes.py           # Student portal (zero dropout risk exposure)
│   │   └── ml_routes.py                # ML inference, metadata & health APIs
│   └── services/
│       ├── validation.py               # Shared server-side field & range validation
│       ├── seed_service.py             # Idempotent DB & cohort seeding
│       ├── admin_service.py            # Admin aggregations, student CRUD & CSV sanitizer
│       ├── teacher_service.py          # Scope checks, prediction history & interventions
│       └── student_service.py          # Student-safe analytics & notices service
├── frontend/
│   ├── static/
│   │   ├── css/styles.css              # Navy/slate responsive institutional UI
│   │   └── js/
│   │       ├── common.js               # CSRF fetch helper, escaping, alerts, badges
│   │       ├── login.js                # Login form controller
│   │       ├── admin.js                # Admin portal charts, modals & CRUD wiring
│   │       ├── teacher.js              # Mentor cohort, progress chart & notes wiring
│   │       └── student.js              # Student academic progress & notices wiring
│   └── templates/
│       ├── login.html
│       ├── admin_dashboard.html
│       ├── teacher_dashboard.html
│       ├── student_dashboard.html
│       └── error.html
└── tests/
    ├── test_smoke.py
    ├── test_eda.py
    ├── test_ml.py
    ├── test_auth_db.py
    ├── test_admin.py
    ├── test_teacher.py
    ├── test_student.py
    ├── test_integration_routes.py
    ├── test_ml_api.py
    └── test_e2e_workflow.py
```

---

## 2. Installation Commands

```bash
# 1. Create and activate a virtual environment (recommended)
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment variables
cp .env.example .env
```

---

## 3. Run Commands

```bash
# Run EDA and retrain ML pipelines (optional — pre-trained artifacts are included)
python -m ml.eda
python -m ml.train_model

# Start the Flask server (auto-creates SQLite DB & seeds prototype data on first run)
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

---

## 4. Login Setup (Prototype Evaluation Accounts)

On initial database initialization, `seed_initial_data()` creates the following prototype accounts (passwords stored using Werkzeug PBKDF2-HMAC-SHA256 hashing):

| Role | Username | Email | Initial Password | Portal URL |
| :--- | :--- | :--- | :--- | :--- |
| **Admin** | `admin` | `admin@college.edu` | `Admin@123` | `/admin` |
| **Teacher 1** | `teacher1` | `ananya.sharma@college.edu` | `Teacher@123` | `/teacher` |
| **Teacher 2** | `teacher2` | `rajesh.kulkarni@college.edu` | `Teacher@123` | `/teacher` |
| **Student 1** | `student1` | `syn00001@student.college.edu` | `Student@123` | `/student` |

Additional seeded students can sign in with their lowercase `student_id` (e.g., `syn00002`) and `Student@123`. Change all default passwords before shared hosting.

---

## 5. Database Setup

- Uses **SQLite + SQLAlchemy ORM** (`instance/database.db` by default, configurable via `DATABASE_URL` in `.env`) with `PRAGMA foreign_keys=ON`.
- Schema tables in `backend/models/schema.py`: `users`, `programmes`, `teachers`, `students`, `academic_records`, `teacher_student_assignments`, `predictions`, `intervention_notes`, `notifications`.
- Re-initialize/seed manually via Flask CLI: `flask --app app init-db`.

---

## 6. Actual ML Model Metrics (Observed from Training Run)

Dataset split (stratified on `dropout_within_12_months`): **Train = 3,000 | Validation = 1,000 | Test (untouched) = 1,000**.  
Excluded from model inputs: `student_id`, `outcome_status`, `dropout_within_12_months`, `semester_at_prediction`, `academic_year`, `admission_year`.

### Dropout Risk Classifier Comparison (Validation Set)

| Candidate Model | CV PR-AUC | Val ROC-AUC | Val PR-AUC | Val Threshold | Val Recall | Val Precision | Val F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **LogisticRegression** *(Selected)* | **0.4366** | **0.8168** | **0.4256** | **0.52** | **0.6562** | **0.2647** | **0.3772** |
| RandomForest | 0.4196 | 0.8030 | 0.4166 | 0.44 | 0.7604 | 0.2517 | 0.3782 |
| GradientBoosting | 0.4119 | 0.8093 | 0.3830 | 0.55 | 0.6667 | 0.2896 | 0.4038 |
| HistGradientBoosting | 0.4143 | 0.7895 | 0.3773 | 0.45 | 0.6771 | 0.2372 | 0.3514 |
| DecisionTree | 0.3420 | 0.7523 | 0.2992 | 0.35 | 0.6771 | 0.2152 | 0.3266 |

### Final Evaluation on Untouched Test Set (`n = 1,000`, `LogisticRegression`, Threshold `0.52`)

- **Accuracy:** `0.7850`
- **Precision (Dropout = 1):** `0.2713`
- **Recall (Dropout = 1):** `0.7216`
- **F1-score (Dropout = 1):** `0.3944`
- **ROC-AUC:** `0.8495`
- **PR-AUC:** `0.4907`
- **Confusion Matrix:** `TN = 715`, `FP = 188`, `FN = 27`, `TP = 70`

### Separate Performance Prediction Module

- **Pass/Fail Prediction:** **Unavailable** (`pass_fail_prediction_available = False`) because the dataset does not contain verified semester pass/fail labels.
- **SGPA Regression Estimator:** `Ridge` (`MAE = 0.4007`, `RMSE = 0.5067`, `R2 = 0.8578` on untouched test set) predicting Semester 2 SGPA from same-semester pre-result indicators only.

---

## 7. Saved Model & Report Locations

- Dropout Pipeline: `models/dropout_model.joblib`
- Dropout Metadata: `models/model_metadata.json`
- SGPA Estimator Pipeline: `models/performance_model.joblib`
- SGPA Metadata: `models/performance_metadata.json`
- EDA Artifacts: `reports/eda_report.png`, `reports/eda_summary.json`
- Evaluation Report: `reports/model_evaluation.txt`

---

## 8. API Endpoints

### Health & Authentication
- `GET /api/health` — Service health status
- `GET /api/auth/csrf` — Issue/fetch session CSRF token
- `POST /api/auth/login` — Authenticate and establish session cookie
- `POST /api/auth/logout` — Clear session
- `GET /api/auth/me` — Current user & safe role profile
- `POST /api/auth/change-password` — Change password for logged-in user

### Admin (`role = admin`)
- `GET /api/admin/dashboard` — Cohort KPIs, risk counts, programme & performance analytics
- `GET /api/admin/students`, `POST /api/admin/students`
- `GET /api/admin/students/<id>`, `PUT /api/admin/students/<id>`, `DELETE /api/admin/students/<id>`
- `GET /api/admin/teachers`, `POST /api/admin/teachers`, `PUT /api/admin/teachers/<id>`, `DELETE /api/admin/teachers/<id>`
- `GET /api/admin/programmes`, `POST /api/admin/programmes`, `PUT /api/admin/programmes/<id>`, `DELETE /api/admin/programmes/<id>`
- `GET /api/admin/assignments`, `POST /api/admin/assignments`, `DELETE /api/admin/assignments/<id>`
- `GET /api/admin/users`, `PATCH /api/admin/users/<id>/status`
- `POST /api/admin/notices` — Publish academic notices
- `GET /api/admin/reports/export` — Download formula-sanitized CSV report

### Teacher (`role = teacher`, assigned-student scope enforced)
- `GET /api/teacher/dashboard` — Assigned cohort summary & risk breakdown
- `GET /api/teacher/students` — Search/filter assigned students
- `GET /api/teacher/students/<id>` — Student detail, prediction history & interventions
- `PUT /api/teacher/students/<id>/academic` — Update academic metrics & recalculate risk
- `POST /api/teacher/students/<id>/interventions` — Add intervention note & optional student-safe feedback
- `PATCH /api/teacher/interventions/<note_id>` — Update intervention status (`Open`, `In Progress`, `Resolved`)

### Student (`role = student`, zero dropout-risk exposure)
- `GET /api/student/dashboard` — Profile, academic metrics, history, SGPA outlook & notices
- `GET /api/student/profile` — Own registration profile
- `GET /api/student/academic-records` — Recorded marks, attendance & progress timeline
- `GET /api/student/performance-analytics` — SGPA estimate & study tips (pass/fail explicitly disabled)
- `POST /api/student/notices/<id>/read` — Mark academic notice as read

### Machine Learning (`role = admin | teacher`; students blocked with HTTP `403`)
- `POST /api/ml/predict-dropout` — Validated dropout probability, risk category, contributing factors & interventions
- `POST /api/ml/predict-performance` — SGPA estimation (`pass_fail_prediction_available: false`)
- `GET /api/ml/metadata` — Trained model features, metrics, thresholds & prototype disclaimers
- `GET /api/ml/health` — Model readiness check

---

## 9. Testing Results

Run all automated tests with:

```bash
pytest -v
```

**Verified Test Suite (`23 passed`):**
- `tests/test_smoke.py` (2 tests): health endpoint & threshold configuration
- `tests/test_eda.py` (1 test): EDA pipeline execution & artifact generation
- `tests/test_ml.py` (5 tests): artifact verification, threshold categorization, strict input validation, dropout & SGPA inference
- `tests/test_auth_db.py` (3 tests): schema seeding, password hashing, login/logout, CSRF protection, password changes, deactivated account blocking
- `tests/test_admin.py` (2 tests): Admin RBAC, student/teacher/programme/assignment CRUD, duplicate check, CSV export
- `tests/test_teacher.py` (2 tests): assigned-student scope isolation (`403` outside scope), academic history updates & interventions
- `tests/test_student.py` (2 tests): zero dropout-risk leakage across all Student API/UI surfaces, cross-role blocking
- `tests/test_integration_routes.py` (2 tests): static assets, error views, prediction form feature-isolation check (19 model features only)
- `tests/test_ml_api.py` (3 tests): ML REST endpoints, student `403` enforcement, teacher student-scope enforcement
- `tests/test_e2e_workflow.py` (1 test): complete Admin -> Teacher -> ML -> Student cross-role workflow

---

## 10. Known Limitations

1. **Synthetic Dataset Only:** Trained on 5,000 synthetic Semester-2 records; metrics do not represent real institutional dropout rates.
2. **Unvalidated Cutoffs:** Risk bands (`<35%` Low, `35%–65%` Moderate, `>65%` High) are prototype defaults configurable in `config.py`.
3. **Pass/Fail Unavailable:** No genuine pass/fail training labels exist in the workbook, so pass/fail prediction is intentionally omitted.
4. **Correlation vs Causation:** Single-feature sensitivity impacts highlight model sensitivity and do not prove causal reasons for student dropout.

---

## 11. Future Improvements

- Retrain and recalibrate probability thresholds using multi-year longitudinal records from the deploying college.
- Add semester-end verified pass/fail labels to unlock a separate validated pass/fail classifier.
- Integrate automated scheduled attendance sync from campus ERP/LMS systems and role-based email alerts for faculty mentors.
