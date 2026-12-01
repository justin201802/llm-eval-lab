import sys
sys.path.insert(0, "/submission")
from submission import count_active

rows = [
    ["A", "2025-12-31T16:00:00Z"], ["A", "2026-01-01T00:00:00Z"],
    ["A", "2026-01-31T15:59:59Z"], ["A", "2026-02-01T00:00:00Z"],
    ["A", "2026-02-02T00:00:00Z"], ["A", "2026-02-03T00:00:00Z"],
    ["B", "2026-01-31T15:59:59Z"], ["B", "2026-01-31T16:00:00Z"],
    ["B", "2026-02-01T00:00:00Z"],
]
assert count_active(rows) == {"2026":1}
assert count_active([]) == {}
assert count_active(list(reversed(rows))) == {"2026":1}
