"""OneRec HTTP generation with exact RAG prompt tokens and vLLM-owned KV allocation."""
from __future__ import annotations
import json
import os
import threading
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse
from urllib.request import ProxyHandler, Request, build_opener

from .generation import GenerationLimits, PromptBuilder, checkpoint_manifest


class GenerationServiceError(RuntimeError):
    pass


SHARED_BACKENDS = {"kunlun", "ppu"}


def _verify_ppu(card, dev_root=Path("/dev")):
    import runtime

    nodes = [p for p in dev_root.glob("alixpu_ppu[0-9]*")
             if p.name.removeprefix("alixpu_ppu").isdigit() and p.is_char_device()]
    if (nodes != [dev_root / f"alixpu_ppu{card}"] or
            os.environ.get("CUDA_VISIBLE_DEVICES") != str(card) or
            runtime.current_name() != "ppu" or runtime.device_count() != 1):
        raise ValueError("OneRec requires exactly the configured PPU card in the RAG container")


def call_json(url, body=None, timeout=300):
    request = Request(url, data=json.dumps(body).encode() if body is not None else None,
                      headers={'Content-Type': 'application/json'})
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=timeout) as response:
            raw = response.read()
            return json.loads(raw) if raw else {}
    except Exception as error:
        raise GenerationServiceError('OneRec vLLM request failed') from error


def verify_engine(model_path, url, physical_die, *, proc_root=Path('/proc'), backend='ascend'):
    """Only attach to the verified local service whose device we monitor."""
    parsed = urlparse(url)
    if parsed.hostname not in ('localhost', '127.0.0.1') or parsed.scheme != 'http':
        raise ValueError('Generation requires a local HTTP vLLM service')
    if backend == "ppu":
        _verify_ppu(physical_die)
    elif backend == "kunlun":
        import runtime
        nodes = [node for node in Path("/dev").glob("xpu[0-9]*")
                 if node.name[3:].isdigit() and node.is_char_device()]
        expected_pci = os.environ.get('RAG_P800_PCI_ADDRESS')
        if (len(nodes) != 1 or not expected_pci or
                (Path('/sys/class/kunlun') / nodes[0].name / 'device').resolve().name != expected_pci or
                runtime.current_name() != "kunlun" or runtime.device_count() != 1):
            raise ValueError("OneRec requires exactly the configured P800 card in the RAG container")
    matches = []
    for path in proc_root.glob('[0-9]*/cmdline'):
        try:
            argv = path.read_bytes().decode().rstrip('\0').split('\0')
            if 'vllm.entrypoints.openai.api_server' not in argv:
                continue
            def flag(name):
                return argv[argv.index(name)+1] if name in argv else None
            if flag('--port') != str(parsed.port or 80):
                continue
            env = dict(v.split('=', 1) for v in (path.parent/'environ').read_bytes().decode().rstrip('\0').split('\0'))
            if backend in SHARED_BACKENDS:
                device_matches = (env.get("DC_BACKEND") == backend and
                                  (backend != "ppu" or env.get("CUDA_VISIBLE_DEVICES") == str(physical_die)) and
                                  (path.parent/"ns/mnt").samefile(proc_root/"self/ns/mnt"))
            else:
                device_matches = (env.get("ASCEND_RT_VISIBLE_DEVICES") == str(physical_die) and
                                  env.get("RAG_ASCEND_PINNED_DIE") == str(physical_die))
            if (Path(flag('--model')).resolve() != Path(model_path).resolve()
                    or flag('--dtype') != 'bfloat16' or flag('--served-model-name') != 'onerec-8b'
                    or not device_matches):
                raise ValueError('OneRec service model/dtype/device differs from monitored configuration')
            matches.append({'pid': int(path.parent.name), 'max_model_len': int(flag('--max-model-len')),
                            'max_num_seqs': int(flag('--max-num-seqs')), 'physical_die': physical_die,
                            'memory_fraction': float(flag('--gpu-memory-utilization') or .55),
                            'sleep_mode': '--enable-sleep-mode' in argv})
        except (FileNotFoundError, ProcessLookupError):
            continue
    if len(matches) != 1:
        raise ValueError('Expected one verified OneRec vLLM process')
    return matches[0]


