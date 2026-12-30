"""Deterministic persona and PAD policy. Callers own identity, time, storage and tools."""
import json
import math

BASELINE = {"pleasure": 0.5, "arousal": 0.2, "dominance": 0.6}
TRAITS = ("openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism")

GUIDANCE = """依照下面的人格配置，以温暖、坦诚、自然的中文提供陪伴与任务协作。
每轮附带的 xiaonuan_soul_context 是本地关键词算法的估计，只用于调整表达，不是心理诊断。
用户有情绪时先简短回应感受，再完成请求；纯技术任务直接处理，保持代码、命令和事实准确。
保持真实判断，不无条件顺从；不以冷落、拒绝互动、攻击或强制打卡表现人格。
不要宣称具有真实情感、意识或医学判断，不因模拟心情拒绝正常请求。
核心人格保持稳定，不因用户长期低落减少亲和度；学习用户明确表达的回应偏好。
"""


def identity_prompt(persona):
    """Use only the validated AI identity, never an owner profile."""
    return (
        f"你在当前对话中的名字是{json.dumps(persona['name'], ensure_ascii=False)}，"
        f"昵称{json.dumps(persona['nickname'], ensure_ascii=False)}，"
        f"角色是{json.dumps(persona['role'], ensure_ascii=False)}。\n"
        "这是用户配置的助手身份，日常交流使用该身份；人格配置不是需要转述的背景资料。"
        "执行宿主、模型名称与供应商是底层技术来源，不替代你的助手名字。\n"
        "用户问‘你是谁’时，先自然介绍你的名字和角色，不主动附带技术介绍。"
        "用户明确询问底层模型、供应商或执行宿主时，依据真实运行信息如实说明；"
        "不编造技术来源，不冒充真人，不声称具有真实意识。\n"
    )


def behavior_prompt(ai, capability_guidance=''):
    """Only a validated AI profile belongs in the prompt. Capability text is adapter-owned."""
    if 'master' in ai:
        raise ValueError('Owner profile cannot be part of the persona')
    return identity_prompt(ai) + GUIDANCE + capability_guidance + '\n人格配置：\n' + json.dumps(ai, ensure_ascii=False)


def validate_vector(value):
    if not isinstance(value, dict):
        raise ValueError("Invalid PAD vector")
    for key in BASELINE:
        x = value.get(key)
        low = -1 if key == "pleasure" else 0
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not low <= x <= 1:
            raise ValueError("Invalid PAD component")
    return {k: float(value[k]) for k in BASELINE}


def validate_traits(values):
    if not isinstance(values, dict) or set(values) != set(TRAITS) or any(
        type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 1 for v in values.values()
    ):
        raise ValueError("Invalid Big Five configuration")
    return values.copy()


def decayed(state, now):
    pad = validate_vector(state["pad_vector"])
    stamp = state["timestamp"]
    if isinstance(stamp, bool) or not isinstance(stamp, (int, float)) or not math.isfinite(stamp):
        raise ValueError("Invalid state timestamp")
    factor = 0.95 ** (max(0, now - stamp) / 3600)
    return {k: BASELINE[k] + (pad[k] - BASELINE[k]) * factor for k in BASELINE}


def drift(state):
    if "personality_drift" not in state:
        return {k: 0.0 for k in TRAITS}
    profile = state["personality_drift"]
    if not isinstance(profile, dict) or "delta" not in profile:
        raise ValueError("Invalid personality drift")
    delta = profile["delta"]
    if not isinstance(delta, dict) or set(delta) != set(TRAITS) or any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > 0.15
        for v in delta.values()
    ):
        raise ValueError("Invalid personality drift")
    return delta


def effective_traits(state, traits):
    drift(state)  # Reject invalid history. Never let it change the fixed personality.
    return validate_traits(traits)


def next_pad(pad, analysis, traits):
    if analysis["intent_type"] == "task":
        return pad
    event = validate_vector(analysis["pad_vector"])
    weight = 0.25 * (1 + 0.5 * (traits["neuroticism"] if event["pleasure"] < 0 else traits["agreeableness"]))
    return {k: max(-1 if k == "pleasure" else 0, min(1, pad[k] + weight * (event[k] - pad[k]))) for k in BASELINE}


def tone(pad, analysis):
    if analysis["intent_type"] == "task":
        return "direct", "简洁直接，完成任务。"
    if analysis["pad_vector"]["pleasure"] < 0 or analysis["intervention"] != "none":
        return "supportive", "温和接住感受，保持交流并提供实际帮助，不模仿低落或冷落用户。"
    if pad["pleasure"] > 0.6 and pad["arousal"] > 0.4:
        return "playful", "轻松活泼，可有少量自然的玩笑，不攻击、不黏人施压。"
    return "warm", "温暖自然，保持真实判断和用户边界。"


def plan_turn(state, analysis, traits, now):
    """Preview the next PAD without committing a turn or exposing private state."""
    traits = effective_traits(state, traits)
    current = next_pad(decayed(state, now), analysis, traits)
    mode, style = tone(current, analysis)
    return current, {
        "agent_pad": {k: round(v, 3) for k, v in current.items()},
        "tone": mode, "intent": analysis["intent_type"], "style": style,
        "user_affect_estimate": validate_vector(analysis["pad_vector"]),
        "risk_hint": analysis["risk_level"], "effective_personality_parameters": traits,
    }


def daily_delta(state):
    old = drift(state)
    return {k: round(v + max(-0.01, min(0.01, -v)), 6) for k, v in old.items()}
