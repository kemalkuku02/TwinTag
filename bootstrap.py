from storage import init, root

if __name__ == "__main__":
    init()
    from matching import load, report

    if not (root / "base.json").exists() or not (root / "base.cbm").exists():
        from experiment import train

        train()
    # Upgrade reports in place without replacing any previously trained weights.
    import json

    from experiment import evaluate, generate, metrics, pairs
    from sheets import digest
    from storage import read

    for version in set(
        read("mine", metadata_only=True)[0]["models"]
        + read("demo", metadata_only=True)[0]["models"]
    ):
        cfg = report(version)
        model = load(version)
        if "controlHash" not in cfg:
            data = generate(4000, 35)
            control, *_ = evaluate(pairs(data), model)
            cfg.update(
                controlHash=digest(data),
                controlPredictions=control,
                control=metrics(control, cfg["threshold"], cfg["gap"]),
            )
            target = root / (version + ".json")
            temp = target.with_suffix(".upgrade")
            temp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf8")
            temp.replace(target)
