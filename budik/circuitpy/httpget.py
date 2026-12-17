# Minimal blocking HTTP/1.0 GET for servers on the local network, see ANALYZA.md 4.7.
# Used by outdoor.py and remote.py. Parsing without hardware, tests in tests/test_outdoor.py.
SOCKET_TIMEOUT_S = 1  # local server answers in ~0.1 s, bounds button latency, see ANALYZA.md 4.8
MAX_RESPONSE = 1024


def parse_url(url):
    """http://host[:port]/path -> (host, port, path). HTTPS is not supported."""
    if not url.startswith("http://"):
        raise ValueError("url must start with http://")
    rest = url[len("http://"):]
    slash = rest.find("/")
    if slash < 0:
        host_port, path = rest, "/"
    else:
        host_port, path = rest[:slash], rest[slash:]
    parts = host_port.split(":")
    port = int(parts[1]) if len(parts) > 1 else 80
    return parts[0], port, path


def parse_response(data):
    """HTTP response bytes -> body as text. ValueError if not 200."""
    data = bytes(data)
    end = data.find(b"\r\n\r\n")
    status = data[:max(end, 0)].split(b"\r\n", 1)[0].split(b" ")
    if end < 0 or len(status) < 2 or status[1] != b"200":
        raise ValueError("HTTP response: " + repr(data[:40]))
    return data[end + 4:].decode("utf-8")


class HttpGet:
    def __init__(self, pool, url, host=None):
        """url with an IP address and host for the Host header skips DNS. Bad url = ValueError."""
        self._host, self._port, self._path = parse_url(url)
        self._host_header = host if host else self._host
        self._pool = pool
        self._addr = None

    def get(self):
        """Body of a 200 response. OSError or ValueError on failure."""
        try:
            return parse_response(self._fetch())
        except (OSError, ValueError):
            # Resolve the address again next time
            self._addr = None
            raise

    def send(self):
        """Sends the request and reads the response without checking it. OSError on failure."""
        try:
            self._fetch()
        except OSError:
            self._addr = None
            raise

    def _fetch(self):
        if self._addr is None:
            # An IP address in the url is not resolved via DNS
            self._addr = self._pool.getaddrinfo(self._host, self._port)[0][-1]
        sock = self._pool.socket(self._pool.AF_INET, self._pool.SOCK_STREAM)
        try:
            sock.settimeout(SOCKET_TIMEOUT_S)
            sock.connect(self._addr)
            request = "GET {} HTTP/1.0\r\nHost: {}\r\nConnection: close\r\n\r\n".format(
                self._path, self._host_header)
            sock.send(request.encode())
            data = bytearray()
            buf = bytearray(256)
            while len(data) < MAX_RESPONSE:
                count = sock.recv_into(buf)
                if not count:
                    break
                data.extend(buf[:count])
            return data
        finally:
            sock.close()
