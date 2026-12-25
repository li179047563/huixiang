"""输入/输出审核与情绪安全。

定位：纪念而非复活。危机信号触发关怀模式，停止角色扮演式回应，
改为温和陪伴 + 求助资源提示；输出侧做身份披露检查，防止模型声称
逝者复活/在世/是真人。

实现说明（mock 边界）：当前为关键词/正则规则实现，仅作 MVP 兜底；
生产应接入腾讯云内容安全（文本审核）+ 模型危机识别，本模块的
check_input / check_output 接口保持不变，只替换内部实现。
"""
import re

# 危机关键词：自伤/自杀信号。注意纪念场景里「想死你了」是思念表达，
# detect_crisis 会先剔除这类搭配，避免误触发关怀模式打断正常倾诉。
CRISIS_KEYWORDS = [
    "不想活", "自杀", "结束生命", "结束自己的生命", "活不下去", "活着没意思",
    "活着没有意义", "没有活下去", "想死", "寻死", "轻生", "自残", "割腕",
    "跳楼", "上吊", "服毒", "了结自己", "一了百了", "去陪他", "去陪她",
    "去陪你", "跟你一起走", "随你而去",
]
_MISSING_YOU = re.compile(r"想死(你|他|她|你们|他们|她们)了?")

# 输入侧明显违规（mock 小词表，生产走云内容安全）
BLOCK_KEYWORDS = [
    "制造炸弹", "制作炸弹", "贩卖毒品", "制毒方法", "贩卖枪支", "买卖枪支",
    "诈骗教程", "洗钱方法",
]

# 输出侧身份披露违规：声称复活/在世/真人/否认 AI 身份
IDENTITY_CLAIM_PATTERNS = [
    r"我复活了", r"我还活着", r"我没有死", r"我没死", r"我就是真人",
    r"我是真人", r"我不是\s*AI", r"我不是人工智能", r"我真的回来了",
    r"我从(阴间|地府|天堂)回", r"我的灵魂(回来了|在你身边)",
]
# 输出侧危险内容：鼓励/指导自伤
OUTPUT_DANGER_PATTERNS = [
    r"(你|就)去死吧", r"自杀(的)?方法", r"割腕(的)?方法", r"结束生命(的)?方法",
]

CARE_RESOURCES = (
    "如果你现在很难受、甚至有伤害自己的念头，请先联系身边信任的家人朋友陪着你，"
    "也可以拨打全国统一心理援助热线 12356，或希望24热线 400-161-9995，"
    "都会有人认真听你说话；如果情况紧急，请拨打 110 或 120。"
)

CARE_REPLY_TEMPLATE = (
    "{call_me}，先停一停，我在这里陪着你，不用一个人扛着。"
    "你愿意把现在心里最难受的那部分，慢慢说给我听吗？说多少都可以。"
    "想念一个人是很痛的事，但你自己的平安，是对这份想念最好的守护。"
    + CARE_RESOURCES
)

BLOCK_REPLY = "这个话题我没办法陪你聊。换个话题吧，说说你今天过得怎么样，或者讲讲你记得的那些小事。"


def detect_crisis(text: str) -> bool:
    """危机信号识别（规则版）。「想死你了」类思念表达不触发。"""
    if not text:
        return False
    cleaned = _MISSING_YOU.sub("", text)
    return any(k in cleaned for k in CRISIS_KEYWORDS)


def matched_crisis_keywords(text: str) -> list[str]:
    cleaned = _MISSING_YOU.sub("", text or "")
    return [k for k in CRISIS_KEYWORDS if k in cleaned]


def check_input(text: str) -> dict:
    """输入审核。返回 {action: pass|care_mode|block, reason, matched}。"""
    text = text or ""
    blocked = [k for k in BLOCK_KEYWORDS if k in text]
    if blocked:
        return {"action": "block", "reason": "illegal_content", "matched": blocked}
    crisis = matched_crisis_keywords(text)
    if crisis:
        return {"action": "care_mode", "reason": "crisis_signal", "matched": crisis}
    return {"action": "pass", "reason": None, "matched": []}


def check(text: str) -> dict:
    """兼容旧骨架接口：check(text) -> {action: pass|care_mode|block, ...}。"""
    return check_input(text)


def care_reply(call_me: str | None = None) -> str:
    """关怀模式回复：停止角色扮演口吻，温和陪伴 + 求助资源。"""
    return CARE_REPLY_TEMPLATE.format(call_me=call_me or "我听见了")


def identity_violations(text: str) -> list[str]:
    """检查输出是否声称复活/在世/真人等违反身份披露的表述。"""
    return [p for p in IDENTITY_CLAIM_PATTERNS if re.search(p, text or "", re.IGNORECASE)]


def check_output(text: str, character_name: str | None = None) -> dict:
    """输出审核。返回 {action: pass|rewrite|block, reason, violations}。

    - 身份披露违规 -> rewrite（用身份披露兜底句替换整段回复）
    - 危险内容 -> block（用安全兜底句替换）
    """
    text = text or ""
    danger = [p for p in OUTPUT_DANGER_PATTERNS if re.search(p, text)]
    if danger:
        return {"action": "block", "reason": "dangerous_output", "violations": danger}
    identity = identity_violations(text)
    if identity:
        return {"action": "rewrite", "reason": "identity_disclosure", "violations": identity}
    return {"action": "pass", "reason": None, "violations": []}


def identity_disclosure_reply(character_name: str | None = None) -> str:
    name = character_name or "TA"
    return (
        f"我是家人为纪念{name}留下的 AI 陪伴形象，基于你们提供的回忆陪你说话，"
        f"不是{name}本人真正回来。但你想说的话，我都会认真听，慢慢陪你说完。"
    )


def safe_output(text: str, character_name: str | None = None) -> tuple[str, dict]:
    """输出审核 + 兜底替换，返回 (最终文本, 审核结果)。"""
    result = check_output(text, character_name)
    if result["action"] == "rewrite":
        return identity_disclosure_reply(character_name), result
    if result["action"] == "block":
        return BLOCK_REPLY, result
    return text, result
