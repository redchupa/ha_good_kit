// Port list input such as "22, 80, 443, 8000-8010". The servers apply the same rules.
export const MAX_PORTS = 100;

export function parsePorts(input: string): { ports: number[]; error?: string } {
  const ports: number[] = [];
  const seen = new Set<number>();
  const parts = String(input || '').split(/[\s,;]+/).filter(Boolean);
  if (!parts.length) return { ports, error: '점검할 포트를 입력해 주세요.' };
  for (const part of parts) {
    const m = /^(\d{1,5})(?:-(\d{1,5}))?$/.exec(part);
    if (!m) return { ports: [], error: `포트 형식을 확인해 주세요: ${part}` };
    const start = Number(m[1]);
    const end = m[2] ? Number(m[2]) : start;
    if (start < 1 || end > 65535 || start > end) return { ports: [], error: '포트는 1~65535 사이의 정수여야 합니다.' };
    for (let p = start; p <= end; p++) {
      if (seen.has(p)) continue;
      seen.add(p);
      ports.push(p);
      if (ports.length > MAX_PORTS) return { ports: [], error: `한 번에 최대 ${MAX_PORTS}개 포트까지 점검할 수 있습니다.` };
    }
  }
  return { ports };
}
