constraint IsPoint(p):
    isinstance(p, dict)
    sorted(p.keys()) == ["x", "y"]
    all(isinstance(v, int) for v in p.values())

module Shift(points, dx) -> shifted:
    all(IsPoint(p) for p in points)
    isinstance(dx, int)
    len(shifted) == n
    n = len(points)
    all(IsPoint(p) for p in shifted)
    if dx == 0:
        shifted == points
+     else:
+         shifted == [ShiftOne(p, dx) for p in points]

+ module ShiftOne(p, dx) -> q:
+     q == {**p, "x": p["x"] + dx}
