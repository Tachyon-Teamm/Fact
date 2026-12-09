"""Bedrock Titan Text Embeddings V2 (512-d, normalized). Needs AWS creds; never called by tests."""
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np

MODEL_ID = "amazon.titan-embed-text-v2:0"
DIM = 512
_client = None
_lock = threading.Lock()


def _bedrock():
    global _client
    with _lock:
        if _client is None:
            import boto3
            from botocore.config import Config
            cfg = Config(retries={"max_attempts": 5, "mode": "adaptive"}, connect_timeout=5, read_timeout=20)
            _client = boto3.client("bedrock-runtime", region_name=os.environ.get("AWS_REGION", "us-east-1"),
                                   config=cfg)
        return _client


def _one(text: str) -> list[float]:
    body = json.dumps({"inputText": text, "dimensions": DIM, "normalize": True})
    resp = _bedrock().invoke_model(modelId=MODEL_ID, body=body,
                                   contentType="application/json", accept="application/json")
    return json.loads(resp["body"].read())["embedding"]


def embed(texts: list[str]) -> np.ndarray:
    """float32 array [len(texts), 512], row order = input order."""
    if not texts:
        return np.zeros((0, DIM), dtype=np.float32)
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(_one, texts))
    return np.asarray(rows, dtype=np.float32)
