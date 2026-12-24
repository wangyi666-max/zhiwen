"""Synthetic retail demo database (second business pack, proves the engine is domain-agnostic)."""
from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

STORES = [
    ("S01", "钟楼店", "西安", "城区", "旗舰店", "2021-03-18", "张敏"),
    ("S02", "高新店", "西安", "城区", "标准店", "2022-05-20", "李强"),
    ("S03", "曲江店", "西安", "城区", "标准店", "2022-09-01", "王芳"),
    ("S04", "小寨店", "西安", "城区", "社区店", "2023-01-12", "赵磊"),
    ("S05", "北大街店", "西安", "城区", "社区店", "2021-11-05", "刘洋"),
    ("S06", "大明宫店", "西安", "城区", "标准店", "2023-06-18", "陈静"),
    ("S07", "浐灞店", "西安", "郊区", "社区店", "2024-03-22", "杨帆"),
    ("S08", "长安店", "西安", "郊区", "社区店", "2024-08-09", "周婷"),
    ("S09", "咸阳人民店", "咸阳", "城区", "标准店", "2022-03-15", "吴刚"),
    ("S10", "宝鸡经二路店", "宝鸡", "城区", "标准店", "2022-07-01", "郑丽"),
    ("S11", "渭南东风店", "渭南", "城区", "社区店", "2023-04-10", "孙涛"),
    ("S12", "延安宝塔店", "延安", "城区", "社区店", "2023-10-01", "马超"),
]

PRODUCTS = [
    ("P001", "农夫山泉550ml", "饮料", "农夫山泉", 2.0, 1.2),
    ("P002", "可口可乐330ml", "饮料", "可口可乐", 3.0, 1.8),
    ("P003", "元气森林白桃", "饮料", "元气森林", 5.5, 3.4),
    ("P004", "东方树叶乌龙", "饮料", "农夫山泉", 5.0, 3.0),
    ("P005", "蒙牛纯牛奶", "饮料", "蒙牛", 3.5, 2.4),
    ("P006", "伊利安慕希", "饮料", "伊利", 6.5, 4.2),
    ("P007", "乐事薯片", "零食", "乐事", 7.5, 4.8),
    ("P008", "奥利奥饼干", "零食", "奥利奥", 9.9, 6.2),
    ("P009", "三只松鼠坚果", "零食", "三只松鼠", 29.9, 19.5),
    ("P010", "良品铺子肉脯", "零食", "良品铺子", 19.9, 12.8),
    ("P011", "旺旺雪饼", "零食", "旺旺", 8.5, 5.4),
    ("P012", "德芙巧克力", "零食", "德芙", 12.9, 8.1),
    ("P013", "红富士苹果", "生鲜", "鲜果直采", 8.8, 5.6),
    ("P014", "香蕉", "生鲜", "鲜果直采", 5.9, 3.8),
    ("P015", "赣南脐橙", "生鲜", "鲜果直采", 9.9, 6.4),
    ("P016", "散养鸡蛋", "生鲜", "本地农场", 15.8, 11.2),
    ("P017", "五花肉", "生鲜", "本地农场", 26.8, 20.5),
    ("P018", "鲈鱼", "生鲜", "本地农场", 32.0, 24.0),
    ("P019", "蓝月亮洗衣液", "日化", "蓝月亮", 39.9, 26.5),
    ("P020", "舒肤佳沐浴露", "日化", "舒肤佳", 29.9, 19.8),
    ("P021", "云南白药牙膏", "日化", "云南白药", 22.5, 14.6),
    ("P022", "海飞丝洗发水", "日化", "海飞丝", 45.9, 30.2),
    ("P023", "维达抽纸", "日化", "维达", 19.9, 12.5),
    ("P024", "心相印湿巾", "日化", "心相印", 9.9, 6.1),
    ("P025", "金龙鱼调和油", "粮油", "金龙鱼", 69.9, 52.0),
    ("P026", "五常大米", "粮油", "福临门", 59.9, 44.0),
    ("P027", "福临门面粉", "粮油", "福临门", 25.9, 19.5),
    ("P028", "海天酱油", "粮油", "海天", 12.9, 8.6),
    ("P029", "恒顺香醋", "粮油", "恒顺", 9.9, 6.5),
    ("P030", "太太乐鸡精", "粮油", "太太乐", 11.9, 8.0),
]

