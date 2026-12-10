"""sigring: exact, streaming, sliding-window path signatures in an integer ring.

Exact engines: WindowSig (sliding windows), IntervalStore (any interval of a stored stream).
Float baselines, for side-by-side comparison only: sigring.baselines.FusedF64, sigring.baselines.PrefixInverseF64.
Evaluation on your own data: python -m sigring.eval --help
"""
from ._sigring import WindowSig, IntervalStore

__all__ = ["WindowSig", "IntervalStore"]
