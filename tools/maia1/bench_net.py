"""MAIA-1B D: the forward pass alone (zugzwang/maia/net.py), for the thread and maths-library choices.

    <python with numpy> tools/maia1/bench_net.py <model.npz> <inputs.npz> <threads>

<inputs.npz>: MAIA-0 F's 1,000 positions as Maia's input tensors (`x`, `se`, `oe`; tools/maia1/b_numpy_probe.py dump).
Prints one JSON line: numpy's maths library, the latency of one position (median and p90 of 500 after 20 warm-up calls)
and positions per second in batches of 64, the load average.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def main() -> None:
    model, inputs, threads = sys.argv[1], sys.argv[2], int(sys.argv[3])
    from zugzwang.maia.net import Net, limit_threads
    limit_threads(threads)
    import numpy as np
    cfg = np.show_config(mode="dicts")
    blas = cfg.get("Build Dependencies", {}).get("blas", {}).get("name")
    I = np.load(inputs)
    x, se, oe = I["x"], I["se"], I["oe"]
    net = Net(model)
    for i in range(20):
        net.forward(x[i:i + 1], se[i:i + 1], oe[i:i + 1])
    lat = []
    for i in range(500):
        t = time.perf_counter()
        net.forward(x[i:i + 1], se[i:i + 1], oe[i:i + 1])
        lat.append(time.perf_counter() - t)
    t = time.perf_counter()
    for s in range(0, len(x), 64):
        net.forward(x[s:s + 64], se[s:s + 64], oe[s:s + 64])
    thr = len(x) / (time.perf_counter() - t)
    lat.sort()
    print(json.dumps({"model": Path(model).name, "numpy": np.__version__, "blas": blas, "threads": threads,
                      "one_ms_median": round(1000 * lat[250], 2), "one_ms_p90": round(1000 * lat[450], 2),
                      "batch64_pos_per_s": round(thr, 1), "loadavg": [round(v, 2) for v in os.getloadavg()]}))


if __name__ == "__main__":
    main()
