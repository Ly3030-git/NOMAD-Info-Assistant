"""从当前空间的公开文章中提取兴趣与机会。只把原文中明确的截止日用于倒数。"""
import re
from collections import Counter, defaultdict
from datetime import date, timedelta

import recommender


# 兴趣标签用于显示反馈模型中的主题，不反推学校、专业或其他身份。
_TOPICS = {
    "机器人": r"机器人|机械臂|具身智能|\brobot(?:s|ics|ic)?\b",
    "计算机视觉": r"计算机视觉|机器视觉|视觉导航|图像识别|目标检测|\bcomputer vision\b",
    "人工智能": r"人工智能|机器学习|深度学习|神经网络|\b(?:ai|ml|deep learning|machine learning|artificial intelligence)\b",
    "大语言模型": r"大语言模型|大模型|语言模型|智能体|\b(?:llms?|large language models?|agents?)\b",
    "自然语言处理": r"自然语言处理|文本分析|\bnlp\b",
    "开源": r"开源|\bopen[ -]source\b",
    "知识管理": r"知识管理|个人知识库|知识图谱|文档检索|笔记软件",
    "嵌入式": r"嵌入式|单片机|微控制器|\b(?:stm32|esp32|embedded systems?)\b",
    "传感器": r"传感器|触觉反馈|\bsensors?\b",
    "自动化": r"自动化|控制工程|自动控制|\bautomation\b",
    "电子设计": r"电路设计|电子设计|集成电路|半导体|\b(?:pcb|fpga)\b",
    "机械设计": r"机械设计|机械工程|机械结构|增材制造|3d\s*打印",
    "数据科学": r"数据科学|数据分析|数据挖掘|大数据|\bdata science\b",
    "软件开发": r"软件开发|软件工程|前端开发|后端开发|\bsoftware engineering\b",
    "数据库": r"数据库|\b(?:sql|databases?)\b",
    "数学建模": r"数学建模|数模竞赛|\bmathematical modell?ing\b",
    "材料科学": r"新材料|材料科学|高分子|复合材料",
    "环境科学": r"环境科学|生态保护|气候变化|冰川|环境工程",
    "新能源": r"新能源|储能|太阳能|光伏|清洁能源",
    "设计": r"工业设计|产品设计|交互设计|视觉传达|平面设计",
    "创业": r"创新创业|初创企业|创业项目|创业大赛",
    "摄影": r"摄影|影像创作|\bphotography\b",
    "经济学": r"经济学|宏观经济|计量经济|\beconomics\b",
}
_TOPICS = {key: re.compile(rx, re.I) for key, rx in _TOPICS.items()}
_TECH = re.compile(r"(?<![a-z0-9])(?:python|rust|java|javascript|typescript|pytorch|ros2?|opencv|linux|blender|unity|arduino|matlab)(?![a-z0-9])", re.I)
_SPLIT = re.compile(r"[,，;；、|\n]+")


def terms(value):
    if not isinstance(value, (tuple, list)):
        value = _SPLIT.split(str(value or ""))
    return list(dict.fromkeys(str(t).strip() for t in value if str(t).strip()))


def _topics(text):
    return {name for name, rx in _TOPICS.items() if rx.search(text)} | {
        name.lower() for name in _TECH.findall(text)
    }


