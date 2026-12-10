"""Exporta o OpenAPI do app, de onde o `npm run api` gera os tipos do frontend."""

import json
import sys
from pathlib import Path

from .server import create_app


def main() -> None:
    document = create_app(port=8765).openapi()
    text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
