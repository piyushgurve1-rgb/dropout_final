# Student Performance Prediction and Dropout Risk Analysis System

A full-stack academic monitoring, student performance analytics, and early dropout risk prediction system designed as a prototype for Indian colleges.

> **Important Prototype Notice:** The initial dataset (`Indian_College_Student_Dropout_Synthetic_5000.xlsx`) is **synthetic** (5,000 simulated undergraduate records measured at the end of Semester 2). Model metrics reflect fit to the synthetic simulation, not verified real-world predictive accuracy. Validation on actual historical institutional records is required before deployment.

## Key Features

- **Role-Based Access Control (RBAC):** Separate Admin, Teacher, and Student portals with strict backend API enforcement.
- **Student Risk Privacy Rule:** Students never have access to dropout risk probabilities, risk categories, or internal risk analytics (enforced at API and template levels).
- **Leakage-Free ML Pipeline:** Stratified train/validation/test split, Scikit-learn `Pipeline` + `ColumnTransformer`, multi-model comparison, validation-based threshold selection, and untouched test-set evaluation.
- **Academic Monitoring & Interventions:** Attendance, SGPA/CGPA trends, backlogs, teacher assignments, intervention notes, and CSV exports.

## Tech Stack

- **Frontend:** HTML5, CSS3, Vanilla JavaScript, Chart.js
- **Backend:** Python 3.11, Flask, Flask-SQLAlchemy, SQLite
- **Machine Learning:** Pandas, NumPy, Scikit-learn, Joblib, Matplotlib, Seaborn

## Project Structure

```text
dropout_prediction2/
├── app.py
├── config.py
├── requirements.txt
├── .env.example
├── .gitignore
├── backend/
│   ├── __init__.py
│   ├── models/
│   ├── routes/
│   ├── services/
│   ├── utils/
│   └── auth/
├── frontend/
│   ├── templates/
│   └── static/
│       ├── css/
│       ├── js/
│       └── images/
├── data/
│   └── Indian_College_Student_Dropout_Synthetic_5000.xlsx
├── ml/
├── models/
├── reports/
├── tests/
└── instance/
```

## Quick Start

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and update secrets.
3. Run EDA & model training (see `ml/README` instructions added in ML milestones).
4. Start the Flask server:
   ```bash
   python app.py
   ```
