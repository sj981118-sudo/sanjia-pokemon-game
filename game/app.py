import copy
import datetime
import io
import json
import os
import random
import re
import secrets
import socket
import sqlite3
import time
import urllib.parse
import zipfile
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape as xml_escape

import qrcode
import hashlib
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from data.game_data import (
    BALLS,
    GYMS,
    ITEMS,
    LEVEL_EXP_TABLE,
    MAP_CHESTS,
    MAX_LEVEL,
    PET_SLOT_THRESHOLDS,
    PETS,
    RANDOM_QUESTIONS,
    ROOM_ITEMS,
    STAGES,
    compute_level_from_exp,
    compute_pet_stats,
    get_pet_evolution,
    get_pet_max_level,
)

BASE_DIR = Path(__file__).resolve().parent
DB_DIR = BASE_DIR / "db"
DB_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DB_DIR / "game.sqlite3"
STATIC_DIR = BASE_DIR / "static"

NAMED_STUDENTS = [
    (1, "廷皓"),
    (2, "蒔樟"),
    (3, "世勳"),
    (4, "宸安"),
    (5, "堉倫"),
    (6, "愷妡"),
    (7, "若語"),
    (8, "瑞容"),
    (9, "芷玉"),
    (10, "恣毓"),
    (11, "家銘"),
    (12, "宸熙"),
    (13, "宛錚"),
    (14, "僑志"),
]

app = FastAPI(title="三甲國數奇幻世界")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql://" + DATABASE_URL[len("postgres://"):]


def _translate_sql_pg(sql: str) -> str:
    if "PRAGMA table_info(students)" in sql:
        return "SELECT column_name AS name FROM information_schema.columns WHERE table_name = 'students'"
    s = sql.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
    s = s.replace(" REAL ", " DOUBLE PRECISION ")
    # Convert ? placeholders to %s outside single-quoted string literals
    out = []
    in_sq = False
    for ch in s:
        if ch == "'":
            in_sq = not in_sq
            out.append(ch)
        elif ch == "?" and not in_sq:
            out.append("%s")
        else:
            out.append(ch)
    return "".join(out)


class _PGCursor:
    def __init__(self, cur):
        self._cur = cur

    def execute(self, sql: str, params=()):
        self._cur.execute(_translate_sql_pg(sql), params)
        return self

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()


class _PGConn:
    def __init__(self, dsn: str):
        import psycopg
        from psycopg.rows import dict_row
        self._conn = psycopg.connect(dsn, row_factory=dict_row)

    def cursor(self):
        return _PGCursor(self._conn.cursor())

    def execute(self, sql: str, params=()):
        cur = self.cursor()
        cur.execute(sql, params)
        return cur

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


def get_conn():
    if DATABASE_URL:
        return _PGConn(DATABASE_URL)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS students (
            id TEXT PRIMARY KEY,
            seat_no INTEGER NOT NULL,
            name TEXT NOT NULL,
            token TEXT UNIQUE NOT NULL,
            pin TEXT,
            pet_id TEXT,
            pet_exp INTEGER NOT NULL DEFAULT 0,
            pet_exps_json TEXT NOT NULL DEFAULT '{}',
            total_correct INTEGER NOT NULL DEFAULT 0,
            unlocked_pets_json TEXT NOT NULL DEFAULT '[]',
            gold INTEGER NOT NULL DEFAULT 35,
            inventory_json TEXT NOT NULL DEFAULT '[]',
            equipped_json TEXT NOT NULL DEFAULT '[]',
            balls_json TEXT NOT NULL DEFAULT '{"poke_ball": 1, "great_ball": 0, "master_ball": 0}',
            room_owned_json TEXT NOT NULL DEFAULT '[]',
            room_placed_json TEXT NOT NULL DEFAULT '[]',
            cleared_stages_json TEXT NOT NULL DEFAULT '{}',
            stage_pcts_json TEXT NOT NULL DEFAULT '{}',
            opened_chests_json TEXT NOT NULL DEFAULT '[]',
            badges_json TEXT NOT NULL DEFAULT '[]',
            pos_x INTEGER NOT NULL DEFAULT 18,
            pos_y INTEGER NOT NULL DEFAULT 13,
            last_weekly_claim TEXT
        )
        """
    )
    # Safe column migrations if DB already existed
    existing_cols = {r["name"] for r in cur.execute("PRAGMA table_info(students)").fetchall()}
    if "last_weekly_claim" not in existing_cols:
        cur.execute("ALTER TABLE students ADD COLUMN last_weekly_claim TEXT")
    if "pin" not in existing_cols:
        cur.execute("ALTER TABLE students ADD COLUMN pin TEXT")
    if "room_owned_json" not in existing_cols:
        cur.execute("ALTER TABLE students ADD COLUMN room_owned_json TEXT NOT NULL DEFAULT '[]'")
    if "room_placed_json" not in existing_cols:
        cur.execute("ALTER TABLE students ADD COLUMN room_placed_json TEXT NOT NULL DEFAULT '[]'")
    if "total_correct" not in existing_cols:
        cur.execute("ALTER TABLE students ADD COLUMN total_correct INTEGER NOT NULL DEFAULT 0")
    if "unlocked_pets_json" not in existing_cols:
        cur.execute("ALTER TABLE students ADD COLUMN unlocked_pets_json TEXT NOT NULL DEFAULT '[]'")
    if "stage_pcts_json" not in existing_cols:
        cur.execute("ALTER TABLE students ADD COLUMN stage_pcts_json TEXT NOT NULL DEFAULT '{}'")
    if "balls_json" not in existing_cols:
        cur.execute("ALTER TABLE students ADD COLUMN balls_json TEXT NOT NULL DEFAULT '{\"poke_ball\": 1, \"great_ball\": 0, \"master_ball\": 0}'")
    if "pet_exps_json" not in existing_cols:
        cur.execute("ALTER TABLE students ADD COLUMN pet_exps_json TEXT NOT NULL DEFAULT '{}'")
    # Backfill pet_exps_json for existing active pets
    cur.execute("UPDATE students SET pet_exps_json = '{\"' || pet_id || '\": ' || pet_exp || '}' WHERE pet_id IS NOT NULL AND pet_exps_json = '{}'")
    # Backfill unlocked_pets_json for existing players & ensure teacher 15 ho has 100+ total_correct and balls
    cur.execute("UPDATE students SET unlocked_pets_json = '[\"' || pet_id || '\"]' WHERE pet_id IS NOT NULL AND unlocked_pets_json = '[]'")
    cur.execute("UPDATE students SET total_correct = 100, balls_json = '{\"poke_ball\": 10, \"great_ball\": 10, \"master_ball\": 10}' WHERE seat_no = 15 AND name = 'ho'")

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS gyms (
            id TEXT PRIMARY KEY,
            current_hp INTEGER NOT NULL,
            max_hp INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            round_no INTEGER NOT NULL DEFAULT 1
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS gym_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            gym_id TEXT NOT NULL,
            round_no INTEGER NOT NULL,
            student_id TEXT NOT NULL,
            student_name TEXT NOT NULL,
            pet_name TEXT NOT NULL,
            damage INTEGER NOT NULL,
            is_crit INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS answer_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id TEXT NOT NULL,
            student_name TEXT NOT NULL,
            stage_id TEXT NOT NULL,
            stage_title TEXT NOT NULL,
            question_text TEXT NOT NULL,
            selected_text TEXT NOT NULL,
            correct_text TEXT NOT NULL,
            is_correct INTEGER NOT NULL,
            created_at REAL NOT NULL,
            elapsed_sec REAL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS custom_questions (
            stage_id TEXT NOT NULL,
            q_index INTEGER NOT NULL,
            q_json TEXT NOT NULL,
            PRIMARY KEY (stage_id, q_index)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS daily_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_date TEXT NOT NULL,
            title TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_value TEXT NOT NULL DEFAULT '',
            target_student_id TEXT NOT NULL DEFAULT 'all',
            reward_gold INTEGER NOT NULL DEFAULT 30,
            reward_exp INTEGER NOT NULL DEFAULT 40,
            claimed_by_json TEXT NOT NULL DEFAULT '[]',
            created_at REAL NOT NULL
        )
        """
    )
    if not cur.execute("SELECT value FROM settings WHERE key = 'teacher_password'").fetchone():
        cur.execute("INSERT INTO settings (key, value) VALUES ('teacher_password', 'coco1234')")
    if not cur.execute("SELECT value FROM settings WHERE key = 'teacher_token'").fetchone():
        cur.execute("INSERT INTO settings (key, value) VALUES ('teacher_token', ?)", (secrets.token_urlsafe(16),))
    conn.commit()
    try:
        cur.execute("ALTER TABLE students ADD COLUMN purchased_items_json TEXT NOT NULL DEFAULT '[]'")
        conn.commit()
    except Exception:
        conn.rollback()
    try:
        cur.execute("ALTER TABLE answer_logs ADD COLUMN elapsed_sec REAL")
        conn.commit()
    except Exception:
        conn.rollback()
    # One-time migration: reclaim battle items dropped by clearing stages (keep student-purchased items)
    if not cur.execute("SELECT value FROM settings WHERE key = 'reclaimed_stage_drops_v1'").fetchone():
        stage_drop_map = {s["id"]: s.get("drop_item") for s in STAGES if s.get("drop_item")}
        s_rows = cur.execute("SELECT id, seat_no, inventory_json, equipped_json, cleared_stages_json, purchased_items_json FROM students WHERE seat_no <= 14").fetchall()
        for sr in s_rows:
            try:
                inv = json.loads(sr["inventory_json"] or "[]")
                eq = json.loads(sr["equipped_json"] or "[]")
                clr = json.loads(sr["cleared_stages_json"] or "{}")
                purch = set(json.loads(sr["purchased_items_json"] or "[]")) if "purchased_items_json" in sr.keys() else set()
            except Exception:
                continue
            drops_from_clears = {stage_drop_map[sid] for sid in clr.keys() if sid in stage_drop_map}
            reclaim_set = {iid for iid in drops_from_clears if iid not in purch and ITEMS.get(iid, {}).get("price", 0) < 500}
            if reclaim_set:
                new_inv = [x for x in inv if x not in reclaim_set]
                new_eq = [x for x in eq if x not in reclaim_set]
                if new_inv != inv or new_eq != eq:
                    cur.execute(
                        "UPDATE students SET inventory_json = ?, equipped_json = ? WHERE id = ?",
                        (json.dumps(new_inv), json.dumps(new_eq), sr["id"]),
                    )
        cur.execute("INSERT INTO settings (key, value) VALUES ('reclaimed_stage_drops_v1', '1')")
    for g in GYMS:
        existing_g = cur.execute("SELECT id, max_hp FROM gyms WHERE id = ?", (g["id"],)).fetchone()
        if not existing_g:
            cur.execute(
                "INSERT INTO gyms (id, current_hp, max_hp, status, round_no) VALUES (?, ?, ?, 'active', 1)",
                (g["id"], g["max_hp"], g["max_hp"]),
            )
        elif existing_g["max_hp"] != g["max_hp"]:
            cur.execute(
                "UPDATE gyms SET current_hp = ?, max_hp = ?, status = 'active' WHERE id = ?",
                (g["max_hp"], g["max_hp"], g["id"]),
            )
    if cur.execute("SELECT COUNT(*) as c FROM students").fetchone()["c"] == 0:
        for seat_no, name in NAMED_STUDENTS:
            sid = f"s{seat_no:02d}"
            token = secrets.token_urlsafe(8)
            cur.execute(
                "INSERT INTO students (id, seat_no, name, token, gold) VALUES (?, ?, ?, ?, 35)",
                (sid, seat_no, name, token),
            )
    all_pets = list(PETS.keys())
    all_exps = {pid: LEVEL_EXP_TABLE[PETS[pid].get("max_level", MAX_LEVEL)] for pid in all_pets}
    ho_row = cur.execute("SELECT id, pet_id FROM students WHERE seat_no = 15 OR name = 'ho'").fetchone()
    if not ho_row:
        all_items = list(ITEMS.keys())
        all_room = list(ROOM_ITEMS.keys())
        all_cleared = {s["id"]: len(s["questions"]) for s in STAGES}
        all_chests = [c["id"] for c in MAP_CHESTS]
        all_badges = [g["badge_name"] for g in GYMS]
        all_balls = {"poke_ball": 10, "great_ball": 10, "master_ball": 10}
        cur.execute(
            """
            INSERT INTO students (
                id, seat_no, name, token, pin, pet_id, pet_exp, pet_exps_json, total_correct,
                unlocked_pets_json, gold, inventory_json, equipped_json, balls_json,
                room_owned_json, room_placed_json, cleared_stages_json, opened_chests_json, badges_json,
                pos_x, pos_y
            ) VALUES (?, 15, 'ho', ?, NULL, 'ember_ram', ?, ?, 100, ?, 99999, ?, ?, ?, ?, ?, ?, ?, ?, 18, 13)
            """,
            (
                "s15",
                secrets.token_urlsafe(8),
                all_exps["ember_ram"],
                json.dumps(all_exps),
                json.dumps(all_pets),
                json.dumps(all_items),
                json.dumps(["champion_crown", "wind_boots"]),
                json.dumps(all_balls),
                json.dumps(all_room),
                json.dumps(all_room),
                json.dumps(all_cleared),
                json.dumps(all_chests),
                json.dumps(all_badges),
            ),
        )
    else:
        cur_pet = ho_row["pet_id"] or "ember_ram"
        if cur_pet not in PETS:
            cur_pet = "ember_ram"
        all_items = list(ITEMS.keys())
        cur.execute(
            "UPDATE students SET pet_id = ?, unlocked_pets_json = ?, pet_exps_json = ?, pet_exp = ?, inventory_json = ?, gold = 99999 WHERE id = ?",
            (cur_pet, json.dumps(all_pets), json.dumps(all_exps), all_exps.get(cur_pet, LEVEL_EXP_TABLE[MAX_LEVEL]), json.dumps(all_items), ho_row["id"]),
        )
    # One-time idempotent migration to 74-monster sprite set (inherits level/EXP & preserves gold/items/progress)
    PET_ID_MIGRATION = {
        "flame_fox": "ember_ram", "char_lizard": "ember_ram",
        "aqua_turtle": "bubble_rabbit", "squirtle_shell": "bubble_rabbit", "ocean_whale": "bubble_rabbit",
        "leaf_sprout": "moss_bear", "bulba_seed": "moss_bear",
        "spark_chu": "volt_wolf", "ice_bird": "frost_fox",
        "bug_beetle": "prism_moth", "rock_golem": "rune_golem",
        "pidgy_sky": "vermilion_bird", "abra_psy": "sphinx_cat", "gastly_ghost": "lantern_fox",
        "metagross": "gear_beetle", "tyranitar": "venom_rex", "dragonite": "azure_dragon",
        "salamence": "crimson_mantis", "machamp": "martial_tiger",
        "scyther_blade": "crimson_mantis", "pinsir_horn": "gear_beetle",
        "gyarados_sea": "abyss_kraken", "lapras_sea": "aurora_owl", "aerodactyl_wing": "nocturne_bat",
        "kyogre": "eclipse_manta", "groudon": "xuanwu_tortoise", "lugia": "lugia_wing",
        "rayquaza": "rayquaza_sky", "dialga": "dialga_steel", "arceus": "arceus_gold",
    }
    if not cur.execute("SELECT value FROM settings WHERE key = 'migrated_74_monsters_v1'").fetchone():
        stu_rows = cur.execute("SELECT id, seat_no, pet_id, pet_exp, pet_exps_json, unlocked_pets_json FROM students WHERE seat_no <= 14").fetchall()
        for sr in stu_rows:
            old_pid = sr["pet_id"]
            new_pid = PET_ID_MIGRATION.get(old_pid, old_pid) if old_pid else None
            if new_pid and new_pid not in PETS:
                new_pid = "ember_ram"
            try:
                old_unlocked = json.loads(sr["unlocked_pets_json"] or "[]")
            except Exception:
                old_unlocked = []
            new_unlocked = []
            for p in old_unlocked:
                mp = PET_ID_MIGRATION.get(p, p)
                if mp in PETS and mp not in new_unlocked:
                    new_unlocked.append(mp)
            if new_pid and new_pid not in new_unlocked:
                new_unlocked.insert(0, new_pid)
            try:
                old_exps = json.loads(sr["pet_exps_json"] or "{}")
            except Exception:
                old_exps = {}
            new_exps = {}
            for k, v in old_exps.items():
                mk = PET_ID_MIGRATION.get(k, k)
                if mk in PETS:
                    new_exps[mk] = max(new_exps.get(mk, 0), int(v or 0))
            if new_pid:
                new_exps[new_pid] = max(new_exps.get(new_pid, 0), int(sr["pet_exp"] or 0))
            cur.execute(
                "UPDATE students SET pet_id = ?, pet_exp = ?, pet_exps_json = ?, unlocked_pets_json = ? WHERE id = ?",
                (new_pid, int(sr["pet_exp"] or 0), json.dumps(new_exps), json.dumps(new_unlocked), sr["id"]),
            )
        cur.execute("INSERT INTO settings (key, value) VALUES ('migrated_74_monsters_v1', 'done')")
        conn.commit()
    # One-time student inventory/gold/chest reset (for seats 1-14, clean baseline v3)
    if not cur.execute("SELECT value FROM settings WHERE key = 'reset_20261222_v3_clean'").fetchone():
        cur.execute(
            """
            UPDATE students
            SET gold = 35,
                inventory_json = '[]',
                equipped_json = '[]',
                room_owned_json = '[]',
                room_placed_json = '[]',
                opened_chests_json = '[]',
                balls_json = '{"poke_ball": 1, "great_ball": 0, "master_ball": 0}'
            WHERE seat_no <= 14
            """
        )
        cur.execute("INSERT INTO settings (key, value) VALUES ('reset_20261222_v3_clean', '1')")
    conn.commit()
    conn.close()


