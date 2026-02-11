# Blue Jays Data Engineer Assessment

## Project Structure

```
config.py            # Database connection configuration
schema.sql           # Part 1 - Table definitions (game, linescore, runner_play)
create_tables.py     # Executes schema.sql against the database
etl_pipeline.py      # Part 2 - Transform and load data
queries.sql          # Part 3 - SQL queries
README.md
```

## Prerequisites

- Python 3.9+
- PostgreSQL (tested with [Neon](https://neon.tech/))

```bash
pip install psycopg2-binary pandas
```

## Database Configuration

Set the `DATABASE_URL` environment variable to your PostgreSQL connection string:

```bash
export DATABASE_URL="postgresql://user:password@host:port/dbname?sslmode=require"
```

Or edit the default value in `config.py` directly.

## How to Run

### 1. Create Tables (Part 1)

```bash
python create_tables.py
```

Reads `schema.sql` and creates the `game`, `linescore`, and `runner_play` tables. Running again will drop and recreate all tables.

### 2. Load Data (Part 2)

```bash
python etl_pipeline.py /path/to/data
```

Pass the path to the directory containing the date-stamped folders. The script expects each folder to contain `sport_1/games.csv`, `sport_1/linescores.csv`, and `sport_1/runners.csv`. Empty or missing folders are skipped.

- **Games (2a):** Deduplicates by `gamePk`, keeping the most recent `gameDate`.
- **Linescores (2b):** Deduplicates by `(gamePk, inning, half)`, computes `battingteam_score` and `battingteam_score_diff`.
- **Runners (2c):** Deduplicates by `(gamePk, atBatIndex, playIndex, runnerid)`, maps base codes, computes derived boolean columns.

### 3. Run Queries (Part 3)

Queries are in `queries.sql`. Run with any PostgreSQL client:

```bash
psql $DATABASE_URL -f queries.sql
```

## Part 1 - Table Definitions

| Table | Primary Key | Notes |
|---|---|---|
| `game` | `gamepk` | All fields from games.csv. `gamedate` as TIMESTAMP, `officialdate` as DATE. |
| `linescore` | `(gamepk, inning, half)` | Composite key per half-inning. Includes computed `battingteam_score` and `battingteam_score_diff`. |
| `runner_play` | `(gamepk, atbatindex, playindex, runnerid)` | Base codes: B, 1B, 2B, 3B, HM. `playid` as UUID (nullable). |

Indexes on `gametype`, team IDs, `eventtype`, and runner IDs.

## Part 2 - ETL Design Decisions

- **eventtype/movementreason:** Used the `eventType` and `movementReason` source columns because they provide standardised codes more consistent for querying than the `event` column.
- **Base mapping:** Empty/null start = B (batter). "score" end = HM (home). Empty/null end = NULL.
- **reachedbase:** Set to endbase when safe, NULL when out.
- **Home run exclusion:** `is_firsttothird` and `is_secondtohome` set to FALSE on home runs per the spec.
- **Performance:** `execute_batch` for bulk inserts. `ON CONFLICT DO NOTHING` for idempotent loads.

## Part 3 - Query Answers

**3a)** Counts wins per team across home and away in completed regular season games.

**3b)** Filters runner_play for successful stolen base events joined to regular season games.

**3c)** Counts baserunner advances exceeding expected movement: >1 base on singles, >2 on doubles. Uses numeric base values to measure advancement distance.

**3d)** Joins each game's winner with their worst `battingteam_score_diff` during the game. The most negative value across all games is the largest comeback.

**3e)** Counts games where the winning team had `battingteam_score_diff < 0` at the start of any half-inning. Covers all 2025 game types as specified; a commented-out regular-season-only variant is included.

**3f)** Defines baserunner aggressiveness as the rate of aggressive plays (extra-base advances, first-to-third, second-to-home, steals) divided by total on-base opportunities. Minimum 100 opportunities to filter small samples.
