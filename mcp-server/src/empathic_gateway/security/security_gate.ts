import { SourceAdapter } from '../adapters/source_adapter.js';
import { mapXiaonuanPath } from '../../utils.js';

export type SecurityLevel = 'public' | 'protected' | 'sealed';
export interface SecurityCheckResult { allowed: boolean; level: SecurityLevel; reason?: string; }
export interface SecurityEvent {
    timestamp: number;
    event_type: 'access_denied' | 'write_attempt' | 'seal_violation';
    path: string;
    operation: 'read' | 'write';
    user_id?: string;
    details?: string;
}

const SEALED_PATTERNS = [/key[_-]?\d+/i, /password/i, /api[_-]?key/i, /secret/i, /private[_-]?key/i, /-----BEGIN.*PRIVATE KEY-----/, /secure[_-]?message/i];

export class SecurityGate {
    private sourceAdapter: SourceAdapter;
    private securityEvents: SecurityEvent[] = [];
    private enforceSealed = true;

    constructor(sourceAdapter?: SourceAdapter) { this.sourceAdapter = sourceAdapter || new SourceAdapter(); }

    checkAccess(rawPath: string, operation: 'read' | 'write'): SecurityCheckResult {
        const security = this.sourceAdapter.getSecurityPolicy();
        const mapped = mapXiaonuanPath(rawPath, 'memory_bank/');
        if (this.enforceSealed && security.sealed_paths.some(p => mapped.includes(p) || mapped.includes('secure_bank'))) {
            this.logEvent({ timestamp: Date.now(), event_type: 'seal_violation', path: mapped, operation, details: 'Attempted access to SEALED layer' });
            return { allowed: false, level: 'sealed', reason: 'SEALED layer access denied - logging security event' };
        }
        if (security.protected_paths.some(p => mapped.includes(p)) || mapped.includes('master_') || mapped.includes('soul_')) {
            if (operation === 'write') {
                this.logEvent({ timestamp: Date.now(), event_type: 'write_attempt', path: mapped, operation, details: 'Write to PROTECTED layer attempted' });
            }
            return { allowed: true, level: 'protected', reason: operation === 'write' ? 'Write to PROTECTED layer should be local only' : undefined };
        }
        return { allowed: true, level: 'public' };
    }

    private logEvent(event: SecurityEvent): void {
        this.securityEvents.push(event);
        if (this.securityEvents.length > 1000) this.securityEvents = this.securityEvents.slice(-500);
    }

    getSecurityEvents(limit = 50): SecurityEvent[] { return this.securityEvents.slice(-limit); }
    setEnforceSealed(enforce: boolean): void { this.enforceSealed = enforce; }

    shouldBlockOutput(content: string): boolean {
        for (const pattern of SEALED_PATTERNS) {
            if (pattern.test(content)) {
                this.logEvent({ timestamp: Date.now(), event_type: 'seal_violation', path: 'output_content', operation: 'read', details: `Potential SEALED content detected: ${pattern.source}` });
                return true;
            }
        }
        return false;
    }
}

export const defaultSecurityGate = new SecurityGate();
