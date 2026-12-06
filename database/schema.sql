CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS layouts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT UNIQUE NOT NULL,
    data       TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS fan_metrics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   TEXT NOT NULL DEFAULT (datetime('now')),
    temperature REAL NOT NULL,
    fan_on      INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS fan_temp_samples (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   TEXT NOT NULL DEFAULT (datetime('now')),
    temperature REAL NOT NULL,
    fan_on      INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_fan_temp_ts ON fan_temp_samples (timestamp);

CREATE TABLE IF NOT EXISTS matrix_metrics (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp  TEXT NOT NULL DEFAULT (datetime('now')),
    brightness INTEGER NOT NULL,
    layout     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS migrations (
    version    INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT OR IGNORE INTO settings (key, value) VALUES
    ('fan_temp_on',  '65.0'),
    ('fan_temp_off', '55.0'),
    ('fan_auto_mode','1'),
    ('matrix_brightness', '80'),
    ('active_layout', 'clock'),
    ('weather_city',    'Castricum'),
    ('weather_lat',     '52.55'),
    ('weather_lon',     '4.67'),
    ('weather_refresh', '15');

CREATE TABLE IF NOT EXISTS weather_cache (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp     TEXT NOT NULL DEFAULT (datetime('now')),
    latitude      REAL NOT NULL,
    longitude     REAL NOT NULL,
    response_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS weather_history (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp    TEXT NOT NULL DEFAULT (datetime('now')),
    weather_code INTEGER NOT NULL,
    temperature  REAL NOT NULL,
    wind_speed   REAL NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_wh_ts ON weather_history (timestamp);
