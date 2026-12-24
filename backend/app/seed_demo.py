"""Demo data generator for the Shaanxi road-transport safety supervision scenario.

The generated SQLite database is fully synthetic, but its schema, KPIs and
question patterns mirror a real "两客一危一重" supervision platform.
"""
from __future__ import annotations

import json
import math
import random
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

REGIONS = [
    ("R01", "西安市", "关中", "陕A", 0.24),
    ("R02", "宝鸡市", "关中", "陕C", 0.09),
    ("R03", "咸阳市", "关中", "陕D", 0.10),
    ("R04", "铜川市", "关中", "陕B", 0.05),
    ("R05", "渭南市", "关中", "陕E", 0.10),
    ("R06", "延安市", "陕北", "陕J", 0.08),
    ("R07", "榆林市", "陕北", "陕K", 0.13),
    ("R08", "汉中市", "陕南", "陕F", 0.08),
    ("R09", "安康市", "陕南", "陕G", 0.07),
    ("R10", "商洛市", "陕南", "陕H", 0.06),
]

INDUSTRIES = [
    ("道路客运", "客运", 0.30),
    ("旅游客运", "旅游客运", 0.14),
    ("危化品运输", "危运", 0.20),
    ("普通货运", "物流", 0.36),
]

BRAND_WORDS = [
    "长安", "秦川", "西秦", "渭水", "华山", "黄河", "延运", "宝塔", "榆能", "塞北",
    "天汉", "汉江", "安运", "金州", "商山", "秦岭", "铜运", "陈炉", "秦都", "咸阳",
    "陈仓", "宝运", "渭南", "沣东", "曲江", "浐灞", "临潼", "阎良", "高陵", "鄠邑",
    "蓝田", "周至", "太白", "凤翔", "岐山", "扶风", "眉县", "陇州", "千阳", "麟游",
    "凤州", "洋州", "城固", "勉县", "西乡", "略阳", "镇巴", "留坝", "佛坪", "宁强",
    "紫阳", "岚皋", "旬阳", "汉阴", "石泉", "平利", "镇坪", "白河", "丹凤", "商南",
]

VEHICLE_TYPES = [
    ("长途客车", 0.26, ["宇通", "金龙", "海格", "比亚迪", "安凯", "中通"]),
    ("旅游包车", 0.12, ["宇通", "金龙", "海格", "申龙", "中通"]),
    ("危化品运输车", 0.18, ["陕汽", "一汽解放", "东风", "福田", "中国重汽"]),
    ("重型货车", 0.44, ["陕汽", "一汽解放", "东风", "福田", "中国重汽"]),
]

ALARM_TYPES = [
    ("疲劳驾驶", 0.18, "一级", [0, 1, 2, 3, 4, 5, 13, 14, 15]),
    ("超速行驶", 0.16, "一级", list(range(6, 22))),
    ("抽烟", 0.12, "三级", list(range(7, 21))),
    ("接打电话", 0.14, "二级", list(range(7, 21))),
    ("不系安全带", 0.15, "三级", list(range(6, 20))),
    ("车道偏离", 0.07, "二级", list(range(5, 23))),
    ("前向碰撞", 0.04, "一级", list(range(5, 23))),
    ("急刹车", 0.08, "三级", list(range(5, 23))),
    ("夜间禁行", 0.06, "一级", [22, 23, 0, 1, 2, 3, 4]),
]
ALARM_LEVEL_FACTOR = {"一级": 0.14, "二级": 0.34, "三级": 0.52}
SEASONAL = {1: 1.12, 2: 1.15, 3: 0.98, 4: 0.95, 5: 1.0, 6: 1.03, 7: 1.08, 8: 1.05, 9: 0.97, 10: 0.98, 11: 1.02, 12: 1.06}

SURNAMES = list("王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤")
GIVEN = ["伟", "芳", "娜", "敏", "静", "丽", "强", "磊", "军", "洋", "勇", "艳", "杰", "娟", "涛", "明", "超", "秀英", "霞", "平", "刚", "桂英", "建国", "志强", "海涛", "晓东", "子轩", "浩然", "欣怡", "思远", "嘉怡", "雨桐", "宇航", "佳琪", "文博", "俊杰", "雪梅", "玉兰", "国庆", "卫东", "永刚", "红军", "建军", "振华", "立新", "春生", "秋云", "冬梅", "晓明", "晓丽"]


