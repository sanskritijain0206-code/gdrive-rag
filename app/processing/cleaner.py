"""Makes extracted text tidy and consistent."""
import re
import unicodedata


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)         # "ﬁ" -> "fi"
    text = text.replace("\r\n", "\n").replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)                # many spaces -> one
    text = re.sub(r"(?m)^ ?Page \d+( of \d+)? ?$", "", text)
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)
