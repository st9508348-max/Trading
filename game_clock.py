import time
from datetime import datetime, timezone

from config import SECONDS_PER_SIMULATED_DAY
from database import fetch_one, get_db
from daily_report import create_daily_report
from portfolio import ensure_player, portfolio_value_at


def initialize_clock():
    player = ensure_player()
    now = time.time()
    with get_db() as db:
        db.execute(
            """INSERT OR IGNORE INTO game_state(id, started_at, simulated_day, day_start_value, last_tick_at, paused, paused_at)
               VALUES(1, ?, 1, ?, ?, 0, NULL)""",
            (now, player["starting_balance"], now),
        )
    sync_clock()


def sync_clock(now=None):
    now = now or time.time()
    state = fetch_one("SELECT * FROM game_state WHERE id=1")
    if state and state.get("paused"):
        return get_clock_state(state["paused_at"])
    if not state:
        initialize_clock()
        state = fetch_one("SELECT * FROM game_state WHERE id=1")
    target_day = int((now - state["started_at"]) // SECONDS_PER_SIMULATED_DAY) + 1
    player = ensure_player()
    day_start_value = state["day_start_value"]
    current_day = state["simulated_day"]
    while current_day < target_day:
        boundary = state["started_at"] + current_day * SECONDS_PER_SIMULATED_DAY
        boundary_iso = datetime.fromtimestamp(boundary, timezone.utc).isoformat()
        create_daily_report(
            player["id"], current_day, day_start_value,
            datetime.fromtimestamp(state["started_at"] + (current_day - 1) * SECONDS_PER_SIMULATED_DAY,
                                   timezone.utc).isoformat(),
            boundary_iso,
        )
        day_start_value = portfolio_value_at(player["id"], boundary_iso)
        current_day += 1
    with get_db() as db:
        db.execute(
            "UPDATE game_state SET simulated_day=?, day_start_value=?, last_tick_at=? WHERE id=1",
            (current_day, day_start_value, now),
        )
    return get_clock_state(now)


def toggle_clock(now=None):
    now = now or time.time()
    state = fetch_one("SELECT * FROM game_state WHERE id=1")
    if not state:
        initialize_clock()
        state = fetch_one("SELECT * FROM game_state WHERE id=1")
    with get_db() as db:
        if state["paused"]:
            paused_at = state["paused_at"] or now
            db.execute(
                "UPDATE game_state SET started_at=?, paused=0, paused_at=NULL, last_tick_at=? WHERE id=1",
                (state["started_at"] + (now - paused_at), now),
            )
        else:
            db.execute(
                "UPDATE game_state SET paused=1, paused_at=?, last_tick_at=? WHERE id=1",
                (now, now),
            )
    return get_clock_state(now)


def get_clock_state(now=None):
    now = now or time.time()
    state = fetch_one("SELECT * FROM game_state WHERE id=1")
    effective_now = state["paused_at"] if state["paused"] else now
    elapsed = max(0, effective_now - state["started_at"])
    day_elapsed = elapsed % SECONDS_PER_SIMULATED_DAY
    remaining = max(0, SECONDS_PER_SIMULATED_DAY - day_elapsed)
    return {
        "paused": bool(state["paused"]),
        "simulated_day": int(elapsed // SECONDS_PER_SIMULATED_DAY) + 1,
        "seconds_until_next_day": int(remaining),
        "day_length_seconds": SECONDS_PER_SIMULATED_DAY,
        "next_day_at": state["started_at"]
        + (int(elapsed // SECONDS_PER_SIMULATED_DAY) + 1) * SECONDS_PER_SIMULATED_DAY,
    }