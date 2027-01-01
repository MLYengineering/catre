"""Optional H-243 cross-check on synthetic patches using SciPy's spline evaluator."""
from types import SimpleNamespace

import numpy as np
from scipy.interpolate import BSpline

from tools import limits243


def controls():
    rng = np.random.default_rng(243)
    count = 0
    for k in range(40):
        p, q = 1+k % 5, 1+(k//5) % 5
        fu = np.r_[[0.]*(p+1), .25, .625, [1.]*(p+1)]
        fv = np.r_[[0.]*(q+1), .3, [1.]*(q+1)]
        poles = rng.uniform(-2, 2, (p+3, q+2, 4))
        poles[:, :, 3] = rng.uniform(.5, 2, (p+3, q+2))
        surface = SimpleNamespace(degree=(p, q), flat=(fu, fv), poles=poles)
        d = (.25 if k % 2 else .135, .865, .045, .925)
        extent = limits243.measure(surface, d, 1e-5)
        rows = BSpline(fu, poles, p)(np.linspace(d[0], d[1], 65))
        pts = BSpline(fv, rows, q, axis=1)(np.linspace(d[2], d[3], 65))
        xyz = pts[:, :, :3]/pts[:, :, 3:]
        box = limits243.floats(extent.outer)
        if not (np.all(xyz >= np.array(box[::2])-1e-12) and np.all(xyz <= np.array(box[1::2])+1e-12)):
            raise ValueError(f'point outside patch bound in case {k}')
        count += xyz.shape[0]*xyz.shape[1]
    return count


if __name__ == '__main__':
    print(controls(), 'points enclosed')
