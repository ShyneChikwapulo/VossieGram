import json
from pathlib import Path

FIXTURES = Path(__file__).parent / 'fixtures'


def load_fixture(name):
    return json.loads((FIXTURES / f'{name}.json').read_text())
