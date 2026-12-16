"""Count report words the way the limit counts them: prose, headings, captions and table text;
not HTML comments, [[placeholders]], the reference list, or markdown symbols.

  python -m scripts.wordcount docs/report/draft.md
"""
import re
import sys


def count(text: str) -> tuple[int, int]:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    body = text.split("\n## References")[0]
    placeholders = len(re.findall(r"\[\[.*?\]\]", body, flags=re.S))
    body = re.sub(r"\[\[.*?\]\]", "", body, flags=re.S)
    body = re.sub(r"[#*|`>_]", " ", body)
    body = re.sub(r"^\s*-{3,}.*$", "", body, flags=re.M)
    return len(re.findall(r"[A-Za-z0-9][\w'’.,/%:–-]*", body)), placeholders


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        print(__doc__)
        sys.exit(0 if len(sys.argv) == 2 else 1)
    words, ph = count(open(sys.argv[1]).read())
    print(f"{words} words (limit 3000, references excluded); {ph} placeholders left")
