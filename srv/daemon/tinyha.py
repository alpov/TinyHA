#!/usr/bin/python3 -u

import socket, sys, os, serial, json, time, queue, logging, signal
from threading import Thread, Event, Lock
import sqlite3
from datetime import datetime, date, timedelta
try:
    from astral import LocationInfo
    from astral.sun import sun as astral_sun
    from zoneinfo import ZoneInfo
    ASTRAL_NEW = True
except ImportError:
    from astral import Location
    ASTRAL_NEW = False
from ping3 import ping
import requests, smtplib
from requests_oauthlib import OAuth2Session
from email.mime.text import MIMEText
import hat2

skip_invalid_reed = False
period_comm_seq1 = 2
period_comm_seq2 = 10
period_stats = 60
period_ping = 10
period_nibe = 120
period_email = 10
period_counter_save = 600
period_heartbeat = 60
vm_timeout = 5
email_retry = 300
cam_timeout = 10
smtp_timeout = 30

config = json.load(open(os.path.dirname(os.path.realpath(__file__)) + '/../config.json', encoding='utf-8'))
metrics = config['metrics']
metricsByKey = {hat2.metric_key(m): m for m in metrics}
log = logging.getLogger('tinyha')

# fronta davek vzorku (cas, {klic: hodnota|None}) pro writer, ulohy pro worker
samples = queue.Queue()
jobs = queue.Queue()


class LogLimit:
    """Omezi opakovane hlasky: prvni hned, dalsi nejvys jednou za interval i s poctem."""

    def __init__(self, interval=600):
        self.interval = interval
        self.seen = {}  # klic -> [cas posledniho vypisu, potlaceno]
        self.lock = Lock()

    def __call__(self, level, key, msg, *args):
        now = time.monotonic()
        with self.lock:
            last, suppressed = self.seen.get(key, (None, 0))
            if last is not None and now - last < self.interval:
                self.seen[key] = [last, suppressed + 1]
                return
            self.seen[key] = [now, 0]
        if suppressed:
            msg += ' (a %d dalsich za posledni interval)' % suppressed
        log.log(level, msg, *args)

    def ok(self, key, msg=None):
        """Chyba pominula: zapsat jednou, kdyz predtim byla."""
        with self.lock:
            had = self.seen.pop(key, None)
        if had is not None and msg:
            log.info(msg)


limit = LogLimit()


def ioMask(bit):
    return (1 << (bit - 1))


def doCommBegin(comm, commLock):
    commLock.acquire()
    comm.open()


def doComm(comm, commLock, req):
    if not commLock.locked(): return False
    comm.reset_input_buffer()
    comm.write(bytes(req + '\n', 'utf-8'))
    resp = comm.readline().decode(errors='replace').strip()
    log.debug('%s: %s', req, resp)
    return resp


def doCommEnd(comm, commLock):
    comm.close()
    commLock.release()


def convertBits(bitsValue, bitsValid, openCloseMask, bitLength):
    s = ''
    while bitLength:
        if not bitsValid & 1:
            s += 'X'
        elif bitsValue & 1:
            s += 'C' if openCloseMask & 1 else '1'
        else:
            s += 'O' if openCloseMask & 1 else '0'
        bitsValue >>= 1
        bitsValid >>= 1
        openCloseMask >>= 1
        bitLength -= 1
    return s


def tokenSaver(token):
    with open(config['nibe']['token_filename'], 'w') as token_file:
        json.dump(token, token_file)


