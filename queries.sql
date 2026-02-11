--3a Who were the top 5 teams in regular season wins in 2025
SELECT teamname, COUNT(*) AS wins
FROM (
    SELECT hometeamname AS teamname
    FROM game
    WHERE gametype = 'R'
      AND codedgamestate = 'F'
      AND hometeamscore > awayteamscore

    UNION ALL

    SELECT awayteamname AS teamname
    FROM game
    WHERE gametype = 'R'
      AND codedgamestate = 'F'
      AND awayteamscore > hometeamscore
) AS team_wins
GROUP BY teamname
ORDER BY wins DESC
LIMIT 5;



-- 3b) Which players had 35 or more stolen bases in the 2025 MLB regular season
SELECT rp.runnerfullname,
       COUNT(*) AS stolen_bases
FROM runner_play rp
JOIN game g ON rp.gamepk = g.gamepk
WHERE g.gametype = 'R'
  AND rp.eventtype LIKE 'stolen_base%'
  AND rp.is_out = FALSE
GROUP BY rp.runnerfullname
HAVING COUNT(*) >= 35
ORDER BY stolen_bases DESC;


-- 3c which 10 players had the most "extra bases taken"?
--Extra base taken = advancing more than 1 base on a single, or more than 2 bases on a double.
--Only counts baserunners (startbase != 'B'), not the batter
WITH base_values AS (
    SELECT
        rp.runnerfullname,
        rp.startbase,
        rp.endbase,
        rp.eventtype,
        CASE rp.startbase
            WHEN 'B'  THEN 0
            WHEN '1B' THEN 1
            WHEN '2B' THEN 2
            WHEN '3B' THEN 3
            WHEN 'HM' THEN 4
        END AS start_val,
        CASE rp.endbase
            WHEN 'B'  THEN 0
            WHEN '1B' THEN 1
            WHEN '2B' THEN 2
            WHEN '3B' THEN 3
            WHEN 'HM' THEN 4
        END AS end_val
    FROM runner_play rp
    JOIN game g ON rp.gamepk = g.gamepk
    WHERE g.gametype = 'R'
      AND rp.startbase != 'B'
      AND rp.is_out = FALSE
      AND rp.endbase IS NOT NULL
)
SELECT runnerfullname,
       COUNT(*) AS extra_bases_taken
FROM base_values
WHERE (eventtype = 'single' AND (end_val - start_val) > 1)
   OR (eventtype = 'double' AND (end_val - start_val) > 2)
GROUP BY runnerfullname
ORDER BY extra_bases_taken DESC
LIMIT 10;


--3d) What team (in what gamepk) had the largest deficit but came back to win in 2025?
--for each game's winning team, find the worst (most negative) battingteam_score_diff they faced during
-- the game, the overall minimum is the largest comeback
WITH winners AS (
    SELECT gamepk, hometeamid AS teamid, hometeamname AS teamname
    FROM game
    WHERE codedgamestate = 'F'
      AND hometeamscore > awayteamscore

    UNION ALL

    SELECT gamepk, awayteamid AS teamid, awayteamname AS teamname
    FROM game
    WHERE codedgamestate = 'F'
      AND awayteamscore > hometeamscore
),
deficits AS (
    SELECT l.gamepk,
           l.battingteamid,
           MIN(l.battingteam_score_diff) AS worst_deficit
    FROM linescore l
    GROUP BY l.gamepk, l.battingteamid
)
SELECT w.teamname,
       w.gamepk,
       d.worst_deficit AS largest_deficit_overcome
FROM winners w
JOIN deficits d
  ON w.gamepk = d.gamepk
 AND w.teamid = d.battingteamid
WHERE d.worst_deficit < 0
ORDER BY d.worst_deficit ASC
LIMIT 1;



-- 3e) Top 5 teams with the most come-from-behind wins in all games in 2025
-- Come-from-behind = winning team trailed (battingteam_score_diff < 0) at some point
WITH winners AS (
    SELECT gamepk, hometeamid AS teamid, hometeamname AS teamname
    FROM game
    WHERE codedgamestate = 'F'
      AND hometeamscore > awayteamscore

    UNION ALL

    SELECT gamepk, awayteamid AS teamid, awayteamname AS teamname
    FROM game
    WHERE codedgamestate = 'F'
      AND awayteamscore > hometeamscore
),
trailed AS (
    SELECT l.gamepk,
           l.battingteamid
    FROM linescore l
    WHERE l.battingteam_score_diff < 0
    GROUP BY l.gamepk, l.battingteamid
)
SELECT w.teamname,
       COUNT(*) AS comeback_wins
