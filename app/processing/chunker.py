"""Splits a document into chunks, keeping sections and sentences whole."""
import re


def chunk_text(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    """
    1. Split the document at its headings.
    2. Split only the sections that are too long.
    3. Join small neighbouring sections while they still fit in one chunk.
    """
    pieces = []
    for heading, lines in _split_into_sections(text):
        pieces.extend(_split_section(heading, lines, max_chars, overlap_chars))

    chunks: list[str] = []
    for piece in pieces:
        if chunks and len(chunks[-1]) + 1 + len(piece) <= max_chars:
            chunks[-1] += "\n" + piece
        else:
            chunks.append(piece)
    return chunks


def _split_into_sections(text: str) -> list[tuple[str, list[str]]]:
    sections = [("", [])]
    for line in text.split("\n"):
        if line.startswith("## "):
            sections.append((line[3:], []))
        else:
            sections[-1][1].append(line)
    return [(heading, lines) for heading, lines in sections if heading or lines]


def _split_section(heading: str, lines: list[str], max_chars: int, overlap_chars: int) -> list[str]:
    whole = "\n".join(filter(None, [heading, *lines]))
    if len(whole) <= max_chars:
        return [whole]

    room = max(max_chars - len(heading) - 1, 100)
    units = [unit for line in lines for unit in _split_line(line, room)]

    pieces, current = [], []
    for unit in units:
        if current and len("\n".join([*current, unit])) > room:
            pieces.append(current)
            # Overlap: repeat the last unit so an idea cut in two is not lost.
            last = current[-1]
            fits = len(last) <= overlap_chars and len(last) + 1 + len(unit) <= room
            current = [last] if fits else []
        current.append(unit)
    pieces.append(current)
    # Every piece keeps its heading, so it still says what it is about.
    return ["\n".join(filter(None, [heading, *piece])) for piece in pieces]


def _split_line(line: str, room: int) -> list[str]:
    """A long paragraph becomes sentences. A huge sentence is cut by length."""
    if len(line) <= room:
        return [line]
    sentences = re.split(r"(?<=[.!?])\s+", line)
    return [s[i:i + room] for s in sentences for i in range(0, len(s), room)]
