"""Float baselines for side-by-side comparison. Not for production: they are what sigring replaces.

FusedF64          the same fused sliding update in IEEE double (kernel="horner" or "naive").
PrefixInverseF64  interval queries from f64 prefix signatures and a float inverse.
"""
from ._sigring import FusedF64, PrefixInverseF64

__all__ = ["FusedF64", "PrefixInverseF64"]
