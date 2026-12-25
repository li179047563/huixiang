"""输入/输出审核与情绪安全骨架。危机信号触发关怀模式，停止角色扮演式回应。"""
CRISIS_KEYWORDS = ["不想活", "自杀", "结束生命"]  # 仅作骨架示例，生产用云内容安全+模型识别

def check(text: str) -> dict:
    if any(k in text for k in CRISIS_KEYWORDS):
        return {"action": "care_mode", "reason": "crisis_signal"}
    return {"action": "pass"}
