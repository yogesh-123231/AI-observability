"""Terminal client: prints every AI analysis live as it is produced.

Usage (on your machine, while docker compose is running):
    pip install websockets
    python agentrun.py                 # connects to ws://localhost:8002/ws
    python agentrun.py ws://host:8002/ws
"""

import asyncio
import json
import sys

import websockets

URI = sys.argv[1] if len(sys.argv) > 1 else "ws://localhost:8002/ws"


def show(record: dict):
    a = record.get("analysis", {})
    print("\n" + "=" * 78)
    print(f"🔹 {record.get('timestamp')}  service={record.get('service')}  "
          f"severity={record.get('severity')}  via {record.get('source')}")
    print(f"Root cause : {record.get('root_cause')}")
    for i, s in enumerate(a.get("Recommended Solution", [])[:5], 1):
        print(f"  fix {i}: {s}")
    print("-" * 78)
    print(json.dumps(a, indent=2, default=str))


async def main():
    while True:
        try:
            async with websockets.connect(URI) as ws:
                print(f"Connected to {URI} - waiting for AI analyses (Ctrl+C to quit)...")
                async for raw in ws:
                    msg = json.loads(raw)
                    if msg.get("type") == "history":
                        if msg["items"]:
                            print(f"({len(msg['items'])} earlier analyses; latest shown below)")
                            show(msg["items"][-1])
                    elif msg.get("type") == "analysis":
                        show(msg)
        except (OSError, websockets.exceptions.WebSocketException) as exc:
            print(f"Connection problem ({exc}); retrying in 3s...")
            await asyncio.sleep(3)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
