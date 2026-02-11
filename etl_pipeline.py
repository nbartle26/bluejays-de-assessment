import psycopg2
import psycopg2.extras
import pandas as pd
import os
import sys
from config import DATABASE_URL


def get_all_date_folders(data_path):
    #Return sorted list of date-stamped subdirectory paths
    folders = []
    for item in sorted(os.listdir(data_path)):
        folder_path = os.path.join(data_path, item)
        if os.path.isdir(folder_path):
            folders.append(folder_path)
    return folders


def read_csvs_from_folders(date_folders, filename):
    #Read a specific CSV from every date folder's sport_1/ directory. Returns a single concatenated DataFrame.
    frames = []
    for folder in date_folders:
        csv_path = os.path.join(folder, "sport_1", filename)
        if not os.path.exists(csv_path):
            continue
        try:
            df = pd.read_csv(csv_path)
            if not df.empty:
                frames.append(df)
        except Exception as e:
            print(f"  Warning: could not read {csv_path}: {e}")
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


#Process Games
def process_games(date_folders, conn):
    #Read games data and load it into the game table3When a game appears on multiple dates, keep the most recent version
    print("processing games") #sanity check
    df = read_csvs_from_folders(date_folders, "games.csv")
    if df.empty:
        print("  No games data found.")
        return

    # Deduplicate: keep the row with the latest gameDate for each gamePk
    df["gameDate"] = pd.to_datetime(df["gameDate"])
    df = df.sort_values("gameDate").drop_duplicates(subset=["gamePk"], keep="last")
    print(f"  Unique games: {len(df)}")

    cursor = conn.cursor()
    insert_sql = """
        INSERT INTO game (
            gamepk, gamedate, officialdate, sportid, gametype,
            codedgamestate, detailedstate, awayteamid, awayteamname,
            awayteamscore, hometeamid, hometeamname, hometeamscore,
            venueid, venuename, scheduledinnings
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (gamepk) DO NOTHING
    """

    rows = []
    for _, r in df.iterrows():
        rows.append((
            int(r["gamePk"]),
            r["gameDate"],
            r["officialDate"],
            int(r["sportId"]),
            r["gameType"],
            r["codedGameState"],
            r["detailedState"],
            int(r["awayteamid"]),
            r["awayteamname"],
            safe_int(r["awayteamscore"]),
            int(r["hometeamid"]),
            r["hometeamname"],
            safe_int(r["hometeamscore"]),
            int(r["venueid"]),
            r["venuename"],
            int(r["scheduledInnings"]),
        ))

    psycopg2.extras.execute_batch(cursor, insert_sql, rows, page_size=500)
    conn.commit()
    print(f"  Loaded {len(rows)} games.")




#Process Linescores
def compute_linescore_fields(df):
    df = df.sort_values(["gamePk", "inning", "half"]).reset_index(drop=True)

    batting_scores = []
    diff_scores = []

    for gamepk, grp in df.groupby("gamePk", sort=False):
        # Track cumulative runs per team BEFORE each half-inning
        team_runs = {}  # battingteamid -> cumulative runs so far
        for idx, row in grp.iterrows():
            team = row["battingteamid"]
            runs_this_inning = int(row["runs"]) if pd.notna(row["runs"]) else 0

            # Initialise team if first appearance
            if team not in team_runs:
                team_runs[team] = 0

            # Scores at the start of this half-inning (before runs are added)
            batting_score = team_runs[team]
            fielding_score = sum(v for k, v in team_runs.items() if k != team)

            batting_scores.append(batting_score)
            diff_scores.append(batting_score - fielding_score)

            # Update cumulative total after recording start-of-inning values
            team_runs[team] += runs_this_inning

    df["battingteam_score"] = batting_scores
    df["battingteam_score_diff"] = diff_scores
    return df


def process_linescores(date_folders, conn):
    #Read linescores data, compute additional fields, and load into the linescore table.  Linescores that appear on multiple dates are identical,
    #so we simply deduplicate on (gamePk, inning, half).
    print("processing linescores")   #sanity check
    df = read_csvs_from_folders(date_folders, "linescores.csv")
    if df.empty:
        print("  No linescore data found.")
        return

    #deduplicate — keep first occurrence
    df = df.drop_duplicates(subset=["gamePk", "inning", "half"], keep="first")
    print(f"  Unique linescore rows: {len(df)}")

    df = compute_linescore_fields(df)    # Compute derived columns

    cursor = conn.cursor()
    insert_sql = """
        INSERT INTO linescore (
            gamepk, inning, half, battingteamid, runs,
            hits, errors, leftonbase,
            battingteam_score, battingteam_score_diff
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (gamepk, inning, half) DO NOTHING
    """

    rows = []
    for _, r in df.iterrows():
        rows.append((
            int(r["gamePk"]),
            int(r["inning"]),
            int(r["half"]),
            safe_int(r["battingteamid"]),
            safe_int(r["runs"]),
            safe_int(r["hits"]),
            safe_int(r["errors"]),
            safe_int(r["leftOnBase"]),
            int(r["battingteam_score"]),
            int(r["battingteam_score_diff"]),
        ))

    psycopg2.extras.execute_batch(cursor, insert_sql, rows, page_size=1000)
    conn.commit()
    print(f"  Loaded {len(rows)} linescore rows.")




#process Runners
BASE_MAP = {
    "1B": "1B",
    "2B": "2B",
    "3B": "3B",
    "score": "HM",
}


def map_start_base(value):
    #Map the start column. Empty/NaN means the runner is the batter (B)
    if pd.isna(value) or str(value).strip() == "":
        return "B"
    return BASE_MAP.get(str(value).strip(), str(value).strip())


