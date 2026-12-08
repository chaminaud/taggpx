"""Lancement : python -m taggpx [--port 8765] [--no-browser]"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import threading
import webbrowser

import uvicorn


class _QuietShutdown(logging.Filter):
    """Masque les traces d'annulation des requêtes interrompues par Ctrl+C."""

    def filter(self, record: logging.LogRecord) -> bool:
        if "graceful shutdown" in record.getMessage():
            return False
        exc = record.exc_info[1] if record.exc_info else None
        while exc is not None:
            if isinstance(exc, asyncio.CancelledError):
                return False
            exc = exc.__context__
        return True


def main() -> None:
    ap = argparse.ArgumentParser(prog="taggpx", description="Éditeur EXIF et géotagging de photos")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur")
    args = ap.parse_args()

    url = f"http://127.0.0.1:{args.port}/"
    if not args.no_browser:
        t = threading.Timer(1.0, webbrowser.open, args=(url,))
        t.daemon = True
        t.start()
    print(f"taggpx : {url}  (Ctrl+C pour quitter)", flush=True)
    logging.getLogger("uvicorn.error").addFilter(_QuietShutdown())
    try:
        # Ctrl+C : on laisse 3 s aux requêtes en cours (écriture d'un fichier) puis on coupe
        uvicorn.run("taggpx.app:app", host="127.0.0.1", port=args.port, log_level="warning",
                    timeout_graceful_shutdown=3)
    except KeyboardInterrupt:
        pass
    finally:
        from .exif import ET

        ET.close()
        print("taggpx arrêté.", flush=True)
        sys.stderr.flush()
        # ne pas attendre d'éventuels threads de travail encore occupés
        os._exit(0)


if __name__ == "__main__":
    main()
