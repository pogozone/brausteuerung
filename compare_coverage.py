"""Vergleicht den lokalen pytest-Bericht mit dem Linux-Referenzlauf."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent


def read_totals(row):
    return (row["covered_lines"] + row["covered_branches"],
            row["num_statements"] + row["num_branches"])


def main():
    report = ROOT / "reports/tests/coverage.json"
    if not report.exists():
        raise SystemExit("Bericht fehlt. Zuerst python -m pytest im Projektstamm ausführen.")
    data = json.loads(report.read_text(encoding="utf-8"))
    ref = json.loads((ROOT / "docs/tests/coverage-reference.json").read_text(encoding="utf-8"))
    local = {}
    for name, info in data["files"].items():
        path = Path(name)
        if path.is_absolute() and path.is_relative_to(ROOT):
            path = path.relative_to(ROOT)
        local[path.as_posix().replace(chr(92), "/")] = read_totals(info["summary"])
    hits, total = read_totals(data["totals"])
    print(f"Lokaler Bericht: {hits}/{total} ({100*hits/total:.2f} %)" if total else "Keine Messdaten")
    print("Referenz:", ref["environment"], ref["percent"])
    print("Nur abweichende Dateien. Erreichte / mögliche Zeilen und Zweige zusammen.")
    rows = []
    for path in sorted(local.keys() | ref["files"].keys()):
        before = ref["files"].get(path)
        now = local.get(path)
        if before and now and tuple(before) == now:
            continue
        def display(pair):
            return f"{pair[0]}/{pair[1]}" if pair else "fehlt"
        def missing(pair):
            return pair[1]-pair[0] if pair else 0
        delta = missing(now) - missing(before)
        rows.append((delta, f"{delta:+5} offen | lokal {display(now):>9} | Referenz {display(before):>9} | {path}"))
    for _, line in sorted(rows, reverse=True):
        print(line)
    if not rows:
        print("Alle Dateisummen stimmen überein.")


if __name__ == "__main__":
    main()
