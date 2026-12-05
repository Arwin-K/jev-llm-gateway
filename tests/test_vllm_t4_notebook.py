import json
import sys
import types
import zipfile
from pathlib import Path

NOTEBOOK = Path(__file__).resolve().parents[1] / 'notebooks' / 'vllm_t4_benchmark.ipynb'


def code_cells():
    notebook = json.loads(NOTEBOOK.read_text())
    return [''.join(c['source']) for c in notebook['cells'] if c['cell_type'] == 'code']


def test_code_cells_are_valid_python():
    for index, src in enumerate(code_cells()):
        compile(src, f'{NOTEBOOK}#code-{index}', 'exec')


def test_notebook_measures_rather_than_assumes_and_stays_local():
    text = '\n'.join(code_cells())
    assert "VLLM_VERSION = '0.33.0'" in text
    assert "'--host', '127.0.0.1'" in text and '0.0.0.0' not in text and 'ngrok' not in text
    assert "'--dtype', 'half'" in text                      # T4 has no bfloat16
    assert "'vllm', 'bench', 'serve'" in text and "'--ignore-eos'" in text
    assert "'--revision', revision" in text                  # the served model revision is pinned
    assert 'finally:' in text and 'server.terminate()' in text
    assert "'--save-result'" in text                         # raw vLLM results are kept


def test_summary_quotes_vllm_fields_and_packages_raw_results(tmp_path, monkeypatch):
    out = tmp_path / 'vllm-benchmark'
    out.mkdir()
    (out / 'server-qwen2.5-1.5b-instruct.log').write_text('log')
    downloads = []
    colab = types.ModuleType('google.colab')
    colab.files = types.SimpleNamespace(download=downloads.append)
    monkeypatch.setitem(sys.modules, 'google', types.ModuleType('google'))
    monkeypatch.setitem(sys.modules, 'google.colab', colab)
    monkeypatch.chdir(tmp_path)
    throughput = {'completed': 200, 'duration': 40.0, 'request_throughput': 5.0, 'output_throughput': 640.0,
                  'total_token_throughput': 1920.0, 'median_ttft_ms': 120.0, 'median_tpot_ms': 22.0,
                  'unrelated': 'dropped'}
    single = {'completed': 20, 'output_throughput': 48.0, 'median_ttft_ms': 40.0, 'median_tpot_ms': 20.0}
    namespace = {
        'OUT': out, 'gpu': {'name': 'Tesla T4'}, 'versions': {'vllm': '0.33.0'}, 'started_utc': 'x',
        'INPUT_LEN': 256, 'OUTPUT_LEN': 128, 'THROUGHPUT': {'num_prompts': 200, 'max_concurrency': 16},
        'SINGLE': {'num_prompts': 20, 'max_concurrency': 1},
        'runs': [{'model': 'Qwen/Qwen2.5-1.5B-Instruct', 'revision': 'abc', 'status': 'ok', 'startup_s': 90.0,
                  'throughput': throughput, 'single': single},
                 {'model': 'Qwen/Qwen2.5-7B-Instruct-AWQ', 'status': 'failed', 'error': 'RuntimeError: oom'}],
    }
    summary_cell = code_cells()[-1].replace("pathlib.Path(f'/content/", "pathlib.Path(f'")
    exec('import json, pathlib, platform, time, zipfile\n' + summary_cell, namespace)
    summary = json.loads((out / 'summary.json').read_text())
    ok, failed = summary['models']
    assert ok['throughput']['output_throughput'] == 640.0 and 'unrelated' not in ok['throughput']
    assert ok['single_request']['tokens_per_second_one_user'] == 50.0      # 1000 / 20 ms
    assert failed == {'model': 'Qwen/Qwen2.5-7B-Instruct-AWQ', 'status': 'failed', 'error': 'RuntimeError: oom'}
    archive = Path(downloads[0])
    with zipfile.ZipFile(tmp_path / archive.name) as z:
        names = z.namelist()
    assert any(n.endswith('/summary.json') for n in names) and any(n.endswith('.log') for n in names)
