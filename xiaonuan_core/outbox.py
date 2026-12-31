"""Durable, explicitly granted outbound messages. Unknown results never retry."""
from datetime import datetime
import hashlib
import json
import math
import re
from zoneinfo import ZoneInfo


def fingerprint(grant):
    return hashlib.sha256(json.dumps(grant, sort_keys=True).encode()).hexdigest()


class Outbox:
    def __init__(self, life, sender=None):
        self.life, self.sender = life, sender

    def enqueue(self, key, alias, text, refs):
        if self.sender is None: raise PermissionError('transport_unavailable')
        c, now = self.life.config(), self.life.clock()
        if not isinstance(alias, str) or alias not in c['targets']: raise ValueError('contact_outside_grant')
        grant = c['targets'][alias]
        if now >= grant['expires_at']: raise ValueError('contact_expired')
        if not isinstance(text, str) or not text.strip() or len(text) > 2000: raise ValueError('invalid_message')
        if re.search(r'MEDIA\s*:|\[\[', text, re.IGNORECASE): raise ValueError('attachments_not_granted')
        identity = hashlib.sha256(f"{c['world_id']}:{key}:{alias}".encode()).hexdigest()
        with self.life.store.edit() as s:
            self.life._renew(s, c, now); self.life._allowed(s, c, now)
            prev = next((v for v in s['outbox'] if v['id'] == identity), None)
            if prev: return prev['id']
            avail = {v['ref'] for v in s['sources']}
            if not isinstance(refs, list) or not refs or any(r not in avail for r in refs): raise ValueError('missing_message_source')
            s['outbox'].append(dict(id=identity, target_alias=alias, platform=grant['platform'], target=grant['target'],
                                    account=grant['platform'] + ':default', grant_hash=fingerprint(grant), world_id=c['world_id'],
                                    text=text, refs=refs, created_at=now, expires_at=min(now + 86400, grant['expires_at']),
                                    status='pending', attempts=0, retry_at=0, message_id=None))
        return identity

    def tick(self, now=None):
        if self.sender is None: return
        now = self.life.clock() if now is None else now
        c, selected = self.life.config(), None
        with self.life.store.edit() as s:
            self.life._renew(s, c, now)
            for row in s['outbox']:
                if row['status'] == 'dispatching': row['status'] = 'uncertain'
            for row in s['outbox']:
                if row['status'] != 'pending': continue
                grant = c['targets'].get(row['target_alias'])
                if not grant or fingerprint(grant) != row['grant_hash'] or row['world_id'] != c['world_id']:
                    row['status'] = 'cancelled'; continue
                if now >= row['expires_at'] or now >= grant['expires_at']:
                    row['status'] = 'expired'; continue
                try: self.life._allowed(s, c, now)
                except ValueError: continue
                hour = datetime.fromtimestamp(now, ZoneInfo(c['timezone'])).hour
                a, b = c['quiet_start'], c['quiet_end']
                if (a <= hour < b if a < b else hour >= a or hour < b) or now < row['retry_at']: continue
                same = [v for v in c['targets'].values() if v['platform'] == grant['platform']]
                attempts = [v for v in s['receipts'] if v['account'] == row['account']]
                if sum(v['at'] > now - 86400 for v in attempts) >= min(v['daily_limit'] for v in same): continue
                if sum(v['at'] > now - 3600 for v in attempts) >= min(v['hourly_limit'] for v in same): continue
                if len(s['receipts']) >= 2000: s.update(paused=True, last_error='receipts_full'); break
                row.update(status='dispatching', attempts=row['attempts'] + 1)
                s['receipts'].append(dict(id=row['id'], account=row['account'], at=now, status='dispatching'))
                selected = dict(row); break
        if selected is None: return
        result = None
        try:
            latest = self.life.config()
            grant = latest['targets'].get(selected['target_alias'])
            if not latest['enabled'] or self.life.store.read()['paused'] or self.life._stop.is_set():
                return self._finish(selected, 'cancelled')
            self.life._allowed(self.life.store.read(), latest, self.life.clock())
            if not grant or fingerprint(grant) != selected['grant_hash'] or self.life.clock() >= grant['expires_at']:
                return self._finish(selected, 'cancelled')
            raw = self.sender(f"{selected['platform']}:{selected['target']}", selected['text'])
            result = json.loads(raw) if isinstance(raw, str) else raw
        except Exception: pass
        status, mid, retry_at = 'uncertain', None, 0
        if isinstance(result, dict):
            m = result.get('message_id')
            if result.get('success') is True and not result.get('partial_success') and not result.get('skipped') and isinstance(m, (str, int)) and not isinstance(m, bool) and str(m).strip():
                status, mid = 'delivered', str(m)[:200]
            else:
                delay = result.get('retry_after')
                if result.get('success') is False and result.get('sent') is False and not result.get('partial_success') and isinstance(delay, (int, float)) and not isinstance(delay, bool) and math.isfinite(delay) and 0 < delay <= 86400:
                    status, retry_at = ('pending' if selected['attempts'] < 3 else 'failed'), self.life.clock() + max(60, delay)
        self._finish(selected, status, mid, retry_at)

    def _finish(self, selected, status, message_id=None, retry_at=0):
        with self.life.store.edit() as s:
            next(v for v in s['outbox'] if v['id'] == selected['id']).update(status=status, message_id=message_id, retry_at=retry_at)
            next(v for v in reversed(s['receipts']) if v['id'] == selected['id']).update(status=status, message_id=message_id)
            s['updated_at'] = self.life.clock()
