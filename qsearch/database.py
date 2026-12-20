"""Seeded student database, attribute encodings and the classical predicate f(x).

Every attribute is stored losslessly in a small number of bits, so the quantum
oracle (which only sees the bit codes) and the classical predicate (which sees
the decoded values) can be checked against each other exactly.
"""
from __future__ import annotations

import operator
import re
from dataclasses import dataclass

import numpy as np

DEPARTMENTS = ("CS", "EE", "Math", "Physics")
GPA_VALUES = tuple(2.0 + 0.25 * i for i in range(8))  # 2.00 .. 3.75
AGE_VALUES = tuple(range(18, 26))  # 18 .. 25
BOOL_VALUES = (False, True)


@dataclass(frozen=True)
class Field:
    """One attribute column: its name, bit width and the value of every code."""

    name: str
    bits: int
    values: tuple
    description: str

    def encode(self, value) -> int:
        return self.values.index(value)

    def decode(self, code: int):
        return self.values[code]


FIELDS = {
    "dept": Field("dept", 2, DEPARTMENTS, "department"),
    "gpa": Field("gpa", 3, GPA_VALUES, "academic performance (GPA, 0.25 steps)"),
    "age": Field("age", 3, AGE_VALUES, "age in years"),
    "eligible": Field("eligible", 1, BOOL_VALUES, "scholarship eligibility"),
}
FIELD_ORDER = tuple(FIELDS)


@dataclass(frozen=True)
class Record:
    index: int
    name: str
    dept: str
    gpa: float
    age: int
    eligible: bool

    def value(self, field: str):
        return getattr(self, field)

    def code(self, field: str) -> int:
        return FIELDS[field].encode(self.value(field))


def generate_database(size: int, seed: int = 420) -> list[Record]:
    """Seeded synthetic student records; `size` must be a power of two."""
    if size < 2 or size & (size - 1):
        raise ValueError("database size must be a power of two >= 2")
    rng = np.random.default_rng(seed + size)
    records = []
    for i in range(size):
        dept = DEPARTMENTS[rng.choice(4, p=[0.35, 0.25, 0.2, 0.2])]
        gpa_code = int(np.clip(np.round(rng.normal(4.0, 1.9)), 0, 7))
        age_code = int(rng.choice(8, p=[0.2, 0.2, 0.18, 0.15, 0.1, 0.07, 0.05, 0.05]))
        eligible = bool(rng.random() < (0.25 + 0.45 * (gpa_code >= 5)))
        records.append(
            Record(i, f"S{i:03d}", dept, GPA_VALUES[gpa_code], AGE_VALUES[age_code], eligible)
        )
    return records


_OPS = {
    "=": operator.eq,
    "==": operator.eq,
    "!=": operator.ne,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}


def _parse_value(field: Field, text: str):
    text = text.strip()
    if field.values is BOOL_VALUES:
        low = text.lower()
        if low in ("1", "true", "yes", "y"):
            return True
        if low in ("0", "false", "no", "n"):
            return False
        raise ValueError(f"not a boolean: {text!r}")
    if field.values is DEPARTMENTS:
        for d in DEPARTMENTS:
            if d.lower() == text.lower():
                return d
        raise ValueError(f"unknown department {text!r}; choose from {DEPARTMENTS}")
    if field.values is AGE_VALUES:
        return int(text)
    return float(text)


@dataclass(frozen=True)
class Criterion:
    """A single condition `field op value` (or `field in v1,v2,...`)."""

    field: str
    op: str
    value: object

    def matches_value(self, v) -> bool:
        if self.op == "in":
            return v in self.value
        return bool(_OPS[self.op](v, self.value))

    def matches(self, record: Record) -> bool:
        return self.matches_value(record.value(self.field))

    def allowed_codes(self) -> list[int]:
        """Bit codes of this field that satisfy the condition."""
        f = FIELDS[self.field]
        return [c for c, v in enumerate(f.values) if self.matches_value(v)]

    def __str__(self) -> str:
        if self.op == "in":
            return f"{self.field} in {{{', '.join(map(str, self.value))}}}"
        return f"{self.field} {self.op} {self.value}"


_CRIT_RE = re.compile(r"^\s*(\w+)\s*(==|!=|<=|>=|=|<|>|\s+in\s+)\s*(.+?)\s*$")


def parse_criterion(text: str) -> Criterion:
    """Parse 'dept=CS', 'gpa>=3.5', 'age<21', 'eligible=yes', 'dept in CS,EE'."""
    m = _CRIT_RE.match(text)
    if not m:
        raise ValueError(f"cannot parse criterion {text!r}")
    name, op, rest = m.group(1), m.group(2).strip(), m.group(3)
    if name not in FIELDS:
        raise ValueError(f"unknown field {name!r}; choose from {FIELD_ORDER}")
    field = FIELDS[name]
    if op == "in":
        return Criterion(name, "in", tuple(_parse_value(field, t) for t in rest.split(",")))
    return Criterion(name, "=" if op == "==" else op, _parse_value(field, rest))


def predicate(record: Record, criteria: list[Criterion]) -> bool:
    """f(x) = 1 iff record x satisfies every criterion."""
    return all(c.matches(record) for c in criteria)


def matching_indices(db: list[Record], criteria: list[Criterion]) -> list[int]:
    return [r.index for r in db if predicate(r, criteria)]


def format_table(db: list[Record], marked: set[int] | None = None) -> str:
    marked = marked or set()
    lines = ["| idx | id | dept | GPA | age | eligible | match |", "|---|---|---|---|---|---|---|"]
    for r in db:
        lines.append(
            f"| {r.index} | {r.name} | {r.dept} | {r.gpa:.2f} | {r.age} | "
            f"{'yes' if r.eligible else 'no'} | {'**yes**' if r.index in marked else ''} |"
        )
    return "\n".join(lines)
