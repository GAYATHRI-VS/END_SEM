import io
import sqlite3
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st


BASE_DIR = Path(__file__).parent
CSV_PATH = BASE_DIR / "StudentPerformanceFactors.csv"
DB_PATH = BASE_DIR / "student_performance.db"

raw_data = pd.read_csv(CSV_PATH)
data = raw_data.copy()

for column in data.select_dtypes(include=np.number).columns:
    data[column] = data[column].fillna(data[column].median())

for column in data.select_dtypes(exclude=np.number).columns:
    modes = data[column].mode()
    data[column] = data[column].fillna(modes.iloc[0] if not modes.empty else "Unknown")

data["Study_Efficiency"] = np.where(
    data["Hours_Studied"] > 0,
    data["Exam_Score"] / data["Hours_Studied"],
    0,
)
data["Performance_Category"] = np.select(
    [
        data["Exam_Score"] >= 80,
        (data["Exam_Score"] >= 60) & (data["Exam_Score"] < 80),
    ],
    ["Excellent", "Good"],
    default="Needs Improvement",
)

columns = list(raw_data.columns)
numeric_columns = list(data.select_dtypes(include=np.number).columns)
text_columns = list(data.select_dtypes(exclude=np.number).columns)


def initialize_database():
    column_definitions = []
    for column in columns:
        sql_type = "REAL" if column in numeric_columns else "TEXT"
        column_definitions.append(f'"{column}" {sql_type}')

    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS students "
            "(student_id INTEGER PRIMARY KEY AUTOINCREMENT, "
            + ", ".join(column_definitions)
            + ")"
        )
        count = connection.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        if count == 0:
            placeholders = ", ".join(["?"] * len(columns))
            names = ", ".join(f'"{column}"' for column in columns)
            query = f"INSERT INTO students ({names}) VALUES ({placeholders})"
            rows = [
                tuple(value.item() if isinstance(value, np.generic) else value for value in row)
                for row in data[columns].itertuples(index=False, name=None)
            ]
            connection.executemany(query, rows)


def get_students():
    with sqlite3.connect(DB_PATH) as connection:
        return pd.read_sql_query("SELECT * FROM students ORDER BY student_id", connection)


def insert_student(values):
    names = ", ".join(f'"{column}"' for column in columns)
    placeholders = ", ".join(["?"] * len(columns))
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            f"INSERT INTO students ({names}) VALUES ({placeholders})",
            tuple(values[column] for column in columns),
        )


def update_student(student_id, values):
    assignments = ", ".join(f'"{column}" = ?' for column in columns)
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            f"UPDATE students SET {assignments} WHERE student_id = ?",
            tuple(values[column] for column in columns) + (student_id,),
        )


def delete_student(student_id):
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("DELETE FROM students WHERE student_id = ?", (student_id,))


def student_inputs(values, prefix):
    result = {}
    form_columns = st.columns(3)

    for index, column in enumerate(columns):
        current_value = values[column] if values is not None else data[column].iloc[0]
        label = column.replace("_", " ")
        with form_columns[index % 3]:
            if column in numeric_columns:
                if pd.api.types.is_integer_dtype(data[column]):
                    result[column] = st.number_input(
                        label,
                        min_value=0,
                        value=int(current_value),
                        step=1,
                        key=f"{prefix}_{column}",
                    )
                else:
                    result[column] = st.number_input(
                        label,
                        min_value=0.0,
                        value=float(current_value),
                        step=0.5,
                        key=f"{prefix}_{column}",
                    )
            else:
                options = sorted(data[column].dropna().astype(str).unique().tolist())
                current_value = str(current_value)
                if current_value not in options:
                    options.append(current_value)
                result[column] = st.selectbox(
                    label,
                    options,
                    index=options.index(current_value),
                    key=f"{prefix}_{column}",
                )
    return result


initialize_database()
students = get_students()
student_data = students[columns].copy()