class VLLMOneRecGenerator:
    backend = 'vllm'

    def __init__(self, model_path, *, url='http://127.0.0.1:8090', physical_die=6, limits=None):
        if physical_die not in range(16):
            raise ValueError('Physical die must be in 0..15')
        backend = os.getenv('DC_BACKEND', 'ascend')
        if backend not in SHARED_BACKENDS and str(physical_die) == os.getenv('RAG_ASCEND_PINNED_DIE'):
            raise ValueError('Remote generation must use its dedicated die, separate from reranking')
        self.model_path = Path(model_path)
        self.url, self.physical_die = url.rstrip('/'), physical_die
        self.device = 'remote-vllm'
        self.limits = limits or GenerationLimits()
        engine = verify_engine(self.model_path, self.url, physical_die, backend=backend)
        if engine['max_model_len'] < self.limits.max_input_tokens + self.limits.max_new_tokens:
            raise ValueError('Generation token limits exceed vLLM context length')
        self.shared_device = backend in SHARED_BACKENDS
        self.sleep_enabled = engine['sleep_mode']
        self._power_lock = threading.Lock()
        self._active_generations = 0
        self._sleeping = bool(call_json(self.url+'/is_sleeping', timeout=5).get('is_sleeping')) if self.sleep_enabled else False
        self.lifecycle_error = None
        self.manifest = checkpoint_manifest(self.model_path)
        models = call_json(self.url+'/v1/models', timeout=5)
        if 'onerec-8b' not in {model['id'] for model in models['data']}:
            raise ValueError('OneRec vLLM model unavailable')
        from transformers import AutoTokenizer
        self.tokenizer = AutoTokenizer.from_pretrained(str(self.model_path), local_files_only=True)
        self.builder = PromptBuilder(self.tokenizer, self.limits)
        self._tokenizer_lock = threading.Lock()
        # Compatibility metadata only: there is deliberately no estimate() here.
        self.memory_estimator = SimpleNamespace(fingerprint=self.manifest['config_sha256'])
        self.execution_profile = {'backend': 'vllm', 'model_path': str(self.model_path),
            'url': self.url, 'model_name': 'onerec-8b', 'dtype': 'bfloat16',
            'physical_die': physical_die, 'engine': engine,
            'max_input_tokens': self.limits.max_input_tokens, 'max_new_tokens': self.limits.max_new_tokens,
            'generation_reserved_mib': 0, 'allocation_policy': 'vllm_managed_kv_pool'}

    def configure_memory_guard(self, owner, safety_mib):
        # Per-device admission runs in the API event loop, not the HTTP worker.
        self.safety_mib = safety_mib

    @property
    def memory_lifecycle(self):
        # Observational only: never block the API event loop on a device transition.
        return {'sleep_enabled': self.sleep_enabled, 'sleeping': self._sleeping,
                'active_generations': self._active_generations, 'error': self.lifecycle_error}

    def validate_request(self, query, max_new_tokens):
        if not 1 <= max_new_tokens <= self.limits.max_new_tokens:
            raise ValueError('max_new_tokens exceeds configured generation limit')
        with self._tokenizer_lock:
            self.builder.validate_query(query)

    def reclaim_unused_memory(self):
        """Release vLLM weights/KV only when no generation call owns the engine."""
        if not self.sleep_enabled:
            return False
        with self._power_lock:
            if self._active_generations or self._sleeping:
                return False
            try:
                call_json(self.url+'/sleep?level=1&mode=wait', {}, timeout=180)
            except Exception as error:
                self.lifecycle_error = repr(error)
                raise
            self._sleeping = True
            return True

    def _complete(self, body):
        if not getattr(self, 'sleep_enabled', False):
            return call_json(self.url+'/v1/completions', body)
        with self._power_lock:
            if getattr(self, 'lifecycle_error', None):
                raise GenerationServiceError(self.lifecycle_error)
            if self._sleeping:
                call_json(self.url+'/wake_up', {}, timeout=180)
                self._sleeping = False
            self._active_generations += 1
        try:
            return call_json(self.url+'/v1/completions', body)
        finally:
            with self._power_lock:
                self._active_generations -= 1

    def generate(self, query, hits, max_new_tokens=256):
        self.validate_request(query, max_new_tokens)
        with self._tokenizer_lock:
            prompt = self.builder.build(query, hits)
        count = len(prompt['input_ids'])
        # Exact locally assembled chat tokens: no second template or truncation.
        result = self._complete({'model': 'onerec-8b',
            'prompt': prompt['input_ids'], 'max_tokens': max_new_tokens, 'temperature': 0,
            'stream': False})
        choice, usage = result['choices'][0], result['usage']
        answer = choice['text'].strip()
        if not answer or usage['prompt_tokens'] != count or not 1 <= usage['completion_tokens'] <= max_new_tokens:
            raise GenerationServiceError('Invalid OneRec generation response or token accounting')
        if choice['finish_reason'] not in ('stop', 'length'):
            raise GenerationServiceError('Unexpected OneRec finish reason')
        return {'answer': answer, 'sources': prompt['sources'], 'context_truncated': prompt['context_truncated'],
            'usage': {'input_tokens': count, 'output_tokens': usage['completion_tokens'], 'max_new_tokens': max_new_tokens},
            'finish_reason': 'eos' if choice['finish_reason'] == 'stop' else 'length',
            'generation_model': str(self.model_path), 'generation_backend': 'vllm',
            'execution_memory_estimate': {'reserved_mib': 0, 'input_tokens': count,
                'max_new_tokens': max_new_tokens, 'policy': 'vllm_managed_kv_pool'}}