def month_iter(start: date, end: date):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def build_demo_db(path: Path) -> None:
    rng = random.Random(20261224)
    if path.exists():
        path.unlink()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE dim_region (
            region_id TEXT PRIMARY KEY,
            region_name TEXT NOT NULL,
            area TEXT NOT NULL
        );
        CREATE TABLE dim_enterprise (
            enterprise_id TEXT PRIMARY KEY,
            enterprise_name TEXT NOT NULL,
            short_name TEXT,
            region_id TEXT NOT NULL,
            industry_type TEXT NOT NULL,
            credit_level TEXT NOT NULL,
            risk_level TEXT NOT NULL
        );
        CREATE TABLE dim_vehicle (
            vehicle_id TEXT PRIMARY KEY,
            plate_no TEXT NOT NULL,
            vehicle_type TEXT NOT NULL,
            enterprise_id TEXT NOT NULL,
            region_id TEXT NOT NULL,
            brand TEXT NOT NULL,
            install_date TEXT NOT NULL,
            online_status TEXT NOT NULL
        );
        CREATE TABLE dim_driver (
            driver_id TEXT PRIMARY KEY,
            driver_name TEXT NOT NULL,
            gender TEXT NOT NULL,
            age INTEGER NOT NULL,
            age_group TEXT NOT NULL,
            driving_years INTEGER NOT NULL,
            enterprise_id TEXT NOT NULL,
            vehicle_id TEXT NOT NULL
        );
        CREATE TABLE fact_alarm (
            alarm_id TEXT PRIMARY KEY,
            vehicle_id TEXT NOT NULL,
            driver_id TEXT NOT NULL,
            enterprise_id TEXT NOT NULL,
            region_id TEXT NOT NULL,
            alarm_type TEXT NOT NULL,
            alarm_level TEXT NOT NULL,
            alarm_time TEXT NOT NULL,
            speed REAL,
            status TEXT NOT NULL,
            handle_minutes INTEGER,
            handle_time TEXT,
            source TEXT NOT NULL
        );
        CREATE TABLE fact_vehicle_monthly (
            stat_month TEXT NOT NULL,
            vehicle_id TEXT NOT NULL,
            enterprise_id TEXT NOT NULL,
            region_id TEXT NOT NULL,
            vehicle_type TEXT NOT NULL,
            mileage_km REAL NOT NULL,
            online_hours REAL NOT NULL,
            online_rate REAL NOT NULL,
            alarm_count INTEGER NOT NULL,
            risk_score REAL NOT NULL,
            PRIMARY KEY (stat_month, vehicle_id)
        );
        """
    )

    # regions
    cur.executemany("INSERT INTO dim_region VALUES (?,?,?)", [(r[0], r[1], r[2]) for r in REGIONS])

    # enterprises: 6 per region
    enterprises = []
    ent_index = 0
    brand_cursor = 0
    credit_levels = ["AA", "A", "B", "C", "D"]
    for region in REGIONS:
        rid, rname, _area, _plate, _w = region
        city = rname.replace("市", "")
        for k in range(6):
            brand = BRAND_WORDS[brand_cursor]
            brand_cursor += 1
            ind = rng.choices(INDUSTRIES, weights=[i[2] for i in INDUSTRIES])[0]
            ent_index += 1
            eid = f"E{ent_index:03d}"
            name = f"{city}{brand}{ind[1]}有限公司"
            short = f"{brand}{ind[1]}"
            credit = rng.choices(credit_levels, weights=[0.10, 0.28, 0.34, 0.20, 0.08])[0]
            risk = rng.choices(["低风险", "中风险", "高风险"], weights=[0.55, 0.33, 0.12])[0]
            enterprises.append((eid, name, short, rid, ind[0], credit, risk))

    cur.executemany(
        "INSERT INTO dim_enterprise VALUES (?,?,?,?,?,?,?)",
        enterprises,
    )

    # vehicles
    n_vehicles = 1500
    ent_by_region: dict[str, list[tuple]] = defaultdict(list)
    for e in enterprises:
        ent_by_region[e[3]].append(e)
    region_by_id = {r[0]: r for r in REGIONS}
    vehicles = []
    vehicle_weights = []
    plate_seq: dict[str, int] = defaultdict(int)
    risk_factor = {"低风险": 0.75, "中风险": 1.0, "高风险": 1.55}
    for i in range(n_vehicles):
        vid = f"V{i + 1:05d}"
        region = rng.choices(REGIONS, weights=[r[4] for r in REGIONS])[0]
        rid, rname, _area, plate_prefix, _w = region
        # 70%: enterprise in the same region; 30%: random enterprise (cross-region operation)
        if rng.random() < 0.70:
            ent = rng.choice(ent_by_region[rid])
        else:
            ent = rng.choice(enterprises)
        # enterprise industry restricts vehicle type
        if ent[4] == "道路客运":
            vtype = rng.choices(["长途客车", "旅游包车"], weights=[0.78, 0.22])[0]
        elif ent[4] == "旅游客运":
            vtype = rng.choices(["旅游包车", "长途客车"], weights=[0.75, 0.25])[0]
        elif ent[4] == "危化品运输":
            vtype = rng.choices(["危化品运输车", "重型货车"], weights=[0.85, 0.15])[0]
        else:
            vtype = rng.choices(["重型货车", "危化品运输车"], weights=[0.94, 0.06])[0]
        brands = next(v[2] for v in VEHICLE_TYPES if v[0] == vtype)
        brand = rng.choice(brands)
        plate_seq[plate_prefix] += 1
        suffix = f"{plate_seq[plate_prefix]:05d}"
        plate = f"{plate_prefix}{suffix}"
        install = date(2024, 1, 1) + timedelta(days=rng.randint(0, 700))
        online = rng.choices(["在线", "离线"], weights=[0.86, 0.14])[0]
        vehicles.append((vid, plate, vtype, ent[0], rid, brand, install.isoformat(), online))
        vehicle_weights.append(risk_factor[ent[6]] * rng.paretovariate(1.7))
    cur.executemany("INSERT INTO dim_vehicle VALUES (?,?,?,?,?,?,?,?)", vehicles)
    vehicle_by_id = {v[0]: v for v in vehicles}
    ent_by_id = {e[0]: e for e in enterprises}

    # drivers 1:1 with vehicles
    drivers = []
    used_names: set[str] = set()
    age_groups = [(24, "25岁以下"), (34, "25-34岁"), (44, "35-44岁"), (54, "45-54岁"), (99, "55岁及以上")]
    for i in range(n_vehicles):
        v = vehicles[i]
        did = f"D{i + 1:05d}"
        while True:
            nm = rng.choice(SURNAMES) + rng.choice(GIVEN)
            if nm not in used_names or rng.random() < 0.15:
                used_names.add(nm)
                break
        gender = rng.choices(["男", "女"], weights=[0.86, 0.14])[0]
        age = rng.randint(23, 60)
        ag = next(label for hi, label in age_groups if age <= hi)
        years = max(1, min(age - 20, int(rng.gauss(14, 7))))
        drivers.append((did, nm, gender, age, ag, years, v[3], v[0]))
    cur.executemany("INSERT INTO dim_driver VALUES (?,?,?,?,?,?,?,?)", drivers)
    driver_by_vehicle = {d[7]: d for d in drivers}

    # alarms
    start = date(2025, 1, 1)
    end = date(2026, 11, 30)
    months = list(month_iter(start, end))
    alarms = []
    alarm_count_by_vehicle_month: dict[tuple[str, str], int] = defaultdict(int)
    alarm_seq = 0
    for m_idx, (y, m) in enumerate(months):
        monthly_total = int(round(2600 * (0.985 ** m_idx) * SEASONAL[m]))
        days_in_month = (date(y + (m == 12), (m % 12) + 1, 1) - date(y, m, 1)).days
        handled_prob = 0.80 if y == 2025 else 0.865
        pending_prob = 0.03 if y == 2025 else 0.045
        ignored_prob = 0.11 if y == 2025 else 0.055
        # status probabilities: handled, pending, ignored, false positive
        statuses = rng.choices(
            ["已处理", "待处理", "已忽略", "误报"],
            weights=[handled_prob, pending_prob, ignored_prob, max(0.01, 1 - handled_prob - pending_prob - ignored_prob)],
            k=monthly_total,
        )
        chosen_vehicles = rng.choices(range(n_vehicles), weights=vehicle_weights, k=monthly_total)
        for j in range(monthly_total):
            v = vehicles[chosen_vehicles[j]]
            ent = ent_by_id[v[3]]
            d = driver_by_vehicle[v[0]]
            atype, _w, default_level, hours = rng.choices(ALARM_TYPES, weights=[a[1] for a in ALARM_TYPES])[0]
            hour = rng.choice(hours if rng.random() < 0.75 else list(range(24)))
            day = rng.randint(1, days_in_month)
            minute = rng.randint(0, 59)
            second = rng.randint(0, 59)
            atime = datetime(y, m, day, hour, minute, second)
            level = default_level if rng.random() < 0.7 else rng.choices(["一级", "二级", "三级"], weights=[0.14, 0.34, 0.52])[0]
            if atype in ("超速行驶", "急刹车"):
                speed = round(rng.uniform(95, 135), 1)
            else:
                speed = round(rng.uniform(35, 98), 1)
            status = statuses[j]
            if status == "待处理":
                handle_minutes = None
                handle_time = None
            else:
                base = {"已处理": 95, "已忽略": 40, "误报": 25}[status]
                handle_minutes = int(max(2, min(2880, rng.lognormvariate(math.log(base), 0.9))))
                handle_time = (atime + timedelta(minutes=handle_minutes)).strftime("%Y-%m-%d %H:%M:%S")
            alarm_seq += 1
            aid = f"AL{alarm_seq:07d}"
            source = rng.choices(["车载终端", "平台巡查"], weights=[0.88, 0.12])[0]
            alarms.append(
                (
                    aid,
                    v[0],
                    d[0],
                    v[3],
                    v[4],
                    atype,
                    level,
                    atime.strftime("%Y-%m-%d %H:%M:%S"),
                    speed,
                    status,
                    handle_minutes,
                    handle_time,
                    source,
                )
            )
            alarm_count_by_vehicle_month[(v[0], f"{y}-{m:02d}")] += 1
    cur.executemany(
        "INSERT INTO fact_alarm VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        alarms,
    )

    # monthly vehicle facts
    monthly_rows = []
    type_risk = {"危化品运输车": 8, "长途客车": 5, "旅游包车": 2, "重型货车": 0}
    type_km = {"长途客车": 280, "旅游包车": 230, "危化品运输车": 190, "重型货车": 260}
    for (y, m) in months:
        ymd = f"{y}-{m:02d}"
        days_in_month = (date(y + (m == 12), (m % 12) + 1, 1) - date(y, m, 1)).days
        for v in vehicles:
            vtype = v[2]
            ac = alarm_count_by_vehicle_month.get((v[0], ymd), 0)
            mileage = round(type_km[vtype] * days_in_month * rng.uniform(0.78, 1.18), 1)
            online_hours = round(days_in_month * 24 * rng.uniform(0.70, 0.99), 1)
            online_rate = round(online_hours / (days_in_month * 24) * 100, 2)
            risk = 52 + ac * 3.6 + type_risk[vtype] + (6 if ent_by_id[v[3]][6] == "高风险" else 0) + rng.gauss(0, 11)
            risk = round(max(18.0, min(99.0, risk)), 1)
            monthly_rows.append((ymd, v[0], v[3], v[4], vtype, mileage, online_hours, online_rate, ac, risk))
    cur.executemany(
        "INSERT INTO fact_vehicle_monthly VALUES (?,?,?,?,?,?,?,?,?,?)",
        monthly_rows,
    )

    cur.executescript(
        """
        CREATE INDEX idx_alarm_time ON fact_alarm(alarm_time);
        CREATE INDEX idx_alarm_vehicle ON fact_alarm(vehicle_id);
        CREATE INDEX idx_alarm_enterprise ON fact_alarm(enterprise_id);
        CREATE INDEX idx_alarm_region ON fact_alarm(region_id);
        CREATE INDEX idx_alarm_type ON fact_alarm(alarm_type);
        CREATE INDEX idx_alarm_status ON fact_alarm(status);
        CREATE INDEX idx_vm_month ON fact_vehicle_monthly(stat_month);
        CREATE INDEX idx_vm_vehicle ON fact_vehicle_monthly(vehicle_id);
        CREATE INDEX idx_vm_enterprise ON fact_vehicle_monthly(enterprise_id);
        CREATE INDEX idx_vehicle_enterprise ON dim_vehicle(enterprise_id);
        CREATE INDEX idx_driver_vehicle ON dim_driver(vehicle_id);
        """
    )
    conn.commit()
    conn.close()


if __name__ == "__main__":
    import sys

    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "data" / "demo_transport.db"
    build_demo_db(target)
    print(f"built {target}")
