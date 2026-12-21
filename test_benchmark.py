import numpy as np
import pytest


def test_no_label_features_or_shared_records():
    from benchmark import gallery, lexical, validate

    a = dict(
        title_left="Phone Q1",
        title_right="Phone Q2",
        brand_left="A",
        brand_right="A",
        id_left=10,
        id_right=42,
        label=1,
        cluster_id_left=1,
        cluster_id_right=1,
    )
    assert lexical(a) == lexical(
        dict(a, label=0, id_left=7, cluster_id_right=5, is_hard_negative=True)
    )
    with pytest.raises(ValueError):
        validate([[a], [dict(a, id_left=6)]])
    products, offers = gallery([a])
    assert len(products) == len(offers) == 1 and offers[0]["truth"] == products[0]["id"]
    assert set(products[0]) == {"id", "title", "brand"}


def test_pooled_padding():
    from embeddings import pool

    values = np.array([[[3.0, 4.0], [90.0, 20.0]]])
    assert np.allclose(pool(values, np.array([[1, 0]])), [[0.6, 0.8]])


def test_errors_have_reconcilable_shap_scores():
    from benchmark import explain
    from experiment import fit

    x = np.arange(80).reshape(40, 2)
    y = [0] * 20 + [1] * 20
    model = fit(x, y)
    result = explain(model, x, ["a", "b"], y, 0.0)
    assert result["examples"][0]["type"] == "FP"
    assert result["maxResidual"] < 1e-6
    assert set(result["importance"]) == {"a", "b"}
