# Tests of outdoor.py and httpget.py on the PC: python tests/test_outdoor.py
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "circuitpy"))

from httpget import parse_response, parse_url  # noqa: E402
from outdoor import RETRY_MS, OutdoorTemp, format_temp, parse_temp  # noqa: E402

EXAMPLE = os.path.join(os.path.dirname(__file__), "..", "circuitpy", "config.example.json")
BODY = "23.1\u00b0C,23.1\u00b0C,13.2\u00b0C,-,1.2\u00b0C,21.6\u00b0C,715 ppm,45%,-,19.548 kWh,-,1289 W"


def example_config():
    with open(EXAMPLE, encoding="utf-8") as file:
        return json.load(file)["outdoor"]


def http(body, status="200 OK"):
    head = "HTTP/1.1 {}\r\nContent-Type: text/html; charset=UTF-8\r\n\r\n".format(status)
    return (head + body).encode("utf-8")


class FakeSocket:
    def __init__(self, pool):
        self.pool = pool

    def settimeout(self, value):
        self.pool.timeout = value

    def connect(self, addr):
        if self.pool.fail:
            raise OSError(110)
        self.pool.connected = addr

    def send(self, data):
        self.pool.request = bytes(data)
        return len(data)

    def recv_into(self, buf):
        # In chunks, like a real socket
        chunk = self.pool.response[:7]
        self.pool.response = self.pool.response[7:]
        buf[:len(chunk)] = chunk
        return len(chunk)

    def close(self):
        self.pool.closed = True


class FakePool:
    AF_INET = 2
    SOCK_STREAM = 1

    def __init__(self, response=b"", fail=False):
        self.response = response
        self.fail = fail
        self.lookups = []
        self.closed = False

    def getaddrinfo(self, host, port):
        self.lookups.append(host)
        return [(2, 1, 0, "", (host, port))]

    def socket(self, family, kind):
        return FakeSocket(self)


class ParseTest(unittest.TestCase):
    def test_url(self):
        self.assertEqual(parse_url("http://192.168.1.3/dbGetMeas.php"),
                         ("192.168.1.3", 80, "/dbGetMeas.php"))
        self.assertEqual(parse_url("http://host:8080"), ("host", 8080, "/"))
        with self.assertRaises(ValueError):
            parse_url("https://ha.example/x.php")

    def test_example_regex(self):
        regex = re.compile(example_config()["regex"])
        self.assertEqual(parse_temp(BODY, regex), 1)
        self.assertEqual(parse_temp(BODY.replace("1.2\u00b0C", "-7.5\u00b0C"), regex), -7)
        self.assertEqual(parse_temp(BODY.replace("1.2\u00b0C", "-"), regex), None)

    def test_rounding_and_range(self):
        regex = re.compile("(-?[0-9.]+)")
        for text, value in (("1.2", 1), ("1.5", 2), ("2.5", 3), ("-0.4", 0), ("-0.6", -1),
                            ("-12.5", -12), ("59.9", 60)):
            self.assertEqual(parse_temp(text, regex), value, text)
        self.assertIsNone(parse_temp("61", regex))
        self.assertIsNone(parse_temp("-41", regex))
        self.assertIsNone(parse_temp("1.2.3", regex))

    def test_format(self):
        self.assertEqual(format_temp(1), " 1'C")
        self.assertEqual(format_temp(0), " 0'C")
        self.assertEqual(format_temp(23), "23'C")
        self.assertEqual(format_temp(-5), "-5'C")
        self.assertEqual(format_temp(-12), "-12'")
        self.assertEqual(format_temp(None), "--'C")
        for value in range(-40, 61):
            self.assertEqual(len(format_temp(value)), 4, value)

    def test_response(self):
        self.assertEqual(parse_response(http(BODY)), BODY)
        with self.assertRaises(ValueError):
            parse_response(http("", "301 Moved Permanently"))
        with self.assertRaises(ValueError):
            parse_response(b"garbage")


class OutdoorTempTest(unittest.TestCase):
    def make(self, pool):
        config = example_config()
        config.update(period_s=600, max_age_s=3600, show_s=5)
        return OutdoorTemp(config, pool)

    def test_fetch(self):
        pool = FakePool(http(BODY))
        temp = self.make(pool)
        self.assertTrue(temp.update(0))
        self.assertEqual(temp.value(0), 1)
        self.assertEqual(temp.text(0), " 1'C")
        self.assertTrue(pool.closed)
        self.assertEqual(pool.connected, ("192.168.1.3", 80))
        self.assertIn(b"GET /dbGetMeas.php HTTP/1.0\r\n", pool.request)
        self.assertIn(b"\r\nHost: tinyha.lan\r\n", pool.request)
        self.assertEqual(temp.show_ms, 5000)
        self.assertEqual(temp.ring_time_ms, 5000)
        self.assertEqual(temp.ring_temp_ms, 2000)

    def test_period_and_max_age(self):
        pool = FakePool(http(BODY))
        temp = self.make(pool)
        temp.update(0)
        self.assertFalse(temp.update(599 * 1000))
        self.assertEqual(temp.value(3600 * 1000), 1)
        self.assertIsNone(temp.value(3600 * 1000 + 1))
        self.assertEqual(temp.text(3600 * 1000 + 1), "--'C")
        pool.response = http(BODY.replace("1.2\u00b0C", "3.8\u00b0C"))
        self.assertTrue(temp.update(600 * 1000))
        self.assertEqual(temp.value(600 * 1000), 4)
        # The address is resolved only once
        self.assertEqual(pool.lookups, ["192.168.1.3"])

    def test_error_keeps_old_value_and_retries(self):
        pool = FakePool(http(BODY))
        temp = self.make(pool)
        temp.update(0)
        pool.fail = True
        self.assertTrue(temp.update(600 * 1000))
        self.assertEqual(temp.value(600 * 1000), 1)
        self.assertFalse(temp.update(600 * 1000 + RETRY_MS - 1))
        pool.fail = False
        pool.response = http(BODY)
        self.assertTrue(temp.update(600 * 1000 + RETRY_MS))
        # After an error the address is resolved again
        self.assertEqual(len(pool.lookups), 2)

    def test_bad_value_retries(self):
        pool = FakePool(http(BODY.replace("1.2\u00b0C", "-")))
        temp = self.make(pool)
        self.assertTrue(temp.update(0))
        self.assertIsNone(temp.value(0))
        self.assertFalse(temp.update(RETRY_MS - 1))
        self.assertTrue(temp.update(RETRY_MS))

    def test_bad_config(self):
        with self.assertRaises(ValueError):
            OutdoorTemp({"url": "https://x/y", "regex": "(1)"}, FakePool())
        with self.assertRaises(KeyError):
            OutdoorTemp({"url": "http://x/y"}, FakePool())


if __name__ == "__main__":
    unittest.main()
