import json
from pathlib import Path

NOTEBOOK = Path(__file__).resolve().parents[2] / 'notebooks' / 'everyday_colab.ipynb'


def sources():
    notebook = json.loads(NOTEBOOK.read_text())
    return [(cell['cell_type'], ''.join(cell['source'])) for cell in notebook['cells']]


def test_code_cells_are_valid_python():
    code = [src for kind, src in sources() if kind == 'code']
    assert code
    for index, src in enumerate(code):
        compile(src, f'{NOTEBOOK}#code-{index}', 'exec')


def test_notebook_keeps_its_safeguards():
    text = '\n'.join(src for _, src in sources())
    # The bundle is verified file by file and Ollama/judge identities must match the Mac.
    assert "hashlib.sha256(data).hexdigest() == index['files'][name]" in text
    assert "index['mac_ollama_version'] == OLLAMA_VERSION" in text
    assert "digests.get(JUDGE) == expected" in text
    # Ollama stays on loopback; no tunnel tooling.
    assert "OLLAMA_HOST='127.0.0.1:11434'" in text
    assert 'ngrok' not in text and 'cloudflared' not in text and '0.0.0.0' not in text
    # The pre-registered agreement gate runs before the full grading pass.
    assert text.index("assert agreement['passed_gate']") < text.index('for attempt in range(3):')
    assert 'AGREEMENT_GATE = 54' in text
    # Training uses CUDA with the Mac's output names, and partial runs are moved aside, not deleted.
    assert "'--device', 'cuda'" in text and "distilbert-success-sweep-{R}.json" in text
    assert 'shutil.move' in text and 'rmtree' not in text and 'unlink' not in text
    # Test-split labels go to their own file; the server this notebook started is stopped.
    assert "'--test-output', TEST_LABELS" in text
    assert 'server.terminate()' in text
