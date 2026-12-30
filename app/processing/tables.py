"""Turns table rows into sentences that make sense on their own."""


def table_to_lines(rows: list[list[str | None]]) -> list[str]:
    """Repeat the column name next to every value.

    [["Grade", "Hotel"], ["G7", "6400"]]  ->  ["Grade: G7 | Hotel: 6400"]

    Without this, a chunk from the middle of a table is only numbers.
    """
    clean_rows = [[" ".join((cell or "").split()) for cell in row] for row in rows]
    if len(clean_rows) < 2:
        return [" | ".join(row) for row in clean_rows]
    header, *body = clean_rows
    return [
        " | ".join(f"{name}: {value}" for name, value in zip(header, row) if value)
        for row in body
    ]