def dailyCron():
    mdb = sqlite3.connect(config['db'])
    mcur = mdb.cursor()

    # reset counters
    mcur.execute('insert into output (dt, cmd) values ("1970-01-01", ?)', ('COMMWR 20 13 1',)) # RESET_FLOW
    mcur.execute('insert into output (dt, cmd) values ("1970-01-01", ?)', ('COMMWR 22 33 1',)) # RESET_VALUE/kWh

    # external illumination
    if ASTRAL_NEW:
        loc = LocationInfo('Brno', '', config['sunset']['timezone'], config['sunset']['latitude'], config['sunset']['longitude'])
        sunset_dt = astral_sun(loc.observer, date=date.today(), tzinfo=ZoneInfo(config['sunset']['timezone']))['sunset']
    else:
        loc = Location(('Brno', '', config['sunset']['latitude'], config['sunset']['longitude'], config['sunset']['timezone']))
        loc.solar_depression = 'civil'
        sunset_dt = loc.sun(date.today())['sunset']
    sunset = (sunset_dt + timedelta(minutes = config['sunset']['shift'])).strftime('%H:%M')
    mcur.execute('insert into output (dt, cmd) values (datetime(date("now", "localtime"), ?, "utc"), ?)', (sunset,  'OSETBIT %04X' % ioMask(config['io']['out_illumination'])))
    mcur.execute('insert into output (dt, cmd) values (datetime(date("now", "localtime"), ?, "utc"), ?)', ('23:00', 'OCLRBIT %04X' % ioMask(config['io']['out_illumination'])))

    # upper floor heater
    if datetime.now().month >= 10 or datetime.now().month <= 5:
        mcur.execute('insert into output (dt, cmd) values (datetime(date("now", "localtime"), ?, "utc"), ?)', ('21:30', 'OSETBIT %04X' % ioMask(config['io']['out_heater_l2'])))
        mcur.execute('insert into output (dt, cmd) values (datetime(date("now", "localtime"), ?, "utc"), ?)', ('22:00', 'OCLRBIT %04X' % ioMask(config['io']['out_heater_l2'])))

    mdb.commit()
    mdb.close()
    log.info('Daily cron: naplanovano nulovani citacu a vystupy (zapad %s)', sunset)


def collectSeq2(parsed, values):
    """Hodnoty ze SEQ2 podle registru, neplatna pole jako None."""
    for m in metrics:
        if m['src'] == 'seq2':
            values[hat2.metric_key(m)] = hat2.seq2_value(parsed, m['field'], m['valid'])
    # odvozeny vykon zdroje: napeti baterie x vystupni proud
    u = values.get('psu_batt_voltage_volts')
    i = values.get('psu_out_current_amps')
    values['psu_out_power_watts'] = u * i if u is not None and i is not None else None


def collectTotals(totalizer, values):
    """Monotonni soucty z nulovanych citacu (0.3)."""
    for m in metrics:
        if m['src'] == 'total' and m['of'] in values:
            total, reset = totalizer.update(m['of'], values[m['of']])
            if total is not None:
                values[hat2.metric_key(m)] = total
            if reset:
                log.info('Citac %s vynulovan, soucet %s pokracuje', m['of'], total)


def saveTotals(mcur, rows):
    for name, last, offset in rows:
        mcur.execute('INSERT OR REPLACE INTO counter_total (name, last, offset, dt) VALUES (?, ?, ?, current_timestamp)', (name, last, offset))


