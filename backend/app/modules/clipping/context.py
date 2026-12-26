"""Local multilingual passage similarity. No network or generative calls."""

import numpy as np

from app.modules.runtime.install import EMBED, TOKENIZER


def vectors(texts):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(TOKENIZER))
    tokenizer.enable_truncation(max_length=128)
    tokenizer.enable_padding(pad_id=1)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    session = ort.InferenceSession(str(EMBED), options, providers=["CPUExecutionProvider"])
    result = []
    for i in range(0, len(texts), 12):
        batch = tokenizer.encode_batch(texts[i : i + 12])
        ids = np.array([e.ids for e in batch], dtype=np.int64)
        mask = np.array([e.attention_mask for e in batch], dtype=np.int64)
        tokens = session.run(
            None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        )[0]
        encoded = (tokens * mask[:, :, None]).sum(axis=1)
        result.append(encoded / np.maximum(np.linalg.norm(encoded, axis=1, keepdims=True), 1e-9))
    return np.concatenate(result)


def rerank(candidates, prompt, focus=""):
    if not candidates:
        return
    if not EMBED.exists() or not TOKENIZER.exists():
        if prompt:
            raise ValueError("Run make models to install multilingual search.")
        return
    # Cap embedding work for long recordings using the local preselection scores.
    # For general discovery keep good examples across the whole recording.
    # Topic searches retain the larger budget for rare matches.
    cap = 480 if prompt else 240
    if len(candidates) > cap:
        terms = set(prompt.casefold().split())

        def priority(c):
            words = set((c["passage"] + " " + c.get("visual_terms", "")).casefold().split())
            return len(terms & words), c["score"]

        candidates.sort(key=priority, reverse=True)
        if not prompt:
            leaders = {}
            for c in candidates:
                leaders.setdefault(int(c["start"] // 90), c)
            candidates.sort(key=lambda c: leaders[int(c["start"] // 90)] is not c)
        for c in candidates[cap:]:
            c["score"] = 0
        del candidates[cap:]
    passages = [c["passage"] or c["visual_terms"] for c in candidates]
    target = prompt or focus
    embeddings = vectors(passages + ([target] if target else []))
    rows = embeddings[: len(passages)]
    topic = rows.mean(axis=0)
    topic /= max(np.linalg.norm(topic), 1e-9)
    relevance = rows @ topic
    if prompt:
        relevance = 0.2 * relevance + 0.8 * (rows @ embeddings[-1])
    elif focus:
        relevance = 0.8 * relevance + 0.2 * (rows @ embeddings[-1])
    for c, sim, vector in zip(candidates, relevance, rows, strict=True):
        if c.get("story") and len(c["passage"].split()) >= 12:
            c["_vector"] = vector
        if prompt and c["passage"]:
            # A visible subject can match a prompt even if nobody names it.
            terms = set(prompt.casefold().split())
            visible = set(c.get("visual_terms", "").casefold().replace(",", " ").split())
            sim = max(sim, 0.85 * len(terms & visible) / max(1, len(terms)))
        weight = 0.56 if prompt else 0.28
        c["score"] = int(round((1 - weight) * c["score"] + weight * 100 * max(0, min(1, sim))))
        c["reason"] += " Ranked against " + (
            "your topic."
            if prompt
            else "the conversation and your niche."
            if focus
            else "the wider conversation."
        )
