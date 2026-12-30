"""Version-compatible identity state, completed turns and daily reflection."""
import contextlib
from datetime import datetime, timedelta
import json
import logging
import math
import os
import re
import tempfile
import time
from zoneinfo import ZoneInfo

from . import companion, locks, soul

LOG = logging.getLogger(__name__)
BASELINE = soul.BASELINE
_vector, _decayed, _drift = soul.validate_vector, soul.decayed, soul.drift


@contextlib.contextmanager
def locked(root, owner, *, existing=False):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', owner):
        raise ValueError('invalid_owner')
    folder = root / "soul_variable"
    if existing:
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError('missing_private_directory')
    else:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    lockfile = folder / f"{owner}.lock"
    with locks.acquire_lock(lockfile):
        path = folder / f"{owner}.json"
        if existing and (path.is_symlink() or not path.is_file()):
            raise ValueError('missing_private_state')
        yield path


def read(path):
    if path.is_symlink():
        raise ValueError('invalid_state_link')
    if not path.exists():
        return {"pad_vector": BASELINE.copy(), "timestamp": time.time(), "turn_count": 0, "completed_turns": []}
    if path.stat().st_size > 16000000:
        raise ValueError('Invalid or oversized private state')
    state = json.loads(path.read_text(encoding='utf-8'))
    _decayed(state, time.time())  # Corrupt state is reported, never silently replaced.
    _drift(state)
    companion.profile(state)
    done = state.get('completed_turns', [])
    if (type(state.get('turn_count', 0)) is not int or state.get('turn_count', 0) < 0
            or not isinstance(done, list) or any(not isinstance(v, str) for v in done)):
        raise ValueError('invalid_turn_history')
    return state


def write(path, value):
    serialized = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
    if len(serialized.encode()) > 16000000:
        raise ValueError('Private state capacity reached; export and review before continuing')
    write_text(path, serialized)