def taskCommBody(exitEvent, comm, commLock):
    mdb = sqlite3.connect(config['db']) # main DB
    mcur = mdb.cursor()
    rdb = sqlite3.connect(config['db_ram']) # run DB
    rcur = rdb.cursor()

    mcur.execute('CREATE TABLE IF NOT EXISTS counter_total (name VARCHAR(100) PRIMARY KEY, last REAL, offset REAL, dt DATETIME)')
    mcur.execute('SELECT name, last, offset FROM counter_total')
    totalizer = hat2.Totalizer({r[0]: [r[1], r[2]] for r in mcur.fetchall()})
    mdb.commit()
    lastCounterSave = time.monotonic()

    doCommBegin(comm, commLock)
    try:
        doComm(comm, commLock, 'ICONFIG %02X' % (ioMask(config['io']['inp_doorbell']) | ioMask(config['io']['inp_ext_power'])))
        doComm(comm, commLock, 'OWSCAN')
    finally:
        doCommEnd(comm, commLock)

    mcur.execute('SELECT val FROM log WHERE what == 201 ORDER BY dt DESC LIMIT 1')
    stateSaved = mcur.fetchone()[0]

    inp_oc_mask = 0
    for b in config['io']['inp_oc_mask']:
        inp_oc_mask |= ioMask(b)

    passNr = 0
    statsNr = 0
    seq1MaxMs = None
    seq1Metrics = [m for m in metrics if m['src'] == 'seq1']
    seq1Last = None
    seq1Sent = 0
    while not exitEvent.wait(period_comm_seq1):
        doCommBegin(comm, commLock)
        try:
            t0 = time.monotonic()
            resp = doComm(comm, commLock, 'SEQ1').split(' ')
            ms = (time.monotonic() - t0) * 1000
            seq1MaxMs = ms if seq1MaxMs is None else max(seq1MaxMs, ms)
            if resp[0] == 'OK' and len(resp) >= 7:
                limit.ok('seq1', 'SEQ1 opet odpovida')
                # stavy jazycku, vstupu a vystupu do VM: pri zmene a jinak kazdych 60 s
                parsed1 = hat2.parse_seq1(' '.join(resp))
                if parsed1:
                    vals = {hat2.metric_key(m): hat2.seq1_value(parsed1, m['part'], m['bit']) for m in seq1Metrics}
                    if vals != seq1Last or time.monotonic() - seq1Sent >= period_heartbeat:
                        samples.put((time.time(), vals))
                        seq1Last = vals
                        seq1Sent = time.monotonic()
                # OK 00 FF 00 00 0 0000
                state = convertBits(~int(resp[1], 16), int(resp[2], 16), 0xFF, 8) + '-' + \
                        convertBits(int(resp[3], 16), 0xFF & ~ioMask(config['io']['inp_doorbell']), inp_oc_mask, 8) + '-' + \
                        convertBits(int(resp[6], 16), 0xFFFF, 0x0000, 16)
                if not skip_invalid_reed or resp[2] == 'FF':
                    rcur.execute('UPDATE state SET dt = current_timestamp, val = ? WHERE what = 101', (state,))
                    log.debug('Saved reed: %s', state)
                    if state[:13] != stateSaved:
                        stateSaved = state[:13]
                        mcur.execute('INSERT INTO log (what, val) VALUES (201, ?)', (stateSaved,))
                        log.debug('Saved change to log')
                else:
                    log.debug('Skipped invalid reed: %s', state)
                if int(resp[4], 16) & ioMask(config['io']['inp_doorbell']):
                    mcur.execute('SELECT * FROM log WHERE what = 202 AND dt > datetime(\'now\', \'-5 seconds\')')
                    if len(mcur.fetchall()) > 0:
                        log.debug('Ignored: doorbell')
                    else:
                        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
                        jobs.put(('doorbell', timestamp))
                        samples.put((time.time(), {'doorbell_ring': 1}))
                        mcur.execute('INSERT INTO log (what, val) VALUES (202, ?)', (timestamp,))
                        log.info('Zvonek')
                if int(resp[4], 16) & ioMask(config['io']['inp_ext_power']):
                    newState = int(resp[3], 16) & ioMask(config['io']['inp_ext_power'])
                    mcur.execute('INSERT INTO log (what, val) VALUES (203, ?)', ('ONLINE' if newState else 'OFFLINE',))
                    doComm(comm, commLock, '%s %04X' % ('OSETBIT' if newState else 'OCLRBIT', ioMask(config['io']['out_ext_power'])));
                    log.info('Externi napajeni: %s', 'ONLINE' if newState else 'OFFLINE')
                mdb.commit()
                rdb.commit()
            else:
                limit(logging.WARNING, 'seq1', 'SEQ1 bez platne odpovedi: %r', ' '.join(resp))

            mcur.execute('SELECT id, cmd FROM output WHERE dt < datetime("now") ORDER BY dt')
            for row in mcur.fetchall():
                resp = doComm(comm, commLock, row[1])
                if resp == 'OK':
                    mcur.execute('DELETE FROM output WHERE ID=?', (row[0],))
                    log.info('Naplanovany vystup %s: %s', row[0], row[1])
                else:
                    limit(logging.WARNING, 'output%s' % row[0], 'Naplanovany vystup %s (%s) selhal: %r', row[0], row[1], resp)
            mdb.commit()

            passNr += 1
            if passNr >= (period_comm_seq2 / period_comm_seq1):
                passNr = 0
                now = time.time()
                values = {}

                t0 = time.monotonic()
                resp = doComm(comm, commLock, 'SEQ2')
                values['bus_seq2_ms'] = (time.monotonic() - t0) * 1000
                values['bus_seq1_ms'] = seq1MaxMs
                seq1MaxMs = None
                parsed = hat2.parse_seq2(resp)
                if parsed:
                    limit.ok('seq2', 'SEQ2 opet odpovida')
                    collectSeq2(parsed, values)
                    collectTotals(totalizer, values)
                    values['bus_seq2_valid'] = hat2.seq2_valid_count(parsed)
                    if values['bus_seq2_valid'] < 6:
                        limit(logging.WARNING, 'seq2valid', 'SEQ2 neplatna pole, maska %02X', parsed[1])

                    # verify tank level, shutdown water pump if low (jen platna hodnota)
                    tank = hat2.seq2_value(parsed, hat2.SEQ2_TANK_FIELD, hat2.SEQ2_TANK_VALID)
                    if tank is not None and tank < 50:
                        doComm(comm, commLock, 'OCLRBIT %04X' % ioMask(config['io']['out_pump']));
                        limit(logging.WARNING, 'pump', 'Vypnuto cerpadlo, nizka hladina v nadrzi (%d l)', tank)
                else:
                    values['bus_seq2_valid'] = 0
                    limit(logging.WARNING, 'seq2', 'SEQ2 bez platne odpovedi: %r', resp)

                resp = doComm(comm, commLock, 'OWRD')
                temps = hat2.parse_owrd(resp)
                if temps is None:
                    limit(logging.WARNING, 'owrd', 'OWRD bez platne odpovedi: %r', resp)
                    temps = []
                for m in metrics:
                    if m['src'] == 'owrd':
                        values[hat2.metric_key(m)] = temps[m['index']] if m['index'] < len(temps) else None
                values['bus_owrd_valid'] = sum(1 for t in temps if t is not None)
                if None in temps:
                    limit(logging.WARNING, 'owrdx', 'OWRD vadne cidlo: %r', resp)

                # STATS kazdych 10 s do RAM DB pro web, do historie kazdych 60 s
                resp = doComm(comm, commLock, 'STATS')
                stats = hat2.parse_stats(resp)
                statsNr += 1
                if stats:
                    # OK 1172857 333 6 13 4652123 68 4653299 0 0 0 1568 48 9 238
                    rcur.execute('UPDATE state SET dt = current_timestamp, val = ? WHERE what = 104', (','.join(str(x) for x in stats),))
                    rdb.commit()
                    if statsNr >= (period_stats / period_comm_seq2):
                        statsNr = 0
                        for m in metrics:
                            if m['src'] == 'stats':
                                values[hat2.metric_key(m)] = stats[m['index']]
                else:
                    limit(logging.WARNING, 'stats', 'STATS bez platne odpovedi: %r', resp)

                samples.put((now, values))

                rows = totalizer.dirty()
                if time.monotonic() - lastCounterSave > period_counter_save:
                    rows = totalizer.dirty(all_names=True)
                    lastCounterSave = time.monotonic()
                if rows:
                    saveTotals(mcur, rows)
                    mdb.commit()
        finally:
            doCommEnd(comm, commLock)

    saveTotals(mcur, totalizer.dirty(all_names=True))
    mdb.commit()
    mdb.close()
    rdb.close()
    log.debug('Exiting taskComm')


