import pandas as pd
import os
from datetime import datetime


def save_job(job: dict):
    csv_path = "applied_jobs.csv"

    columns = ["title", "company", "link", "status", "date", "time"]

    if os.path.exists(csv_path) and os.path.getsize(csv_path) > 0:
        try:
            df = pd.read_csv(csv_path)
        except Exception:
            df = pd.DataFrame(columns=columns)
    else:
        df = pd.DataFrame(columns=columns)

    # Add date and time
    now = datetime.now()
    job["date"] = now.strftime("%d-%m-%Y")   # e.g. 15-03-2026
    job["time"] = now.strftime("%H:%M:%S")   # e.g. 14:35:22

    df = pd.concat([df, pd.DataFrame([job])], ignore_index=True)
    df.to_csv(csv_path, index=False)