def write_text(path, text):
    fd, name = tempfile.mkstemp(prefix=".state-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def commit(root, owner, turn, analysis, traits, now, *, existing=False):
    with locked(root, owner, existing=existing) as path:
        state = read(path)
        done = state.get("completed_turns", [])
        if turn and turn in done:
            return
        current, plan = soul.plan_turn(state, analysis, traits, now)
        tone = plan['tone']
        count = state.get("turn_count", 0) + 1
        saved = {**state, "version": 1, "pad_vector": current, "timestamp": now, "turn_count": count,
                 "tone": tone, "intent_type": analysis["intent_type"], "user_affect_estimate": analysis["pad_vector"],
                 "completed_turns": (done + ([turn] if turn else []))[-64:]}
        write(path, saved)
        # Numeric trajectory only: raw messages, responses, credentials and sender IDs are never logged.
        history = root / "soul_logs"
        history.mkdir(parents=True, exist_ok=True, mode=0o700)
        logpath = history / f"{owner}.jsonl"
        with logpath.open("a", encoding="utf-8") as log:
            os.chmod(logpath, 0o600)
            log.write(json.dumps({"timestamp": now, "pad_vector": current, "tone": tone,
                                  "intent": analysis["intent_type"], "turn_count": count,
                                  "user_affect_estimate": analysis["pad_vector"],
                                  "cognitive_hints": analysis.get("cognitive_hints", [])}) + "\n")
    return count


def decay_all(root):
    for path in (root / "soul_variable").glob("*.json"):
        with locked(root, path.stem) as target:
            state = read(target)
            now = time.time()
            state["pad_vector"] = _decayed(state, now)
            state["timestamp"] = now
            write(target, state)


def _review_history(root, owner, end):
    start = end - timedelta(days=14)
    per_day, seen = {}, set()
    skipped = 0
    path = root / "soul_logs" / f"{owner}.jsonl"
    if not path.exists():
        return {"samples": 0, "active_days": 0, "mean_pleasure": None, "skipped_rows": 0}
    with path.open(encoding="utf-8") as f:
        for line in f:
            try:
                row = json.loads(line)
                stamp, count = row["timestamp"], row["turn_count"]
                if isinstance(stamp, bool) or not isinstance(stamp, (float, int)) or not math.isfinite(stamp):
                    raise ValueError("Invalid trajectory timestamp")
                if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
                    raise ValueError("Invalid trajectory turn count")
                when = datetime.fromtimestamp(stamp, end.tzinfo)
                if not start <= when < end or row.get("intent") not in {"emotion", "mixed"} or count in seen:
                    continue
                # Legacy trajectories record only the simulated agent PAD; do not treat it as user affect.
                pad = _vector(row["user_affect_estimate"])
                seen.add(count)
                per_day.setdefault(when.date().isoformat(), []).append(pad["pleasure"])
            except (ValueError, KeyError, TypeError, OverflowError):
                skipped += 1
    means = [sum(samples) / len(samples) for samples in per_day.values()]
    return {"samples": len(seen), "active_days": len(means),
            "mean_pleasure": sum(means) / len(means) if means else None, "skipped_rows": skipped}


def _write_reflection(root, owner, report):
    datetime.strptime(report["review_date"], "%Y-%m-%d")
    folder = root / "soul_logs" / "reflections" / report["review_date"]
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    write(folder / f"{owner}.json", report)
    text = (f"# 小暖每日反思：{report['review_date']}\n\n"
            f"- 观察：过去 14 个完整自然日，有效情绪样本 {report['evidence']['samples']} 条，"
            f"覆盖 {report['evidence']['active_days']} 天。\n"
            f"- 自动推断：{report['reason']}\n"
            "- 复核：关键词估计可能有误，用户暂时的心情不能证明任何人的真实人格。\n"
            "- 替代解释：负面表达可能是在请求支持，不应被当成对助手的攻击。\n"
            "- 行动：保留温暖、真实和任务能力；参数每日变化不超过 0.01，累计不超过 ±0.15。\n"
            f"- 模拟漂移：{json.dumps(report['delta'], ensure_ascii=False)}\n\n"
            "这是确定性的模拟人格反思，不是心理治疗或医学评价。\n")
    write_text(folder / f"{owner}.md", text)


def daily_reflect_all(root, now=None, owner_filter=None):
    now = time.time() if now is None else now
    end = datetime.fromtimestamp(now, ZoneInfo("Asia/Shanghai")).replace(hour=0, minute=0, second=0, microsecond=0)
    review_date = (end - timedelta(days=1)).date().isoformat()
    results, failures = [], []
    for path in (root / "soul_variable").glob("*.json"):
        owner = path.stem
        if owner_filter is not None and owner != owner_filter:
            continue
        try:
            with locked(root, owner, existing=True) as target:
                state = read(target)
                previous = state.get("personality_drift", {})
                last_date = previous.get("last_review_date")
                if last_date:
                    datetime.strptime(last_date, "%Y-%m-%d")
                if last_date and last_date >= review_date:
                    report = previous["reflection"]
                    _write_reflection(root, owner, report)  # Repair a report interrupted after the atomic state commit.
                    results.append({"status": "already_reviewed", "owner": owner})
                    continue
                evidence = _review_history(root, owner, end)
                enough = evidence["samples"] >= 12 and evidence["active_days"] >= 3
                delta = soul.daily_delta(state)
                report = {"version": 1, "review_date": review_date, "timestamp": now,
                          "evidence": evidence, "delta": delta,
                          "reason": "保留情绪统计，不从用户心情推断人格；历史漂移缓慢回归零，回应偏好仅由用户明确表达更新。"}
                state["personality_drift"] = {"delta": delta, "last_review_date": review_date,
                                              "reflection": report}
                write(target, state)
                _write_reflection(root, owner, report)
                results.append({"status": "updated" if enough else "insufficient_history", "owner": owner})
        except Exception as exc:
            LOG.error("xiaonuan-soul daily review failed for %s: %s", owner, type(exc).__name__)
            failures.append(owner)
    if failures:
        raise RuntimeError(f"Daily review failed for {len(failures)} user(s); no state reset performed")
    return results