def taskWriterBody(exitEvent):
    """Zapis davek vzorku do VictoriaMetrics podle registru (RRD zruseno v kroku 8)."""
    while not (exitEvent.is_set() and samples.empty()):
        try:
            ts, values = samples.get(timeout=1)
        except queue.Empty:
            continue
        # pri vypadku VictoriaMetrics se davka zahodi (rozhodnuti B)
        lines = hat2.vm_lines(metricsByKey, values, ts)
        if lines:
            try:
                r = requests.post(config['vm_url'] + '/api/v1/import/prometheus', data='\n'.join(lines) + '\n', timeout = vm_timeout)
                r.raise_for_status()
                limit.ok('vm', 'VictoriaMetrics opet zapisuje')
            except requests.exceptions.RequestException as e:
                limit(logging.ERROR, 'vm', 'VictoriaMetrics: %s (davka zahozena)', e)
    log.debug('Exiting taskWriter')


def snapDoorbell(timestamp):
    for cam in config['php']['cam_doorbell']:
        name = "%s/%s-%d.jpg" % (config['cam_dir'], timestamp, cam)
        try:
            r = requests.get(
                config['php']['cam_url'] % cam,
                auth = requests.auth.HTTPDigestAuth(config['php']['cam_user'], config['php']['cam_password']),
                timeout = cam_timeout)
        except requests.exceptions.RequestException as e:
            limit(logging.WARNING, 'cam%d' % cam, 'Kamera %d: %s', cam, e)
            continue
        if r.status_code != requests.codes.ok:
            limit(logging.WARNING, 'cam%d' % cam, 'Kamera %d: HTTP %u', cam, r.status_code)
            continue
        with open(name, 'wb') as fp:
            fp.write(r.content)
        log.info('Snimek zvonku %s', name)


