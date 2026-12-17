#!/usr/bin/python3
"""Testy parseru hat2 a registru. Spusteni: python3 test_hat2.py"""

import json, os, unittest
import hat2

CONFIG = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', 'config.json')


class TestSeq2(unittest.TestCase):
    def test_all_valid(self):
        p = hat2.parse_seq2('OK 0 2522 6822 276 +0.00 13.1 +1.50 3F')
        self.assertEqual(hat2.seq2_value(p, 2, 0x02), 2522)
        self.assertEqual(hat2.seq2_value(p, 6, 0x10), 13.1)
        self.assertEqual(hat2.seq2_value(p, 7, 0x20), 1.5)
        self.assertEqual(hat2.seq2_valid_count(p), 6)

    def test_invalid_tank(self):
        # nadrz neodpovedela: v poli je stara hodnota, bit 02 chybi
        p = hat2.parse_seq2('OK 0 12 6822 276 +0.00 13.1 +1.50 3D')
        self.assertIsNone(hat2.seq2_value(p, hat2.SEQ2_TANK_FIELD, hat2.SEQ2_TANK_VALID))
        self.assertEqual(hat2.seq2_value(p, 3, 0x04), 6822)
        self.assertEqual(hat2.seq2_valid_count(p), 5)

    def test_negative_current(self):
        p = hat2.parse_seq2('OK 0 2522 6822 276 -1.25 12.9 +0.40 3F')
        self.assertEqual(hat2.seq2_value(p, 5, 0x10), -1.25)

    def test_bad(self):
        for r in ['', 'ERR', 'OK 1 2 3', 'OK 0 2522 6822 276 +0.00 13.1 +1.50 ZZ', 'OK a 2 3 4 5 6 7 3F']:
            self.assertIsNone(hat2.parse_seq2(r), r)


