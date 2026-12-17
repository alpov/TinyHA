CREATE TABLE state (
    what integer primary key,
    dt datetime not null default current_timestamp,
    val varchar(30)
);
INSERT INTO state (what) VALUES (101), (102), (103);
-- 101...reed
-- 102...online
-- 103...armed

CREATE TABLE log (
    id integer primary key autoincrement,
    what integer not null,
    dt datetime not null default current_timestamp,
    val varchar(30)
);
-- 201...reed
-- 202...doorbell
DROP TRIGGER IF EXISTS log_reed;
CREATE TRIGGER log_reed AFTER UPDATE ON state
WHEN new.what = 101 and
    (substr(new.val, 1, 10) || '-' || substr(new.val, 12, 2)) <>
    (SELECT val FROM log WHERE what = 201 ORDER BY id DESC LIMIT 1)
BEGIN
    INSERT INTO log (what, val) VALUES (201, substr(new.val, 1, 10) || '-' || substr(new.val, 12, 2));
END;
INSERT INTO log (what, val) VALUES (201, 'init');

CREATE TABLE output (
    id integer primary key autoincrement,
    dt datetime not null,
    filename varchar(50),
    filevalue varchar(20)
);
-- ponechat puvodni
-- pokud filename==sqlite, tak filevalue bude sql prikaz

CREATE TABLE email (
    id integer primary key autoincrement,
    dt datetime not null default current_timestamp,
    sent datetime,
    what integer not null,
    body varchar(1000)
);
-- 103...alarm
DROP TRIGGER IF EXISTS email_alarm;
CREATE TRIGGER email_alarm AFTER INSERT ON log
WHEN ((SELECT COUNT(*) FROM state WHERE what = 103 AND val = '1' AND dt < datetime('now', '-10 minute')) > 0) AND
    ((SELECT COUNT(*) FROM email WHERE what = 103 AND dt > datetime('now', '-30 minute')) = 0)
BEGIN
    INSERT INTO email (what, body) VALUES (103, 'State changed to ' || new.val || ' when armed.');
END;
