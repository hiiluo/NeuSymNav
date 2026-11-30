"""The ``find`` skill: B3 v5 (paper mode) as an object-search skill that a symbolic layer can call.

Journal: docs/objectnav/journal/L2-instance-relational.md. With a plain category target and no predicates the
skill makes exactly the decisions of B3 v5; what it adds is a target spec, the objects of every other
detector label (anchors), predicates checked before STOP, and a structured result.
"""
