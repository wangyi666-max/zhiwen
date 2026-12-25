"""Synthetic 12345 government hotline demo database (fourth built-in business pack)."""
from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DISTRICTS = [
    ("D01", "雁塔区", 120.0, "城区"),
    ("D02", "碑林区", 75.0, "城区"),
    ("D03", "莲湖区", 78.0, "城区"),
    ("D04", "未央区", 95.0, "城区"),
    ("D05", "长安区", 110.0, "郊区"),
    ("D06", "高新区", 85.0, "开发区"),
    ("D07", "经开区", 65.0, "开发区"),
    ("D08", "曲江新区", 40.0, "新区"),
    ("D09", "浐灞生态区", 35.0, "新区"),
    ("D10", "国际港务区", 30.0, "新区"),
]

DEPARTMENTS = [
    ("P01", "市交通局", "交通出行", "029-12328"),
    ("P02", "市市场监管局", "市场监管", "029-12315"),
    ("P03", "市住建局", "住房物业", "029-12345"),
    ("P04", "市教育局", "教育入学", "029-12345"),
    ("P05", "市卫健委", "医疗保障", "029-12320"),
    ("P06", "市城管局", "市容环境", "029-12319"),
    ("P07", "市人社局", "劳动就业", "029-12333"),
    ("P08", "市生态环境局", "环境保护", "029-12369"),
    ("P09", "市公安局", "公共安全", "029-110"),
    ("P10", "市水务局", "水电气暖", "029-12345"),
]

CATEGORIES = ["交通出行", "市容环境", "教育入学", "医疗保障", "住房物业", "劳动就业", "市场监管", "公共安全", "水电气暖", "其他"]
CHANNELS = ["电话", "微信", "APP", "网站", "现场"]
CHANNEL_WEIGHTS = [42, 25, 18, 10, 5]
URGENCIES = ["一般", "紧急", "特急"]
URGENCY_WEIGHTS = [75, 20, 5]
STATUSES = ["已办结", "办理中", "已退回"]
STATUS_WEIGHTS = [88, 9, 3]
SATISFACTION_WEIGHTS = [3, 5, 12, 35, 45]


def build_gov_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            """
            CREATE TABLE dim_district (
                district_id TEXT PRIMARY KEY,
                district_name TEXT NOT NULL,
                population REAL NOT NULL,
                area_type TEXT NOT NULL
            );
            CREATE TABLE dim_department (
                dept_id TEXT PRIMARY KEY,
                dept_name TEXT NOT NULL,
                category TEXT NOT NULL,
                contact TEXT NOT NULL
            );
            CREATE TABLE fact_ticket (
                ticket_id TEXT PRIMARY KEY,
                created_date TEXT NOT NULL,
                district_id TEXT NOT NULL,
                dept_id TEXT NOT NULL,
                category TEXT NOT NULL,
                channel TEXT NOT NULL,
                urgency TEXT NOT NULL,
                status TEXT NOT NULL,
                satisfaction INTEGER NOT NULL,
                handle_hours REAL NOT NULL,
                due_hours REAL NOT NULL,
                is_overdue INTEGER NOT NULL,
                is_repeat INTEGER NOT NULL
            );
            CREATE INDEX idx_ticket_date ON fact_ticket(created_date);
            CREATE INDEX idx_ticket_district ON fact_ticket(district_id);
            CREATE INDEX idx_ticket_dept ON fact_ticket(dept_id);
            """
        )
        conn.executemany("INSERT INTO dim_district VALUES (?,?,?,?)", DISTRICTS)
        conn.executemany("INSERT INTO dim_department VALUES (?,?,?,?)", DEPARTMENTS)

        rng = random.Random(20261130)
        start = date(2025, 1, 1)
        end = date(2026, 11, 30)
        district_ids = [d[0] for d in DISTRICTS]
        district_weights = [int(d[2]) for d in DISTRICTS]
        dept_by_cat = {d[2]: d[0] for d in DEPARTMENTS}
        rows = []
        day = start
        seq_by_year: dict[int, int] = {}
        while day <= end:
            base = 4 if day.weekday() < 5 else 2
            if day.year == 2026:
                base += 1
            n = max(1, int(rng.gauss(base, 1.2)))
            for _ in range(n):
                seq_by_year[day.year] = seq_by_year.get(day.year, 0) + 1
                ticket_id = f"T{day.year}{seq_by_year[day.year]:04d}"
                district_id = rng.choices(district_ids, weights=district_weights, k=1)[0]
                category = rng.choice(CATEGORIES)
                dept_id = dept_by_cat.get(category) or rng.choice(DEPARTMENTS)[0]
                channel = rng.choices(CHANNELS, weights=CHANNEL_WEIGHTS, k=1)[0]
                urgency = rng.choices(URGENCIES, weights=URGENCY_WEIGHTS, k=1)[0]
                status = rng.choices(STATUSES, weights=STATUS_WEIGHTS, k=1)[0]
                due = {"一般": 72.0, "紧急": 24.0, "特急": 8.0}[urgency]
                if status == "已办结":
                    handle = round(due * rng.uniform(0.35, 1.25), 1)
                    overdue = 1 if handle > due else 0
                    sat = rng.choices([1, 2, 3, 4, 5], weights=SATISFACTION_WEIGHTS, k=1)[0]
                else:
                    handle = round(due * rng.uniform(0.1, 0.5), 1)
                    overdue = 0
                    sat = 0
                repeat = 1 if rng.random() < 0.12 else 0
                hour = rng.randint(8, 20)
                minute = rng.choice([0, 10, 20, 30, 40, 50])
                ts = f"{day.isoformat()} {hour:02d}:{minute:02d}:00"
                rows.append((
                    ticket_id, ts, district_id, dept_id, category, channel, urgency,
                    status, sat, handle, due, overdue, repeat,
                ))
            day += timedelta(days=1)
        conn.executemany("INSERT INTO fact_ticket VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        conn.commit()
    finally:
        conn.close()