student_data["Study_Efficiency"] = np.where(
    student_data["Hours_Studied"] > 0,
    student_data["Exam_Score"] / student_data["Hours_Studied"],
    0,
)
student_data["Performance_Category"] = np.select(
    [
        student_data["Exam_Score"] >= 80,
        (student_data["Exam_Score"] >= 60) & (student_data["Exam_Score"] < 80),
    ],
    ["Excellent", "Good"],
    default="Needs Improvement",
)

st.set_page_config(page_title="Student Performance Analytics and Management", layout="wide")
st.title("Student Performance Analytics and Management")

overview_tab, data_tab, records_tab = st.tabs(["Dashboard", "Dataset", "Student Records"])

with overview_tab:
    st.subheader("Overall Student Statistics")
    metric_columns = st.columns(3)
    metric_columns[0].metric("Average exam score", f"{student_data['Exam_Score'].mean():.2f}")
    metric_columns[1].metric("Average attendance", f"{student_data['Attendance'].mean():.2f}%")
    metric_columns[2].metric("Average study hours", f"{student_data['Hours_Studied'].mean():.2f}")

    st.subheader("Filters")
    filters = st.columns(4)
    gender_options = sorted(student_data["Gender"].dropna().unique().tolist())
    parental_options = sorted(student_data["Parental_Involvement"].dropna().unique().tolist())
    resource_options = sorted(student_data["Access_to_Resources"].dropna().unique().tolist())
    min_hours = float(student_data["Hours_Studied"].min())
    max_hours = float(student_data["Hours_Studied"].max())

    selected_genders = filters[0].multiselect("Gender", gender_options, default=gender_options)
    selected_parental = filters[1].multiselect(
        "Parental involvement", parental_options, default=parental_options
    )
    selected_resources = filters[2].multiselect(
        "Access to resources", resource_options, default=resource_options
    )
    selected_hours = filters[3].slider(
        "Average study hours",
        min_value=min_hours,
        max_value=max_hours,
        value=(min_hours, max_hours),
    )

    filtered = student_data[
        student_data["Gender"].isin(selected_genders)
        & student_data["Parental_Involvement"].isin(selected_parental)
        & student_data["Access_to_Resources"].isin(selected_resources)
        & student_data["Hours_Studied"].between(selected_hours[0], selected_hours[1])
    ]

    st.subheader("Performance Visualizations")
    chart_columns = st.columns(2)
    with chart_columns[0]:
        figure, axis = plt.subplots()
        gender_scores = filtered.groupby("Gender")["Exam_Score"].mean()
        if not gender_scores.empty:
            axis.bar(gender_scores.index, gender_scores.values)
        axis.set_title("Average Exam Score by Gender")
        axis.set_xlabel("Gender")
        axis.set_ylabel("Average exam score")
        st.pyplot(figure)
        plt.close(figure)

    with chart_columns[1]:
        figure, axis = plt.subplots()
        categories = filtered["Performance_Category"].value_counts()
        if not categories.empty:
            axis.pie(categories, labels=categories.index, autopct="%1.1f%%")
        axis.set_title("Performance Categories")
        st.pyplot(figure)
        plt.close(figure)

    with chart_columns[0]:
        figure, axis = plt.subplots()
        axis.hist(filtered["Exam_Score"], bins=10, edgecolor="black")
        axis.set_title("Distribution of Exam Scores")
        axis.set_xlabel("Exam score")
        axis.set_ylabel("Number of students")
        st.pyplot(figure)
        plt.close(figure)

    with chart_columns[1]:
        figure, axis = plt.subplots()
        axis.scatter(filtered["Hours_Studied"], filtered["Exam_Score"], alpha=0.6)
        axis.set_title("Study Hours and Exam Scores")
        axis.set_xlabel("Hours studied")
        axis.set_ylabel("Exam score")
        st.pyplot(figure)
        plt.close(figure)

    st.subheader("Average Exam Score by Parental Involvement")
    summary = (
        filtered.groupby("Parental_Involvement", as_index=False)["Exam_Score"]
        .mean()
        .rename(columns={"Exam_Score": "Average Exam Score"})
    )
    st.dataframe(summary, use_container_width=True)
    st.download_button(
        "Download filtered records as CSV",
        filtered.to_csv(index=False).encode("utf-8"),
        file_name="filtered_student_records.csv",
        mime="text/csv",
    )

