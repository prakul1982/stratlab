"""A forward proxy with a fixed IP for the trader's calls to Zerodha (which takes orders from a whitelisted IP only).

It opens tunnels (CONNECT) to the hosts in ALLOW and nothing else, for callers who know the key; only the key's
SHA-256 is kept here. The calls inside a tunnel are TLS from the trader to Zerodha: nothing in them is readable here.
Python standard library only. Run by systemd, see README.md."""
import asyncio
import base64
import hashlib
import hmac
import os
import socket

PORT = int(os.environ.get("RELAY_PORT", "18443"))
KEY_SHA256 = os.environ.get("RELAY_KEY_SHA256", "")
ALLOW = set(os.environ.get("RELAY_ALLOW", "api.kite.trade:443,api.ipify.org:443").split(","))
IDLE, MAX_OPEN = 300, 40
_open = [0]


def key_ok(headers: list[str]) -> bool:
    for h in headers:
        name, _, value = h.partition(":")
        if name.strip().lower() == "proxy-authorization":
            try:
                key = base64.b64decode(value.strip().split(" ", 1)[1]).decode().split(":", 1)[1]
            except Exception:
                return False
            return bool(KEY_SHA256) and hmac.compare_digest(hashlib.sha256(key.encode()).hexdigest(), KEY_SHA256)
    return False


async def pump(src, dst) -> None:
    while data := await asyncio.wait_for(src.read(65536), IDLE):
        dst.write(data)
        await dst.drain()


async def handle(r, w) -> None:
    up = None
    _open[0] += 1
    try:
        if _open[0] > MAX_OPEN:
            return
        head = (await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 10)).decode("latin-1").split("\r\n")
        parts = head[0].split(" ")
        if not key_ok(head[1:]):
            w.write(b"HTTP/1.1 407 Proxy Authentication Required\r\nProxy-Authenticate: Basic\r\nContent-Length: 0\r\n\r\n")
        elif len(parts) != 3 or parts[0] != "CONNECT" or parts[1] not in ALLOW:
            w.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
        else:
            host, port = parts[1].rsplit(":", 1)
            ur, up = await asyncio.wait_for(asyncio.open_connection(host, int(port), family=socket.AF_INET), 10)
            w.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
            await w.drain()
            tasks = [asyncio.create_task(pump(r, up)), asyncio.create_task(pump(ur, w))]
            _, rest = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for t in rest:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        await w.drain()
    except Exception:
        pass
    finally:
        _open[0] -= 1
        for x in (w, up):
            if x is not None:
                x.close()


async def main() -> None:
    server = await asyncio.start_server(handle, "0.0.0.0", PORT, limit=8192)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
