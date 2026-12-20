"""Talks to the Steam interface in game mode through its debugging port (CEF, tab SharedJSContext).

That port only exists when Steam was started with remote debugging on (Decky Loader does it, or the empty file
~/.local/share/Steam/.cef-enable-remote-debugging). TuxKeys never turns it on: without it, Steam keeps its own keyboard.
Only the standard library: a websocket of one request and one answer.
"""
import base64
import json
import os
import socket
import struct
import urllib.request

PORT = 8080


class Unavailable(Exception):
    """No Steam interface to talk to right now."""


def _tab():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json", timeout=5) as answer:
            tabs = json.load(answer)
    except (OSError, ValueError) as error:
        raise Unavailable(str(error)) from error
    tab = next((t for t in tabs if t.get("title") == "SharedJSContext"), None)
    if not tab:
        raise Unavailable("no SharedJSContext")
    return tab["webSocketDebuggerUrl"]


def _frame(data):
    mask, size = os.urandom(4), len(data)
    head = b"\x81" + (bytes([128 | size]) if size < 126 else bytes([254]) + struct.pack(">H", size) if size < 65536 else bytes([255]) + struct.pack(">Q", size))
    return head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data))


def evaluate(expression, timeout=8):
    """Runs JavaScript there (awaiting a promise) and returns its value; an exception there comes back as Unavailable."""
    path = _tab().split(str(PORT), 1)[1]
    try:
        connection = socket.create_connection(("127.0.0.1", PORT), timeout)
    except OSError as error:
        raise Unavailable(str(error)) from error
    with connection:
        key = base64.b64encode(os.urandom(16)).decode()
        connection.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{PORT}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        stream = connection.makefile("rb")
        if b"101" not in stream.readline():
            raise Unavailable("refused")
        while stream.readline() not in (b"\r\n", b""):
            pass
        request = {"id": 1, "method": "Runtime.evaluate", "params": {"expression": expression, "returnByValue": True, "awaitPromise": True}}
        connection.sendall(_frame(json.dumps(request).encode()))
        while True:
            head = stream.read(2)
            if len(head) < 2:
                raise Unavailable("closed")
            size = head[1] & 127
            if size == 126:
                size = struct.unpack(">H", stream.read(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", stream.read(8))[0]
            body = stream.read(size)
            if head[0] & 15 != 1:
                continue
            answer = json.loads(body)
            if answer.get("id") != 1:
                continue
            result = answer.get("result", {})
            if "exceptionDetails" in result:
                raise Unavailable(result["exceptionDetails"].get("exception", {}).get("description", "error"))
            return result.get("result", {}).get("value")
