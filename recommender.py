"""空间内的内容推荐。使用 TF-IDF 与 Rocchio 相关反馈，不依赖网络服务。"""
import math
import re
import threading
from collections import Counter, defaultdict
from datetime import date


# 同一篇文章只贡献一次，明确反馈优先于打开、收藏等间接行为。
def signal(item, use_opens):
    if item.get("source_id") == "manual":
        return 0.0, ""
    preference = item.get("interest", 0)
    if preference < 0:
        return -1.25, "不感兴趣"
    if preference > 0:
        return 1.0, "喜欢"
    if item.get("starred"):
        return 0.85, "收藏"
    if item.get("saved"):
        return 0.65, "入库"
    if use_opens and item.get("opened"):
        return 0.18, "打开"
    return 0.0, ""


_STOP = set("""the and for are with using via how new this from that have about into
    一种 一个 如何 通过 使用 关于 最新 研究 内容 可以 进行 信息 以及 项目 本文 介绍
    这些 我们 相关 发展 方面 其中 基于 的是 不同 工作 来源 发布 参考""".split())
_WORDS = re.compile(r"[a-z][a-z0-9+#.-]*|[\u4e00-\u9fff]{2,}")
_LOCK = threading.Lock()
_CACHE = {}


def _features(item, normalize):
    # 中文使用相邻二字和三字，只有单字重叠不算相关。标题的权重高于摘要。
    terms = Counter()
    for field, strength in (("title", 3), ("summary", 1), ("zh", 1)):
        for word in _WORDS.findall(normalize((item.get(field) or "")[:400])):
            if word.isascii():
                term = word.strip(".-")
                if len(term) > 1 and term not in _STOP:
                    terms[term] += strength
                continue
            for length in (2, 3):
                for i in range(len(word) - length + 1):
                    term = word[i:i+length]
                    if term not in _STOP:
                        terms[term] += strength
    # 对长摘要限制词项数量，标题与高频主题优先。
    return dict(terms.most_common(128)) if len(terms) > 128 else terms


def _cached_vectors(items, normalize, space):
    # 翻译、标题和摘要有变动就重建。喜欢、收藏只更新兴趣向量。
    if not space:
        return _vectors(items, normalize)
    signature = tuple((d["id"], d.get("title"), d.get("summary"), d.get("zh"))
                      for d in items if d.get("source_id") != "manual")
    with _LOCK:
        cached = _CACHE.get(space)
        if cached and cached[0] == signature:
            return cached[1]
    vectors = _vectors(items, normalize)
    with _LOCK:
        _CACHE.pop(space, None)
        if sum(map(len, vectors.values())) <= 250000:
            if len(_CACHE) >= 2:
                _CACHE.pop(next(iter(_CACHE)))
            _CACHE[space] = (signature, vectors)
    return vectors


def _vectors(items, normalize):
    """仅为当前空间建模。只比较标题、摘要、中文摘要，排除笔记和批注。"""
    docs, freq = {}, Counter()
    for item in items:
        if item.get("source_id") == "manual":
            continue
        doc = _features(item, normalize)
        docs[item["id"]] = doc
        freq.update(doc.keys())
    n = len(docs)
    idf = {w: math.log((n + 1) / (df + 0.5)) + 0.45 for w, df in freq.items()}
    for key, doc in docs.items():
        weights = {w: (1 + math.log(tf)) * idf[w] for w, tf in doc.items()}
        length = math.sqrt(sum(v * v for v in weights.values())) or 1.0
        docs[key] = {w: weight / length for w, weight in weights.items()}
    return docs


def _age(item, today):
    for field in ("date", "first_seen", "fetched_at"):
        try:
            return max(0, (today - date.fromisoformat(item[field][:10])).days)
        except (KeyError, TypeError, ValueError):
            continue
    return 30


def rank(items, candidates, use_opens, normalize, today=None, space=None):
    """对已通过筛选、按日期排列的候选条目重排。相同分数保留原顺序。"""
    if not candidates:
        return candidates
    today = today or date.today()
    signals = {d["id"]: signal(d, use_opens) for d in items}
    active = any(weight for weight, _ in signals.values())
    if not active and not any(d["score"] for d in candidates):
        return candidates

    vectors = _cached_vectors(items, normalize, space) if active else {}
    profile, sources = Counter(), Counter()
    evidence = defaultdict(Counter)
    for item in items:
        key = item["id"]
        weight, kind = signals[key]
        if not weight:
            continue
        sources[item["source_id"]] += weight
        for term, value in vectors[key].items():
            profile[term] += weight * value
            if weight > 0:
                evidence[term][kind] += weight * value

    def score(d):
        key, source = d["id"], d["source_id"]
        weight, kind = signals[key]
        vec = vectors.get(key, {})
        # 去除自身贡献，避免一篇文章仅仅因为被收藏就反复置顶。
        related = 0.0
        reasons = Counter()
        for term, value in vec.items():
            own = weight * value
            related += value * (profile.get(term, 0) - own)
            for label, strength in evidence.get(term, {}).items():
                reasons[label] += value * (strength - (own if kind == label else 0))

        affinity = sources[source] - weight if source not in ("manual", "saved_web") else 0
        # 单篇反馈只作用于内容；多次一致的偏好才轻微影响整个来源。
        if abs(affinity) < 1.3:
            affinity = 0
        days = _age(d, today)
        fresh = math.exp(-days / 14)
        # 同类反馈逐渐饱和，避免高产站点压住其他来源。保留旧文被发现的机会。
        similarity = math.tanh(related * 2.5)
        topic = max(-2, min(2, d["score"]))
        value = 0.39 * fresh + (0.36 + 0.24 * fresh) * similarity
        value += 0.065 * math.tanh(affinity) + 0.16 * topic
        if use_opens and d.get("opened"):
            value -= 0.09
        if related >= 0.045 and reasons:
            label = max(reasons, key=reasons.get)
            d["why"] = {
                "喜欢": "与你喜欢的文章主题相近",
                "收藏": "与你收藏的文章主题相近",
                "入库": "与你存入资料库的内容相近",
                "打开": "与你打开过的文章主题相近",
            }[label]
        elif topic > 0 and d.get("source_id") != "manual":
            d["why"] = "命中关注词「" + "、".join(d["matched"][:2])[:32] + "」"
        elif affinity > 0 and related >= 0:
            d["why"] = "来自你偏好的信息源"
        return value

    return sorted(candidates, key=score, reverse=True)
