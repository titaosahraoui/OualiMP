"""Print the API's OpenAPI schema as JSON (input for packages/contracts)."""

import json
import sys

from oualimp.main import create_app


def main() -> None:
    sys.stdout.reconfigure(newline="\n", encoding="utf-8")  # stable output on Windows too
    json.dump(create_app().openapi(), sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
