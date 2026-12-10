"""Synthetic recordings and the commissioning walk-through."""

import random


REGIME = dict(fixture="bench-4", epoch=3, specimen="pad-4", time_span=10, min_pulses=2)


def example(mode="drive"):
    rows = []
    for index, (command, response) in enumerate(((10, 7), (20, 12)), 1):
        reference = command + (4 if mode == "drive" else 0)
        stub = dict(REGIME, key=f"p{index}", tick=index, command=command, quality=1)
        rows.append(stub | dict(channel="sample", observed=response))
        rows.append(stub | dict(channel="drive", observed=reference))
    return rows


def simulated(count, seed, bias=0, confound=0, offset=0):
    if type(count) is not int or not 1 <= count <= 250000:
        raise ValueError("count must be in [1,250000]")
    gen = random.Random(seed)
    for index in range(count):
        command = gen.randrange(8, 25)
        error = gen.choice((-0.25, 0, 0.25))
        quality = gen.choice((0.5, 0.75, 1))
        if index % 11 == 0:
            quality = 0
        common = dict(REGIME, key=f"v{index}", tick=index, command=command, quality=quality)
        yield common | dict(channel="sample", observed=max(0, offset + command * 0.5 + bias + error))
        yield common | dict(channel="drive", observed=max(0, command + confound))


def demo(desk):
    desk.call("/regimes/register", REGIME)
    desk.call("/models/save", {"version": "transfer-a", "slope": 0.5})
    desk.call("/models/install", dict(fixture="bench-4", epoch=3, version="transfer-a"))
    source = dict(fixture="bench-4", epoch=3)
    reviewed = desk.call("/review/run", source | {"pulses": example(), "program": [10, 20]})
    reservation = desk.call("/work/open", dict(id="r401", assessment=reviewed["id"], kind="piece",
                                               shift="morning", operator="lee"))
    response = desk.call("/work/return", dict(id=reservation["id"], operator="lee",
                                               result=dict(verdict="within-limit", source="ref-17",
                                                           note="independent run", values=[0.2, -0.2],
                                                           independent=True)))
    use = desk.call("/work/disposition", source)
    return dict(review=reviewed, received=response, disposition=use)