def sendEmails(mcur):
    mcur.execute('SELECT id, body FROM email WHERE what = 103 AND sent IS NULL ORDER BY dt DESC')
    for row in mcur.fetchall():
        msg = MIMEText(row[1] + "\n" + config['email']['footer'] + "\n")
        msg['Subject'] = 'TinyHA alert'
        msg['From'] = config['email']['from']
        msg['To'] = config['email']['to']
        with smtplib.SMTP('smtp.gmail.com', 587, timeout = smtp_timeout) as server:
            server.starttls()
            server.login(config['email']['user'], config['email']['pass'])
            server.sendmail(config['email']['from'], [config['email']['to']], msg.as_string())
        mcur.execute('UPDATE email SET sent = current_timestamp WHERE ID=?', (row[0],))
        log.info('Odeslan e-mail %s', row[0])


def taskWorkerBody(exitEvent):
    """Pomale ulohy mimo sbernici: snimky kamer pri zvonku, e-maily."""
    mdb = sqlite3.connect(config['db'])
    mcur = mdb.cursor()
    nextEmail = 0
    while not exitEvent.is_set():
        try:
            job = jobs.get(timeout=1)
        except queue.Empty:
            job = None
        if job and job[0] == 'doorbell':
            snapDoorbell(job[1])
        if time.monotonic() >= nextEmail:
            nextEmail = time.monotonic() + period_email
            try:
                sendEmails(mcur)
                limit.ok('smtp', 'E-maily opet odchazeji')
            except (smtplib.SMTPException, OSError) as e:
                limit(logging.ERROR, 'smtp', 'Odeslani e-mailu selhalo, dalsi pokus za %d s: %s', email_retry, e)
                nextEmail = time.monotonic() + email_retry
            mdb.commit()
    mdb.close()
    log.debug('Exiting taskWorker')


def taskPingBody(exitEvent):
    rdb = sqlite3.connect(config['db_ram'])
    rcur = rdb.cursor()
    pingMetrics = [m for m in metrics if m['src'] == 'ping']
    pingNr = 0

    while not exitEvent.wait(period_ping):
        state = ''
        for addr in config['ping']:
            r = ping(addr, timeout = 0.1) if addr else None
            if r == None:
                state += '1'
            elif r == False:
                state += '2'
            else:
                state += '0'

        rcur.execute('UPDATE state SET dt = current_timestamp, val = ? WHERE what = 102', (state,))
        log.debug('Saved online: %s', state)
        rdb.commit()

        pingNr += 1
        if pingNr >= period_heartbeat / period_ping:
            pingNr = 0
            samples.put((time.time(), {hat2.metric_key(m): (1 if state[m['index']] == '0' else 0) for m in pingMetrics}))

    rdb.close()
    log.debug('Exiting taskPing')


