DROP TABLE IF EXISTS runner_play CASCADE;
DROP TABLE IF EXISTS linescore CASCADE;
DROP TABLE IF EXISTS game CASCADE;

--1a Game table (PK: gamepk)
CREATE TABLE game (
    gamepk              INTEGER PRIMARY KEY,
    gamedate            TIMESTAMP,
    officialdate        DATE,
    sportid             INTEGER,
    gametype            VARCHAR(5),
    codedgamestate      VARCHAR(5),
    detailedstate       VARCHAR(50),
    awayteamid          INTEGER,
    awayteamname        VARCHAR(100),
    awayteamscore       INTEGER,
    hometeamid          INTEGER,
    hometeamname        VARCHAR(100),
    hometeamscore       INTEGER,
    venueid             INTEGER,
    venuename           VARCHAR(100),
    scheduledinnings    INTEGER
);

--1b Linescore table (comp PK: gamepk, inning, half)
-- battingteam_score: cumulative batting team runs at START of half-inning
-- battingteam_score_diff: (batting - fielding) score at START of half-inning
CREATE TABLE linescore (
    gamepk                  INTEGER NOT NULL REFERENCES game(gamepk),
    inning                  INTEGER NOT NULL,
    half                    INTEGER NOT NULL,
    battingteamid           INTEGER,
    runs                    INTEGER,
    hits                    INTEGER,
    errors                  INTEGER,
    leftonbase              INTEGER,
    battingteam_score       INTEGER,
    battingteam_score_diff  INTEGER,
    PRIMARY KEY (gamepk, inning, half)
);

-- 1c) Runner play table (PK: gamepk, atbatindex, playindex, runnerid)
-- Base codes: B=Batter, 1B=First, 2B=Second, 3B=Third, HM=Home
CREATE TABLE runner_play (
    gamepk          INTEGER NOT NULL REFERENCES game(gamepk),
    atbatindex      INTEGER NOT NULL,
    playindex       INTEGER NOT NULL,
    runnerid        INTEGER NOT NULL,
    playid          UUID,
    runnerfullname  VARCHAR(100),
    startbase       VARCHAR(5),
    endbase         VARCHAR(5),
    reachedbase     VARCHAR(5),
    is_out          BOOLEAN,
    eventtype       VARCHAR(50),
    movementreason  VARCHAR(50),
    is_risp         BOOLEAN,
    is_firsttothird BOOLEAN,
    is_secondtohome BOOLEAN,
    PRIMARY KEY (gamepk, atbatindex, playindex, runnerid)
);

CREATE INDEX idx_game_gametype ON game(gametype);
CREATE INDEX idx_game_teams ON game(hometeamid, awayteamid);
CREATE INDEX idx_linescore_gamepk ON linescore(gamepk);
CREATE INDEX idx_runner_play_gamepk ON runner_play(gamepk);
CREATE INDEX idx_runner_play_eventtype ON runner_play(eventtype);
CREATE INDEX idx_runner_play_runner ON runner_play(runnerid, runnerfullname);