def map_end_base(value):
    #map the end column. Empty/NaN means the runner did not reach a base
    if pd.isna(value) or str(value).strip() == "":
        return None
    return BASE_MAP.get(str(value).strip(), str(value).strip())


def is_home_run(event_val, eventtype_val):
    #Check if the play is a home run
    ev = str(event_val).lower() if pd.notna(event_val) else ""
    et = str(eventtype_val).lower() if pd.notna(eventtype_val) else ""
    return "home_run" in et or "home run" in ev


def process_runners(date_folders, conn):
    #Read runners data, compute the runner_play dataset, and load it.
    #Duplicate play-by-play across date folders is identical; deduplicate
    #on the composite key (gamePk, atBatIndex, playIndex, runnerid)

    #Derived columns:
     # - startbase / endbase / reachedbase: mapped to B, 1B, 2B, 3B, HM
     # - is_out:           boolean from the source isOut column
    #  - is_risp:          runner was in scoring position (2B or 3B) at start
    #  - is_firsttothird:  runner went 1B → 3B, excluding home runs
    #  - is_secondtohome:  runner went 2B → HM, excluding home runs

   # eventtype and movementreason are taken from the source eventType and movementReason columns respectively, as these provide the most
    #standardised and query-friendly values

    print("processing runners")     #sanity check
    df = read_csvs_from_folders(date_folders, "runners.csv")
    if df.empty:
        print("no runners data found.")
        return

    # Deduplicate on the composite key
    df = df.drop_duplicates(
        subset=["gamePk", "atBatIndex", "playIndex", "runnerid"], keep="first"
    )
    print(f"Unique runner-play rows: {len(df)}")

    #Map base codes
    df["startbase"] = df["start"].apply(map_start_base)
    df["endbase"] = df["end"].apply(map_end_base)

    df["is_out"] = df["isOut"].apply(
        lambda v: True if str(v).strip().upper() == "TRUE" else False
    )

    #reachedbase: the final base reached safely
    # If the runner is not out, they reached their end base.
    # If out, they did not reach a base safely on this play.
    df["reachedbase"] = df.apply(
        lambda r: r["endbase"] if not r["is_out"] else None, axis=1)

    #is_risp: runner in scoring position (2B or3B) at start
    df["is_risp"] = df["startbase"].isin(["2B", "3B"])

    #identify home runs for the exclusion rule
    df["_is_hr"] = df.apply(
        lambda r: is_home_run(r.get("event"), r.get("eventType")), axis=1
    )

    #is_firsttothird: 1B → 3B, excluding home runs
    df["is_firsttothird"] = (
        (df["startbase"] == "1B")
        & (df["reachedbase"] == "3B")
        & (~df["_is_hr"])
    )

    #is_secondtohome: 2B → HM, excluding home runs
    df["is_secondtohome"] = (
        (df["startbase"] == "2B")
        & (df["reachedbase"] == "HM")
        & (~df["_is_hr"]))

    #set both flags to False on home runs
    df.loc[df["_is_hr"], "is_firsttothird"] = False
    df.loc[df["_is_hr"], "is_secondtohome"] = False

    #choose eventtype and movementreason
    df["eventtype_out"] = df["eventType"].where(df["eventType"].notna(), None)
    df["movementreason_out"] = df["movementReason"].where(
        df["movementReason"].notna(), None
    )

    #handle playId (UUID, may be null
    df["playid_clean"] = df["playId"].where(df["playId"].notna(), None)

    cursor = conn.cursor()
    insert_sql = """
        INSERT INTO runner_play (
            gamepk, atbatindex, playindex, runnerid,
            playid, runnerfullname, startbase, endbase, reachedbase,
            is_out, eventtype, movementreason,
            is_risp, is_firsttothird, is_secondtohome
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (gamepk, atbatindex, playindex, runnerid) DO NOTHING
    """

    rows = []
    for _, r in df.iterrows():
        rows.append((
            int(r["gamePk"]),
            int(r["atBatIndex"]),
            int(r["playIndex"]),
            int(r["runnerid"]),
            r["playid_clean"],
            r["runnerfullName"],
            r["startbase"],
            r["endbase"],
            r["reachedbase"],
            bool(r["is_out"]),
            r["eventtype_out"],
            r["movementreason_out"],
            bool(r["is_risp"]),
            bool(r["is_firsttothird"]),
            bool(r["is_secondtohome"]),
        ))

    psycopg2.extras.execute_batch(cursor, insert_sql, rows, page_size=1000)
    conn.commit()
    print(f"  Loaded {len(rows)} runner-play rows.")



def safe_int(val):
    #Convert to int, handling NaN/None gracefully
    if pd.isna(val):
        return None
    return int(val)



def main():
    if len(sys.argv) < 2:
        print("Usage: python etl_pipeline.py <path_to_data_directory>")
        print("e.g. python etl_pipeline.py ./MLB_Data_2025")
        sys.exit(1)

    data_path = sys.argv[1]
    if not os.path.isdir(data_path):
        print(f"Error: {data_path} is not a valid directory.")
        sys.exit(1)

    date_folders = get_all_date_folders(data_path)
    print(f"Found {len(date_folders)} date folders in {data_path}")

    conn = psycopg2.connect(DATABASE_URL)
    try:
        process_games(date_folders, conn)
        process_linescores(date_folders, conn)
        process_runners(date_folders, conn)
    finally:
        conn.close()
    print("\nETL complete.")


if __name__ == "__main__":
    main()
