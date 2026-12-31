from pathlib import Path

from gate.common import save
from gate.contracts import SCHEMAS, schema


if __name__ == "__main__":
    for name in SCHEMAS:
        save(Path("schemas") / (name + ".schema.json"), schema(name))
