"""Startet Qdrant, Backend, Frontend und den RAG-Indexer gemeinsam."""

import argparse
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parent


def wait_for_service(url, process, label, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            raise RuntimeError(f"{label} wurde mit Exitcode {process.returncode} beendet.")
        try:
            with urlopen(url, timeout=1) as response:
                if response.status < 500:
                    return
        except HTTPError as error:
            if error.code < 500:
                return
        except (URLError, TimeoutError, OSError):
            pass
        time.sleep(0.5)
    raise RuntimeError(f"{label} ist unter {url} nicht erreichbar.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true",
                        help="Tabellen einrichten und beide Webdienste ohne Docker und Indexer starten.")
    args = parser.parse_args(argv)
    processes = []
    try:
        if args.local:
            subprocess.run([sys.executable, "-m", "backend.create_tables"], cwd=ROOT, check=True)
        else:
            print("Qdrant über Docker Compose starten …", flush=True)
            subprocess.run(["docker", "compose", "up", "-d", "qdrant"], cwd=ROOT, check=True)
            wait_for_service("http://127.0.0.1:6333/healthz", None, "Qdrant", timeout=60)

        for label, command, url in (
            ("Backend", [sys.executable, "-m", "flask", "--app", "backend.app:create_app",
                         "run", "--no-reload", "--port", "5001"], "http://127.0.0.1:5001/"),
            ("Frontend", [sys.executable, "-m", "flask", "--app", "frontend.app:create_app",
                          "run", "--no-reload", "--port", "5000"], "http://127.0.0.1:5000/"),
        ):
            print(f"{label} starten …", flush=True)
            process = subprocess.Popen(command, cwd=ROOT)
            processes.append((label, process))
            wait_for_service(url, process, label)

        if args.local:
            print("Bereit: http://127.0.0.1:5000/  |  Strg+C beendet beide Webdienste.", flush=True)
        else:
            print("RAG-Indexer starten …", flush=True)
            processes.append(("RAG-Indexer", subprocess.Popen([sys.executable, "start_rag.py"], cwd=ROOT)))
            time.sleep(1)
            if processes[-1][1].poll() is not None:
                raise RuntimeError("RAG-Indexer konnte nicht gestartet werden; Ausgabe oben prüfen.")

            print("Bereit: http://127.0.0.1:5000/  |  Qdrant: http://127.0.0.1:6333/dashboard", flush=True)
            print("Mit Strg+C Backend, Frontend und Indexer beenden. Qdrant läuft in Docker weiter.", flush=True)
        while True:
            for label, process in processes:
                if process.poll() is not None:
                    raise RuntimeError(f"{label} wurde mit Exitcode {process.returncode} beendet.")
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nDienste beenden …", flush=True)
    except (FileNotFoundError, subprocess.CalledProcessError, RuntimeError) as error:
        print(f"Start fehlgeschlagen: {error}", file=sys.stderr, flush=True)
        return 1
    finally:
        for _, process in reversed(processes):
            if process.poll() is None:
                process.terminate()
        for _, process in reversed(processes):
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
