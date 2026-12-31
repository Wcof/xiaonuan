import path from 'path';
import { fileURLToPath } from 'url';

export const projectRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');

export const PATHS = {
    config: path.join(projectRoot, 'config'),
    data: path.join(projectRoot, 'data'),
    identity: path.join(projectRoot, 'data', 'identity'),
    memory: path.join(projectRoot, 'data', 'memory'),
};

export function isSafeSegment(value: string): boolean {
    return !value.includes('..') && !value.includes('/') && !value.includes('\\') && !value.includes('\0') && value.trim().length > 0;
}

export function mapXiaonuanPath(rawPath: string, memoryBankTarget = 'memory/'): string {
    const prefixes: Array<[string, string]> = [
        ['/xiaonuan/memory_bank/', memoryBankTarget], ['/xiaonuan/memory/', 'memory/'],
        ['/xiaonuan/master/', 'master/'], ['/xiaonuan/soul/', 'soul/'], ['/xiaonuan/task/', 'task/'],
        ['/xiaonuan/skills/', 'skills/'], ['/xiaonuan/secure_bank/', 'secure_bank/'], ['/xiaonuan/', ''],
    ];
    for (const [prefix, target] of prefixes) {
        if (rawPath.startsWith(prefix)) return target + rawPath.slice(prefix.length);
    }
    return rawPath;
}