def taskNibeBody(exitEvent):
    with open(config['nibe']['token_filename'], 'r') as token_file:
        token = json.load(token_file)

    myuplink = OAuth2Session(
        client_id = config['nibe']['client_id'],
        token = token,
        auto_refresh_url = 'https://api.myuplink.com/oauth/token',
        auto_refresh_kwargs = {'client_id': config['nibe']['client_id'], 'client_secret': config['nibe']['client_secret']},
        token_updater = tokenSaver)

    nibe = [m for m in metrics if m['src'] == 'nibe']
    while not exitEvent.wait(period_nibe):
        try:
            r = myuplink.get('https://api.myuplink.com/v2/devices/' + config['nibe']['device_id'] + '/points', timeout = 30)
            if r.status_code != requests.codes.ok:
                limit(logging.WARNING, 'nibe', 'NIBE: HTTP %u', r.status_code)
                continue
            points = {int(j['parameterId']): j['value'] for j in r.json()}
        except Exception as e:
            limit(logging.WARNING, 'nibe', 'NIBE: %s', e)
            continue
        limit.ok('nibe', 'NIBE opet odpovida')
        values = {}
        for m in nibe:
            v = points.get(m['param'])
            values[hat2.metric_key(m)] = round(float(v), 1) if isinstance(v, (int, float)) else None
        missing = [m['param'] for m in nibe if values[hat2.metric_key(m)] is None]
        if missing:
            limit(logging.WARNING, 'nibemissing', 'NIBE: chybi parametry %s', missing)
        log.debug('Saving Nibe %s', values)
        samples.put((time.time(), values))

    log.debug('Exiting taskNibe')


def sigterm(signum, frame):
    raise KeyboardInterrupt  # systemctl stop: cisty konec, ulozi soucty citacu


def mainBody():
    debug = len(sys.argv) > 1 and sys.argv[1] == '-v'
    signal.signal(signal.SIGTERM, sigterm)
    logging.basicConfig(stream=sys.stdout, level=logging.DEBUG if debug else logging.INFO,
                        format='%(levelname)s [%(threadName)s] %(message)s')

    rdb = sqlite3.connect(config['db_ram'])
    rcur = rdb.cursor()
    rcur.execute('CREATE TABLE IF NOT EXISTS state (what INTEGER PRIMARY KEY, dt DATETIME NOT NULL DEFAULT current_timestamp, val VARCHAR(200))')
    rcur.execute('INSERT OR REPLACE INTO state (what) VALUES (101), (102), (103), (104)')
    rdb.commit()
    rdb.close()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(5)
    sock.bind(('localhost', 9011))
    comm = serial.Serial('/dev/ttyUSB0', 19200, timeout=1.0)
    comm.close() # keep closed for power consuption reasons
    commLock = Lock()
    exitEvent = Event()

    tasks = [
        Thread(name='bus', target=taskCommBody, args=(exitEvent, comm, commLock)),
        Thread(name='writer', target=taskWriterBody, args=(exitEvent,)),
        Thread(name='worker', target=taskWorkerBody, args=(exitEvent,)),
        Thread(name='ping', target=taskPingBody, args=(exitEvent,)),
        Thread(name='nibe', target=taskNibeBody, args=(exitEvent,)),
    ]
    for t in tasks:
        t.start()
    log.info('TinyHA daemon started (%d velicin v registru)', len(metrics))
    log.debug('Debugging enabled')
    exitCode = 0

    while True:
        try:
            data, addr = sock.recvfrom(1024)
        except KeyboardInterrupt:
            break
        except socket.timeout:
            dead = [t.name for t in tasks if not t.is_alive()]
            if dead:
                log.error('Internal thread died: %s', ', '.join(dead))
                exitCode = 1
                break
        else:
            req = data.decode().strip()
            if req == 'DAILYCRON':
                log.debug('Socket request: daily handler from cron')
                dailyCron()
            elif len(req):
                log.debug('Socket request: %s', req)
                doCommBegin(comm, commLock)
                try:
                    resp = doComm(comm, commLock, req)
                finally:
                    doCommEnd(comm, commLock)
                sock.sendto(bytes(resp + '\n', 'utf-8'), addr)

    log.debug('Interrupted!')
    exitEvent.set()
    for t in tasks:
        t.join()
    log.info('TinyHA exitting with code %u', exitCode)
    sys.exit(exitCode)


if __name__ == '__main__':
    mainBody()
