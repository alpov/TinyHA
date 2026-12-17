DROP TABLE IF EXISTS state;

DROP TABLE IF EXISTS log;
CREATE TABLE log (
    id integer primary key autoincrement,
    what integer not null,
    dt datetime not null default current_timestamp,
    val varchar(200)
);
-- 201...reed
-- 202...doorbell
-- 203...main power
-- 204...armed
INSERT INTO log (what, val) VALUES (201, 'init');

DROP TABLE IF EXISTS output;
CREATE TABLE output (
    id integer primary key autoincrement,
    dt datetime not null,
    cmd varchar(100)
);

DROP TRIGGER IF EXISTS email_alarm;
CREATE TRIGGER email_alarm AFTER INSERT ON log
WHEN (new.what <> 204) AND
     ((SELECT val FROM log WHERE what = 204 AND dt < datetime('now', '-10 minute') ORDER BY id DESC LIMIT 1) = '1') AND
     ((SELECT COUNT(*) FROM email WHERE what = 103 AND dt > datetime('now', '-30 minute')) = 0)
BEGIN
    INSERT INTO email (what, body) VALUES (103, 'State of #' || new.what || ' changed to ' || new.val || ' when armed.');
END;