STORE_WEIGHTS = [14, 12, 10, 9, 8, 8, 6, 6, 8, 7, 6, 5]


def build_retail_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            """
            CREATE TABLE dim_store (
                store_id TEXT PRIMARY KEY,
                store_name TEXT NOT NULL,
                city TEXT NOT NULL,
                area TEXT NOT NULL,
                store_type TEXT NOT NULL,
                open_date TEXT NOT NULL,
                manager TEXT NOT NULL
            );
            CREATE TABLE dim_product (
                product_id TEXT PRIMARY KEY,
                product_name TEXT NOT NULL,
                category TEXT NOT NULL,
                brand TEXT NOT NULL,
                unit_price REAL NOT NULL,
                unit_cost REAL NOT NULL
            );
            CREATE TABLE fact_sales (
                sale_id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL,
                sale_date TEXT NOT NULL,
                store_id TEXT NOT NULL,
                product_id TEXT NOT NULL,
                channel TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                amount REAL NOT NULL,
                cost REAL NOT NULL,
                member_flag INTEGER NOT NULL,
                promotion INTEGER NOT NULL
            );
            CREATE INDEX idx_sales_date ON fact_sales(sale_date);
            CREATE INDEX idx_sales_store ON fact_sales(store_id);
            CREATE INDEX idx_sales_product ON fact_sales(product_id);
            """
        )
        conn.executemany("INSERT INTO dim_store VALUES (?,?,?,?,?,?,?)", STORES)
        conn.executemany("INSERT INTO dim_product VALUES (?,?,?,?,?,?)", PRODUCTS)

        rng = random.Random(20261130)
        start = date(2025, 1, 1)
        end = date(2026, 11, 30)
        store_ids = [s[0] for s in STORES]
        products = [(p[0], p[4], p[5]) for p in PRODUCTS]
        channels = ["到店", "到店", "到店", "到店", "到店", "到店", "外卖", "外卖", "外卖", "小程序", "小程序"]
        rows = []
        seq = 0
        day = start
        day_idx = 0
        while day <= end:
            # seasonality: weekends and Nov/Dec/Jan higher
            weekday = day.weekday()
            month = day.month
            base_orders = 22 + (6 if weekday >= 5 else 0) + (4 if month in (1, 11, 12) else 0)
            # growth in 2026 vs 2025
            if day.year == 2026:
                base_orders += 3
            n_orders = max(8, int(rng.gauss(base_orders, 4)))
            for oi in range(n_orders):
                order_id = f"O{day_idx:04d}{oi:03d}"
                store_id = rng.choices(store_ids, weights=STORE_WEIGHTS, k=1)[0]
                channel = rng.choice(channels)
                member = 1 if rng.random() < 0.55 else 0
                promo = 1 if rng.random() < 0.22 else 0
                n_items = rng.choices([1, 2, 3], weights=[45, 40, 15], k=1)[0]
                for _ in range(n_items):
                    pid, price, cost = rng.choice(products)
                    qty = rng.choices([1, 2, 3, 4], weights=[60, 25, 10, 5], k=1)[0]
                    amount = round(price * qty * (0.85 if promo else 1.0), 2)
                    c = round(cost * qty, 2)
                    seq += 1
                    rows.append((f"S{seq:07d}", order_id, day.isoformat(), store_id, pid, channel, qty, amount, c, member, promo))
            day += timedelta(days=1)
            day_idx += 1
        conn.executemany("INSERT INTO fact_sales VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        conn.commit()
    finally:
        conn.close()
