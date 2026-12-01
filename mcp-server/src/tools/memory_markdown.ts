// Native memory events are also level-two headings. Only named sections end Timeline.
export function extractTimeline(content: string): string {
    const start = /^## Timeline[ \t]*\r?$/m.exec(content);
    if (!start) return '';
    const tail = content.slice(start.index + start[0].length);
    const end = /^#{1,2} (?!\d{4}-\d{2}-\d{2}(?:[ T]|$)).+$/m.exec(tail);
    return tail.slice(0, end?.index ?? tail.length).trim();
}

export function mergeTimelines(...timelines: string[]): string {
    const counts = new Map<string, number>();
    const result: string[] = [];
    for (const timeline of timelines) {
        const local = new Map<string, number>();
        const entries = timeline.trim().split(/(?=^## \d{4}-\d{2}-\d{2}(?:[ T]|$))/m)
            .map(entry => entry.trim()).filter(Boolean);
        for (const entry of entries) {
            const occurrence = (local.get(entry) ?? 0) + 1;
            local.set(entry, occurrence);
            if (occurrence > (counts.get(entry) ?? 0)) {
                result.push(entry);
                counts.set(entry, occurrence);
            }
        }
    }
    return result.join('\n');
}

export function replaceTimeline(content: string, timeline: string): string {
    const start = /^## Timeline[ \t]*\r?$/m.exec(content);
    if (!start) return `${content.trim()}\n\n## Timeline\n${timeline}\n`;
    const offset = start.index + start[0].length;
    const tail = content.slice(offset);
    const end = /^#{1,2} (?!\d{4}-\d{2}-\d{2}(?:[ T]|$)).+$/m.exec(tail);
    return `${content.slice(0, offset)}\n${timeline}\n\n${end ? tail.slice(end.index) : ''}`;
}
