"""Queued Gradio transport for ZeroGPU; reuse all semantic response validation."""
from concurrent.futures import TimeoutError
import re
import time
from urllib.parse import urlsplit
from config import get_settings
from graphcodebert.remote import RemoteSemanticEngine


class GradioSemanticEngine(RemoteSemanticEngine):
    # Each Gradio call reserves a ZeroGPU queue slot.  The Space validates this
    # limit and the model then uses its own smaller BATCH_SIZE internally.
    preferred_embedding_request_size = 64

    def __init__(self):
        self._gradio_client = None
        super().__init__()

    def close(self):
        client = getattr(self, '_gradio_client', None)
        self._gradio_client = None
        if client is not None:
            try:
                client.close()
            except Exception:
                pass

    def __del__(self):
        self.close()

    def _resolve_source(self):
        parsed = urlsplit(self.url)
        if parsed.scheme == 'https' and parsed.port in (None, 443):
            if parsed.hostname.endswith('.hf.space') and parsed.path in ('', '/'):
                return self.url
            if parsed.hostname == 'huggingface.co':
                match = re.fullmatch(
                    r'/spaces/([A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*)/?',
                    parsed.path,
                )
                if match:
                    # The SDK resolves the actual host with the HF token, which
                    # also works for private Spaces and avoids guessed hostnames.
                    return match.group(1)
        raise ValueError('For Gradio, set SEMANTIC_API_URL to '
                         'https://huggingface.co/spaces/OWNER/NAME or the Space https://...hf.space URL')

    def _request(self, method, path, payload=None):
        settings = get_settings()
        source = self._resolve_source()
        try:
            from gradio_client import Client
        except ImportError:
            raise RuntimeError('Install gradio-client==2.3.0 on the backend for ZeroGPU') from None
        timed_out = False
        # Reuse the Gradio Client across calls inside an analysis job so we do
        # not pay multiple cold Space config/handshake round-trips per job.
        # On error/timeout, close and rebuild the client once before failing.
        for attempt in range(2):
            job = None
            try:
                if self._gradio_client is None:
                    self._gradio_client = Client(
                        source, token=settings.HF_TOKEN or False,
                        headers={'X-Semantic-Api-Key': settings.SEMANTIC_API_KEY},
                        verbose=False, download_files=False,
                        analytics_enabled=False, httpx_kwargs={'timeout': self.timeout},
                    )
                job = self._gradio_client.submit(*([] if payload is None else [payload]), api_name=path)
                data = job.result(timeout=self.timeout)
                if not isinstance(data, dict) or data.get('protocol') != 1:
                    raise ValueError('Invalid model response')
                return data
            except TimeoutError:
                timed_out = True
                if job is not None:
                    job.cancel()
                self.close()
            except Exception:
                timed_out = False
                self.close()
            if attempt == 0:
                time.sleep(1.5)
        if timed_out:
            raise RuntimeError('ZeroGPU queue/inference timed out. Retry when the Space is ready; Type-4 was not completed.') from None
        raise RuntimeError('ZeroGPU request failed. Check Space status/logs, HF_TOKEN, the shared model key, '
                           'and your daily GPU quota. Type-4 was not completed.') from None