class TestOwrd(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(hat2.parse_owrd('OK 2150 -350 1200 805'), [21.5, -3.5, 12.0, 8.05])

    def test_one_failed(self):
        self.assertEqual(hat2.parse_owrd('OK 2150 X 1200 805'), [21.5, None, 12.0, 8.05])

    def test_power_on_value(self):
        self.assertEqual(hat2.parse_owrd('OK 8500 1000'), [None, 10.0])

    def test_bad(self):
        self.assertIsNone(hat2.parse_owrd(''))
        self.assertIsNone(hat2.parse_owrd('ERR'))


class TestStats(unittest.TestCase):
    def test_ok(self):
        s = hat2.parse_stats('OK 1172857 333 6 13 4652123 68 4653299 0 0 0 1568 48 9 238')
        self.assertEqual(len(s), 14)
        self.assertEqual(s[0], 1172857)
        self.assertEqual(s[13], 238)

    def test_bad(self):
        self.assertIsNone(hat2.parse_stats('OK 1 2 3'))
        self.assertIsNone(hat2.parse_stats(''))


class TestSeq1(unittest.TestCase):
    def test_reed(self):
        # jazycek 5 (terasa) otevreny, jazycek 8 neplatny
        p = hat2.parse_seq1('OK 10 7F 0D 00 0 0012')
        self.assertEqual(hat2.seq1_value(p, 'reed', 1), 1)
        self.assertEqual(hat2.seq1_value(p, 'reed', 5), 0)
        self.assertIsNone(hat2.seq1_value(p, 'reed', 8))
        self.assertEqual(hat2.seq1_value(p, 'inp', 1), 1)
        self.assertEqual(hat2.seq1_value(p, 'inp', 2), 0)
        self.assertEqual(hat2.seq1_value(p, 'inp', 3), 1)
        self.assertEqual(hat2.seq1_value(p, 'out', 2), 1)
        self.assertEqual(hat2.seq1_value(p, 'out', 5), 1)
        self.assertEqual(hat2.seq1_value(p, 'out', 1), 0)

    def test_bad(self):
        self.assertIsNone(hat2.parse_seq1(''))
        self.assertIsNone(hat2.parse_seq1('OK 00 FF'))

    def test_log201(self):
        v = 'CCCCOCCX-CX0O'
        self.assertEqual(hat2.log201_value(v, 'reed', 1), 1)
        self.assertEqual(hat2.log201_value(v, 'reed', 5), 0)
        self.assertIsNone(hat2.log201_value(v, 'reed', 8))
        self.assertEqual(hat2.log201_value(v, 'inp', 1), 1)
        self.assertIsNone(hat2.log201_value(v, 'inp', 2))
        self.assertEqual(hat2.log201_value(v, 'inp', 3), 0)
        self.assertEqual(hat2.log201_value(v, 'inp', 4), 0)
        self.assertIsNone(hat2.log201_value('init', 'reed', 1))


class TestVm(unittest.TestCase):
    def test_line(self):
        m = {'name': 'temp_celsius', 'labels': {'loc': 'garaz'}}
        self.assertEqual(hat2.vm_line(m['name'], hat2.vm_labels(m), 21.5, 1700000000123),
                         'temp_celsius{loc="garaz",site="tinyha"} 21.5 1700000000123')
        m = {'name': 'x', 'labels': {'site': 'chalupa', 'loc': 'a"b'}}
        self.assertEqual(hat2.vm_line(m['name'], hat2.vm_labels(m), 1, 5), 'x{loc="a\\"b",site="chalupa"} 1 5')

    def test_lines_skip_none(self):
        ms = {'a': {'name': 'a'}, 'b': {'name': 'b'}}
        self.assertEqual(hat2.vm_lines(ms, {'a': 1.0, 'b': None, 'c': 2}, 10.5), ['a{site="tinyha"} 1 10500'])


class TestTotalizer(unittest.TestCase):
    def test_daily_reset(self):
        t = hat2.Totalizer()
        self.assertEqual(t.update('e', 100), (100, False))
        self.assertEqual(t.update('e', 150), (150, False))
        self.assertEqual(t.update('e', 0), (150, True))     # nulovani v dailyCron
        self.assertEqual(t.update('e', 20), (170, False))
        self.assertEqual(t.update('e', None), (None, False))
        self.assertEqual(t.update('e', 30), (180, False))

    def test_restart_with_saved_state(self):
        t = hat2.Totalizer({'e': [500, 1000]})
        self.assertEqual(t.update('e', 520), (1520, False))
        t = hat2.Totalizer({'e': [500, 1000]})
        self.assertEqual(t.update('e', 10), (1510, True))   # reset behem vypadku daemonu

    def test_dirty(self):
        t = hat2.Totalizer()
        t.update('e', 100)
        self.assertEqual(t.dirty(), [('e', 100, 0.0)])
        t.update('e', 110)
        self.assertEqual(t.dirty(), [])
        t.update('e', 5)
        self.assertEqual(t.dirty(), [('e', 5, 110)])
        self.assertEqual(t.dirty(all_names=True), [('e', 5, 110)])


class TestRegistry(unittest.TestCase):
    def setUp(self):
        with open(CONFIG, encoding='utf-8') as f:
            self.metrics = json.load(f)['metrics']

    def test_unique_keys(self):
        keys = [hat2.metric_key(m) for m in self.metrics]
        self.assertEqual(len(keys), len(set(keys)))

    def test_required_fields(self):
        srcs = {'seq2', 'owrd', 'stats', 'diag', 'nibe', 'calc', 'total', 'seq1', 'ping', 'event', 'meas', 'import',
                'chalupa_itp', 'chalupa_adc', 'chalupa_calc', 'chalupa_stats'}
        for m in self.metrics:
            self.assertIn(m['src'], srcs, m)
            self.assertIn(m['type'], ('gauge', 'counter'), m)
            for f in ('name', 'unit', 'desc'):
                self.assertIn(f, m)
            if m['src'] == 'seq2':
                self.assertTrue(1 <= m['field'] <= hat2.SEQ2_FIELDS)
                self.assertTrue(m['valid'])
            if m['src'] == 'seq1':
                self.assertIn(m['part'], ('reed', 'inp', 'out'))
            if m['src'] == 'total':
                self.assertTrue(any(hat2.metric_key(x) == m['of'] for x in self.metrics), m)


if __name__ == '__main__':
    unittest.main()
