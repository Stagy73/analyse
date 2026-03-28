#!/usr/bin/env python3
"""
run.py — Point d'entrée Reddit Outreach Bot
Usage : python run.py [--host 0.0.0.0] [--port 8000] [--reload]
"""
import argparse
import os
import sys
from pathlib import Path

# S'assurer qu'on est dans le bon répertoire
os.chdir(Path(__file__).parent)
sys.path.insert(0, str(Path(__file__).parent))

import uvicorn

def main():
    parser = argparse.ArgumentParser(description="Reddit Outreach Bot")
    parser.add_argument("--host",   default=os.getenv("HOST", "0.0.0.0"))
    parser.add_argument("--port",   type=int, default=int(os.getenv("PORT", 8000)))
    parser.add_argument("--reload", action="store_true", help="Hot reload (dev)")
    parser.add_argument("--workers",type=int, default=1)
    args = parser.parse_args()

    print(f"""
╔═══════════════════════════════════════╗
║       Reddit Outreach Bot v1.0        ║
║  Dashboard → http://{args.host}:{args.port}  ║
╚═══════════════════════════════════════╝
""")
    uvicorn.run(
        "backend.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        workers=args.workers if not args.reload else 1,
        log_level="info",
    )

if __name__ == "__main__":
    main()
