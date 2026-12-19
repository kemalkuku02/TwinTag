import gzip
import hashlib
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

from experiment import classification, fit, optimal
from matching import CatBoostClassifier, vector
from sheets import check
from storage import root

url = "https://data.dws.informatik.uni-mannheim.de/largescaleproductcorpus/data/wdc-products/50pair.zip"
files = [
    "wdcproducts50cc50rnd" + suffix + ".json.gz"
    for suffix in ["000un_train_small", "000un_valid_small", "100un_gs"]
]


def pair(r):
    def side(k):
        return {f: r[f + "_" + k] or "" for f in ("title", "brand")}

    check(r["label"] in (0, 1), "label")
    return vector(side("left"), side("right"), 0), r["label"]


def prepare(path):
    if path == "download":
        path = "wdc.zip"
        with urllib.request.urlopen(url, timeout=90) as r:
            Path(path).write_bytes(r.read(30000000))
    check(
        hashlib.sha256(Path(path).read_bytes()).hexdigest()
        == "57fca0c66bd1d7a09298dfb5df4ed6428251487517e9cfbce209aad99388359d",
        "SHA256 отличается",
    )
    with zipfile.ZipFile(path) as z:
        for i, name in enumerate(files):
            with gzip.GzipFile(fileobj=z.open(name)) as f:
                x, y = zip(*(pair(json.loads(line)) for line in f))
                np.savez(root / f"wdc{i}", x=x, y=y)
                print(name, len(y))


def data(i):
    a = np.load(root / f"wdc{i}.npz")
    return a["x"], a["y"]


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare(sys.argv[2])
    if sys.argv[1] == "train":
        fit(*data(0)).save_model(str(root / "wdc.cbm"))
    if sys.argv[1] == "eval":
        model = CatBoostClassifier().load_model(str(root / "wdc.cbm"))
        x, y = data(1)
        t = optimal(y, model.predict_proba(x)[:, 1])
        x, y = data(2)
        result = dict(
            files=files,
            url=url,
            test=classification(y, model.predict_proba(x)[:, 1], t),
        )
        Path("docs/wdc.json").write_text(json.dumps(result, indent=2))
        print(result["test"]["f1"])
