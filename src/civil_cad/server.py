"""Dual-Stack Web Server for Civil Drawing 2D Platform.

Resolves Windows IPv4/IPv6 localhost binding issues by enabling IPV6_V6ONLY = 0.
Ensures http://localhost:8000, http://127.0.0.1:8000, and http://[::1]:8000
all work seamlessly across all browsers.
"""

import socket
import sys
import uvicorn
from civil_cad.api.app import app


def run_server(host: str = "", port: int = 8000):
    """Starts Uvicorn using a dual-stack socket for seamless Windows localhost resolution."""
    try:
        # Create dual-stack socket supporting both IPv4 (127.0.0.1) and IPv6 (::1 / localhost)
        sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        # Disable V6ONLY to accept both IPv4 and IPv6 connections
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        sock.bind((host, port))
        sock.listen(128)
        print("=" * 70)
        print(" CIVIL DRAWING 2D PLATFORM : REVIEW SERVER (DUAL STACK)")
        print("=" * 70)
        print(f"  • Localhost URL : http://localhost:{port}")
        print(f"  • IPv4 URL      : http://127.0.0.1:{port}")
        print(f"  • API Docs      : http://localhost:{port}/docs")
        print("=" * 70)
        config = uvicorn.Config(app, log_level="info")
        server = uvicorn.Server(config)
        server.run(sockets=[sock])
    except Exception as e:
        print(f"Dual-stack bind notice ({e}), falling back to standard uvicorn...")
        uvicorn.run("civil_cad.api.app:app", host="0.0.0.0", port=port)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    run_server(port=port)
