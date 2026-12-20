"""The benchmark queries used by the experiments, tests and report.

Each one has four simultaneous criteria over all four attributes. The expected
match sets are asserted by the tests against the classical predicate.
"""
from __future__ import annotations

import itertools

from .database import DEPARTMENTS, Criterion, Record, matching_indices, parse_criterion

QUERIES = {
    16: {
        "zero": ["dept=EE", "gpa>=3.5", "age<=21", "eligible=yes"],
        "one": ["dept=CS", "gpa>=3.5", "age>=20", "eligible=no"],
        "two": ["dept=Physics", "gpa>=3.5", "age<=19", "eligible=yes"],
        "three": ["dept=CS", "gpa>=3.5", "age<=19", "eligible=yes"],
    },
    32: {
        "zero": ["dept=EE", "gpa>=3.5", "age<=21", "eligible=yes"],
        "one": ["dept=Math", "gpa>=3.5", "age<=21", "eligible=yes"],
        "two": ["dept=CS", "gpa>=3.25", "age<=21", "eligible=yes"],
        "four": ["dept=Physics", "gpa>=3.25", "age<=22", "eligible=yes"],
    },
}

EXPECTED = {
    16: {"zero": [], "one": [2], "two": [1, 15], "three": [6, 8, 13]},
    32: {"zero": [], "one": [11], "two": [2, 25], "four": [0, 1, 7, 26]},
}


def criteria(texts: list[str]) -> list[Criterion]:
    return [parse_criterion(t) for t in texts]


def find_query(db: list[Record], target_m: int) -> list[str]:
    """First four-criterion query (deterministic grid order) with exactly target_m matches."""
    grid = itertools.product(DEPARTMENTS, ("3.75", "3.5", "3.25", "3.0"), ("19", "20", "21", "22", "23"),
                             ("yes", "no"))
    for dept, gpa, age, elig in grid:
        q = [f"dept={dept}", f"gpa>={gpa}", f"age<={age}", f"eligible={elig}"]
        if len(matching_indices(db, criteria(q))) == target_m:
            return q
    raise LookupError(f"no grid query with {target_m} matches")
