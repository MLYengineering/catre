"""Show selected sketch links from the two bundled R21 parts. Offline, read-only."""
from tools.catia_k59 import REFERENCE, expected
from tools.diff_k59 import ERRORS, inspect


def describe(rectangle, circle):
    lines = []
    for case, graph in (("K5.7", rectangle), ("K5.9", circle)):
        if any(profile["unresolved"] for profile in graph.values()):
            raise ValueError("unresolved sketch links")
        pad = graph["Pad"]["observed"]
        edges = [pad[name] for name in pad["members"] if name.startswith("2DLine.")]
        points = {point for edge in edges for point in edge}
        lines.append(f"{case} Pad | {len(edges)} lines, {len(points)} distinct endpoint "
                     f"IDs, {len(pad['solver'])} solver entries")
    pocket = circle["Pocket"]["observed"]
    (key,) = pocket["solver"]
    relation = pocket[key]
    (element,) = relation["elements"]
    if (relation["type"] != 44 or not element.startswith("2DCircle.")
            or not relation["matches"] or pocket[element]["center"] != "2DAxis_Origin.1"):
        raise ValueError("unexpected circle relation")
    radius = relation["radius"]
    lines.append(f"K5.9 Pocket | {element} -> type {relation['type']}, "
                 f"radius {radius:g} mm, linked length {relation['stored']:g} mm")
    lines.append("Prediction for 140 x 80 x 16 mm stock and 10 mm pocket depth")
    for r in (radius, 18):
        volume, _ = expected(r)
        lines.append(f"  diameter {2*r:g} mm -> {volume:,.2f} mm^3")
    lines.append("No CATIA session. Editing and reopening remain unverified.")
    return "\n".join(lines)


def main():
    try:
        rectangle = inspect(REFERENCE.with_name("K5_7.CATPart").read_bytes())
        circle = inspect(REFERENCE.read_bytes())
        print(describe(rectangle, circle))
    except (OSError, *ERRORS):
        raise SystemExit("Cannot read the expected sketch links. Check examples/native/SHA256SUMS.")


if __name__ == "__main__":
    main()
