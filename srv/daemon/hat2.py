"""Parsery odpovedi brany hat2 a pomocne tridy daemonu TinyHA.

Bez zavislosti na seriove lince a databazi, aby sly testovat lokalne
(test_hat2.py).
"""

# SEQ2: "OK <litres> <tank> <Wh> <W> <i_batt> <u_batt> <i_out> <valid>"
# valid: 01 litres, 02 tank, 04 Wh, 08 W, 10 i_batt+u_batt, 20 i_out
SEQ2_FIELDS = 7
SEQ2_TANK_FIELD = 2
SEQ2_TANK_VALID = 0x02

# STATS: 14 citacu ve stejnem poradi jako struct stats v hat2
STATS_FIELDS = 14

# DS18B20 vraci po resetu 85.00 C, to neni platne mereni
OW_POWER_ON_VALUE = 85.0


def parse_seq1(resp):
    """SEQ1: "OK <stav> <platnost> <vstupy> <zmeny> <x> <vystupy>" -> (stav, platnost, vstupy, vystupy).

    stav/platnost: 8 jazycku zaluzii (uzly 1,2,3,6,7,8,9,10), bit 1 = jazycek NEsepnut (otevreno).
    """
    t = resp.split()
    if len(t) < 7 or t[0] != 'OK':
        return None
    try:
        return int(t[1], 16), int(t[2], 16), int(t[3], 16), int(t[6], 16)
    except ValueError:
        return None


def seq1_value(parsed, part, bit):
    """Hodnota 0/1 ze SEQ1: reed (1 = zavreno, None = neplatne), inp, out."""
    state, valid, inp, out = parsed
    b = 1 << (bit - 1)
    if part == 'reed':
        if not valid & b:
            return None
        return 0 if state & b else 1
    if part == 'inp':
        return 1 if inp & b else 0
    if part == 'out':
        return 1 if out & b else 0
    raise ValueError(part)


def log201_value(val, part, bit):
    """Hodnota 0/1 ze zaznamu tabulky log (what=201), napr. 'CCCCOCCC-CX0C'.

    Znaky 0-7 jazycky (C/O/X), 8 '-', 9-12 vstupy 1-4 (C/O u OC vstupu, 1/0 ostatni, X neplatne).
    """
    if len(val) != 13 or val[8] != '-':
        return None
    if part == 'reed' and 1 <= bit <= 8:
        c = val[bit - 1]
    elif part == 'inp' and 1 <= bit <= 4:
        c = val[8 + bit]
    else:
        return None
    return {'C': 1, '1': 1, 'O': 0, '0': 0}.get(c)


def parse_seq2(resp):
    """Vrati (fields, valid): fields[1..7] jako float, valid jako maska. None pri chybe."""
    t = resp.split()
    if len(t) != SEQ2_FIELDS + 2 or t[0] != 'OK':
        return None
    try:
        valid = int(t[-1], 16)
        fields = [None] + [float(x) for x in t[1:-1]]
    except ValueError:
        return None
    return fields, valid


def seq2_value(parsed, field, valid_bit):
    """Hodnota pole SEQ2, nebo None kdyz neni platne."""
    fields, valid = parsed
    if field < 1 or field > SEQ2_FIELDS or not (valid & valid_bit):
        return None
    return fields[field]


def seq2_valid_count(parsed):
    return bin(parsed[1] & 0x3F).count('1')


def parse_owrd(resp):
    """Vrati seznam teplot (float nebo None za vadne cidlo). None pri chybe odpovedi."""
    t = resp.split()
    if not t or t[0] != 'OK':
        return None
    vals = []
    for x in t[1:]:
        try:
            v = int(x) / 100.
        except ValueError:
            v = None  # 'X' = cidlo neodpovedelo
        if v == OW_POWER_ON_VALUE:
            v = None
        vals.append(v)
    return vals


def parse_stats(resp):
    """Vrati seznam 14 citacu (int). None pri chybe."""
    t = resp.split()
    if len(t) != STATS_FIELDS + 1 or t[0] != 'OK':
        return None
    try:
        return [int(x) for x in t[1:]]
    except ValueError:
        return None


def metric_key(m):
    """Jednoznacny klic veliciny: name{label="x",...}"""
    labels = m.get('labels')
    if not labels:
        return m['name']
    return m['name'] + '{' + ','.join('%s="%s"' % (k, labels[k]) for k in sorted(labels)) + '}'


def vm_labels(m, site='tinyha'):
    """Labely pro VictoriaMetrics: labely z registru + site (pokud ho registr neurcuje)."""
    labels = dict(m.get('labels') or {})
    labels.setdefault('site', site)
    return labels


def vm_line(name, labels, value, ts_ms):
    """Radek Prometheus text formatu s casem v ms."""
    lab = ','.join('%s="%s"' % (k, str(labels[k]).replace('\\', '\\\\').replace('"', '\\"'))
                   for k in sorted(labels))
    return '%s{%s} %.12g %d' % (name, lab, value, ts_ms)


def vm_lines(metrics_by_key, values, ts):
    """Davka {klic: hodnota|None} -> radky pro /api/v1/import/prometheus (None se vynecha)."""
    out = []
    ts_ms = int(ts * 1000)
    for key, v in values.items():
        m = metrics_by_key.get(key)
        if m is None or v is None:
            continue
        out.append(vm_line(m['name'], vm_labels(m), v, ts_ms))
    return out


class Totalizer:
    """Monotonni soucet z citacu, ktere se nuluji (dailyCron, restart uzlu).

    Kdyz nova hodnota klesne pod predchozi, predchozi se pricte k offsetu.
    Stav {name: (last, offset)} se uklada mimo (tinyha.db) pres dirty().
    """

    def __init__(self, state=None):
        self.state = dict(state or {})  # name -> [last, offset]
        self._dirty = set()

    def update(self, name, raw):
        """Vrati (total, reset). raw None -> (None, False), stav se nemeni."""
        if raw is None:
            return None, False
        last, offset = self.state.get(name, (None, 0.0))
        reset = last is not None and raw < last
        if reset:
            offset += last
        self.state[name] = [raw, offset]
        if reset or last is None:
            self._dirty.add(name)
        return offset + raw, reset

    def dirty(self, all_names=False):
        """Vrati a vycisti seznam (name, last, offset) k ulozeni."""
        names = set(self.state) if all_names else self._dirty
        out = [(n, self.state[n][0], self.state[n][1]) for n in sorted(names)]
        self._dirty = set()
        return out
