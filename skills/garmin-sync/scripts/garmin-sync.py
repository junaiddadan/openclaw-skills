#!/usr/bin/env python3
"""
Garmin Connect Activity Sync
Fetches new activities from Garmin and appends them to the workout log.
Includes lap-level data for detailed analysis.
"""

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

try:
    from garminconnect import Garmin
except ImportError:
    print("ERROR: garminconnect not installed. Run: pip install garminconnect")
    sys.exit(1)

# Paths
WORKSPACE = Path("/workspace") if os.path.exists("/workspace/.secrets") else Path("/root/.openclaw/workspace")
SECRETS_PATH = WORKSPACE / ".secrets/garmin.json"
STATE_PATH = WORKSPACE / ".secrets/garmin-sync-state.json"
LOG_PATH = WORKSPACE / "memory/garmin-activities.md"
LAP_DATA_PATH = WORKSPACE / "memory/garmin-lap-data.json"
TOKEN_PATH = WORKSPACE / ".secrets/garmin-tokens.json"

def load_credentials():
    with open(SECRETS_PATH) as f:
        return json.load(f)

def load_state():
    if STATE_PATH.exists():
        with open(STATE_PATH) as f:
            return json.load(f)
    return {"last_sync": None, "synced_ids": [], "lap_fetched_ids": []}

def save_state(state):
    with open(STATE_PATH, "w") as f:
        json.dump(state, f, indent=2)

def load_lap_data():
    """Load existing lap data."""
    if LAP_DATA_PATH.exists():
        with open(LAP_DATA_PATH) as f:
            return json.load(f)
    return {}

def save_lap_data(lap_data):
    """Save lap data."""
    with open(LAP_DATA_PATH, "w") as f:
        json.dump(lap_data, f, indent=2)

def get_garmin_client(creds):
    """Authenticate with Garmin Connect, using cached tokens if available."""
    client = Garmin(creds["email"], creds["password"])
    
    if TOKEN_PATH.exists():
        try:
            with open(TOKEN_PATH) as f:
                tokens = json.load(f)
            client.login(tokens)
            print("Logged in with cached tokens")
            return client
        except Exception as e:
            print(f"Token login failed ({e}), doing full login...")
    
    client.login()
    
    try:
        tokens = client.garth.dumps()
        with open(TOKEN_PATH, "w") as f:
            json.dump(tokens, f)
        os.chmod(str(TOKEN_PATH), 0o600)
        print("Logged in and saved tokens")
    except Exception as e:
        print(f"Warning: couldn't save tokens: {e}")
    
    return client

