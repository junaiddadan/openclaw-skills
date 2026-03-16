---
name: garmin-sync
description: Sync activities from Garmin Connect to a local Markdown log. Fetches new activities, lap data, and appends them to memory/garmin-activities.md. Use when asked to sync Garmin, update the activity log, or check for new workouts.
---

# Garmin Connect Sync Skill

Syncs Garmin Connect activities (including lap data) to a local Markdown log file.

## Requirements

Python 3.10+ and the `garminconnect` package must be installed.

Credentials must be stored at:
- `<workspace>/.secrets/garmin.json`

Format:
```json
{
  "email": "your@email.com",
  "password": "your-garmin-password"
}
```

Tokens are cached to `<workspace>/.secrets/garmin-tokens.json` after first login.

State (last sync, synced IDs) is stored at `<workspace>/.secrets/garmin-sync-state.json`.

Output is appended to `<workspace>/memory/garmin-activities.md`.

Lap data is stored in `<workspace>/memory/garmin-lap-data.json`.

## Setup (first time only)

```bash
pip install garminconnect
```

## Usage

Run from the `exec` tool. The script auto-detects workspace path (`/workspace` or `~/.openclaw/workspace`).

### Sync new activities
```bash
pip install -q garminconnect && python3 ~/.openclaw/workspace/skills/garmin-sync/scripts/garmin-sync.py
```

### Sync only missing lap data (no new activities)
```bash
python3 ~/.openclaw/workspace/skills/garmin-sync/scripts/garmin-sync.py --sync-missing-laps
```

### Force re-fetch all lap data
```bash
python3 ~/.openclaw/workspace/skills/garmin-sync/scripts/garmin-sync.py --sync-laps
```

## What it does

1. Authenticates with Garmin Connect (uses cached tokens after first run)
2. Fetches activities since last sync date (or last 3 years if first run)
3. Fetches lap-level data for each new activity (pace, HR, duration per lap)
4. Appends formatted activity entries to `memory/garmin-activities.md`
5. Updates `memory/garmin-lap-data.json` with lap-level detail
6. Saves sync state so it does not re-sync already-seen activities

## Output format

Activities are appended as Markdown:

```
### DD/MM/YYYY - Activity Name (Garmin)
- Distance: X.X km
- Duration: Xm
- Avg pace: X:XX/km
- Avg HR: XXX bpm
- Max HR: XXX bpm
- Elevation: XXXm
- Calories: XXX
- **Work lap paces:** X:XX/km, X:XX/km, ...
```

## Cron setup

To keep activities synced automatically, add a cron job (isolated, runs on macOS node):

```json
{
  "name": "garmin-sync",
  "schedule": { "kind": "cron", "expr": "0 */6 * * *", "tz": "Africa/Johannesburg" },
  "payload": {
    "kind": "agentTurn",
    "message": "Run the Garmin sync script. Use exec to run: pip install -q garminconnect && python3 ~/.openclaw/workspace/skills/garmin-sync/scripts/garmin-sync.py"
  },
  "sessionTarget": "isolated"
}
```

## Troubleshooting

**Login failed**: Delete `<workspace>/.secrets/garmin-tokens.json` to force a fresh login using credentials from `garmin.json`.

**No new activities**: The sync state tracks already-synced IDs. If you need to reset, delete or edit `garmin-sync-state.json`.

**Missing lap data**: Run with `--sync-missing-laps` to fetch laps for any activities that do not have them yet.

**"garminconnect not installed"**: Run `pip install garminconnect` before the sync script.
