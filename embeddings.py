"""Optional local multilingual MiniLM benchmark. Only public model files are downloaded."""

import hashlib
import urllib.request
from pathlib import Path

import numpy as np

REV = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
URL = (
    "https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/"
    + REV
    + "/"
)
FILES = {
    "tokenizer.json": "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8",
    "onnx/model_quint8_avx2.onnx": "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f",
}


def pool(hidden, mask):
    total = (hidden * mask[..., None]).sum(axis=1)
    return total / np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-12)


def encode(texts, folder, download=False):
    import onnxruntime as rt
    from tokenizers import Tokenizer

    folder.mkdir(exist_ok=True, parents=True)
    for name, digest in FILES.items():
        dest = folder / Path(name).name
        if not dest.exists() and download:
            with urllib.request.urlopen(URL + name, timeout=120) as stream:
                raw = stream.read(120_000_000)
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError(name)
            dest.write_bytes(raw)
        if hashlib.sha256(dest.read_bytes()).hexdigest() != digest:
            raise ValueError(name)
    tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json")).compile()
    options = rt.SessionOptions()
    options.intra_op_num_threads = 4
    session = rt.InferenceSession(
        str(folder / "model_quint8_avx2.onnx"),
        options,
        providers=["CPUExecutionProvider"],
    )
    batches = []
    for i in range(0, len(texts), 32):
        rows = [list(item.ids) for item in tokenizer.encode_batch(texts[i : i + 32])]
        size = min(128, max(map(len, rows)))
        ids = np.full((len(rows), size), tokenizer.token_to_id("<pad>"), dtype=np.int64)
        mask = np.zeros_like(ids)
        for j, row in enumerate(rows):
            tokens = row[: size - 1] + [row[-1]]
            ids[j, : len(tokens)] = tokens
            mask[j, : len(tokens)] = 1
        hidden = session.run(
            None,
            {
                "input_ids": ids,
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(ids),
            },
        )[0]
        batches.append(pool(hidden, mask))
    return np.vstack(batches)