FROM winners w
JOIN trailed t
  ON w.gamepk = t.gamepk
 AND w.teamid = t.battingteamid
GROUP BY w.teamname
ORDER BY comeback_wins DESC
LIMIT 5;


-- --Regular season only version of 3e:
-- WITH winners AS (
--     SELECT gamepk, hometeamid AS teamid, hometeamname AS teamname
--     FROM game
--     WHERE gametype = 'R'
--       AND codedgamestate = 'F'
--       AND hometeamscore > awayteamscore
--     UNION ALL
--     SELECT gamepk, awayteamid AS teamid, awayteamname AS teamname
--     FROM game
--     WHERE gametype = 'R'
--       AND codedgamestate = 'F'
--       AND awayteamscore > hometeamscore
-- ),
-- trailed AS (
--     SELECT l.gamepk, l.battingteamid
--     FROM linescore l
--     WHERE l.battingteam_score_diff < 0
--     GROUP BY l.gamepk, l.battingteamid
-- )
-- SELECT w.teamname, COUNT(*) AS comeback_wins
-- FROM winners w
-- JOIN trailed t ON w.gamepk = t.gamepk AND w.teamid = t.battingteamid
-- GROUP BY w.teamname
-- ORDER BY comeback_wins DESC
-- LIMIT 5;





-- 3f) Most aggressive baserunners
-- Aggressiveness = rate of aggressive plays per opportunity on the basepaths.
-- Aggressive plays include: extra-base advances on singles/doubles,
-- first-to-third, second-to-home, and stolen bases.
-- Normalized by total opportunities (times on base and safe) with a
-- minimum threshold of 100 to filter small sample sizes, I'd check with team for optimal threshold preferences though.
WITH runner_opps AS (
    SELECT rp.runnerfullname,
           COUNT(*) AS opportunities,
           COUNT(*) FILTER (
               WHERE (rp.eventtype = 'single'
                      AND CASE rp.endbase WHEN '1B' THEN 1 WHEN '2B' THEN 2
                          WHEN '3B' THEN 3 WHEN 'HM' THEN 4 ELSE 0 END
                        - CASE rp.startbase WHEN '1B' THEN 1 WHEN '2B' THEN 2
                          WHEN '3B' THEN 3 ELSE 0 END > 1)
                  OR (rp.eventtype = 'double'
                      AND CASE rp.endbase WHEN '1B' THEN 1 WHEN '2B' THEN 2
                          WHEN '3B' THEN 3 WHEN 'HM' THEN 4 ELSE 0 END
                        - CASE rp.startbase WHEN '1B' THEN 1 WHEN '2B' THEN 2
                          WHEN '3B' THEN 3 ELSE 0 END > 2)
           ) AS extra_base_advances,
           COUNT(*) FILTER (WHERE rp.is_firsttothird = TRUE) AS first_to_third,
           COUNT(*) FILTER (WHERE rp.is_secondtohome = TRUE) AS second_to_home,
           COUNT(*) FILTER (
               WHERE rp.eventtype LIKE 'stolen_base%' AND rp.is_out = FALSE
           ) AS stolen_bases
    FROM runner_play rp
    JOIN game g ON rp.gamepk = g.gamepk
    WHERE g.gametype = 'R'
      AND rp.startbase != 'B'
      AND rp.is_out = FALSE
    GROUP BY rp.runnerfullname
    HAVING COUNT(*) >= 100
)
SELECT runnerfullname,
       extra_base_advances + first_to_third + second_to_home + stolen_bases
           AS aggressive_plays,
       opportunities,
       ROUND(
           (extra_base_advances + first_to_third + second_to_home + stolen_bases)::NUMERIC
           / opportunities, 3
       ) AS aggressiveness_rate
FROM runner_opps
ORDER BY aggressiveness_rate DESC
LIMIT 15;