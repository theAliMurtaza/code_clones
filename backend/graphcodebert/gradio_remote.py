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

    def _request(self, method, path, payload=None):
        settings = get_settings()
        parsed = urlsplit(self.url)
        source = None
        if parsed.scheme == 'https' and parsed.port in (None, 443):
            if parsed.hostname.endswith('.hf.space') and parsed.path in ('', '/'):
                source = self.url
            elif parsed.hostname == 'huggingface.co':
                match = re.fullmatch(
                    r'/spaces/([A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*)/?',
                    parsed.path,
                )
                if match:
                    # The SDK resolves the actual host with the HF token, which
                    # also works for private Spaces and avoids guessed hostnames.
                    source = match.group(1)
        if source is None:
            raise ValueError('For Gradio, set SEMANTIC_API_URL to '
                             'https://huggingface.co/spaces/OWNER/NAME or the Space https://...hf.space URL')
        try:
            from gradio_client import Client
        except ImportError:
            raise RuntimeError('Install gradio-client==2.3.0 on the backend for ZeroGPU') from None
        timed_out = False
        # A cold ZeroGPU worker can drop a queued request while becoming ready.
        # Retry it once; quota/authentication errors remain explicit after retry.
        for attempt in range(2):
            client, job = None, None
            try:
                # Keep the HF Authorization header separate from the model key.
                # No code, credentials, or remote exception body is printed to logs.
                client = Client(source, token=settings.HF_TOKEN or False,
                                headers={'X-Semantic-Api-Key': settings.SEMANTIC_API_KEY},
                                # Keep SDK worker defaults: one request also needs SSE
                                # readers and cancellation workers. The Space limits
                                # actual model concurrency to one.
                                verbose=False, download_files=False,
                                analytics_enabled=False, httpx_kwargs={'timeout': self.timeout})
                job = client.submit(*([] if payload is None else [payload]), api_name=path)
                data = job.result(timeout=self.timeout)
                if not isinstance(data, dict) or data.get('protocol') != 1:
                    raise ValueError('Invalid model response')
                return data
            except TimeoutError:
                timed_out = True
                if job is not None:
                    job.cancel()
            except Exception:
                timed_out = False
            finally:
                if client is not None:
                    client.close()
            if attempt == 0:
                time.sleep(2)
        if timed_out:
            raise RuntimeError('ZeroGPU queue/inference timed out. Retry when the Space is ready; Type-4 was not completed.') from None
        raise RuntimeError('ZeroGPU request failed. Check Space status/logs, HF_TOKEN, the shared model key, '
                           'and your daily GPU quota. Type-4 was not completed.') from None
