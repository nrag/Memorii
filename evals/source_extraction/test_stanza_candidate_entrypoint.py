"""The active entry point must not silently select the retired model stack."""
import os
import subprocess
from pathlib import Path

import pytest

RUNNER = Path(__file__).with_name('run_extraction_evals.sh')


def test_e2e_candidate_mode_is_not_offered():
    result = subprocess.run(['sh', str(RUNNER), 'e2e', 'candidate'], capture_output=True, text=True, check=False)
    assert result.returncode == 2
    assert 'Usage:' in result.stderr


@pytest.mark.parametrize('level,mode', [
    ('class', 'candidate'), ('class', 'fallback'), ('class', 'live'), ('e2e', 'fallback'), ('e2e', 'live'),
])
def test_modes_require_explicit_assets(level: str, mode: str) -> None:
    env = {key: value for key, value in os.environ.items() if key not in {
        'MEMORII_STANZA_CANDIDATE_CONFIG', 'MEMORII_STANZA_ASSETS',
        'MEMORII_FASTTEXT_PYTHON', 'MEMORII_NUMPY1_PYTHON',
    }}
    result = subprocess.run(['sh', str(RUNNER), level, mode], env=env,
                            capture_output=True, text=True, check=False)
    assert result.returncode == 2
    assert 'MEMORII_STANZA_CANDIDATE_CONFIG' in result.stderr


def test_live_e2e_requires_private_key_and_explicit_model_identity(tmp_path):
    env = {'PATH': os.defpath, 'MEMORII_STANZA_CANDIDATE_CONFIG': str(tmp_path / 'config.json'),
           'MEMORII_STANZA_ASSETS': str(tmp_path), 'MEMORII_FASTTEXT_PYTHON': str(tmp_path),
           'MEMORII_NUMPY1_PYTHON': str(tmp_path)}
    result = subprocess.run(['sh', str(RUNNER), 'e2e', 'live'], env=env,
                            capture_output=True, text=True, check=False)
    assert result.returncode == 2 and 'OPENAI_API_KEY' in result.stderr
    env['OPENAI_API_KEY'] = 'controlled-test-only'
    result = subprocess.run(['sh', str(RUNNER), 'e2e', 'live'], env=env,
                            capture_output=True, text=True, check=False)
    assert result.returncode == 2 and 'MEMORII_EXTRACTION_MODEL_RELEASE_SHA256' in result.stderr


def test_class_runtime_forwards_limit_into_container_command(tmp_path):
    docker = tmp_path / 'docker'
    docker.write_text('#!/bin/sh\nif [ "$1" = run ]; then printf "%s\\n" "$@" > "$DOCKER_ARGS"; fi\n')
    docker.chmod(0o755)
    args_file = tmp_path / 'docker-args'
    env = {
        'PATH': f'{tmp_path}:{os.defpath}',
        'DOCKER_ARGS': str(args_file),
        'MEMORII_STANZA_CANDIDATE_CONFIG': str(tmp_path / 'config.json'),
        'MEMORII_STANZA_ASSETS': str(tmp_path),
        'MEMORII_FASTTEXT_PYTHON': str(tmp_path),
        'MEMORII_NUMPY1_PYTHON': str(tmp_path),
        'MEMORII_EXTRACTION_LIMIT': '1',
    }
    result = subprocess.run(['sh', str(RUNNER), 'class', 'fallback', str(tmp_path / 'out')],
                            env=env, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    args = args_file.read_text()
    assert 'MEMORII_EXTRACTION_LIMIT' in args
    class_command = args.split('run_stanza_candidate_evals.py', 1)[1]
    assert 'set -- "$@" --limit "$MEMORII_EXTRACTION_LIMIT"' in class_command
    assert '--output "/out/class-$MEMORII_CLASS_EVAL_MODE.json" "$@"' in class_command
