"""CLI: python3 -m catre info|params|set|export ..."""
import argparse
import json
from . import read, set_param, write, container


def main():
    ap = argparse.ArgumentParser(prog="catre")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info"); p.add_argument("file")
    p = sub.add_parser("params"); p.add_argument("file")
    p = sub.add_parser("set"); p.add_argument("file"); p.add_argument("name"); p.add_argument("value"); p.add_argument("out")
    p = sub.add_parser("export"); p.add_argument("file"); p.add_argument("out")
    a = ap.parse_args()

    part = read(a.file)
    if a.cmd == "info":
        print(json.dumps({
            "segments": len(part.segments),
            "coverage": round(container.coverage(part.segments), 4),
            "kinds": sorted({s.kind for s in part.segments}),
            "features": len(part.features),
            "parameters": len(part.parameters),
            "brep_points": len(part.brep.points),
        }, indent=2))
    elif a.cmd == "params":
        for n, prm in part.parameters.items():
            print(f"{n}\t{prm.value}\t{prm.unit or ''}")
    elif a.cmd == "set":
        v = a.value
        try:
            v = float(v)
        except ValueError:
            pass
        set_param(part, a.name, v)
        write(part, a.out)
    elif a.cmd == "export":
        write(part, a.out)


if __name__ == "__main__":
    main()
