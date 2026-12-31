export function calculateRewriteIntensity(
    emotionLevel: number,
    interventionType: 'none' | 'emotional_support' | 'safety_protocol'
): number {
    if (interventionType === 'safety_protocol') return 0.9;
    const base = ({ 0: 0.1, 1: 0.25, 2: 0.5, 3: 0.75, 4: 0.9 } as Record<number, number>)[emotionLevel] || 0.1;
    return interventionType === 'emotional_support' ? base + 0.1 : base;
}