with data_tab:
    st.subheader("First 10 Student Records")
    st.dataframe(data.head(10), use_container_width=True)

    st.subheader("Dataset Information")
    information = io.StringIO()
    data.info(buf=information)
    st.code(information.getvalue())

    st.subheader("Missing Values")
    missing_counts = pd.DataFrame(
        {
            "Missing before cleaning": raw_data.isna().sum(),
            "Missing after cleaning": data.isna().sum(),
        }
    )
    st.dataframe(missing_counts, use_container_width=True)

    st.subheader("NumPy Statistics")
    exam_scores = data["Exam_Score"].to_numpy()
    study_hours = data["Hours_Studied"].to_numpy()
    stat_columns = st.columns(5)
    stat_columns[0].metric("Exam score mean", f"{np.mean(exam_scores):.2f}")
    stat_columns[1].metric("Exam score median", f"{np.median(exam_scores):.2f}")
    stat_columns[2].metric("Exam score standard deviation", f"{np.std(exam_scores):.2f}")
    stat_columns[3].metric("Minimum study hours", f"{np.min(study_hours):.0f}")
    stat_columns[4].metric("Maximum study hours", f"{np.max(study_hours):.0f}")
    st.metric("Students scoring above 80", int(np.sum(exam_scores > 80)))

    st.subheader("Study Efficiency and Performance Category")
    category_counts = (
        student_data["Performance_Category"]
        .value_counts()
        .reindex(["Excellent", "Good", "Needs Improvement"], fill_value=0)
        .rename_axis("Performance Category")
        .reset_index(name="Student Count")
    )
    st.dataframe(category_counts, use_container_width=True, hide_index=True)
    st.dataframe(
        student_data[["Study_Efficiency", "Performance_Category"]],
        use_container_width=True,
    )

with records_tab:
    st.subheader("Read: Student Records from SQLite")
    st.dataframe(students, use_container_width=True)

    st.subheader("Search by Student ID")
    search_id = st.number_input("Student ID", min_value=1, step=1, key="search_id")
    if st.button("Search"):
        matching_student = students[students["student_id"] == search_id]
        if matching_student.empty:
            st.warning("No student found with that ID.")
        else:
            st.dataframe(matching_student, use_container_width=True)

    st.subheader("Create: Add a Student")
    with st.form("add_student_form"):
        new_values = student_inputs(None, "new")
        add_submitted = st.form_submit_button("Add student")
    if add_submitted:
        insert_student(new_values)
        st.success("Student record added.")
        st.rerun()

    st.subheader("Update: Edit a Student")
    available_ids = students["student_id"].astype(int).tolist()
    if available_ids:
        selected_id = st.selectbox("Select student ID to update", available_ids)
        selected_record = students.loc[students["student_id"] == selected_id].iloc[0]
        current_values = {column: selected_record[column] for column in columns}
        with st.form("update_student_form"):
            updated_values = student_inputs(current_values, "update")
            update_submitted = st.form_submit_button("Save changes")
        if update_submitted:
            update_student(selected_id, updated_values)
            st.success("Student record updated.")
            st.rerun()

    st.subheader("Delete: Remove a Student")
    if available_ids:
        delete_id = st.selectbox("Select student ID to delete", available_ids, key="delete_id")
        if st.button("Delete student"):
            delete_student(delete_id)
            st.success("Student record deleted.")
            st.rerun()
            