def _matches(term, text, labels):
    if term in labels:
        return True
    if term.isascii():
        return bool(re.search(r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?![a-z0-9])", text.lower()))
    return term.casefold() in text.casefold()


def profile(items, persona):
    care = terms(persona.get("care"))
    goals = terms(persona.get("goals"))
    ignored = terms(persona.get("ignore"))
    smart = persona.get("smart", True)
    points, examples = Counter(), defaultdict(list)
    if smart:
        for d in items:
            weight, _ = recommender.signal(d, persona.get("learn_opens", False))
            if not weight:
                continue
            text = " ".join((d.get(k) or "")[:400] for k in ("title", "summary", "zh"))
            for topic in sorted(_topics(text)):
                points[topic] += weight
                if weight > 0:
                    examples[topic].append((weight, d["title"]))
    inferred = []
    for topic, value in points.most_common():
        if value < 0.35 or any(kw.casefold() == topic.casefold() for kw in ignored):
            continue
        evidence = sorted(examples[topic], key=lambda pair: -pair[0])
        inferred.append({"topic": topic, "count": len(evidence), "example": evidence[0][1][:100]})
        if len(inferred) == 8:
            break
    return {"care": care, "goals": goals, "major": persona.get("major", ""),
            "inferred": inferred, "smart": smart}


# 机会类型与行动词必须同时出现。避免把获奖报道、论文和经验帖当作报名通知。
_TYPES = [
    ("实习", r"实习(?:生|岗|机会|招聘|招募|项目|计划)?|校园招聘|校招|暑期招聘|\bintern(?:s|ship|ships)?\b"),
    ("竞赛", r"竞赛|挑战赛|大赛|比赛|黑客松|创新赛|\b(?:hackathons?|contests?|competitions?)\b"),
    ("科研", r"科研(?:项目|立项|助理|训练|实习|计划|课题)|研究助理|大学生创新|大创项目|实验室|课题组|研究项目|项目申报|研究计划|\bresearch (?:projects?|assistants?|opportunit(?:y|ies)|fellowships?)\b"),
    ("奖助", r"奖学金|助学金|奖助金|资助项目|助学计划|\b(?:scholarships?|fellowships?|grants?)\b"),
]
_TYPES = [(name, re.compile(pattern, re.I)) for name, pattern in _TYPES]
_ACTION = re.compile(r"报名|参赛|申请|申报|征集|招收|招募|招聘|招新|招录|开放投递|投递简历|截止|遴选|选拔|征募|启动|接受投稿|参评|"
                     r"\b(?:apply|applications? (?:are )?(?:open|due|invited)|call for|register|registration|hiring|recruiting|deadline|join us)\b", re.I)
_REPORT = re.compile(r"获奖(?:名单|公示|结果)|结果(?:公布|公示)|入选名单|录取名单|拟录取|公布.*名单|圆满|落幕|顺利举办|成功举办|"
                     r"报名(?:情况|人数)统计|已有\s*\d+\s*(?:人|支队伍|名学生)报名|颁奖|答辩结果|总结会|回顾|经验分享|申请(?:经验|攻略)|实习(?:心得|日记|总结)|赛后|喜报|风采展示|"
                     r"(?:比赛|竞赛|大赛|挑战赛).{0,12}(?:获奖|荣获|夺冠)|"
                     r"\b(?:winners?|recap|results? announced)\b", re.I)
_CLOSED = re.compile(r"(?:报名|申报|投递|申请)(?:现)?已(?:经)?(?:截止|结束|关闭)|停止报名|applications? (?:are )?closed", re.I)

# 苹果、安卓、桌面浏览器共用服务端的自然日。只读与截止词紧邻的日期，避开发布日期和比赛日期。
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_EN_MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
_DATE = re.compile(
    r"(?<!\d)(?:20\d{2}\s*[年./-]\s*)?\d{1,2}\s*[月./-]\s*\d{1,2}(?:日|号)?(?!\d)|"
    + _EN_MONTH + r"\s+\d{1,2}(?:st|nd|rd|th)?,?\s+20\d{2}\b|\b\d{1,2}\s+" + _EN_MONTH + r"\s+20\d{2}\b", re.I)
_BEFORE = re.compile(r"(?:截止(?:时间|日期|日|至|到)?|最后期限|(?:报名|投递|申请|申报|提交)(?:时间)?(?:截至|至)|"
                     r"\b(?:deadline|apply by|applications? due|closes?|register by|submit by))"
                     r"(?:\s*(?:是|为|于|至|到|on|is|[:：]))*\s*$", re.I)
_AFTER = re.compile(r"^\s*(?:[（(][^()（）]{1,10}[）)]\s*)?(?:\d{1,2}[:：时]\d{0,2}分?\s*)?"
                    r"(?:前(?:完成|提交|报名|申报|申请|投递|截止)|(?:报名|申请|投递|申报)?截止|为(?:报名|申请)?截止)")
_WINDOW = re.compile(r"(?:报名|申报|申请|投递)(?:时间|日期|期间|窗口)?\s*[:：为]?\s*$")
_IGNORED_DEADLINE = re.compile(r"(?:公示|缴费|付款|退款|异议|投票|评审)(?:时间|日期)?\s*截[止至]")
_RANGE = re.compile(r"\s*(?:至|到|—+|~|～|-)\s*")


def _parse_day(raw):
    numbers = [int(x) for x in re.findall(r"\d+", raw)]
    try:
        if len(numbers) == 3:
            return date(*numbers)
        month = re.search(r"[a-zA-Z]{3,}", raw)
        if month and len(numbers) == 2:
            return date(numbers[1], _MONTHS.index(month[0][:3].lower()) + 1, numbers[0])
    except ValueError:
        pass
    return None


def deadline(text):
    """返回可核对的日期与原文片段。多个截止日、缺年和无效日期一律待核实。"""
    matches = {}
    for part in re.split(r"[\n。！？；;!?]", text):
        dates = list(_DATE.finditer(part))
        for i, m in enumerate(dates):
            left = part[max(0, m.start()-36):m.start()]
            right = part[m.end():m.end()+28]
            if _IGNORED_DEADLINE.search(left) or _IGNORED_DEADLINE.match(right):
                continue
            is_end = i and _RANGE.fullmatch(part[dates[i-1].end():m.start()]) and \
                _WINDOW.search(part[:dates[i-1].start()])
            if _BEFORE.search(left) or _AFTER.search(right) or is_end:
                day = _parse_day(m[0])
                matches.setdefault(day, (left + m[0] + right).strip())
    if len(matches) == 1:
        return next(iter(matches.items()))
    if matches:
        return None, "发现多处截止信息，请核对适用于你的时间。"
    return None, ""


_ADVICE = {
    "竞赛": ["核对参赛资格、赛道和组队人数", "确定队友与分工，整理一个可演示的作品方案", "提交报名信息，保存报名回执"],
    "实习": ["核对工作地点、到岗时间和实习周期", "对照岗位要求调整简历，突出一个相关项目和你的贡献", "通过官方渠道投递，记录岗位与投递时间"],
    "科研": ["确认研究方向、参与周期和导师要求", "写一页研究设想，列出问题、方法和现有基础", "按公告联系负责人或提交申请，确认是否收到"],
    "奖助": ["核对年级、申请条件与院系推荐流程", "按原文列出材料，预留证明或签字时间", "按官方要求提交，留存回执或截图"],
}
_DRAFT = {"竞赛": "作品方案", "科研": "研究设想", "实习": "简历", "奖助": "申请材料"}


def _steps(kind, hits):
    steps = list(_ADVICE[kind])
    topic = next((label[:28] for _, label in hits if label not in _ADVICE), None)
    if not topic:
        return steps
    if kind == "竞赛":
        if topic == "计算机视觉":
            steps[1] = "和队友准备一个视觉演示，记录识别准确率和响应时间"
        elif topic == "机器人":
            steps[1] = "选一个机器人能完成的任务，和队友分工录制演示"
        else:
            steps[1] = "围绕「%s」选一个可演示的方案，和队友确定分工" % topic
    elif kind == "实习":
        steps[1] = "为「%s」调整简历，用一个项目说明你的贡献和可衡量的结果" % topic
    elif kind == "科研":
        steps[1] = "围绕「%s」写一页研究设想，说明问题、验证方法和已有基础" % topic
    elif kind == "奖助":
        steps[1] = "核对「%s」相关经历能否用作证明，按通知整理材料" % topic
    return steps


def _extract(d):
    title, brief = d.get("title") or "", d.get("summary") or ""
    snippet = title + "\n" + brief
    kind = next((key for key, rx in _TYPES if rx.search(title)), None)
    if not kind:
        kind = next((key for key, rx in _TYPES if rx.search(brief)), None)
    if not kind or _REPORT.search(title):
        return None
    # 正文用于核验通知与日期，不从机器翻译或用户批注推断时间。
    raw = snippet + "\n" + (d.get("content") or "")[:6000]
    if not _ACTION.search(raw) and not _CLOSED.search(snippet):
        return None
    due, evidence = deadline(raw)
    return kind, due, evidence, bool(_CLOSED.search(snippet))


def _relevance(d, tags, kind):
    text = " ".join(d.get(k) or "" for k in ("title", "summary", "zh"))
    labels = _topics(text) | {kind}
    hits = []
    for key, values in (("目标", tags["goals"]), ("专业", [tags["major"]]), ("关注", tags["care"]),
                        ("兴趣", [t["topic"] for t in tags["inferred"]])):
        for term in values:
            if term and _matches(term, text, labels) and not any(t == term for _, t in hits):
                hits.append((key, term))
    return hits


def analyze(items, persona, statuses, today=None):
    today = today or date.today()
    tags = profile(items, persona)
    ignored = terms(persona.get("ignore"))
    cards = []
    for d in items:
        if d.get("source_id") == "manual":
            continue
        state = statuses.get(d["id"], {})
        tracked = bool(state.get("tracked"))
        if not tracked and (d.get("interest") == -1 or (persona.get("strict") and not d["recommended"])):
            continue
        info = _extract(d)
        if not info:
            continue
        kind, due, evidence, closed = info
        text = " ".join(d.get(k) or "" for k in ("title", "summary", "zh"))
        if not tracked and any(_matches(t, text, set()) for t in ignored):
            continue
        hits = _relevance(d, tags, kind)
        delta = (due - today).days if due else None
        expired = closed or (delta is not None and delta < 0)
        done = state.get("done", 0)
        finished = done == 7
        if expired:
            prompt = "原文显示已结束或截止日期已过，查看主办方是否有下一期。"
        elif finished:
            prompt = "清单已完成，请以官方回执或通知确认结果。"
        elif delta is None:
            prompt = "先打开原文确认是否仍可申请，核对截止日期和提交渠道。"
        elif delta <= 3:
            prompt = "先核对截止时刻和时区，再补齐剩余事项。"
        else:
            prompt = "建议 %s 前备好%s，留两天核对提交。" % (
                (due - timedelta(days=2)).strftime("%m月%d日"), _DRAFT[kind])
        steps = _steps(kind, hits)
        why = "、".join("%s「%s」" % (key, label[:36]) for key, label in hits[:2])
        if not why:
            why = "来源中出现了%s相关的申请或招募信息" % kind
        cards.append(dict(id=d["id"], title=d["title"], source=d.get("source_name") or "其他来源",
                          url=d.get("url") or "", category=kind, deadline=due.isoformat() if due else "",
                          evidence=evidence, days=delta, expired=expired, closed=closed, tracked=tracked,
                          done=done, why=why, matched=bool(hits), prompt=prompt, steps=steps,
                          date=(d.get("date") or d.get("first_seen") or "")[:10]))
    def order(card):
        days = card["days"]
        urgent = days is not None and 0 <= days <= 3
        return (card["expired"], card["done"] == 7, not urgent, not card["matched"],
                not card["tracked"], days if days is not None else 99999)
    cards.sort(key=order)
    pending = [c for c in cards if not c["expired"] and c["done"] != 7]
    return {"today": today.isoformat(), "profile": tags, "items": cards, "active": len(pending),
            "urgent": sum(c["days"] is not None and 0 <= c["days"] <= 3 for c in pending)}


def brief(board):
    pending = [c for c in board["items"] if not c["expired"] and c["done"] != 7]
    if not pending:
        return []
    lines = ["值得关注的机会"]
    for c in pending[:3]:
        next_step = next(step for i, step in enumerate(c["steps"]) if not c["done"] & (1 << i))
        lines += ["· %s　%s" % (c["title"], c["deadline"] + " 截止" if c["deadline"] else "截止日待核实"),
                  "  " + c["prompt"], "  下一步　" + next_step]
        if c["url"]:
            lines.append("  " + c["url"])
    return lines + [""]

