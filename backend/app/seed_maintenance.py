"""Synthetic equipment-maintenance demo database (third built-in business pack)."""
from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

WORKSHOPS = [
    ("W01", "一号车间", "西安", "张建国"),
    ("W02", "二号车间", "宝鸡", "李卫东"),
    ("W03", "三号车间", "咸阳", "王海涛"),
    ("W04", "四号车间", "渭南", "赵永刚"),
]

DEVICE_TYPES = ["冲压机", "焊接机", "包装机", "数控机床", "注塑机", "装配线"]
MANUFACTURERS = ["陕鼓装备", "秦川机床", "宝鸡机床", "西安重工", "汉川机床"]
TECHNICIANS = ["刘工", "陈工", "杨工", "周工", "吴工", "郑工", "孙工", "马工"]
FAULT_TYPES = ["机械故障", "电气故障", "液压故障", "程序异常", "磨损老化"]
REPAIR_TYPES = ["大修", "小修", "保养"]
REPAIR_WEIGHTS = [20, 45, 35]
STATUSES = ["已完成", "待处理", "进行中"]
STATUS_WEIGHTS = [86, 7, 7]


def _build_devices() -> list[tuple]:
    devices = []
    idx = 0
    for ti, dtype in enumerate(DEVICE_TYPES):
        for j in range(4):
            idx += 1
            suffix = "ABCD"[j]
            workshop = WORKSHOPS[(ti + j) % len(WORKSHOPS)]
            status = "运行" if (idx % 9 != 0) else ("停机" if idx % 2 == 0 else "检修")
            install = date(2019 + (idx % 6), 1 + (idx % 12), 1 + (idx % 25)).isoformat()
            devices.append((
                f"D{idx:03d}", f"{dtype}{suffix}", dtype, workshop[0], status,
                install, MANUFACTURERS[(ti + j) % len(MANUFACTURERS)],
            ))
    return devices


DEVICES = _build_devices()


def build_maintenance_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            """
            CREATE TABLE dim_workshop (
                workshop_id TEXT PRIMARY KEY,
                workshop_name TEXT NOT NULL,
                city TEXT NOT NULL,
                manager TEXT NOT NULL
            );
            CREATE TABLE dim_device (
                device_id TEXT PRIMARY KEY,
                device_name TEXT NOT NULL,
                device_type TEXT NOT NULL,
                workshop_id TEXT NOT NULL,
                status TEXT NOT NULL,
                install_date TEXT NOT NULL,
                manufacturer TEXT NOT NULL
            );
            CREATE TABLE fact_repair (
                repair_id TEXT PRIMARY KEY,
                device_id TEXT NOT NULL,
                workshop_id TEXT NOT NULL,
                repair_date TEXT NOT NULL,
                repair_type TEXT NOT NULL,
                fault_type TEXT NOT NULL,
                cost REAL NOT NULL,
                duration_hours REAL NOT NULL,
                downtime_hours REAL NOT NULL,
                status TEXT NOT NULL,
                technician TEXT NOT NULL
            );
            CREATE INDEX idx_repair_date ON fact_repair(repair_date);
            CREATE INDEX idx_repair_device ON fact_repair(device_id);
            CREATE INDEX idx_repair_workshop ON fact_repair(workshop_id);
            """
        )
        conn.executemany("INSERT INTO dim_workshop VALUES (?,?,?,?)", WORKSHOPS)
        conn.executemany("INSERT INTO dim_device VALUES (?,?,?,?,?,?,?)", DEVICES)

        rng = random.Random(20261130)
        start = date(2025, 1, 1)
        end = date(2026, 11, 30)
        rows = []
        seq = 0
        day = start
        while day <= end:
            base = 2 if day.weekday() < 5 else 1
            if day.year == 2026:
                base += 0
            n = max(1, int(rng.gauss(base, 0.8)))
            for _ in range(n):
                device = rng.choice(DEVICES)
                repair_type = rng.choices(REPAIR_TYPES, weights=REPAIR_WEIGHTS, k=1)[0]
                fault_type = rng.choice(FAULT_TYPES)
                if repair_type == "大修":
                    cost = round(rng.uniform(800, 5000), 2)
                    duration = round(rng.uniform(4, 16), 1)
                elif repair_type == "小修":
                    cost = round(rng.uniform(200, 1500), 2)
                    duration = round(rng.uniform(1, 8), 1)
                else:
                    cost = round(rng.uniform(100, 800), 2)
                    duration = round(rng.uniform(0.5, 4), 1)
                downtime = round(duration * rng.uniform(1.1, 1.8), 1)
                status = rng.choices(STATUSES, weights=STATUS_WEIGHTS, k=1)[0]
                hour = rng.randint(8, 18)
                minute = rng.choice([0, 15, 30, 45])
                ts = f"{day.isoformat()} {hour:02d}:{minute:02d}:00"
                seq += 1
                rows.append((
                    f"R{seq:06d}", device[0], device[3], ts, repair_type, fault_type,
                    cost, duration, downtime, status, rng.choice(TECHNICIANS),
                ))
            day += timedelta(days=1)
        conn.executemany("INSERT INTO fact_repair VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        conn.commit()
    finally:
        conn.close()