init_db()


def get_merged_stages() -> list[dict]:
    stages = copy.deepcopy(STAGES)
    conn = get_conn()
    rows = conn.execute("SELECT stage_id, q_index, q_json FROM custom_questions").fetchall()
    conn.close()
    overrides = {(r["stage_id"], r["q_index"]): json.loads(r["q_json"]) for r in rows}
    for s in stages:
        for idx in range(len(s["questions"])):
            if (s["id"], idx) in overrides:
                s["questions"][idx] = overrides[(s["id"], idx)]
    return stages


def get_pet_exps(row: sqlite3.Row) -> dict:
    try:
        m = json.loads(row["pet_exps_json"]) if row["pet_exps_json"] else {}
    except Exception:
        m = {}
    if row["pet_id"] and row["pet_id"] not in m:
        m[row["pet_id"]] = row["pet_exp"]
    return m


def serialize_student(row: sqlite3.Row, include_answered: bool = False) -> dict:
    inventory = json.loads(row["inventory_json"])
    equipped = json.loads(row["equipped_json"])
    balls = json.loads(row["balls_json"]) if row["balls_json"] else {"poke_ball": 0, "great_ball": 0, "master_ball": 0}
    room_owned = json.loads(row["room_owned_json"])
    room_placed = json.loads(row["room_placed_json"])
    unlocked_pets = json.loads(row["unlocked_pets_json"])
    if row["pet_id"] and row["pet_id"] not in unlocked_pets:
        unlocked_pets.append(row["pet_id"])
    pet_exps = get_pet_exps(row)
    for pid in unlocked_pets:
        if pid not in pet_exps:
            pet_exps[pid] = 0
    active_exp = pet_exps.get(row["pet_id"], 0) if row["pet_id"] else 0
    total_correct = row["total_correct"]
    max_pet_slots = sum(1 for t in PET_SLOT_THRESHOLDS if total_correct >= t)
    cleared = json.loads(row["cleared_stages_json"])
    chests = json.loads(row["opened_chests_json"])
    badges = json.loads(row["badges_json"])
    pet_stats = None
    if row["pet_id"] and row["pet_id"] in PETS:
        lv = compute_level_from_exp(active_exp, row["pet_id"])
        pet_stats = compute_pet_stats(row["pet_id"], lv, equipped)
    today = datetime.date.today()
    current_week = f"{today.isocalendar()[0]}-W{today.isocalendar()[1]:02d}"
    last_claim = row["last_weekly_claim"] if "last_weekly_claim" in row.keys() else None
    stage_pcts = json.loads(row["stage_pcts_json"]) if ("stage_pcts_json" in row.keys() and row["stage_pcts_json"]) else {}
    seat_no = row["seat_no"]
    if seat_no in (15, 16):
        map2_required_pct = 0
    elif seat_no in (1, 2, 4, 8, 10, 14):
        map2_required_pct = 60
    else:
        map2_required_pct = 85
    map1_ids = [s["id"] for s in STAGES if s.get("map_id", 1) == 1]
    map2_unlocked = (map2_required_pct == 0) or all(stage_pcts.get(sid, 0) >= map2_required_pct for sid in map1_ids)
    out = {
        "id": row["id"],
        "seat_no": row["seat_no"],
        "name": row["name"],
        "token": row["token"],
        "has_pin": bool(row["pin"]),
        "pet_id": row["pet_id"],
        "pet_exp": active_exp,
        "pet_exps": pet_exps,
        "total_correct": total_correct,
        "max_pet_slots": max_pet_slots,
        "unlocked_pets": unlocked_pets,
        "pet": pet_stats,
        "gold": row["gold"],
        "balls": balls,
        "inventory": inventory,
        "equipped": equipped,
        "room_owned": room_owned,
        "room_placed": room_placed,
        "cleared_stages": cleared,
        "stage_pcts": stage_pcts,
        "map2_required_pct": map2_required_pct,
        "map2_unlocked": map2_unlocked,
        "opened_chests": chests,
        "badges": badges,
        "pos_x": row["pos_x"],
        "pos_y": row["pos_y"],
        "weekly_claimed": last_claim == current_week,
    }
    if include_answered:
        conn = get_conn()
        arows = conn.execute(
            "SELECT DISTINCT question_text FROM answer_logs WHERE student_id = ?",
            (row["id"],),
        ).fetchall()
        conn.close()
        out["answered_questions"] = [r["question_text"] for r in arows if r["question_text"]]
    return out


def check_legendary_unlocks(
    unlocked_pets: list[str],
    pet_exps: dict,
    total_correct: int,
    cleared_stages: dict,
    badges: list[str],
) -> list[dict]:
    """Check if player reached any Legendary Pokémon unlock goal; grant at Lv.6."""
    newly_unlocked = []
    goals = {
        "eclipse_manta": total_correct >= 150 and len(badges) >= 3,
        "xuanwu_tortoise": len(cleared_stages) >= 11 and total_correct >= 180,
        "lugia_wing": total_correct >= 220 and len(unlocked_pets) >= 6,
        "rayquaza_sky": total_correct >= 260 and len(badges) >= 4,
        "dialga_steel": len(cleared_stages) >= 15 and total_correct >= 300,
    }
    for pid, met in goals.items():
        if met and pid not in unlocked_pets and pid in PETS:
            unlocked_pets.append(pid)
            pet_exps[pid] = max(pet_exps.get(pid, 0), LEVEL_EXP_TABLE[6])
            newly_unlocked.append({
                "pet_id": pid,
                "name": PETS[pid]["evolutions"][0]["name"],
                "goal": PETS[pid].get("unlock_goal", ""),
            })
    # Check cosmic arceus_gold after legendary unlocks
    if (
        total_correct >= 450
        and len(badges) >= 5
        and len(unlocked_pets) >= 12
        and len(cleared_stages) >= 18
        and "arceus_gold" not in unlocked_pets
        and "arceus_gold" in PETS
    ):
        unlocked_pets.append("arceus_gold")
        pet_exps["arceus_gold"] = max(pet_exps.get("arceus_gold", 0), LEVEL_EXP_TABLE[6])
        newly_unlocked.append({
            "pet_id": "arceus_gold",
            "name": PETS["arceus_gold"]["evolutions"][0]["name"],
            "goal": PETS["arceus_gold"].get("unlock_goal", ""),
        })
    return newly_unlocked


def get_student_by_token(token: str) -> sqlite3.Row:
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (token,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="找不到此學生帳號，請確認 QR Code 或重新登入")
    return row


class PinLoginReq(BaseModel):
    student_id: str
    pin: str


class SelectPetReq(BaseModel):
    token: str
    pet_id: str


class EquipReq(BaseModel):
    token: str
    item_id: str
    action: str


class BuyReq(BaseModel):
    token: str
    item_id: str


class RoomActionReq(BaseModel):
    token: str
    room_item_id: str


class MoveReq(BaseModel):
    token: str
    x: int
    y: int


class ChestReq(BaseModel):
    token: str
    chest_id: str


def _clamp_elapsed_sec(val: Optional[float]) -> Optional[float]:
    if val is None:
        return None
    try:
        v = float(val)
        if v <= 0:
            return None
        return round(max(0.2, min(600.0, v)), 1)
    except Exception:
        return None


class AnswerItem(BaseModel):
    question_index: int
    selected_option: int
    elapsed_sec: Optional[float] = None


class StageCompleteReq(BaseModel):
    token: str
    stage_id: str
    correct_count: int
    total_count: int
    won: bool
    monsters_defeated: int = 0
    answers: list[AnswerItem] = []


class GymAttackReq(BaseModel):
    token: str
    question_stage_id: str
    question_index: int
    selected_option: int
    elapsed_sec: Optional[float] = None


class CreateStudentReq(BaseModel):
    seat_no: int
    name: str


class EditStudentReq(BaseModel):
    seat_no: Optional[int] = None
    name: Optional[str] = None
    gold: Optional[int] = None
    pet_exp: Optional[int] = None
    reset_pin: bool = False


class EditQuestionReq(BaseModel):
    q: str
    options: list[str]
    ans: int
    exp: str


@app.get("/")
async def index_page():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/teacher")
async def teacher_page():
    return FileResponse(str(STATIC_DIR / "teacher.html"))


@app.get("/api/game-config")
async def game_config():
    return {
        "max_level": MAX_LEVEL,
        "pet_slot_thresholds": PET_SLOT_THRESHOLDS,
        "level_exp_table": LEVEL_EXP_TABLE,
        "pets": PETS,
        "balls": BALLS,
        "items": ITEMS,
        "room_items": ROOM_ITEMS,
        "stages": get_merged_stages(),
        "gyms": GYMS,
        "chests": MAP_CHESTS,
    }


@app.get("/api/auth/login")
async def login_by_token(token: str):
    row = get_student_by_token(token)
    return {"student": serialize_student(row, include_answered=True)}


@app.get("/api/auth/quick-list")
async def quick_student_list():
    conn = get_conn()
    rows = conn.execute("SELECT id, seat_no, name, token, pet_id, pin FROM students ORDER BY seat_no ASC").fetchall()
    conn.close()
    return {
        "students": [
            {
                "id": r["id"],
                "seat_no": r["seat_no"],
                "name": r["name"],
                "token": r["token"],
                "pet_id": r["pet_id"],
                "has_pin": bool(r["pin"]),
            }
            for r in rows
        ]
    }


@app.post("/api/auth/pin-login")
async def pin_login(req: PinLoginReq):
    if not re.match(r"^\d{4}$", req.pin):
        raise HTTPException(status_code=400, detail="密碼必須是 4 位數字喔！")
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE id = ?", (req.student_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到這位同學")

    created_new_pin = False
    if not row["pin"]:
        conn.execute("UPDATE students SET pin = ? WHERE id = ?", (req.pin, req.student_id))
        conn.commit()
        created_new_pin = True
        row = conn.execute("SELECT * FROM students WHERE id = ?", (req.student_id,)).fetchone()
    elif row["pin"] != req.pin:
        conn.close()
        raise HTTPException(status_code=401, detail="密碼錯誤！請再試一次，或請 coco 老師幫忙重設密碼")

    conn.close()
    return {"student": serialize_student(row, include_answered=True), "created_new_pin": created_new_pin}


