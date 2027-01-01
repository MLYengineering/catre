"""A fillet thinner than the sagitta of its display triangles. Standard library only, no CAD file.

A rim of radius 250 mm with a 0.2 mm round is a quarter tube on a torus (major 249.8, minor 0.2).
The corners of a display triangle lie on the torus. Its long side is a chord, and a chord of
24 mm leaves the rim by 0.29 mm, more than the tube is thick. At the centroid of such a triangle
the closest point of the torus is on the far side of the tube, and its normal is turned.

    python3 examples/interop/torus_sense.py
"""
from math import atan2, cos, hypot, pi, sin, sqrt


def point(major, minor, u, v):
    r = major+minor*cos(v)
    return r*cos(u), r*sin(u), minor*sin(v)


def normal(major, p):
    """Outward normal of the tube at the point of the torus closest to p."""
    rho = hypot(p[0], p[1])
    v = atan2(p[2], rho-major)
    return cos(v)*p[0]/rho, cos(v)*p[1]/rho, sin(v)


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def facet(t):
    a, b, c = t
    u, v = [y-x for x, y in zip(a, b)], [y-x for x, y in zip(a, c)]
    n = u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0]
    size = sqrt(dot(n, n))
    return size/2, tuple(x/size for x in n)


def strip(major, minor, side, steps=2):
    """One segment of a quarter tube, outward oriented, with long sides of about `side` mm."""
    du, dv = side/(major+minor), pi/2/steps
    out = []
    for k in range(steps):
        a, b = (point(major, minor, u, k*dv) for u in (0, du))
        c, d = (point(major, minor, u, (k+1)*dv) for u in (0, du))
        out += [(a, b, c), (b, d, c)]
    return out


def readings(major, minor, side):
    """Agreement of the largest triangle with the surface: at its centroid, and at its corners."""
    triangles = strip(major, minor, side)
    area, n, t = max(((*facet(t), t) for t in triangles), key=lambda r: r[0])
    centroid = tuple(sum(c)/3 for c in zip(*t))
    return dot(n, normal(major, centroid)), sum(dot(n, normal(major, p)) for p in t)/3


if __name__ == '__main__':
    print('side mm  sagitta mm  at centroid  at corners')
    for side in (6, 12, 24):
        print('%7.0f  %10.3f  %11.3f  %10.3f' % (side, side**2/8/250, *readings(249.8, .2, side)))