def fetch_laps_for_activity(client, activity_id):
    """Fetch lap data for a specific activity."""
    try:
        splits = client.get_activity_splits(activity_id)
        if splits and "lapDTOs" in splits:
            laps = []
            for lap in splits["lapDTOs"]:
                lap_info = {
                    "lap_number": lap.get("lapIndex", 0),
                    "distance_km": round(lap.get("totalDistance", 0) / 1000, 2),
                    "duration_sec": lap.get("totalTime", 0),
                    "avg_hr": lap.get("averageHR", None),
                    "max_hr": lap.get("maxHR", None),
                    "avg_pace_sec_km": lap.get("averageSpeed", None),  # in m/s
                    "calories": lap.get("totalCalories", None),
                    "is_active": lap.get("activeLap", True),
                }
                
                # Convert speed (m/s) to pace (min/km)
                if lap_info["avg_pace_sec_km"] and lap_info["avg_pace_sec_km"] > 0:
                    pace_sec_per_km = 1000 / lap_info["avg_pace_sec_km"]
                    pace_mins = int(pace_sec_per_km // 60)
                    pace_secs = int(pace_sec_per_km % 60)
                    lap_info["avg_pace"] = f"{pace_mins}:{pace_secs:02d}/km"
                    lap_info["avg_pace_sec_km"] = round(pace_sec_per_km, 1)
                else:
                    lap_info["avg_pace"] = None
                
                # Format duration
                if lap_info["duration_sec"]:
                    mins = int(lap_info["duration_sec"] // 60)
                    secs = int(lap_info["duration_sec"] % 60)
                    lap_info["duration"] = f"{mins}:{secs:02d}"
                
                laps.append(lap_info)
            return laps
    except Exception as e:
        print(f"  Warning: couldn't fetch laps for {activity_id}: {e}")
    return None

def format_activity(act, lap_data=None):
    """Format a Garmin activity into a markdown log entry."""
    name = act.get("activityName", "Unknown")
    act_type = act.get("activityType", {}).get("typeKey", "unknown")
    start = act.get("startTimeLocal", "")
    activity_id = str(act.get("activityId", ""))
    
    try:
        dt = datetime.strptime(start, "%Y-%m-%d %H:%M:%S")
        date_str = dt.strftime("%d/%m/%Y")
        time_str = dt.strftime("%H:%M")
    except (ValueError, TypeError):
        date_str = start
        time_str = ""
    
    duration_secs = act.get("duration", 0)
    duration_mins = int(duration_secs / 60) if duration_secs else 0
    
    distance_m = act.get("distance", 0)
    distance_km = round(distance_m / 1000, 2) if distance_m else 0
    
    avg_hr = act.get("averageHR", None)
    max_hr = act.get("maxHR", None)
    calories = act.get("calories", None)
    
    avg_pace = ""
    if distance_km > 0 and duration_mins > 0 and act_type in ["running", "trail_running", "treadmill_running"]:
        pace_mins = duration_mins / distance_km
        pace_m = int(pace_mins)
        pace_s = int((pace_mins - pace_m) * 60)
        avg_pace = f"{pace_m}:{pace_s:02d}/km"
    
    elevation = act.get("elevationGain", None)
    
    lines = [f"### {date_str} — {name} (Garmin)"]
    
    details = []
    if distance_km > 0:
        details.append(f"Distance: {distance_km} km")
    if duration_mins > 0:
        if duration_mins >= 60:
            hours = duration_mins // 60
            mins = duration_mins % 60
            details.append(f"Duration: {hours}h {mins}m")
        else:
            details.append(f"Duration: {duration_mins}m")
    if avg_pace:
        details.append(f"Avg pace: {avg_pace}")
    if avg_hr:
        details.append(f"Avg HR: {avg_hr} bpm")
    if max_hr:
        details.append(f"Max HR: {max_hr} bpm")
    if elevation and elevation > 0:
        details.append(f"Elevation: {round(elevation)}m")
    if calories and calories > 0:
        details.append(f"Calories: {round(calories)}")
    
    for d in details:
        lines.append(f"- {d}")
    
    # Add lap summary if available
    if lap_data and len(lap_data) > 0:
        active_laps = [l for l in lap_data if l.get("is_active", True)]
        if active_laps:
            # For interval workouts, show active lap paces
            paces = [l.get("avg_pace") for l in active_laps if l.get("avg_pace")]
            if paces:
                lines.append(f"- **Work lap paces:** {', '.join(paces)}")
    
    return "\n".join(lines), dt, activity_id

def sync_lap_data_for_all(client, force=False):
    """Fetch lap data for all activities that don't have it yet."""
    print("\n=== Syncing lap-level data ===")
    
    state = load_state()
    lap_data = load_lap_data()
    
    # Get list of all activity IDs from the state
    all_ids = set(state.get("synced_ids", []))
    fetched_ids = set(state.get("lap_fetched_ids", []))
    
    to_fetch = all_ids - fetched_ids if not force else all_ids
    to_fetch = list(to_fetch)
    
    if not to_fetch:
        print("All activities already have lap data.")
        return
    
    print(f"Fetching lap data for {len(to_fetch)} activities...")
    
    count = 0
    for act_id in to_fetch:
        count += 1
        print(f"  [{count}/{len(to_fetch)}] Fetching laps for {act_id}...")
        
        laps = fetch_laps_for_activity(client, act_id)
        if laps:
            lap_data[act_id] = laps
            print(f"    Found {len(laps)} laps")
        else:
            lap_data[act_id] = []  # Mark as checked but empty
            print(f"    No lap data available")
        
        fetched_ids.add(act_id)
        
        # Save progress every 10 activities
        if count % 10 == 0:
            save_lap_data(lap_data)
            state["lap_fetched_ids"] = list(fetched_ids)
            save_state(state)
    
    save_lap_data(lap_data)
    state["lap_fetched_ids"] = list(fetched_ids)
    save_state(state)
    
    print(f"✅ Lap data saved for {len([k for k, v in lap_data.items() if v])} activities")

def main():
    print("=== Garmin Connect Sync ===")
    
    creds = load_credentials()
    state = load_state()
    lap_data = load_lap_data()
    
    client = get_garmin_client(creds)
    
    # Check if we're doing a full lap data resync
    if len(sys.argv) > 1 and sys.argv[1] == "--sync-laps":
        sync_lap_data_for_all(client, force=True)
        return
    
    if len(sys.argv) > 1 and sys.argv[1] == "--sync-missing-laps":
        sync_lap_data_for_all(client, force=False)
        return
    
    # Regular activity sync
    if state["last_sync"]:
        start_date = datetime.fromisoformat(state["last_sync"]).date()
    else:
        start_date = (datetime.now() - timedelta(days=3*365)).date()
    
    end_date = datetime.now().date()
    
    print(f"Fetching activities from {start_date} to {end_date}...")
    
    try:
        activities = client.get_activities_by_date(
            start_date.isoformat(),
            end_date.isoformat()
        )
    except Exception as e:
        print(f"Error fetching activities: {e}")
        sys.exit(1)
    
    if not activities:
        print("No activities found.")
        save_state({
            "last_sync": datetime.now().isoformat(),
            "synced_ids": state.get("synced_ids", []),
            "lap_fetched_ids": state.get("lap_fetched_ids", [])
        })
        return
    
    print(f"Found {len(activities)} activities")
    
    synced_ids = set(state.get("synced_ids", []))
    fetched_lap_ids = set(state.get("lap_fetched_ids", []))
    new_activities = [a for a in activities if str(a.get("activityId")) not in synced_ids]
    
    if not new_activities:
        print("All activities already synced.")
        # Still try to fetch missing lap data
        sync_lap_data_for_all(client, force=False)
        save_state({
            "last_sync": datetime.now().isoformat(),
            "synced_ids": list(synced_ids),
            "lap_fetched_ids": list(fetched_lap_ids)
        })
        return
    
    print(f"Syncing {len(new_activities)} new activities...")
    
    entries = []
    for act in new_activities:
        act_id = str(act.get("activityId"))
        
        # Fetch lap data for new activity
        print(f"  Fetching laps for {act_id}...")
        laps = fetch_laps_for_activity(client, act_id)
        if laps:
            lap_data[act_id] = laps
            fetched_lap_ids.add(act_id)
        
        entry, dt, _ = format_activity(act, laps)
        entries.append((dt, entry, act_id))
    
    entries.sort(key=lambda x: x[0])
    
    if not LOG_PATH.exists():
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_PATH, "w") as f:
            f.write("# Garmin Activities Log\n\nAuto-synced from Garmin Connect.\n\n---\n\n")
    
    with open(LOG_PATH, "a") as f:
        for dt, entry, act_id in entries:
            f.write(f"\n{entry}\n")
    
    for _, _, act_id in entries:
        synced_ids.add(act_id)
    
    save_lap_data(lap_data)
    save_state({
        "last_sync": datetime.now().isoformat(),
        "synced_ids": list(synced_ids),
        "lap_fetched_ids": list(fetched_lap_ids)
    })
    
    print(f"✅ Synced {len(entries)} new activities to {LOG_PATH}")
    
    # Rebuild combined training log
    build_script = WORKSPACE / "scripts/build-training-log.py"
    if build_script.exists():
        import subprocess
        subprocess.run([sys.executable, str(build_script)], check=False)

if __name__ == "__main__":
    main()