@app.post("/api/pet/select")
async def select_starter_pet(req: SelectPetReq):
    if req.pet_id not in PETS:
        raise HTTPException(status_code=400, detail="無效的寵物選擇")
    if not PETS[req.pet_id].get("is_starter"):
        raise HTTPException(status_code=400, detail="此寶可夢無法在開局直接選擇，必須透過對戰收服或達成目標解鎖！")
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    unlocked = json.loads(row["unlocked_pets_json"])
    if row["pet_id"] or len(unlocked) >= 1:
        conn.close()
        raise HTTPException(status_code=400, detail="初始夥伴已經選擇過了，不能再重新選擇喔！請透過對戰收服新夥伴。")

    unlocked = [req.pet_id]

    pet_exps = get_pet_exps(row)
    if req.pet_id not in pet_exps:
        pet_exps[req.pet_id] = 0
    new_active_exp = pet_exps[req.pet_id]

    conn.execute(
        "UPDATE students SET pet_id = ?, pet_exp = ?, pet_exps_json = ?, unlocked_pets_json = ? WHERE token = ?",
        (req.pet_id, new_active_exp, json.dumps(pet_exps), json.dumps(unlocked), req.token),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    return {"student": serialize_student(updated)}


@app.post("/api/pet/switch")
async def switch_pet(req: SelectPetReq):
    if req.pet_id not in PETS:
        raise HTTPException(status_code=400, detail="無效的寵物")
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    unlocked = json.loads(row["unlocked_pets_json"])
    if req.pet_id not in unlocked:
        conn.close()
        raise HTTPException(status_code=400, detail="尚未解鎖這隻寵物喔！")
    pet_exps = get_pet_exps(row)
    new_exp = pet_exps.get(req.pet_id, 0)
    conn.execute(
        "UPDATE students SET pet_id = ?, pet_exp = ?, pet_exps_json = ? WHERE token = ?",
        (req.pet_id, new_exp, json.dumps(pet_exps), req.token),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    return {"student": serialize_student(updated)}


@app.post("/api/pet/equip")
async def equip_item(req: EquipReq):
    if req.item_id not in ITEMS:
        raise HTTPException(status_code=400, detail="無效的道具")
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    inventory = json.loads(row["inventory_json"])
    equipped = json.loads(row["equipped_json"])

    if req.action == "equip":
        if req.item_id not in inventory:
            conn.close()
            raise HTTPException(status_code=400, detail="你還沒有這個道具")
        is_costume = bool(ITEMS[req.item_id].get("is_costume"))
        if is_costume:
            equipped = [req.item_id]
        else:
            if any(ITEMS.get(x, {}).get("is_costume") for x in equipped):
                conn.close()
                raise HTTPException(status_code=400, detail="穿著特殊裝扮時無法配戴一般道具！請先卸下特殊裝扮。")
            if req.item_id not in equipped:
                if len(equipped) >= 2:
                    equipped.pop(0)
                equipped.append(req.item_id)
    elif req.action == "unequip":
        equipped = [x for x in equipped if x != req.item_id]

    conn.execute("UPDATE students SET equipped_json = ? WHERE token = ?", (json.dumps(equipped), req.token))
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    return {"student": serialize_student(updated)}


class BuyBallReq(BaseModel):
    token: str
    ball_id: str


class CatchPetReq(BaseModel):
    token: str
    ball_id: str
    target_pet_id: str


class SellPetReq(BaseModel):
    token: str
    pet_id: str


@app.post("/api/shop/buy-ball")
async def buy_ball(req: BuyBallReq):
    ball = BALLS.get(req.ball_id)
    if not ball:
        raise HTTPException(status_code=400, detail="無效的精靈球")
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    if row["gold"] < ball["price"]:
        conn.close()
        raise HTTPException(status_code=400, detail="金幣不足！")
    balls = json.loads(row["balls_json"]) if row["balls_json"] else {"poke_ball": 0, "great_ball": 0, "master_ball": 0}
    balls[req.ball_id] = balls.get(req.ball_id, 0) + 1
    conn.execute(
        "UPDATE students SET gold = ?, balls_json = ? WHERE token = ?",
        (row["gold"] - ball["price"], json.dumps(balls), req.token),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    return {"student": serialize_student(updated), "bought": ball}


@app.post("/api/pet/catch")
async def catch_pet(req: CatchPetReq):
    ball = BALLS.get(req.ball_id)
    if not ball or req.target_pet_id not in PETS:
        raise HTTPException(status_code=400, detail="無效的收服請求")
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    balls = json.loads(row["balls_json"]) if row["balls_json"] else {}
    if balls.get(req.ball_id, 0) <= 0:
        conn.close()
        raise HTTPException(status_code=400, detail=f"你的{ball['name']}用完了！請到商店購買")

    balls[req.ball_id] -= 1
    target_pet = PETS[req.target_pet_id]
    rarity = target_pet.get("rarity", "normal")
    if rarity == "cosmic":
        catch_rate = max(1, ball.get("legend_rate", ball["rate"]) // 3)
    elif rarity == "legendary":
        catch_rate = ball.get("legend_rate", ball["rate"])
    elif rarity == "rare":
        catch_rate = ball.get("rare_rate", ball["rate"])
    else:
        catch_rate = ball["rate"]
    caught = random.randint(1, 100) <= catch_rate
    unlocked = json.loads(row["unlocked_pets_json"])
    pet_exps = get_pet_exps(row)
    already_owned = req.target_pet_id in unlocked
    bonus_exp = 0
    bonus_gold = 0
    caught_level = 1
    new_active_exp = row["pet_exp"]
    newly_unlocked_legendaries = []
    if caught:
        if target_pet.get("min_level", 1) >= 6:
            caught_level = 6
        else:
            # 75% chance for wild Pokemon to be Lv.2~5, 25% chance Lv.1
            caught_level = random.choice([1, 2, 2, 3, 3, 4, 4, 5])
        if not already_owned:
            unlocked.append(req.target_pet_id)
            pet_exps[req.target_pet_id] = LEVEL_EXP_TABLE[caught_level]
            cleared = json.loads(row["cleared_stages_json"])
            badges = json.loads(row["badges_json"])
            newly_unlocked_legendaries = check_legendary_unlocks(unlocked, pet_exps, row["total_correct"], cleared, badges)
        else:
            bonus_exp = 20 + (caught_level - 1) * 5
            bonus_gold = 15 + (caught_level - 1) * 3
            active_max_lv = get_pet_max_level(row["pet_id"])
            new_active_exp = min(LEVEL_EXP_TABLE[active_max_lv] + 200, row["pet_exp"] + bonus_exp)
            if row["pet_id"]:
                pet_exps[row["pet_id"]] = new_active_exp

    conn.execute(
        "UPDATE students SET balls_json = ?, unlocked_pets_json = ?, pet_exps_json = ?, pet_exp = ?, gold = ? WHERE token = ?",
        (json.dumps(balls), json.dumps(unlocked), json.dumps(pet_exps), new_active_exp, row["gold"] + bonus_gold, req.token),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    pet_name = target_pet["evolutions"][0]["name"]
    return {
        "caught": caught,
        "caught_level": caught_level,
        "already_owned": already_owned,
        "bonus_exp": bonus_exp,
        "bonus_gold": bonus_gold,
        "pet_name": pet_name,
        "ball_name": ball["name"],
        "newly_unlocked_legendaries": newly_unlocked_legendaries,
        "student": serialize_student(updated),
    }


def compute_pet_sell_price(exp: int, pet_id: str | None = None) -> int:
    lv = compute_level_from_exp(exp, pet_id)
    # Lv.1 = 50 gold, Lv.10 = 120 gold, linear increase capped at 120
    return min(120, 50 + round((lv - 1) * 70 / 9))


@app.post("/api/pet/sell")
async def sell_pet(req: SellPetReq):
    if req.pet_id not in PETS:
        raise HTTPException(status_code=400, detail="無效的寵物")
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    unlocked = [p for p in json.loads(row["unlocked_pets_json"]) if p in PETS]
    if req.pet_id not in unlocked:
        conn.close()
        raise HTTPException(status_code=400, detail="你沒有這隻寵物")
    if len(unlocked) <= 1:
        conn.close()
        raise HTTPException(status_code=400, detail="至少要保留 1 隻夥伴寵物，不能賣掉最後一隻喔！")

    pet_exps = get_pet_exps(row)
    sell_gold = compute_pet_sell_price(pet_exps.get(req.pet_id, 0), req.pet_id)
    unlocked = [p for p in unlocked if p != req.pet_id]
    pet_exps.pop(req.pet_id, None)
    new_active = row["pet_id"]
    if new_active == req.pet_id:
        new_active = unlocked[0]
    new_active_exp = pet_exps.get(new_active, 0)

    conn.execute(
        "UPDATE students SET unlocked_pets_json = ?, pet_id = ?, pet_exp = ?, pet_exps_json = ?, gold = ? WHERE token = ?",
        (json.dumps(unlocked), new_active, new_active_exp, json.dumps(pet_exps), row["gold"] + sell_gold, req.token),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    return {"sold_gold": sell_gold, "pet_name": PETS[req.pet_id]["evolutions"][0]["name"], "student": serialize_student(updated)}


class TokenReq(BaseModel):
    token: str


class SaveSyncReq(BaseModel):
    token: str
    pet_id: Optional[str] = None
    pet_exp: int = 0
    pet_exps: dict = {}
    total_correct: int = 0
    unlocked_pets: list[str] = []
    gold: int = 35
    balls: dict = {"poke_ball": 1, "great_ball": 0, "master_ball": 0}
    inventory: list[str] = []
    equipped: list[str] = []
    room_owned: list[str] = []
    room_placed: list[str] = []
    cleared_stages: dict = {}
    opened_chests: list[str] = []
    badges: list[str] = []
    pos_x: int = 18
    pos_y: int = 13


@app.post("/api/save/sync")
async def sync_save(req: SaveSyncReq):
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    # Only restore/overwrite if client snapshot has progress (and server is fresh OR client saves current state)
    valid_unlocked = [p for p in req.unlocked_pets if p in PETS]
    if not valid_unlocked:
        valid_unlocked = [p for p in json.loads(row["unlocked_pets_json"]) if p in PETS]
    valid_pet_id = row["pet_id"] if row["pet_id"] in PETS else (req.pet_id if req.pet_id in PETS else (valid_unlocked[0] if valid_unlocked else None))
    if valid_pet_id and valid_pet_id not in valid_unlocked:
        valid_unlocked.append(valid_pet_id)
    valid_exps = {k: int(v) for k, v in req.pet_exps.items() if k in PETS}
    valid_inv = [i for i in req.inventory if i in ITEMS]
    raw_eq = [i for i in req.equipped if i in valid_inv]
    costume_eq = [i for i in raw_eq if ITEMS[i].get("is_costume")]
    valid_eq = [costume_eq[-1]] if costume_eq else raw_eq[:2]
    valid_room_owned = [r for r in req.room_owned if r in ROOM_ITEMS]
    valid_room_placed = [r for r in req.room_placed if r in valid_room_owned]
    conn.execute(
        """
        UPDATE students
        SET pet_id = ?, pet_exp = ?, pet_exps_json = ?, total_correct = ?,
            unlocked_pets_json = ?, gold = ?, balls_json = ?, inventory_json = ?, equipped_json = ?,
            room_owned_json = ?, room_placed_json = ?, cleared_stages_json = ?,
            opened_chests_json = ?, badges_json = ?, pos_x = ?, pos_y = ?
        WHERE token = ?
        """,
        (
            valid_pet_id,
            max(0, req.pet_exp),
            json.dumps(valid_exps),
            max(0, req.total_correct),
            json.dumps(valid_unlocked),
            max(0, req.gold),
            json.dumps(req.balls),
            json.dumps(valid_inv),
            json.dumps(valid_eq),
            json.dumps(valid_room_owned),
            json.dumps(valid_room_placed),
            json.dumps(req.cleared_stages),
            json.dumps(req.opened_chests),
            json.dumps(req.badges),
            req.pos_x,
            req.pos_y,
            req.token,
        ),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    return {"saved": True, "student": serialize_student(updated, include_answered=True)}


@app.post("/api/lobby/claim-weekly")
async def claim_weekly_gift(req: TokenReq):
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    today = datetime.date.today()
    week_key = f"{today.isocalendar()[0]}-W{today.isocalendar()[1]:02d}"
    if row["last_weekly_claim"] == week_key:
        conn.close()
        raise HTTPException(status_code=400, detail="本週的補給球已經領過囉！下週再來找我吧～")
    balls = json.loads(row["balls_json"]) if row["balls_json"] else {"poke_ball": 0, "great_ball": 0, "master_ball": 0}
    balls["great_ball"] = balls.get("great_ball", 0) + 1
    balls["poke_ball"] = balls.get("poke_ball", 0) + 2
    new_gold = row["gold"] + 25
    conn.execute(
        "UPDATE students SET balls_json = ?, gold = ?, last_weekly_claim = ? WHERE token = ?",
        (json.dumps(balls), new_gold, week_key, req.token),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    return {
        "week_key": week_key,
        "gift": "菁英球 ×1 ＋ 一般球 ×2 ＋ 25 金幣",
        "student": serialize_student(updated),
    }


@app.post("/api/shop/buy")
async def buy_item(req: BuyReq):
    item = ITEMS.get(req.item_id)
    if not item:
        raise HTTPException(status_code=400, detail="商品不存在")
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    inventory = json.loads(row["inventory_json"])
    if req.item_id in inventory:
        conn.close()
        raise HTTPException(status_code=400, detail="你已經擁有這個道具了！")
    if row["gold"] < item["price"]:
        conn.close()
        raise HTTPException(status_code=400, detail="金幣不足！")
    inventory.append(req.item_id)
    purchased = json.loads(row["purchased_items_json"]) if ("purchased_items_json" in row.keys() and row["purchased_items_json"]) else []
    if req.item_id not in purchased:
        purchased.append(req.item_id)
    new_gold = row["gold"] - item["price"]
    conn.execute(
        "UPDATE students SET gold = ?, inventory_json = ?, purchased_items_json = ? WHERE token = ?",
        (new_gold, json.dumps(inventory), json.dumps(purchased), req.token),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    return {"student": serialize_student(updated), "bought": item}


GACHA_COST = 30
GACHA_MIN_CORRECT = 200
# Weights in 0.001% units (100001 total)
GACHA_POOL = [
    {"id": "poke_ball",     "kind": "ball", "ball_id": "poke_ball",   "label": "🔴 一般球 ×1",       "weight": 80000, "pct": "80%"},
    {"id": "great_ball",    "kind": "ball", "ball_id": "great_ball",  "label": "🔵 菁英球 ×1",       "weight": 3000,  "pct": "3%"},
    {"id": "master_ball",   "kind": "ball", "ball_id": "master_ball", "label": "🟣 大師球 ×1",       "weight": 800,   "pct": "0.8%"},
    {"id": "gold_50",       "kind": "gold", "amount": 50,             "label": "🪙 50 金幣",          "weight": 10000, "pct": "10%"},
    {"id": "item_common",   "kind": "item_rarity", "rarity": "普通",  "label": "🎁 普通道具",         "weight": 1000,  "pct": "1%"},
    {"id": "item_rare",     "kind": "item_rarity", "rarity": "稀有",  "label": "💎 稀有道具",         "weight": 600,   "pct": "0.6%"},
    {"id": "item_epic",     "kind": "item_rarity", "rarity": "史詩",  "label": "⚡ 史詩道具",         "weight": 400,   "pct": "0.4%"},
    {"id": "item_legend",   "kind": "item_rarity", "rarity": "傳說",  "label": "👑 傳說道具",         "weight": 200,   "pct": "0.2%"},
    {"id": "costume_mecha", "kind": "item_id", "item_id": "costume_mecha", "label": "🤖 機甲戰神裝甲", "weight": 1,   "pct": "0.001%"},
    {"id": "gold_100",      "kind": "gold", "amount": 100,            "label": "💰 100 金幣",         "weight": 3000,  "pct": "3%"},
    {"id": "gold_120",      "kind": "gold", "amount": 120,            "label": "💎 120 金幣",         "weight": 1000,  "pct": "1%"},
]
GACHA_TOTAL_WEIGHT = sum(x["weight"] for x in GACHA_POOL)


def roll_gacha_prize() -> dict:
    r = secrets.randbelow(GACHA_TOTAL_WEIGHT)
    acc = 0
    for entry in GACHA_POOL:
        acc += entry["weight"]
        if r < acc:
            return entry
    return GACHA_POOL[0]


@app.post("/api/gacha/draw")
async def draw_gacha(req: TokenReq):
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    if row["seat_no"] not in (15, 16) and row["total_correct"] < GACHA_MIN_CORRECT:
        conn.close()
        raise HTTPException(
            status_code=400,
            detail=f"需要累積答對 {GACHA_MIN_CORRECT} 題才能抽扭蛋喔！（目前 {row['total_correct']} / {GACHA_MIN_CORRECT} 題）",
        )
    if row["gold"] < GACHA_COST:
        conn.close()
        raise HTTPException(status_code=400, detail=f"金幣不足！抽一次需要 {GACHA_COST} 金幣。")

    new_gold = row["gold"] - GACHA_COST
    balls = json.loads(row["balls_json"]) if row["balls_json"] else {"poke_ball": 0, "great_ball": 0, "master_ball": 0}
    inventory = json.loads(row["inventory_json"])
    purchased = json.loads(row["purchased_items_json"]) if ("purchased_items_json" in row.keys() and row["purchased_items_json"]) else []

    entry = roll_gacha_prize()
    prize_info = {"id": entry["id"], "kind": entry["kind"], "label": entry["label"], "pct": entry["pct"], "duplicate_gold": 0}

    if entry["kind"] == "ball":
        bid = entry["ball_id"]
        balls[bid] = balls.get(bid, 0) + 1
        bdef = BALLS[bid]
        prize_info["name"] = bdef["name"]
        prize_info["icon"] = bdef["icon"]
        prize_info["detail"] = f"獲得 {bdef['icon']} {bdef['name']} ×1！"
    elif entry["kind"] == "gold":
        amt = entry["amount"]
        new_gold += amt
        prize_info["name"] = f"{amt} 金幣"
        prize_info["icon"] = "💰"
        prize_info["amount"] = amt
        prize_info["detail"] = f"恭喜獲得 💰 {amt} 金幣！"
    else:
        if entry["kind"] == "item_id":
            pool = [entry["item_id"]]
        else:
            pool = [k for k, v in ITEMS.items() if v.get("rarity") == entry["rarity"]]
        unowned = [iid for iid in pool if iid not in inventory]
        chosen_id = secrets.choice(unowned) if unowned else secrets.choice(pool)
        item = ITEMS[chosen_id]
        prize_info["item_id"] = chosen_id
        prize_info["name"] = item["name"]
        prize_info["icon"] = item["icon"]
        if chosen_id not in inventory:
            inventory.append(chosen_id)
            if chosen_id not in purchased:
                purchased.append(chosen_id)
            prize_info["detail"] = f"恭喜獲得 {item['icon']} {item['name']}（{item['rarity']}）！"
        else:
            comp = max(35, item["price"] // 2)
            new_gold += comp
            prize_info["duplicate_gold"] = comp
            prize_info["detail"] = f"抽中 {item['icon']} {item['name']}（已擁有），自動折換為 💰 {comp} 金幣！"

    conn.execute(
        "UPDATE students SET gold = ?, balls_json = ?, inventory_json = ?, purchased_items_json = ? WHERE token = ?",
        (new_gold, json.dumps(balls), json.dumps(inventory), json.dumps(purchased), req.token),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    return {
        "prize": prize_info,
        "student": serialize_student(updated),
        "gacha_cost": GACHA_COST,
        "gacha_min_correct": GACHA_MIN_CORRECT,
    }


# ====== Room Decorations API ======
@app.post("/api/room/buy")
async def buy_room_item(req: RoomActionReq):
    item = ROOM_ITEMS.get(req.room_item_id)
    if not item:
        raise HTTPException(status_code=400, detail="房間裝飾品不存在")
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    owned = json.loads(row["room_owned_json"])
    placed = json.loads(row["room_placed_json"])
    if req.room_item_id in owned:
        conn.close()
        raise HTTPException(status_code=400, detail="你已經買過這個裝飾品了！")
    if row["gold"] < item["price"]:
        conn.close()
        raise HTTPException(status_code=400, detail="金幣不足！多去挑戰關卡賺金幣吧！")
    owned.append(req.room_item_id)
    if req.room_item_id not in placed:
        placed.append(req.room_item_id)
    conn.execute(
        "UPDATE students SET gold = ?, room_owned_json = ?, room_placed_json = ? WHERE token = ?",
        (row["gold"] - item["price"], json.dumps(owned), json.dumps(placed), req.token),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    return {"student": serialize_student(updated), "bought": item}


@app.post("/api/room/toggle")
async def toggle_room_item(req: RoomActionReq):
    if req.room_item_id not in ROOM_ITEMS:
        raise HTTPException(status_code=400, detail="裝飾品不存在")
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    owned = json.loads(row["room_owned_json"])
    placed = json.loads(row["room_placed_json"])
    if req.room_item_id not in owned:
        conn.close()
        raise HTTPException(status_code=400, detail="尚未購買這個裝飾品")
    if req.room_item_id in placed:
        placed = [x for x in placed if x != req.room_item_id]
    else:
        placed.append(req.room_item_id)
    conn.execute("UPDATE students SET room_placed_json = ? WHERE token = ?", (json.dumps(placed), req.token))
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    return {"student": serialize_student(updated)}


@app.post("/api/player/move")
async def save_move(req: MoveReq):
    conn = get_conn()
    conn.execute("UPDATE students SET pos_x = ?, pos_y = ? WHERE token = ?", (req.x, req.y, req.token))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/api/chest/open")
async def open_chest(req: ChestReq):
    chest = next((c for c in MAP_CHESTS if c["id"] == req.chest_id), None)
    if not chest:
        raise HTTPException(status_code=404, detail="寶箱不存在")
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    opened = json.loads(row["opened_chests_json"])
    if req.chest_id in opened:
        conn.close()
        return {"already_opened": True, "student": serialize_student(row)}
    opened.append(req.chest_id)
    inventory = json.loads(row["inventory_json"])
    got_item = None
    if chest["item_id"] not in inventory:
        inventory.append(chest["item_id"])
        got_item = ITEMS[chest["item_id"]]
    new_gold = row["gold"] + chest["gold"]
    conn.execute(
        "UPDATE students SET gold = ?, inventory_json = ?, opened_chests_json = ? WHERE token = ?",
        (new_gold, json.dumps(inventory), json.dumps(opened), req.token),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    return {"already_opened": False, "gold": chest["gold"], "item": got_item, "student": serialize_student(updated)}


class EncounterCompleteReq(BaseModel):
    token: str
    answers: list[AnswerItem]


def _get_student_answered_set(token: str) -> set[str]:
    if not token:
        return set()
    conn = get_conn()
    srow = conn.execute("SELECT id FROM students WHERE token = ?", (token,)).fetchone()
    if not srow:
        conn.close()
        return set()
    rows = conn.execute(
        "SELECT DISTINCT question_text FROM answer_logs WHERE student_id = ?",
        (srow["id"],),
    ).fetchall()
    conn.close()
    return {(r["question_text"] or "").strip() for r in rows if r["question_text"]}


@app.get("/api/encounter/random")
async def get_random_encounter(token: str = ""):
    count = random.choice([1, 2])
    done_set = _get_student_answered_set(token)
    avail = [i for i, q in enumerate(RANDOM_QUESTIONS) if q["q"].strip() not in done_set]
    pool = avail if len(avail) >= count else (avail + [i for i in range(len(RANDOM_QUESTIONS)) if i not in avail])
    indices = random.sample(pool[: max(count, len(avail))], count) if len(avail) >= count else random.sample(range(len(RANDOM_QUESTIONS)), count)
    if len(avail) > 0 and len(avail) < count:
        indices = avail
    questions = []
    for idx in indices:
        q = RANDOM_QUESTIONS[idx]
        questions.append({
            "q_index": idx,
            "subject": q["subject"],
            "q": q["q"],
            "options": q["options"],
            "ans": q["ans"],
            "exp": q["exp"],
        })
    return {"questions": questions}


class NpcQuestCompleteReq(BaseModel):
    token: str
    npc_name: str
    question_index: int
    selected_option: int
    elapsed_sec: Optional[float] = None


@app.get("/api/npc/quest")
async def get_npc_quest(token: str = ""):
    done_set = _get_student_answered_set(token)
    avail = [i for i, q in enumerate(RANDOM_QUESTIONS) if q["q"].strip() not in done_set]
    idx = random.choice(avail) if avail else random.randrange(len(RANDOM_QUESTIONS))
    q = RANDOM_QUESTIONS[idx]
    return {
        "question": {
            "q_index": idx,
            "subject": q["subject"],
            "q": q["q"],
            "options": q["options"],
            "ans": q["ans"],
            "exp": q["exp"],
        },
        "reward_gold": 25,
        "reward_exp": 35,
    }


@app.post("/api/npc/quest/complete")
async def complete_npc_quest(req: NpcQuestCompleteReq):
    if not (0 <= req.question_index < len(RANDOM_QUESTIONS)):
        raise HTTPException(status_code=400, detail="無效的任務題目")
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    if not row["pet_id"]:
        conn.close()
        raise HTTPException(status_code=400, detail="請先選擇夥伴寵物")

    q_obj = RANDOM_QUESTIONS[req.question_index]
    is_cor = req.selected_option == q_obj["ans"]
    sel_txt = q_obj["options"][req.selected_option] if 0 <= req.selected_option < len(q_obj["options"]) else "?"
    conn.execute(
        """
        INSERT INTO answer_logs (student_id, student_name, stage_id, stage_title, question_text, selected_text, correct_text, is_correct, created_at, elapsed_sec)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (row["id"], row["name"], "npc_quest", f"NPC任務:{req.npc_name}", q_obj["q"], sel_txt, q_obj["options"][q_obj["ans"]], 1 if is_cor else 0, time.time(), _clamp_elapsed_sec(req.elapsed_sec)),
    )

    old_lv = compute_level_from_exp(row["pet_exp"], row["pet_id"])
    old_evo = get_pet_evolution(row["pet_id"], old_lv)["stage"]
    equipped = json.loads(row["equipped_json"])
    stats = compute_pet_stats(row["pet_id"], old_lv, equipped)

    base_exp = 35 if is_cor else 10
    gained_exp = int(round(base_exp * (1 + stats["exp_pct"] / 100.0)))
    gained_gold = 25 if is_cor else 6

    new_total = row["total_correct"] + (1 if is_cor else 0)
    max_lv = get_pet_max_level(row["pet_id"])
    new_exp = min(LEVEL_EXP_TABLE[max_lv] + 200, row["pet_exp"] + gained_exp)
    new_lv = compute_level_from_exp(new_exp, row["pet_id"])
    new_evo_info = get_pet_evolution(row["pet_id"], new_lv)
    evolved = new_evo_info["stage"] > old_evo

    pet_exps = get_pet_exps(row)
    pet_exps[row["pet_id"]] = new_exp
    unlocked = json.loads(row["unlocked_pets_json"])
    cleared = json.loads(row["cleared_stages_json"])
    badges = json.loads(row["badges_json"])
    newly_unlocked_legendaries = check_legendary_unlocks(unlocked, pet_exps, new_total, cleared, badges)

    conn.execute(
        "UPDATE students SET pet_exp = ?, pet_exps_json = ?, unlocked_pets_json = ?, total_correct = ?, gold = ? WHERE token = ?",
        (new_exp, json.dumps(pet_exps), json.dumps(unlocked), new_total, row["gold"] + gained_gold, req.token),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()
    return {
        "correct": is_cor,
        "explanation": q_obj["exp"],
        "gained_exp": gained_exp,
        "gained_gold": gained_gold,
        "old_level": old_lv,
        "new_level": new_lv,
        "evolved": evolved,
        "new_evolution": new_evo_info if evolved else None,
        "newly_unlocked_legendaries": newly_unlocked_legendaries,
        "student": serialize_student(updated),
    }


@app.post("/api/encounter/complete")
async def complete_random_encounter(req: EncounterCompleteReq):
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    if not row["pet_id"]:
        conn.close()
        raise HTTPException(status_code=400, detail="請先選擇夥伴寵物")

    now_ts = time.time()
    correct_count = 0
    for a in req.answers:
        if 0 <= a.question_index < len(RANDOM_QUESTIONS):
            q_obj = RANDOM_QUESTIONS[a.question_index]
            is_cor = 1 if a.selected_option == q_obj["ans"] else 0
            if is_cor:
                correct_count += 1
            sel_txt = q_obj["options"][a.selected_option] if 0 <= a.selected_option < len(q_obj["options"]) else "?"
            conn.execute(
                """
                INSERT INTO answer_logs (student_id, student_name, stage_id, stage_title, question_text, selected_text, correct_text, is_correct, created_at, elapsed_sec)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (row["id"], row["name"], "random", q_obj["subject"], q_obj["q"], sel_txt, q_obj["options"][q_obj["ans"]], is_cor, now_ts, _clamp_elapsed_sec(a.elapsed_sec)),
            )

    old_lv = compute_level_from_exp(row["pet_exp"], row["pet_id"])
    old_evo = get_pet_evolution(row["pet_id"], old_lv)["stage"]
    equipped = json.loads(row["equipped_json"])
    stats = compute_pet_stats(row["pet_id"], old_lv, equipped)

    gained_exp = int(round((correct_count * 12) * (1 + stats["exp_pct"] / 100.0)))
    gained_gold = correct_count * 8

    old_total = row["total_correct"]
    new_total = old_total + correct_count
    old_slots = sum(1 for t in PET_SLOT_THRESHOLDS if old_total >= t)
    new_slots = sum(1 for t in PET_SLOT_THRESHOLDS if new_total >= t)
    newly_unlocked_slot = new_slots if new_slots > old_slots else None

    max_lv = get_pet_max_level(row["pet_id"])
    new_exp = min(LEVEL_EXP_TABLE[max_lv] + 200, row["pet_exp"] + gained_exp)
    new_lv = compute_level_from_exp(new_exp, row["pet_id"])
    new_evo_info = get_pet_evolution(row["pet_id"], new_lv)
    evolved = new_evo_info["stage"] > old_evo
    pet_exps = get_pet_exps(row)
    pet_exps[row["pet_id"]] = new_exp

    unlocked = json.loads(row["unlocked_pets_json"])
    cleared = json.loads(row["cleared_stages_json"])
    badges = json.loads(row["badges_json"])
    newly_unlocked_legendaries = check_legendary_unlocks(unlocked, pet_exps, new_total, cleared, badges)

    conn.execute(
        "UPDATE students SET pet_exp = ?, pet_exps_json = ?, unlocked_pets_json = ?, total_correct = ?, gold = ? WHERE token = ?",
        (new_exp, json.dumps(pet_exps), json.dumps(unlocked), new_total, row["gold"] + gained_gold, req.token),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()

    return {
        "correct_count": correct_count,
        "total_count": len(req.answers),
        "gained_exp": gained_exp,
        "gained_gold": gained_gold,
        "old_level": old_lv,
        "new_level": new_lv,
        "evolved": evolved,
        "new_evolution": new_evo_info if evolved else None,
        "newly_unlocked_slot": newly_unlocked_slot,
        "newly_unlocked_legendaries": newly_unlocked_legendaries,
        "student": serialize_student(updated, include_answered=True),
    }


@app.post("/api/stage/complete")
async def complete_stage(req: StageCompleteReq):
    stages = get_merged_stages()
    stage = next((s for s in stages if s["id"] == req.stage_id), None)
    if not stage:
        raise HTTPException(status_code=404, detail="關卡不存在")
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    if not row["pet_id"]:
        conn.close()
        raise HTTPException(status_code=400, detail="請先選擇夥伴寵物")

    # Log each answered question for teacher coco!
    now_ts = time.time()
    for ans_item in req.answers:
        if 0 <= ans_item.question_index < len(stage["questions"]):
            q_obj = stage["questions"][ans_item.question_index]
            sel_txt = q_obj["options"][ans_item.selected_option] if 0 <= ans_item.selected_option < len(q_obj["options"]) else "?"
            cor_txt = q_obj["options"][q_obj["ans"]]
            is_cor = 1 if ans_item.selected_option == q_obj["ans"] else 0
            conn.execute(
                """
                INSERT INTO answer_logs (student_id, student_name, stage_id, stage_title, question_text, selected_text, correct_text, is_correct, created_at, elapsed_sec)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (row["id"], row["name"], stage["id"], f"{stage['subject']} {stage['lesson']}", q_obj["q"], sel_txt, cor_txt, is_cor, now_ts, _clamp_elapsed_sec(ans_item.elapsed_sec)),
            )

    old_lv = compute_level_from_exp(row["pet_exp"], row["pet_id"])
    old_evo = get_pet_evolution(row["pet_id"], old_lv)["stage"]
    equipped = json.loads(row["equipped_json"])
    stats = compute_pet_stats(row["pet_id"], old_lv, equipped)

    old_total_correct = row["total_correct"]
    new_total_correct = old_total_correct + max(0, req.correct_count)
    old_slots = sum(1 for t in PET_SLOT_THRESHOLDS if old_total_correct >= t)
    new_slots = sum(1 for t in PET_SLOT_THRESHOLDS if new_total_correct >= t)
    newly_unlocked_slot = new_slots if new_slots > old_slots else None

    ratio = req.correct_count / max(1, req.total_count)
    base_exp = (stage["reward_exp"] + req.monsters_defeated * 6) if req.won else int(stage["reward_exp"] * 0.25 * ratio)
    gained_exp = int(round(base_exp * (1 + stats["exp_pct"] / 100.0)))
    # Gold is awarded based on how many monsters were defeated!
    gained_gold = req.monsters_defeated * stage["reward_gold"]
    if gained_gold == 0 and req.correct_count > 0:
        gained_gold = 4
    total_score = req.correct_count * 100 + req.monsters_defeated * 250

    max_lv = get_pet_max_level(row["pet_id"])
    new_exp = min(LEVEL_EXP_TABLE[max_lv] + 200, row["pet_exp"] + gained_exp)
    new_lv = compute_level_from_exp(new_exp, row["pet_id"])
    new_evo_info = get_pet_evolution(row["pet_id"], new_lv)
    evolved = new_evo_info["stage"] > old_evo
    pet_exps = get_pet_exps(row)
    pet_exps[row["pet_id"]] = new_exp

    inventory = json.loads(row["inventory_json"])
    room_owned = json.loads(row["room_owned_json"])
    room_placed = json.loads(row["room_placed_json"])
    cleared = json.loads(row["cleared_stages_json"])
    stage_pcts = json.loads(row["stage_pcts_json"]) if ("stage_pcts_json" in row.keys() and row["stage_pcts_json"]) else {}
    pct = int(round(req.correct_count * 100 / max(1, req.total_count)))
    stage_pcts[req.stage_id] = max(stage_pcts.get(req.stage_id, 0), pct)
    dropped_item = None
    dropped_room_item = None

    if req.won:
        prev_best = cleared.get(req.stage_id, 0)
        cleared[req.stage_id] = max(prev_best, req.correct_count)
        unowned_room = [rid for rid in ROOM_ITEMS.keys() if rid not in room_owned]
        if unowned_room:
            got_rid = random.choice(unowned_room)
            room_owned.append(got_rid)
            if got_rid not in room_placed:
                room_placed.append(got_rid)
            dropped_room_item = ROOM_ITEMS[got_rid]
        else:
            gained_gold += 15

    unlocked = json.loads(row["unlocked_pets_json"])
    badges = json.loads(row["badges_json"])
    newly_unlocked_legendaries = check_legendary_unlocks(unlocked, pet_exps, new_total_correct, cleared, badges)

    conn.execute(
        """
        UPDATE students
        SET pet_exp = ?, pet_exps_json = ?, unlocked_pets_json = ?, total_correct = ?, gold = ?, inventory_json = ?, room_owned_json = ?, room_placed_json = ?, cleared_stages_json = ?, stage_pcts_json = ?
        WHERE token = ?
        """,
        (new_exp, json.dumps(pet_exps), json.dumps(unlocked), new_total_correct, row["gold"] + gained_gold, json.dumps(inventory), json.dumps(room_owned), json.dumps(room_placed), json.dumps(cleared), json.dumps(stage_pcts), req.token),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    conn.close()

    return {
        "gained_exp": gained_exp,
        "gained_gold": gained_gold,
        "total_score": total_score,
        "monsters_defeated": req.monsters_defeated,
        "newly_unlocked_slot": newly_unlocked_slot,
        "newly_unlocked_legendaries": newly_unlocked_legendaries,
        "old_level": old_lv,
        "new_level": new_lv,
        "evolved": evolved,
        "new_evolution": new_evo_info if evolved else None,
        "dropped_item": dropped_item,
        "dropped_room_item": dropped_room_item,
        "student": serialize_student(updated, include_answered=True),
    }


def pick_gym_question(gym_def: dict) -> dict:
    pool = []
    q_map_id = gym_def.get("question_map_id")
    for s in get_merged_stages():
        if s["subject"] in gym_def["subjects"] and (not q_map_id or s.get("map_id", 1) == q_map_id):
            for idx, q in enumerate(s["questions"]):
                pool.append({
                    "stage_id": s["id"],
                    "subject": s["subject"],
                    "lesson": s["lesson"],
                    "question_index": idx,
                    "q": q["q"],
                    "options": q["options"],
                })
    return random.choice(pool)


def compute_scaled_gym_stats(gym_def: dict, player_lv: int) -> tuple[int, int, int]:
    safe_lv = max(1, player_lv)
    is_champ = gym_def["id"] == "gym_champion"
    is_map2 = gym_def.get("map_id", 1) == 2
    if is_champ:
        boss_lv = safe_lv + 4
        scaled_hp = 1600 + safe_lv * 300
        boss_def = int(round((18 + boss_lv * 5) * 1.7))
    elif is_map2:
        boss_lv = safe_lv + 2
        scaled_hp = 1000 + safe_lv * 220
        boss_def = int(round((16 + boss_lv * 5) * 1.45))
    else:
        boss_lv = safe_lv
        scaled_hp = 600 + safe_lv * 120
        boss_def = 12 + boss_lv * 4
    return boss_lv, scaled_hp, boss_def


@app.get("/api/gym/{gym_id}/state")
async def get_gym_state(gym_id: str, token: Optional[str] = None):
    gym_def = next((g for g in GYMS if g["id"] == gym_id), None)
    if not gym_def:
        raise HTTPException(status_code=404, detail="道館不存在")
    conn = get_conn()
    gym_row = conn.execute("SELECT * FROM gyms WHERE id = ?", (gym_id,)).fetchone()
    student_data = None
    eff_boss_lv = gym_def["boss_lv"]
    eff_boss_def = int(round((12 + eff_boss_lv * 4) * (1.35 if gym_id == "gym_champion" else 1.0)))
    eff_max_hp = gym_row["max_hp"]
    eff_cur_hp = gym_row["current_hp"]
    if token:
        s_row = conn.execute("SELECT * FROM students WHERE token = ?", (token,)).fetchone()
        if s_row:
            student_data = serialize_student(s_row)
            if s_row["pet_id"]:
                p_lv = compute_level_from_exp(s_row["pet_exp"], s_row["pet_id"])
                eff_boss_lv, target_hp, eff_boss_def = compute_scaled_gym_stats(gym_def, p_lv)
                if gym_row["status"] == "active":
                    if gym_row["current_hp"] >= gym_row["max_hp"]:
                        # Fresh round: match the challenger's level directly
                        eff_max_hp = target_hp
                        eff_cur_hp = target_hp
                        conn.execute("UPDATE gyms SET current_hp = ?, max_hp = ? WHERE id = ?", (eff_cur_hp, eff_max_hp, gym_id))
                        conn.commit()
                    elif target_hp > gym_row["max_hp"]:
                        # Mid-round higher-level challenger: scale up proportionally
                        eff_cur_hp = max(1, round(gym_row["current_hp"] * target_hp / gym_row["max_hp"]))
                        eff_max_hp = target_hp
                        conn.execute("UPDATE gyms SET current_hp = ?, max_hp = ? WHERE id = ?", (eff_cur_hp, eff_max_hp, gym_id))
                        conn.commit()
    logs = conn.execute(
        "SELECT student_id, student_name, pet_name, damage, is_crit, created_at FROM gym_logs WHERE gym_id = ? AND round_no = ? ORDER BY id DESC LIMIT 15",
        (gym_id, gym_row["round_no"]),
    ).fetchall()
    leaders = conn.execute(
        """
        SELECT student_id, MAX(student_name) as student_name, MAX(pet_name) as pet_name, SUM(damage) as total_dmg, COUNT(*) as hits
        FROM gym_logs
        WHERE gym_id = ? AND round_no = ?
        GROUP BY student_id
        ORDER BY total_dmg DESC
        LIMIT 10
        """,
        (gym_id, gym_row["round_no"]),
    ).fetchall()
    conn.close()
    legendary_encounter = None
    if gym_row["status"] == "active" and random.randint(1, 100) <= 3:
        leg_id = random.choice(["eclipse_manta", "xuanwu_tortoise", "lugia_wing", "rayquaza_sky", "dialga_steel"])
        leg = PETS[leg_id]
        legendary_encounter = {
            "pet_id": leg_id,
            "name": leg["evolutions"][0]["name"],
            "sprite": leg["evolutions"][0]["sprite"],
            "level": 6,
            "rarity": "legendary",
        }
    return {
        "gym": {
            **gym_def,
            "boss_lv": eff_boss_lv,
            "boss_def": eff_boss_def,
            "max_hp": eff_max_hp,
            "current_hp": eff_cur_hp,
            "status": gym_row["status"],
            "round_no": gym_row["round_no"],
        },
        "logs": [dict(l) for l in logs],
        "leaderboard": [dict(r) for r in leaders],
        "question": pick_gym_question(gym_def),
        "legendary_encounter": legendary_encounter,
        "student": student_data,
    }


@app.post("/api/gym/{gym_id}/attack")
async def attack_gym(gym_id: str, req: GymAttackReq):
    gym_def = next((g for g in GYMS if g["id"] == gym_id), None)
    if not gym_def:
        raise HTTPException(status_code=404, detail="道館不存在")
    stages = get_merged_stages()
    stage = next((s for s in stages if s["id"] == req.question_stage_id), None)
    if not stage or req.question_index >= len(stage["questions"]):
        raise HTTPException(status_code=400, detail="題目無效")

    q_obj = stage["questions"][req.question_index]
    is_correct = req.selected_option == q_obj["ans"]

    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    if not row["pet_id"]:
        conn.close()
        raise HTTPException(status_code=400, detail="請先選擇夥伴寵物")

    # Log answer for teacher coco
    sel_txt = q_obj["options"][req.selected_option] if 0 <= req.selected_option < len(q_obj["options"]) else "?"
    conn.execute(
        """
        INSERT INTO answer_logs (student_id, student_name, stage_id, stage_title, question_text, selected_text, correct_text, is_correct, created_at, elapsed_sec)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (row["id"], row["name"], stage["id"], f"道館:{stage['lesson']}", q_obj["q"], sel_txt, q_obj["options"][q_obj["ans"]], 1 if is_correct else 0, time.time(), _clamp_elapsed_sec(req.elapsed_sec)),
    )

    gym_row = conn.execute("SELECT * FROM gyms WHERE id = ?", (gym_id,)).fetchone()
    lv = compute_level_from_exp(row["pet_exp"], row["pet_id"])
    equipped = json.loads(row["equipped_json"])
    stats = compute_pet_stats(row["pet_id"], lv, equipped)

    damage = 0
    boss_counter_damage = 0
    is_crit = False
    defeated_now = False
    gained_exp = 0
    gained_gold = 0
    rewarded_item = None
    evolved = False
    new_evo_info = None
    newly_unlocked_legendaries = []

    eff_boss_lv, _, eff_boss_def = compute_scaled_gym_stats(gym_def, lv)

    if not is_correct and gym_row["status"] == "active":
        evo_atk_bonus = (10 if eff_boss_lv >= 4 else 0) + (14 if eff_boss_lv >= 8 else 0)
        boss_atk = 26 + (eff_boss_lv - 1) * 8 + evo_atk_bonus
        if gym_id == "gym_champion":
            boss_counter_damage = max(18, int(round(boss_atk * 1.3)) - (stats["def"] // 3))
        elif gym_def.get("map_id", 1) == 2:
            boss_counter_damage = max(14, int(round(boss_atk * 1.1)) - (stats["def"] // 3))
        else:
            boss_counter_damage = max(8, int(round(boss_atk * 0.75)) - (stats["def"] // 3))

    if is_correct and gym_row["status"] == "active":
        is_crit = random.randint(1, 100) <= stats["crit_pct"]
        raw_dmg = int(stats["atk"] * (1.8 if is_crit else 1.0) + random.randint(4, 10))
        damage = max(12, int(round(raw_dmg * (100.0 / (100.0 + eff_boss_def * 1.5)))))
        new_hp = max(0, gym_row["current_hp"] - damage)
        new_status = "defeated" if new_hp == 0 else "active"
        defeated_now = new_hp == 0

        conn.execute("UPDATE gyms SET current_hp = ?, status = ? WHERE id = ?", (new_hp, new_status, gym_id))
        conn.execute(
            """
            INSERT INTO gym_logs (gym_id, round_no, student_id, student_name, pet_name, damage, is_crit, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (gym_id, gym_row["round_no"], row["id"], row["name"], stats["name"], damage, 1 if is_crit else 0, time.time()),
        )

        gained_exp = int(round(8 * (1 + stats["exp_pct"] / 100.0)))
        gained_gold = 5
        if defeated_now:
            participants = conn.execute(
                "SELECT DISTINCT student_id FROM gym_logs WHERE gym_id = ? AND round_no = ?",
                (gym_id, gym_row["round_no"]),
            ).fetchall()
            for p in participants:
                p_row = conn.execute("SELECT * FROM students WHERE id = ?", (p["student_id"],)).fetchone()
                if not p_row:
                    continue
                p_inv = json.loads(p_row["inventory_json"])
                p_badges = json.loads(p_row["badges_json"])
                if gym_def["badge_name"] not in p_badges:
                    p_badges.append(gym_def["badge_name"])
                p_room_owned = json.loads(p_row["room_owned_json"] or "[]")
                p_room_placed = json.loads(p_row["room_placed_json"] or "[]")
                unowned_r = [rid for rid in ROOM_ITEMS.keys() if rid not in p_room_owned]
                if unowned_r:
                    got_r = random.choice(unowned_r)
                    p_room_owned.append(got_r)
                    if got_r not in p_room_placed:
                        p_room_placed.append(got_r)
                    if p["student_id"] == row["id"]:
                        rewarded_item = ROOM_ITEMS[got_r]
                p_max_lv = get_pet_max_level(p_row["pet_id"])
                is_finisher = p["student_id"] == row["id"]
                add_exp = gym_def["reward_exp"] + (gained_exp if is_finisher else 0)
                add_gold = gym_def["reward_gold"] + (gained_gold if is_finisher else 0)
                p_exp = min(LEVEL_EXP_TABLE[p_max_lv] + 200, p_row["pet_exp"] + add_exp)
                p_gold = p_row["gold"] + add_gold
                p_balls = json.loads(p_row["balls_json"]) if p_row["balls_json"] else {"poke_ball": 0, "great_ball": 0, "master_ball": 0}
                if gym_def.get("reward_ball"):
                    p_balls[gym_def["reward_ball"]] = p_balls.get(gym_def["reward_ball"], 0) + 1
                p_exps = get_pet_exps(p_row)
                if p_row["pet_id"]:
                    p_exps[p_row["pet_id"]] = p_exp
                p_unlocked = json.loads(p_row["unlocked_pets_json"])
                p_cleared = json.loads(p_row["cleared_stages_json"])
                p_total = p_row["total_correct"] + (1 if p["student_id"] == row["id"] else 0)
                leg_unlocked = check_legendary_unlocks(p_unlocked, p_exps, p_total, p_cleared, p_badges)
                if p["student_id"] == row["id"]:
                    newly_unlocked_legendaries = leg_unlocked
                conn.execute(
                    "UPDATE students SET pet_exp = ?, pet_exps_json = ?, unlocked_pets_json = ?, gold = ?, balls_json = ?, inventory_json = ?, room_owned_json = ?, room_placed_json = ?, badges_json = ? WHERE id = ?",
                    (p_exp, json.dumps(p_exps), json.dumps(p_unlocked), p_gold, json.dumps(p_balls), json.dumps(p_inv), json.dumps(p_room_owned), json.dumps(p_room_placed), json.dumps(p_badges), p["student_id"]),
                )
            gained_exp += gym_def["reward_exp"]
            gained_gold += gym_def["reward_gold"]
        else:
            max_lv = get_pet_max_level(row["pet_id"])
            new_exp = min(LEVEL_EXP_TABLE[max_lv] + 200, row["pet_exp"] + gained_exp)
            pet_exps = get_pet_exps(row)
            if row["pet_id"]:
                pet_exps[row["pet_id"]] = new_exp
            p_unlocked = json.loads(row["unlocked_pets_json"])
            p_cleared = json.loads(row["cleared_stages_json"])
            p_badges = json.loads(row["badges_json"])
            newly_unlocked_legendaries = check_legendary_unlocks(p_unlocked, pet_exps, row["total_correct"] + 1, p_cleared, p_badges)
            conn.execute(
                "UPDATE students SET pet_exp = ?, pet_exps_json = ?, unlocked_pets_json = ?, gold = ?, total_correct = total_correct + 1 WHERE token = ?",
                (new_exp, json.dumps(pet_exps), json.dumps(p_unlocked), row["gold"] + gained_gold, req.token),
            )
        if defeated_now:
            conn.execute("UPDATE students SET total_correct = total_correct + 1 WHERE token = ?", (req.token,))

    conn.commit()
    updated_student = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    new_lv = compute_level_from_exp(updated_student["pet_exp"], row["pet_id"])
    if new_lv > lv:
        old_evo = get_pet_evolution(row["pet_id"], lv)["stage"]
        evo_now = get_pet_evolution(row["pet_id"], new_lv)
        if evo_now["stage"] > old_evo:
            evolved = True
            new_evo_info = evo_now

    gym_row_after = conn.execute("SELECT * FROM gyms WHERE id = ?", (gym_id,)).fetchone()
    conn.close()

    return {
        "correct": is_correct,
        "explanation": q_obj["exp"],
        "damage": damage,
        "boss_counter_damage": boss_counter_damage,
        "is_crit": is_crit,
        "defeated_now": defeated_now,
        "gained_exp": gained_exp,
        "gained_gold": gained_gold,
        "rewarded_item": rewarded_item,
        "rewarded_gold": gym_def["reward_gold"] if defeated_now else 0,
        "rewarded_exp": gym_def["reward_exp"] if defeated_now else 0,
        "rewarded_ball": BALLS.get(gym_def.get("reward_ball")) if defeated_now and gym_def.get("reward_ball") else None,
        "badge_name": gym_def["badge_name"] if defeated_now else None,
        "evolved": evolved,
        "new_evolution": new_evo_info,
        "newly_unlocked_legendaries": newly_unlocked_legendaries,
        "gym_current_hp": gym_row_after["current_hp"],
        "gym_status": gym_row_after["status"],
        "next_question": pick_gym_question(gym_def),
        "student": serialize_student(updated_student, include_answered=True),
    }


# ====== Teacher coco Endpoints ======
def verify_teacher(x_teacher_token: Optional[str] = Header(default=None)):
    conn = get_conn()
    row = conn.execute("SELECT value FROM settings WHERE key = 'teacher_token'").fetchone()
    conn.close()
    if not row or not x_teacher_token or x_teacher_token != row["value"]:
        raise HTTPException(status_code=401, detail="請先輸入 coco 老師後台密碼")


class TeacherLoginReq(BaseModel):
    password: str


class ChangeTeacherPwReq(BaseModel):
    new_password: str


@app.post("/api/teacher/login")
async def teacher_login(req: TeacherLoginReq):
    conn = get_conn()
    pw_row = conn.execute("SELECT value FROM settings WHERE key = 'teacher_password'").fetchone()
    tok_row = conn.execute("SELECT value FROM settings WHERE key = 'teacher_token'").fetchone()
    conn.close()
    if not pw_row or req.password != pw_row["value"]:
        raise HTTPException(status_code=401, detail="老師後台密碼錯誤！")
    return {"teacher_token": tok_row["value"]}


@app.post("/api/teacher/change-password", dependencies=[Depends(verify_teacher)])
async def change_teacher_password(req: ChangeTeacherPwReq):
    if len(req.new_password.strip()) < 4:
        raise HTTPException(status_code=400, detail="新密碼至少需要 4 個字元")
    conn = get_conn()
    conn.execute("UPDATE settings SET value = ? WHERE key = 'teacher_password'", (req.new_password.strip(),))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/teacher/overview", dependencies=[Depends(verify_teacher)])
async def teacher_overview(request: Request):
    conn = get_conn()
    students = conn.execute("SELECT * FROM students ORDER BY seat_no ASC").fetchall()
    gyms = conn.execute("SELECT * FROM gyms").fetchall()
    ans_stats = conn.execute(
        """
        SELECT student_id, COUNT(*) as total_q, SUM(is_correct) as correct_q,
               AVG(elapsed_sec) as avg_sec, COUNT(elapsed_sec) as timed_q
        FROM answer_logs
        GROUP BY student_id
        """
    ).fetchall()
    recent_logs = conn.execute(
        "SELECT * FROM answer_logs ORDER BY id DESC LIMIT 40"
    ).fetchall()
    wrong_logs = conn.execute(
        "SELECT * FROM answer_logs WHERE is_correct = 0 ORDER BY id DESC LIMIT 1000"
    ).fetchall()
    correct_logs = conn.execute(
        "SELECT * FROM answer_logs WHERE is_correct = 1 ORDER BY id DESC LIMIT 1000"
    ).fetchall()
    unit_rows = conn.execute(
        """
        SELECT stage_title, MAX(stage_id) as stage_id, COUNT(*) as total_q, SUM(is_correct) as correct_q
        FROM answer_logs
        GROUP BY stage_title
        ORDER BY total_q DESC
        """
    ).fetchall()
    stu_unit_rows = conn.execute(
        """
        SELECT student_id, stage_title, MAX(stage_id) as stage_id, COUNT(*) as total_q, SUM(is_correct) as correct_q
        FROM answer_logs
        GROUP BY student_id, stage_title
        """
    ).fetchall()
    conn.close()

    stat_map = {
        r["student_id"]: {
            "total_q": r["total_q"],
            "correct_q": r["correct_q"] or 0,
            "avg_sec": round(float(r["avg_sec"]), 1) if r["avg_sec"] is not None else None,
            "timed_q": r["timed_q"] or 0,
        }
        for r in ans_stats
    }
    stu_unit_map = {}
    for r in stu_unit_rows:
        tot = r["total_q"] or 0
        cor = r["correct_q"] or 0
        stu_unit_map.setdefault(r["student_id"], []).append({
            "stage_id": r["stage_id"],
            "stage_title": r["stage_title"] or r["stage_id"],
            "total_q": tot,
            "correct_q": cor,
            "accuracy_pct": round(cor * 100 / tot) if tot > 0 else 0,
        })
    unit_stats = []
    for r in unit_rows:
        tot = r["total_q"] or 0
        cor = r["correct_q"] or 0
        unit_stats.append({
            "stage_id": r["stage_id"],
            "stage_title": r["stage_title"] or r["stage_id"],
            "total_q": tot,
            "correct_q": cor,
            "accuracy_pct": round(cor * 100 / tot) if tot > 0 else 0,
        })
    lan_ip = get_lan_ip()
    port = request.url.port or 8000
    base_url = f"http://{lan_ip}:{port}"

    student_list = []
    for s in students:
        sd = serialize_student(s)
        sd["answer_stats"] = stat_map.get(s["id"], {"total_q": 0, "correct_q": 0, "avg_sec": None, "timed_q": 0})
        sd["unit_stats"] = stu_unit_map.get(s["id"], [])
        student_list.append(sd)

    return {
        "teacher": "coco",
        "lan_url": base_url,
        "students": student_list,
        "gyms": [dict(g) for g in gyms],
        "unit_stats": unit_stats,
        "recent_answers": [dict(r) for r in recent_logs],
        "wrong_answers": [dict(r) for r in wrong_logs],
        "correct_answers": [dict(r) for r in correct_logs],
    }


@app.get("/api/teacher/student/{student_id}/answers", dependencies=[Depends(verify_teacher)])
async def teacher_student_answers(student_id: str):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM answer_logs WHERE student_id = ? ORDER BY id DESC LIMIT 3000",
        (student_id,),
    ).fetchall()
    u_rows = conn.execute(
        """
        SELECT stage_title, MAX(stage_id) as stage_id, COUNT(*) as total_q, SUM(is_correct) as correct_q
        FROM answer_logs
        WHERE student_id = ?
        GROUP BY stage_title
        ORDER BY total_q DESC
        """,
        (student_id,),
    ).fetchall()
    conn.close()
    unit_stats = []
    for r in u_rows:
        tot = r["total_q"] or 0
        cor = r["correct_q"] or 0
        unit_stats.append({
            "stage_id": r["stage_id"],
            "stage_title": r["stage_title"] or r["stage_id"],
            "total_q": tot,
            "correct_q": cor,
            "accuracy_pct": round(cor * 100 / tot) if tot > 0 else 0,
        })
    return {"logs": [dict(r) for r in rows], "unit_stats": unit_stats}


# ====== 108 Curriculum Standards & Misconception Breakpoint Diagnostics ======
CURRICULUM_DIAGNOSTICS = {
    "chi_phonics": {
        "code": "國語 4-Ⅱ-4 / 4-Ⅱ-6",
        "standard": "能分辨形近、音近字詞，掌握偏旁變化並正確使用。",
        "misconception": "形近字偏旁與多音字語境辨析混淆",
        "advice": "建議使用「部首拆解比較表」對照易混字（如「償／賞」、「煙／燈」），並搭配造詞口說強化語境記憶。",
    },
    "chi_vocab": {
        "code": "國語 4-Ⅱ-5",
        "standard": "利用字義推論詞義，掌握語詞在句子中的意義。",
        "misconception": "語境詞義推論與近義／反義詞連結斷點",
        "advice": "建議引導學生先看前後文線索，用「替換詞語法」檢查語句是否通順，再選出詞義。",
    },
    "chi_reading": {
        "code": "國語 5-Ⅱ-3 / 5-Ⅱ-5 / 5-Ⅱ-8",
        "standard": "讀懂文本、認識修辭摹寫特徵，並運用推論策略理解文意。",
        "misconception": "修辭手法（擬人／譬喻／感官摹寫）或段落主旨推論斷點",
        "advice": "建議練習「圈出關鍵句與感官動詞」，區分視覺／聽覺／嗅覺摹寫，並用一句話歸納段落重點。",
    },
    "chi_punct": {
        "code": "國語 5-Ⅱ-2",
        "standard": "理解各種標點符號（如頓號、冒號、引號）的用法。",
        "misconception": "並列詞語頓號與逗號使用時機混淆",
        "advice": "建議提醒「並列名詞用頓號、句子停頓用逗號」，多做短句標點改錯練習。",
    },
    "math_angle_rect": {
        "code": "數學 N-3-13 / S-3-1 / S-3-2",
        "standard": "認識直角、銳角、鈍角；以邊與角特徵定義正方形與長方形並計算周長。",
        "misconception": "銳角／鈍角與直角基準混淆，或長方形周長漏算對邊",
        "advice": "建議用三角板直角實際比對（比直角小是銳角、大是鈍角），算周長時先標出四條邊長再相加。",
    },
    "math_div": {
        "code": "數學 N-3-4 / N-3-5",
        "standard": "理解除法意義（等分除與包含除）、直式計算並應用於餘數情境解題。",
        "misconception": "有餘數應用題未依情境進位（如租船／裝盒需 +1）或乘法口訣不熟",
        "advice": "建議先畫圈分組或列出「商×除數＋餘數」，並反問「剩下的需不需要再裝一盒／一艘船？」。",
    },
    "math_vol": {
        "code": "數學 N-3-15 (n-Ⅱ-9)",
        "standard": "認識容量單位「公升(L)」與「毫升(mL)」，進行換算與加減計算。",
        "misconception": "1 公升 = 1000 毫升換算位值錯置，或複名數加減進退位錯誤",
        "advice": "建議先統一換算成「毫升」再計算（例：1L 200mL = 1200mL），熟練千位與百位對齊。",
    },
    "math_frac": {
        "code": "數學 N-3-10 (n-Ⅱ-6)",
        "standard": "認識單位分數並進行簡單同分母分數的比較與加減。",
        "misconception": "誤以為分母越大分數越大（如誤認 1/5 > 1/3），或分子分母同時相加",
        "advice": "建議配合等分圓餅圖操作：同樣 1 塊餅，「平分給越多人，每份反而越小」，且加減時分母不變。",
    },
    "math_circle": {
        "code": "數學 S-3-3",
        "standard": "認識圓的「圓心」、「圓周」、「半徑」與「直徑」，理解直徑為半徑 2 倍。",
        "misconception": "半徑與直徑概念混淆（未乘 2 或除以 2），或未先換算直徑解幾何問題",
        "advice": "建議口訣記憶「半徑是圓心到圓周、直徑通過圓心是半徑的 2 倍」，解題先標出已知是半徑還是直徑。",
    },
}


def _classify_curriculum(stage_id: str, stage_title: str, q_text: str) -> dict:
    sid = stage_id or ""
    st = stage_title or ""
    qt = q_text or ""
    if "math_ch05" in sid or "nov_math_01" in sid or "第5單元" in st or "基礎1" in st or any(k in qt for k in ("直角", "銳角", "鈍角", "長方形", "正方形")):
        return CURRICULUM_DIAGNOSTICS["math_angle_rect"]
    if "math_ch06" in sid or "nov_math_02" in sid or "第6單元" in st or "基礎2" in st or any(k in qt for k in ("÷", "平分", "除法", "餘數")):
        return CURRICULUM_DIAGNOSTICS["math_div"]
    if "math_ch07" in sid or "nov_math_03" in sid or "第7單元" in st or "基礎3" in st or any(k in qt for k in ("公升", "毫升")):
        return CURRICULUM_DIAGNOSTICS["math_vol"]
    if "math_ch08" in sid or "nov_math_04" in sid or "第8單元" in st or "基礎4" in st or "/" in qt or "分數" in qt:
        if any(k in qt for k in ("圓心", "圓周", "半徑", "直徑")):
            return CURRICULUM_DIAGNOSTICS["math_circle"]
        return CURRICULUM_DIAGNOSTICS["math_frac"]
    if "math_ch09" in sid or "第9單元" in st or any(k in qt for k in ("圓心", "圓周", "半徑", "直徑")):
        return CURRICULUM_DIAGNOSTICS["math_circle"]
    if any(k in qt for k in ("頓號", "標點", "引號")):
        return CURRICULUM_DIAGNOSTICS["chi_punct"]
    if "nov_chi_01" in sid or "nov_chi_04" in sid or any(k in qt for k in ("字形", "讀音", "注音", "部首", "形近")):
        return CURRICULUM_DIAGNOSTICS["chi_phonics"]
    if "nov_chi_02" in sid or "nov_chi_03" in sid or any(k in qt for k in ("詞義", "字義", "反義", "近義")):
        return CURRICULUM_DIAGNOSTICS["chi_vocab"]
    return CURRICULUM_DIAGNOSTICS["chi_reading"]


@app.get("/api/teacher/high-freq-errors", dependencies=[Depends(verify_teacher)])
async def teacher_high_freq_errors():
    conn = get_conn()
    rows = conn.execute(
        """
        SELECT l.question_text, l.stage_id, l.stage_title, l.correct_text, l.student_id, s.seat_no, s.name
        FROM answer_logs l
        JOIN students s ON l.student_id = s.id
        WHERE l.is_correct = 0 AND s.seat_no <= 14
        ORDER BY l.id DESC
        """
    ).fetchall()
    conn.close()

    grouped = {}
    for r in rows:
        qt = r["question_text"]
        if qt not in grouped:
            diag = _classify_curriculum(r["stage_id"], r["stage_title"], qt)
            grouped[qt] = {
                "question_text": qt,
                "stage_id": r["stage_id"],
                "stage_title": r["stage_title"],
                "correct_text": r["correct_text"],
                "curriculum_code": diag["code"],
                "misconception": diag["misconception"],
                "total_misses": 0,
                "students_map": {},
            }
        g = grouped[qt]
        g["total_misses"] += 1
        sid = r["student_id"]
        if sid not in g["students_map"]:
            g["students_map"][sid] = {"id": sid, "seat_no": r["seat_no"], "name": r["name"], "miss_times": 0}
        g["students_map"][sid]["miss_times"] += 1

    items = []
    for g in grouped.values():
        stus = sorted(g.pop("students_map").values(), key=lambda x: x["seat_no"])
        g["students"] = stus
        g["student_count"] = len(stus)
        items.append(g)
    items.sort(key=lambda x: (-x["student_count"], -x["total_misses"]))
    return {"items": items[:35]}


@app.get("/api/teacher/student/{student_id}/report", dependencies=[Depends(verify_teacher)])
async def teacher_student_report(student_id: str):
    conn = get_conn()
    stu = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
    if not stu:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    logs = conn.execute(
        "SELECT * FROM answer_logs WHERE student_id = ? ORDER BY id DESC",
        (student_id,),
    ).fetchall()
    conn.close()

    total_q = len(logs)
    correct_q = sum(1 for l in logs if l["is_correct"])
    wrong_q = total_q - correct_q
    overall_pct = round(correct_q * 100 / total_q) if total_q else 0

    chi_tot = sum(1 for l in logs if "國語" in (l["stage_title"] or ""))
    chi_cor = sum(1 for l in logs if "國語" in (l["stage_title"] or "") and l["is_correct"])
    math_tot = sum(1 for l in logs if "數學" in (l["stage_title"] or ""))
    math_cor = sum(1 for l in logs if "數學" in (l["stage_title"] or "") and l["is_correct"])

    unit_map = {}
    bp_map = {}
    for l in logs:
        ut = l["stage_title"] or l["stage_id"] or "其他"
        u = unit_map.setdefault(ut, {"stage_title": ut, "stage_id": l["stage_id"], "total": 0, "correct": 0})
        u["total"] += 1
        if l["is_correct"]:
            u["correct"] += 1
        else:
            diag = _classify_curriculum(l["stage_id"], ut, l["question_text"])
            bp = bp_map.setdefault(diag["code"], {
                "code": diag["code"],
                "standard": diag["standard"],
                "misconception": diag["misconception"],
                "advice": diag["advice"],
                "error_count": 0,
                "samples": [],
            })
            bp["error_count"] += 1
            if len(bp["samples"]) < 4 and not any(s["q"] == l["question_text"] for s in bp["samples"]):
                bp["samples"].append({
                    "q": l["question_text"],
                    "selected": l["selected_text"],
                    "correct": l["correct_text"],
                    "unit": ut,
                })

    unit_breakdown = []
    for u in unit_map.values():
        u["accuracy_pct"] = round(u["correct"] * 100 / u["total"]) if u["total"] else 0
        unit_breakdown.append(u)
    unit_breakdown.sort(key=lambda x: (x["accuracy_pct"], -x["total"]))

    breakpoints = sorted(bp_map.values(), key=lambda x: -x["error_count"])

    # Qualitative summary & tailored teaching recommendations
    chi_pct = round(chi_cor * 100 / chi_tot) if chi_tot else None
    math_pct = round(math_cor * 100 / math_tot) if math_tot else None
    weak_units = [u["stage_title"] for u in unit_breakdown if u["accuracy_pct"] < 75][:3]
    strong_units = [u["stage_title"] for u in reversed(unit_breakdown) if u["accuracy_pct"] >= 85][:3]

    qual_notes = []
    if total_q == 0:
        qual_notes.append("目前尚無答題紀錄，建議先從新手村基礎關卡開始建立信心。")
    else:
        if overall_pct >= 85:
            qual_notes.append(f"整體表現優異（總答對率 {overall_pct}%），具備穩固的國數基礎能力，可進一步挑戰中手村素養題與道館首領。")
        elif overall_pct >= 65:
            qual_notes.append(f"整體表現穩健（總答對率 {overall_pct}%），核心概念已掌握，針對錯題斷點進行個別訂正後可明顯提升。")
        else:
            qual_notes.append(f"目前處於基礎概念建立期（總答對率 {overall_pct}%），建議搭配遊戲「📖 錯題複習」與教室投影逐題釐清迷思。")
        if chi_pct is not None and math_pct is not None:
            if chi_pct - math_pct >= 15:
                qual_notes.append(f"國語表現（{chi_pct}%）明顯高於數學（{math_pct}%），建議加強數學題意拆解與圖解輔助思考。")
            elif math_pct - chi_pct >= 15:
                qual_notes.append(f"數學表現（{math_pct}%）明顯高於國語（{chi_pct}%），建議加強國語字詞形音義與短文閱讀推論。")
        if strong_units:
            qual_notes.append("優勢單元：" + "、".join(strong_units) + "。")
        if weak_units:
            qual_notes.append("優先補強單元：" + "、".join(weak_units) + "。")

    return {
        "student": {"id": stu["id"], "seat_no": stu["seat_no"], "name": stu["name"]},
        "quantitative": {
            "total_q": total_q,
            "correct_q": correct_q,
            "wrong_q": wrong_q,
            "overall_pct": overall_pct,
            "chi_total": chi_tot,
            "chi_correct": chi_cor,
            "chi_pct": chi_pct,
            "math_total": math_tot,
            "math_correct": math_cor,
            "math_pct": math_pct,
            "unit_breakdown": unit_breakdown,
        },
        "breakpoints": breakpoints,
        "qualitative_notes": qual_notes,
    }


def _docx_p(text: str, *, bold: bool = False, size_pt: int = 11, color: str = "1E293B", space_after: int = 100, space_before: int = 0) -> str:
    """Build a single WordprocessingML paragraph with Traditional Chinese font fallback."""
    sz = size_pt * 2
    b_xml = "<w:b/>" if bold else ""
    safe = xml_escape(text or "").replace("\n", "</w:t><w:br/><w:t xml:space=\"preserve\">")
    return (
        f'<w:p><w:pPr><w:spacing w:before="{space_before}" w:after="{space_after}"/></w:pPr>'
        f'<w:r><w:rPr><w:rFonts w:ascii="Microsoft JhengHei" w:eastAsia="標楷體" w:hAnsi="Microsoft JhengHei"/>'
        f'{b_xml}<w:color w:val="{color}"/><w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/></w:rPr>'
        f'<w:t xml:space="preserve">{safe}</w:t></w:r></w:p>'
    )


def _build_wrong_questions_docx(title: str, subtitle: str, items: list[dict]) -> bytes:
    """Generate a valid .docx worksheet (questions + separate answer key page) using stdlib zipfile."""
    body_parts = [
        _docx_p(title, bold=True, size_pt=18, color="1E3A8A", space_after=80),
        _docx_p(subtitle, size_pt=11, color="475569", space_after=140),
        _docx_p("班級：三甲　　座號／姓名：________________　　練習日期：____年____月____日　　練習次數：第____次", size_pt=11, color="0F172A", space_after=180),
        _docx_p("【第一部分：錯題反覆練習區】（請先自行作答，再翻到下一頁核對答案）", bold=True, size_pt=13, color="B91C1C", space_after=140),
    ]

    labels = ["A", "B", "C", "D", "E", "F"]
    for idx, it in enumerate(items, 1):
        cnt_note = f"（曾答錯 {it['wrong_count']} 次）" if it.get("wrong_count", 1) > 1 else ""
        body_parts.append(
            _docx_p(f"第 {idx} 題　【{it['stage_title']}】{cnt_note}", bold=True, size_pt=11, color="1D4ED8", space_before=80, space_after=40)
        )
        body_parts.append(_docx_p(f"(　　)  {it['question_text']}", size_pt=12, color="0F172A", space_after=60))
        opts = it.get("options") or []
        if opts:
            opt_line = "　　".join(f"({labels[i] if i < len(labels) else i+1}) {opt}" for i, opt in enumerate(opts))
            body_parts.append(_docx_p(f"　　{opt_line}", size_pt=11, color="334155", space_after=120))
        else:
            body_parts.append(_docx_p("　　作答區：__________________________________________________", size_pt=11, color="64748B", space_after=120))

    # Page break before Answer Key
    body_parts.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
    body_parts.append(_docx_p("【第二部分：解答與 108 課綱迷思斷點核對表】（教師／家長參考用）", bold=True, size_pt=13, color="15803D", space_after=140))

    for idx, it in enumerate(items, 1):
        body_parts.append(
            _docx_p(f"第 {idx} 題　【{it['stage_title']}】　正確答案：{it['correct_text']}", bold=True, size_pt=11, color="166534", space_before=60, space_after=20)
        )
        if it.get("curriculum_note"):
            body_parts.append(_docx_p(f"　　課綱對照：{it['curriculum_note']}", size_pt=10, color="475569", space_after=80))

    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>'
        + "".join(body_parts)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134"/></w:sectPr>'
        '</w:body></w:document>'
    )
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml.encode("utf-8"))
        zf.writestr("_rels/.rels", rels_xml.encode("utf-8"))
        zf.writestr("word/document.xml", document_xml.encode("utf-8"))
    return buf.getvalue()


@app.get("/api/teacher/wrong-questions/docx", dependencies=[Depends(verify_teacher)])
async def teacher_wrong_questions_docx(student_id: str = "", unit: str = ""):
    conn = get_conn()
    student_label = "全班學生"
    if student_id:
        srow = conn.execute("SELECT seat_no, name FROM students WHERE id = ?", (student_id,)).fetchone()
        if not srow:
            conn.close()
            raise HTTPException(status_code=404, detail="找不到學生")
        student_label = f"{srow['seat_no']}號 {srow['name']}"

    sql = "SELECT stage_id, stage_title, question_text, correct_text FROM answer_logs WHERE is_correct = 0"
    params: list = []
    if student_id:
        sql += " AND student_id = ?"
        params.append(student_id)
    if unit:
        sql += " AND stage_title = ?"
        params.append(unit)
    sql += " ORDER BY id DESC LIMIT 2000"
    rows = conn.execute(sql, tuple(params)).fetchall()
    conn.close()

    if not rows:
        raise HTTPException(status_code=404, detail="此篩選條件下目前沒有錯題紀錄")

    # Build question -> options lookup from merged stages
    opts_map: dict[str, list[str]] = {}
    for st in get_merged_stages():
        for q in st.get("questions", []):
            qt = (q.get("question") or q.get("q") or "").strip()
            if qt and q.get("options"):
                opts_map[qt] = list(q["options"])

    dedup: dict[tuple[str, str], dict] = {}
    for r in rows:
        st_title = r["stage_title"] or r["stage_id"]
        q_text = (r["question_text"] or "").strip()
        key = (st_title, q_text)
        if key not in dedup:
            diag = _classify_curriculum(r["stage_id"] or "", st_title, q_text)
            dedup[key] = {
                "stage_title": st_title,
                "question_text": q_text,
                "correct_text": r["correct_text"],
                "options": opts_map.get(q_text, []),
                "wrong_count": 1,
                "curriculum_note": f"{diag['code']}（{diag['misconception']}）" if diag else "",
            }
        else:
            dedup[key]["wrong_count"] += 1

    items = list(dedup.values())
    unit_label = unit if unit else "全部單元"
    title = f"三甲國數奇幻世界 — {student_label} 錯題練習卷"
    subtitle = f"對象：{student_label}　｜　範圍：{unit_label}　｜　共 {len(items)} 題（已自動去除重複題目）"
    docx_bytes = _build_wrong_questions_docx(title, subtitle, items)

    filename = f"錯題練習卷_{student_label}_{unit_label}.docx".replace(" ", "_")
    encoded_fn = urllib.parse.quote(filename)
    return StreamingResponse(
        io.BytesIO(docx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename=\"wrong_questions.docx\"; filename*=UTF-8''{encoded_fn}"},
    )


@app.post("/api/teacher/students", dependencies=[Depends(verify_teacher)])
async def create_student(req: CreateStudentReq):
    conn = get_conn()
    sid = f"s{req.seat_no:02d}_{secrets.token_hex(2)}"
    token = secrets.token_urlsafe(8)
    conn.execute(
        "INSERT INTO students (id, seat_no, name, token) VALUES (?, ?, ?, ?)",
        (sid, req.seat_no, req.name.strip() or f"{req.seat_no}號學生", token),
    )
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/api/teacher/student/{student_id}/edit", dependencies=[Depends(verify_teacher)])
async def edit_student(student_id: str, req: EditStudentReq):
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    new_seat = req.seat_no if req.seat_no is not None else row["seat_no"]
    new_name = req.name.strip() if (req.name is not None and req.name.strip()) else row["name"]
    new_gold = max(0, req.gold) if req.gold is not None else row["gold"]
    new_exp = max(0, req.pet_exp) if req.pet_exp is not None else row["pet_exp"]
    new_pin = None if req.reset_pin else row["pin"]

    conn.execute(
        "UPDATE students SET seat_no = ?, name = ?, gold = ?, pet_exp = ?, pin = ? WHERE id = ?",
        (new_seat, new_name, new_gold, new_exp, new_pin, student_id),
    )
    conn.commit()
    conn.close()
    return {"ok": True}


@app.delete("/api/teacher/student/{student_id}", dependencies=[Depends(verify_teacher)])
async def delete_student(student_id: str):
    conn = get_conn()
    conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/api/teacher/stage/{stage_id}/question/{q_index}", dependencies=[Depends(verify_teacher)])
async def edit_question(stage_id: str, q_index: int, req: EditQuestionReq):
    if len(req.options) != 4 or not (0 <= req.ans <= 3):
        raise HTTPException(status_code=400, detail="必須有 4 個選項且正確答案為 0~3")
    q_data = {"q": req.q, "options": req.options, "ans": req.ans, "exp": req.exp}
    conn = get_conn()
    conn.execute(
        "INSERT OR REPLACE INTO custom_questions (stage_id, q_index, q_json) VALUES (?, ?, ?)",
        (stage_id, q_index, json.dumps(q_data, ensure_ascii=False)),
    )
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/api/teacher/gym/{gym_id}/reset", dependencies=[Depends(verify_teacher)])
async def reset_gym(gym_id: str):
    gym_def = next((g for g in GYMS if g["id"] == gym_id), None)
    if not gym_def:
        raise HTTPException(status_code=404, detail="道館不存在")
    conn = get_conn()
    conn.execute(
        "UPDATE gyms SET current_hp = ?, status = 'active', round_no = round_no + 1 WHERE id = ?",
        (gym_def["max_hp"], gym_id),
    )
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/qr/{token}")
async def get_qr_code(token: str, request: Request):
    lan_ip = get_lan_ip()
    port = request.url.port or 8000
    host = request.headers.get("host", f"{lan_ip}:{port}")
    if host.startswith("127.0.0.1") or host.startswith("localhost"):
        target_url = f"http://{lan_ip}:{port}/?token={token}"
    else:
        scheme = request.headers.get("x-forwarded-proto", request.url.scheme or "http")
        target_url = f"{scheme}://{host}/?token={token}"

    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(target_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return StreamingResponse(buf, media_type="image/png")


# ====== Class 1v1 PK Arena (Chinese & Math Groups, 60s Split-Screen) ======
PK_GROUPS = {
    "A": {
        "id": "A",
        "subject": "國語",
        "name": "🔥 烈焰戰隊",
        "seats": [3, 6, 7, 9],
        "desc": "隊員座號：3、6、7、9",
        "pool": "advanced",
    },
    "B": {
        "id": "B",
        "subject": "國語",
        "name": "🌊 海洋戰隊",
        "seats": [4, 5, 8, 12, 13],
        "desc": "隊員座號：4、5、8、12、13",
        "pool": "all",
    },
    "C": {
        "id": "C",
        "subject": "國語",
        "name": "🌿 森靈戰隊",
        "seats": [1, 2, 10, 11, 14],
        "desc": "隊員座號：1、2、10、11、14",
        "pool": "basic",
    },
    "M1": {
        "id": "M1",
        "subject": "數學",
        "name": "⚡ 雷電戰隊",
        "seats": [1, 3, 5, 9, 14],
        "desc": "隊員座號：1、3、5、9、14",
        "pool": "all",
    },
    "M2": {
        "id": "M2",
        "subject": "數學",
        "name": "💎 星鑽戰隊",
        "seats": [2, 6, 7, 12, 13],
        "desc": "隊員座號：2、6、7、12、13",
        "pool": "all",
    },
    "M3": {
        "id": "M3",
        "subject": "數學",
        "name": "🌟 極光戰隊",
        "seats": [4, 8, 10, 11],
        "desc": "隊員座號：4、8、10、11",
        "pool": "all",
    },
}


class PkMatchReq(BaseModel):
    group_id: str
    exclude_seats: list[int] = []
    stage_ids: list[str] = []
    p1_seat: Optional[int] = None
    p2_seat: Optional[int] = None


class PkFinishReq(BaseModel):
    group_id: str
    p1_id: str
    p2_id: str
    p1_score: int
    p2_score: int
    p1_correct: int = 0
    p2_correct: int = 0


def _build_pk_question_pool(pool_type: str, stage_ids: Optional[list[str]] = None, subject: str = "國語") -> list[dict]:
    stages = get_merged_stages()
    qs = []
    seen_q = set()
    selected_set = set(stage_ids or [])
    for s in stages:
        if s.get("subject") != subject:
            continue
        if selected_set:
            if s["id"] not in selected_set:
                continue
        else:
            mid = s.get("map_id", 1)
            if pool_type == "basic" and mid != 1:
                continue
            if pool_type == "advanced" and mid != 2:
                continue
        for q in s.get("questions", []):
            q_txt = q["q"]
            if q_txt in seen_q:
                continue
            seen_q.add(q_txt)
            qs.append({
                "stage_title": s.get("title") or s.get("lesson") or "",
                "q": q_txt,
                "options": q["options"],
                "ans": q["ans"],
                "exp": q.get("exp", ""),
            })
    return qs


@app.get("/api/pk/setup")
async def get_pk_setup():
    conn = get_conn()
    rows = conn.execute("SELECT id, seat_no, name, pet_id, pet_exp FROM students WHERE seat_no <= 14 ORDER BY seat_no ASC").fetchall()
    conn.close()
    by_seat = {}
    for r in rows:
        pid = r["pet_id"] or "ember_ram"
        lv = compute_level_from_exp(r["pet_exp"], pid)
        evo = get_pet_evolution(pid, lv)
        by_seat[r["seat_no"]] = {
            "id": r["id"],
            "seat_no": r["seat_no"],
            "name": r["name"],
            "pet_id": pid,
            "pet_name": evo["name"],
            "pet_sprite": evo["sprite"],
            "pet_level": lv,
        }
    groups_out = []
    for gid in ("A", "B", "C", "M1", "M2", "M3"):
        g = PK_GROUPS[gid]
        members = [by_seat[s] for s in g["seats"] if s in by_seat]
        groups_out.append({**g, "members": members})
    lessons = [
        {
            "id": s["id"],
            "subject": s.get("subject", "國語"),
            "map_id": s.get("map_id", 1),
            "lesson": s.get("lesson", s["id"]),
            "title": s.get("title", ""),
            "count": len(s.get("questions", [])),
        }
        for s in get_merged_stages()
        if s.get("subject") in ("國語", "數學")
    ]
    return {"groups": groups_out, "lessons": lessons, "duration_seconds": 60}


@app.post("/api/pk/match")
async def create_pk_match(req: PkMatchReq):
    g = PK_GROUPS.get(req.group_id)
    if not g:
        raise HTTPException(status_code=400, detail="找不到此分組")
    conn = get_conn()
    rows = conn.execute("SELECT id, seat_no, name, pet_id, pet_exp FROM students WHERE seat_no <= 14 ORDER BY seat_no ASC").fetchall()
    conn.close()
    by_seat = {}
    for r in rows:
        if r["seat_no"] not in g["seats"]:
            continue
        pid = r["pet_id"] or "ember_ram"
        lv = compute_level_from_exp(r["pet_exp"], pid)
        evo = get_pet_evolution(pid, lv)
        by_seat[r["seat_no"]] = {
            "id": r["id"],
            "seat_no": r["seat_no"],
            "name": r["name"],
            "pet_id": pid,
            "pet_name": evo["name"],
            "pet_sprite": evo["sprite"],
            "pet_level": lv,
        }

    avail = [s for s in g["seats"] if s in by_seat and s not in (req.exclude_seats or [])]
    if len(avail) < 2:
        raise HTTPException(status_code=400, detail="此分組目前可出戰人數不足 2 人，請取消部分缺席勾選！")

    if req.p1_seat in by_seat and req.p2_seat in by_seat and req.p1_seat != req.p2_seat:
        p1 = by_seat[req.p1_seat]
        p2 = by_seat[req.p2_seat]
    else:
        s1, s2 = random.sample(avail, 2)
        p1, p2 = by_seat[s1], by_seat[s2]

    pool = _build_pk_question_pool(g["pool"], req.stage_ids, g.get("subject", "國語"))
    if len(pool) < 2:
        raise HTTPException(status_code=400, detail="所選課別題目數量不足，請多選幾課！")
    random.shuffle(pool)
    # Deal two completely separate, non-overlapping question streams to P1 and P2
    half = min(40, len(pool) // 2)
    p1_questions = pool[:half]
    p2_questions = pool[half:half * 2]
    if req.stage_ids:
        lesson_names = [
            f"{s.get('lesson', '')} {s.get('title', '')}".strip()
            for s in get_merged_stages()
            if s["id"] in set(req.stage_ids)
        ]
        lesson_label = "、".join(lesson_names)
    else:
        lesson_label = "依組別預設全部課別"

    return {
        "group": g,
        "lesson_label": lesson_label,
        "duration_seconds": 60,
        "p1": p1,
        "p2": p2,
        "p1_questions": p1_questions,
        "p2_questions": p2_questions,
    }


@app.post("/api/pk/finish")
async def finish_pk_match(req: PkFinishReq):
    conn = get_conn()
    results = []
    updated_students = {}
    for idx, (sid, score, opp_score) in enumerate((
        (req.p1_id, req.p1_score, req.p2_score),
        (req.p2_id, req.p2_score, req.p1_score),
    )):
        row = conn.execute("SELECT * FROM students WHERE id = ?", (sid,)).fetchone()
        if not row:
            continue
        is_winner = score > opp_score
        is_tie = score == opp_score
        bonus_gold = 25 if is_winner else (18 if is_tie else 15)
        bonus_exp = 30 if is_winner else (22 if is_tie else 20)
        max_lv = get_pet_max_level(row["pet_id"])
        new_exp = min(LEVEL_EXP_TABLE[max_lv] + 200, (row["pet_exp"] or 0) + bonus_exp)
        pet_exps = get_pet_exps(row)
        if row["pet_id"]:
            pet_exps[row["pet_id"]] = new_exp
        conn.execute(
            "UPDATE students SET gold = COALESCE(gold, 0) + ?, pet_exp = ?, pet_exps_json = ? WHERE id = ?",
            (bonus_gold, new_exp, json.dumps(pet_exps), sid),
        )
        results.append({
            "id": sid,
            "name": row["name"],
            "bonus_gold": bonus_gold,
            "bonus_exp": bonus_exp,
            "is_winner": is_winner,
        })
    conn.commit()
    for sid in (req.p1_id, req.p2_id):
        u_row = conn.execute("SELECT * FROM students WHERE id = ?", (sid,)).fetchone()
        if u_row:
            updated_students[sid] = serialize_student(u_row)
    conn.close()
    return {"ok": True, "rewards": results, "updated_students": updated_students}


# ====== 3-Team Go-Style Territory Capture Game (11x9 Hex Map + Live Tablet Sync) ======
TERRITORY_ROWS = 9
TERRITORY_COLS = 11
TERRITORY_GROUPS = [
    {"id": 1, "name": "第一組・烈焰紅城", "color": "#ef4444", "bg": "rgba(239,68,68,0.22)", "castle": [7, 1], "seats": [3, 6, 11, 1, 13]},
    {"id": 2, "name": "第二組・蒼藍水城", "color": "#2563eb", "bg": "rgba(37,99,235,0.22)", "castle": [1, 5], "seats": [9, 12, 8, 4, 14]},
    {"id": 3, "name": "第三組・黃金聖城", "color": "#f59e0b", "bg": "rgba(245,158,11,0.22)", "castle": [7, 9], "seats": [7, 5, 10, 2]},
]


def _get_hex_neighbors(r: int, c: int, rows: int, cols: int):
    dirs = [(-1, 0), (-1, 1), (0, -1), (0, 1), (1, 0), (1, 1)] if (r % 2 == 1) else [(-1, -1), (-1, 0), (0, -1), (0, 1), (1, -1), (1, 0)]
    out = []
    for dr, dc in dirs:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols:
            out.append((nr, nc))
    return out


def apply_hex_go_captures(board: list[list[int]], castles: dict[str, int], rows: int, cols: int, attacker_id: int) -> list[tuple[int, int]]:
    captured = []
    visited = [[False] * cols for _ in range(rows)]
    for r in range(rows):
        for c in range(cols):
            owner = board[r][c]
            if owner == 0 or owner == attacker_id or visited[r][c]:
                continue
            queue = [(r, c)]
            comp = []
            visited[r][c] = True
            has_liberty = False
            has_castle = False
            while queue:
                cr, cc = queue.pop(0)
                comp.append((cr, cc))
                if castles.get(f"{cr},{cc}") == owner:
                    has_castle = True
                for nr, nc in _get_hex_neighbors(cr, cc, rows, cols):
                    nv = board[nr][nc]
                    if nv == 0:
                        has_liberty = True
                    elif nv == owner and not visited[nr][nc]:
                        visited[nr][nc] = True
                        queue.append((nr, nc))
            if not has_liberty and not has_castle:
                for cr, cc in comp:
                    board[cr][cc] = attacker_id
                    captured.append((cr, cc))

    vis_empty = [[False] * cols for _ in range(rows)]
    for r in range(rows):
        for c in range(cols):
            if board[r][c] != 0 or vis_empty[r][c]:
                continue
            queue = [(r, c)]
            comp = []
            vis_empty[r][c] = True
            enclosed = True
            while queue:
                cr, cc = queue.pop(0)
                comp.append((cr, cc))
                for nr, nc in _get_hex_neighbors(cr, cc, rows, cols):
                    nv = board[nr][nc]
                    if nv == 0 and not vis_empty[nr][nc]:
                        vis_empty[nr][nc] = True
                        queue.append((nr, nc))
                    elif nv != 0 and nv != attacker_id:
                        enclosed = False
            if enclosed and len(comp) < rows * cols:
                for cr, cc in comp:
                    board[cr][cc] = attacker_id
                    captured.append((cr, cc))
    return captured


def _default_territory_state(status: str = "idle", stage_id: str = "ALL", round_id: int = 1) -> dict:
    board = [[0] * TERRITORY_COLS for _ in range(TERRITORY_ROWS)]
    castles = {}
    for g in TERRITORY_GROUPS:
        cr, cc = g["castle"]
        board[cr][cc] = g["id"]
        castles[f"{cr},{cc}"] = g["id"]
    return {
        "status": status,
        "round_id": round_id,
        "stage_id": stage_id,
        "rows": TERRITORY_ROWS,
        "cols": TERRITORY_COLS,
        "board": board,
        "castles": castles,
        "cell_labels": {},
        "recent_events": [],
        "version": 1,
        "updated_at": time.time(),
    }


def _load_territory_state(conn) -> dict:
    row = conn.execute("SELECT value FROM settings WHERE key = 'territory_live_state_v1'").fetchone()
    if row and row["value"]:
        try:
            st = json.loads(row["value"])
            if len(st.get("board", [])) == TERRITORY_ROWS and len(st["board"][0]) == TERRITORY_COLS:
                return st
        except Exception:
            pass
    return _default_territory_state()


def _save_territory_state(conn, st: dict):
    st["updated_at"] = time.time()
    raw = json.dumps(st, ensure_ascii=False)
    exists = conn.execute("SELECT key FROM settings WHERE key = 'territory_live_state_v1'").fetchone()
    if exists:
        conn.execute("UPDATE settings SET value = ? WHERE key = 'territory_live_state_v1'", (raw,))
    else:
        conn.execute("INSERT INTO settings (key, value) VALUES ('territory_live_state_v1', ?)", (raw,))


def _count_territory_scores(board: list[list[int]]) -> dict[str, int]:
    counts = {"1": 0, "2": 0, "3": 0}
    for row in board:
        for v in row:
            if v in (1, 2, 3):
                counts[str(v)] += 1
    return counts


@app.get("/api/territory/setup")
async def get_territory_setup():
    conn = get_conn()
    rows = conn.execute("SELECT id, seat_no, name, pet_id, pet_exp FROM students WHERE seat_no <= 14 ORDER BY seat_no ASC").fetchall()
    conn.close()
    by_seat = {}
    for r in rows:
        pid = r["pet_id"] or "ember_ram"
        lv = compute_level_from_exp(r["pet_exp"], pid)
        evo = get_pet_evolution(pid, lv)
        by_seat[r["seat_no"]] = {
            "id": r["id"],
            "seat_no": r["seat_no"],
            "name": r["name"],
            "pet_sprite": evo["sprite"],
            "pet_level": lv,
        }
    teams = []
    for g in TERRITORY_GROUPS:
        teams.append({
            **g,
            "members": [by_seat[s] for s in g["seats"] if s in by_seat],
        })
    lessons = [
        {
            "id": s["id"],
            "subject": s.get("subject", "國語"),
            "map_id": s.get("map_id", 1),
            "lesson": s.get("lesson", s["id"]),
            "title": s.get("title", ""),
        }
        for s in get_merged_stages()
        if s.get("subject") in ("國語", "數學")
    ]
    return {"teams": teams, "lessons": lessons, "rows": TERRITORY_ROWS, "cols": TERRITORY_COLS}


class TerritoryStartReq(BaseModel):
    stage_id: str = "ALL"


class TerritoryClaimReq(BaseModel):
    token: str
    r: int
    c: int
    round_id: Optional[int] = None
    team_id: Optional[int] = None


@app.get("/api/territory/state")
async def get_territory_state():
    conn = get_conn()
    st = _load_territory_state(conn)
    conn.close()
    return {**st, "scores": _count_territory_scores(st["board"])}


@app.post("/api/territory/start")
async def start_territory_game(req: TerritoryStartReq):
    conn = get_conn()
    prev = _load_territory_state(conn)
    new_round = int(prev.get("round_id", 0)) + 1
    st = _default_territory_state(status="active", stage_id=req.stage_id, round_id=new_round)
    st["version"] = int(prev.get("version", 0)) + 1
    _save_territory_state(conn, st)
    conn.commit()
    conn.close()
    return {**st, "scores": _count_territory_scores(st["board"])}


@app.post("/api/territory/stop")
async def stop_territory_game():
    conn = get_conn()
    st = _load_territory_state(conn)
    st["status"] = "idle"
    st["version"] = int(st.get("version", 0)) + 1
    _save_territory_state(conn, st)
    conn.commit()
    conn.close()
    return {**st, "scores": _count_territory_scores(st["board"])}


@app.post("/api/territory/claim")
async def claim_territory_cell(req: TerritoryClaimReq):
    conn = get_conn()
    row = conn.execute("SELECT id, seat_no, name FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    st = _load_territory_state(conn)
    if st.get("status") != "active":
        conn.close()
        raise HTTPException(status_code=400, detail="領地戰尚未開始或已結束")
    if req.round_id is not None and req.round_id != st.get("round_id"):
        conn.close()
        raise HTTPException(status_code=409, detail="遊戲已進入新一局，請重新作答")

    team_obj = next((g for g in TERRITORY_GROUPS if row["seat_no"] in g["seats"]), None)
    if not team_obj:
        if row["seat_no"] >= 15 and req.team_id in (1, 2, 3):
            team_obj = next(g for g in TERRITORY_GROUPS if g["id"] == req.team_id)
        elif row["seat_no"] >= 15:
            team_obj = TERRITORY_GROUPS[0]
        else:
            conn.close()
            raise HTTPException(status_code=400, detail="找不到所屬隊伍")

    r, c = req.r, req.c
    if not (0 <= r < st["rows"] and 0 <= c < st["cols"]):
        conn.close()
        raise HTTPException(status_code=400, detail="座標超出地圖範圍")
    if f"{r},{c}" in st["castles"]:
        conn.close()
        raise HTTPException(status_code=400, detail="不能佔領城堡喔！")

    tid = team_obj["id"]
    st["board"][r][c] = tid
    st["cell_labels"][f"{r},{c}"] = row["name"]
    enclosed = apply_hex_go_captures(st["board"], st["castles"], st["rows"], st["cols"], tid)
    for er, ec in enclosed:
        st["cell_labels"][f"{er},{ec}"] = row["name"]

    msg = (
        f"🔥 {row['seat_no']}號{row['name']} 佔領 ({r+1},{c+1}) 並圍吃 {len(enclosed)} 格！"
        if enclosed else
        f"🚩 {row['seat_no']}號{row['name']} 佔領了 ({r+1},{c+1})"
    )
    st["recent_events"] = ([msg] + st.get("recent_events", []))[:6]
    st["version"] = int(st.get("version", 0)) + 1
    _save_territory_state(conn, st)
    conn.commit()
    conn.close()
    return {
        "ok": True,
        "enclosed_count": len(enclosed),
        "message": msg,
        "state": {**st, "scores": _count_territory_scores(st["board"])},
    }


@app.get("/api/territory/question")
async def get_territory_question(stage_id: str = "ALL"):
    stages = [s for s in get_merged_stages() if s.get("subject") in ("國語", "數學")]
    if stage_id in ("國語", "數學"):
        pool_stages = [s for s in stages if s.get("subject") == stage_id]
    elif stage_id != "ALL":
        pool_stages = [s for s in stages if s["id"] == stage_id]
    else:
        pool_stages = stages
    pool = []
    for st in pool_stages:
        for q in st.get("questions", []):
            pool.append((st, q))
    if not pool:
        raise HTTPException(status_code=404, detail="找不到題目")
    st, q = secrets.choice(pool)
    return {
        "stage_title": f"{st.get('subject', '')}・{st.get('lesson', '')}",
        "q": q["q"],
        "options": q["options"],
        "ans": q["ans"],
        "exp": q.get("exp", ""),
    }


class TerritoryRewardReq(BaseModel):
    scores: dict[str, int]  # team_id ("1","2","3") -> tile count


@app.post("/api/territory/reward")
async def reward_territory_game(req: TerritoryRewardReq):
    ranked = sorted(TERRITORY_GROUPS, key=lambda g: req.scores.get(str(g["id"]), 0), reverse=True)
    gold_tiers = [30, 15, 10]
    exp_tiers = [40, 20, 15]
    conn = get_conn()
    rewards = []
    for idx, g in enumerate(ranked):
        bg = gold_tiers[idx]
        be = exp_tiers[idx]
        for seat_no in g["seats"]:
            row = conn.execute("SELECT * FROM students WHERE seat_no = ?", (seat_no,)).fetchone()
            if not row or not row["pet_id"]:
                continue
            max_lv = get_pet_max_level(row["pet_id"])
            new_exp = min(LEVEL_EXP_TABLE[max_lv] + 200, row["pet_exp"] + be)
            pet_exps = get_pet_exps(row)
            pet_exps[row["pet_id"]] = new_exp
            conn.execute(
                "UPDATE students SET gold = ?, pet_exp = ?, pet_exps_json = ? WHERE id = ?",
                (row["gold"] + bg, new_exp, json.dumps(pet_exps), row["id"]),
            )
        rewards.append({"team_id": g["id"], "name": g["name"], "tiles": req.scores.get(str(g["id"]), 0), "gold": bg, "exp": be})
    conn.commit()
    conn.close()
    return {"ok": True, "rewards": rewards}


# ====== Teacher-Assigned Daily Tasks ======
class DailyTaskCreateReq(BaseModel):
    title: str
    target_type: str = "stage"  # 'stage', 'correct_count', 'gym', 'custom'
    target_value: str = ""
    target_student_id: str = "all"
    reward_gold: int = 30
    reward_exp: int = 40


class DailyTaskClaimReq(BaseModel):
    token: str


def _is_daily_task_completed(task: dict, student_row, conn) -> bool:
    ttype = task["target_type"]
    tval = task["target_value"] or ""
    if ttype == "stage":
        cleared = json.loads(student_row["cleared_stages_json"] or "{}")
        pcts = json.loads(student_row["stage_pcts_json"] or "{}") if "stage_pcts_json" in student_row.keys() else {}
        return tval in cleared or pcts.get(tval, 0) > 0
    if ttype == "correct_count":
        try:
            need = int(tval)
        except ValueError:
            need = 10
        return (student_row["total_correct"] or 0) >= need
    if ttype == "gym":
        cnt = conn.execute("SELECT COUNT(*) as c FROM gym_logs WHERE student_id = ?", (student_row["id"],)).fetchone()["c"]
        return cnt > 0
    return True


@app.get("/api/teacher/daily-tasks", dependencies=[Depends(verify_teacher)])
async def teacher_list_daily_tasks():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM daily_tasks ORDER BY id DESC LIMIT 30").fetchall()
    conn.close()
    tasks = []
    for r in rows:
        claimed = json.loads(r["claimed_by_json"] or "[]")
        tasks.append({
            "id": r["id"],
            "task_date": r["task_date"],
            "title": r["title"],
            "target_type": r["target_type"],
            "target_value": r["target_value"],
            "target_student_id": r["target_student_id"],
            "reward_gold": r["reward_gold"],
            "reward_exp": r["reward_exp"],
            "claimed_count": len(claimed),
            "claimed_by": claimed,
        })
    return {"tasks": tasks}


@app.post("/api/teacher/daily-tasks", dependencies=[Depends(verify_teacher)])
async def teacher_create_daily_task(req: DailyTaskCreateReq):
    title = req.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="請輸入每日任務名稱")
    today_str = datetime.datetime.now().strftime("%Y-%m-%d")
    conn = get_conn()
    conn.execute(
        """
        INSERT INTO daily_tasks (task_date, title, target_type, target_value, target_student_id, reward_gold, reward_exp, claimed_by_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, '[]', ?)
        """,
        (today_str, title, req.target_type, req.target_value, req.target_student_id or "all", max(0, req.reward_gold), max(0, req.reward_exp), time.time()),
    )
    conn.commit()
    conn.close()
    return {"ok": True}


@app.delete("/api/teacher/daily-tasks/{task_id}", dependencies=[Depends(verify_teacher)])
async def teacher_delete_daily_task(task_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM daily_tasks WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/daily-tasks")
async def student_list_daily_tasks(token: str):
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    rows = conn.execute("SELECT * FROM daily_tasks ORDER BY id DESC LIMIT 20").fetchall()
    out = []
    for r in rows:
        target_sid = r["target_student_id"] or "all"
        if target_sid != "all" and target_sid != row["id"]:
            continue
        claimed = json.loads(r["claimed_by_json"] or "[]")
        is_claimed = row["id"] in claimed
        can_claim = (not is_claimed) and _is_daily_task_completed(dict(r), row, conn)
        out.append({
            "id": r["id"],
            "task_date": r["task_date"],
            "title": r["title"],
            "target_type": r["target_type"],
            "target_value": r["target_value"],
            "target_student_id": target_sid,
            "reward_gold": r["reward_gold"],
            "reward_exp": r["reward_exp"],
            "claimed": is_claimed,
            "can_claim": can_claim,
        })
    conn.close()
    return {"tasks": out}


@app.post("/api/daily-tasks/{task_id}/claim")
async def student_claim_daily_task(task_id: int, req: DailyTaskClaimReq):
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    trow = conn.execute("SELECT * FROM daily_tasks WHERE id = ?", (task_id,)).fetchone()
    if not trow:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到此每日任務")
    target_sid = trow["target_student_id"] or "all"
    if target_sid != "all" and target_sid != row["id"]:
        conn.close()
        raise HTTPException(status_code=403, detail="此任務不是指派給你的喔")
    claimed = json.loads(trow["claimed_by_json"] or "[]")
    if row["id"] in claimed:
        conn.close()
        raise HTTPException(status_code=400, detail="你已經領取過這個任務的獎勵囉！")
    if not _is_daily_task_completed(dict(trow), row, conn):
        conn.close()
        raise HTTPException(status_code=400, detail="尚未達成任務條件，完成後再來領取！")

    claimed.append(row["id"])
    max_lv = get_pet_max_level(row["pet_id"])
    new_exp = min(LEVEL_EXP_TABLE[max_lv] + 200, row["pet_exp"] + trow["reward_exp"])
    pet_exps = get_pet_exps(row)
    if row["pet_id"]:
        pet_exps[row["pet_id"]] = new_exp
    conn.execute(
        "UPDATE students SET gold = gold + ?, pet_exp = ?, pet_exps_json = ? WHERE id = ?",
        (trow["reward_gold"], new_exp, json.dumps(pet_exps), row["id"]),
    )
    conn.execute("UPDATE daily_tasks SET claimed_by_json = ? WHERE id = ?", (json.dumps(claimed), task_id))
    conn.commit()
    updated = conn.execute("SELECT * FROM students WHERE id = ?", (row["id"],)).fetchone()
    conn.close()
    return {
        "ok": True,
        "reward_gold": trow["reward_gold"],
        "reward_exp": trow["reward_exp"],
        "student": serialize_student(updated),
    }


# ====== Student Wrong-Question Review Mode ======
class WrongReviewReq(BaseModel):
    token: str
    question_text: str
    selected_option: int


def _find_question_by_text(q_text: str) -> Optional[dict]:
    for s in get_merged_stages():
        for q_obj in s.get("questions", []):
            if q_obj["q"] == q_text:
                return {
                    "stage_id": s["id"],
                    "stage_title": f"{s['subject']}・{s['lesson']}《{s['title']}》",
                    "q": q_obj["q"],
                    "options": q_obj["options"],
                    "ans": q_obj["ans"],
                    "exp": q_obj.get("exp", ""),
                }
    return None


@app.get("/api/student/wrong-questions")
async def get_student_wrong_questions(token: str):
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    logs = conn.execute(
        "SELECT question_text, stage_title, MAX(created_at) as last_ts, COUNT(*) as miss_count FROM answer_logs WHERE student_id = ? AND is_correct = 0 GROUP BY question_text, stage_title ORDER BY last_ts DESC LIMIT 30",
        (row["id"],),
    ).fetchall()
    conn.close()
    questions = []
    seen = set()
    for l in logs:
        qt = l["question_text"]
        if qt in seen:
            continue
        q_full = _find_question_by_text(qt)
        if q_full:
            seen.add(qt)
            questions.append({**q_full, "miss_count": l["miss_count"]})
    return {"questions": questions}


@app.post("/api/student/wrong-questions/resolve")
async def resolve_student_wrong_question(req: WrongReviewReq):
    conn = get_conn()
    row = conn.execute("SELECT * FROM students WHERE token = ?", (req.token,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到學生")
    q_full = _find_question_by_text(req.question_text)
    if not q_full:
        conn.close()
        raise HTTPException(status_code=404, detail="找不到此題目")

    is_correct = req.selected_option == q_full["ans"]
    if is_correct:
        conn.execute(
            "UPDATE answer_logs SET is_correct = 1 WHERE student_id = ? AND question_text = ? AND is_correct = 0",
            (row["id"], req.question_text),
        )
        gained_gold = 3
        gained_exp = 10
        max_lv = get_pet_max_level(row["pet_id"])
        new_exp = min(LEVEL_EXP_TABLE[max_lv] + 200, row["pet_exp"] + gained_exp)
        pet_exps = get_pet_exps(row)
        if row["pet_id"]:
            pet_exps[row["pet_id"]] = new_exp
        conn.execute(
            "UPDATE students SET gold = gold + ?, pet_exp = ?, pet_exps_json = ? WHERE id = ?",
            (gained_gold, new_exp, json.dumps(pet_exps), row["id"]),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM students WHERE id = ?", (row["id"],)).fetchone()
        conn.close()
        return {
            "correct": True,
            "explanation": q_full["exp"],
            "gained_gold": gained_gold,
            "gained_exp": gained_exp,
            "student": serialize_student(updated),
        }
    conn.close()
    return {
        "correct": False,
        "correct_ans": q_full["ans"],
        "explanation": q_full["exp"],
    }
