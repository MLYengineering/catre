"""Small offline isometric thumbnail of the edited display for H-092.

Uses the Apache-2.0 catpart-parser pin and Pillow only when invoked. The
source thumbnail's framing and palette inform this approximation. It does
not read either thumbnail, reproduce the CATIA renderer or validate a solid.
"""
from io import BytesIO
from math import ceil, floor, hypot, sqrt

from catre.scope import need


def _normal(a, b, c):
    u = [x-y for x, y in zip(b, a)]
    v = [x-y for x, y in zip(c, a)]
    n = [u[i-2]*v[i-1]-u[i-1]*v[i-2] for i in range(3)]
    length = hypot(*n)
    need(length > 0, 'degenerate display triangle')
    return tuple(x/length for x in n)


def _project(points, width, height, guides=None):
    # The thumbnail looks down the positive octant diagonal. The camera
    # stored in region 39 has a different orientation in both revisions.
    def project(vertices):
        return [(y-x, (x+y-2*z)/sqrt(3), x+y+z) for x, y, z in vertices]
    plane = project(points)
    u, v, _ = zip(*plane)
    cx, cy = (max(u)+min(u))/2, (max(v)+min(v))/2
    need(max(u) > min(u) and max(v) > min(v), 'collapsed display')
    scale = min(.86*width/(max(u)-min(u)), .80*height/(max(v)-min(v)))
    if guides is not None:
        plane = project(guides)
    return [((width-1)/2+scale*(x-cx), (height-1)/2+scale*(y-cy), z)
            for x, y, z in plane]


def _raster(points, triangles, width, height):
    projected = _project(points, width, height)
    depth = [float('-inf')]*(width*height)
    visible = [None]*(width*height)
    for indices in triangles:
        normal = _normal(*(points[i] for i in indices))
        if sum(normal) <= 0:
            continue
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = (projected[i] for i in indices)
        area = (by-cy)*(ax-cx)+(cx-bx)*(ay-cy)
        if abs(area) < 1e-10:
            continue
        for y in range(ceil(min(ay, by, cy)), floor(max(ay, by, cy))+1):
            for x in range(ceil(min(ax, bx, cx)), floor(max(ax, bx, cx))+1):
                u = ((by-cy)*(x-cx)+(cx-bx)*(y-cy))/area
                v = ((cy-ay)*(x-cx)+(ax-cx)*(y-cy))/area
                w = 1-u-v
                if min(u, v, w) < -1e-9:
                    continue
                z = u*az+v*bz+w*cz
                i = y*width+x
                if z > depth[i]:
                    depth[i], visible[i] = z, normal
    return visible


def render(document: bytes) -> bytes:
    """Return region 45, a four-byte zero prefix followed by a fresh JPEG."""
    from catpart.geometry.export import export_mesh_with_faces
    from PIL import Image, ImageDraw

    _, points, triangles, _ = export_mesh_with_faces(document)
    need(points and triangles, 'empty display')
    width, height = 130*3, 110*3
    visible = _raster(points, triangles, width, height)
    image = Image.new('RGB', (width, height), (52, 51, 102))
    pixels = image.load()
    for i, normal in enumerate(visible):
        if normal is None:
            if 0 < i//width < height-1 and any(visible[j] is not None
                                                for j in (i-1, i+1, i-width, i+width)):
                pixels[i % width, i // width] = (12, 12, 22)
            continue
        nx, ny, nz = normal
        shade = max(65, round(96+62*nx+9*ny+94*nz))
        color = (shade, shade, round(1.2*shade))
        # Outline silhouettes and sharp edges. Skip internal tessellation.
        for j in (i-1, i+1, i-width, i+width):
            other = visible[j]
            if other is None or sum(a*b for a, b in zip(normal, other)) < .65:
                color = (16, 16, 24)
                break
        pixels[i % width, i // width] = color
    # The source preview also shows three origin-plane outlines. Project
    # these guides separately so they never enter the stored mesh.
    guide = ImageDraw.Draw(image)
    for axis in range(3):
        corners = []
        for u, v in ((-12, -12), (-12, 12), (12, 12), (12, -12)):
            point = [u, v]
            point.insert(axis, 0)
            corners.append(point)
        projected = _project(points, width, height, corners)
        guide.polygon([(x, y) for x, y, _ in projected], outline=(255, 255, 255), width=1)
    out = BytesIO()
    image.resize((130, 110), Image.Resampling.LANCZOS).save(
        out, format='JPEG', dpi=(91, 91), quality=75, subsampling=2)
    return bytes(4)+out.getvalue()
