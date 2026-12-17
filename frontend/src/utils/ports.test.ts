import { describe, expect, it } from 'vitest';
import { parsePorts } from './ports';

describe('parsePorts', () => {
  it('accepts lists and ranges', () => {
    expect(parsePorts('22, 80 443;8000-8002').ports).toEqual([22, 80, 443, 8000, 8001, 8002]);
  });
  it('drops duplicates', () => {
    expect(parsePorts('80,80,79-81').ports).toEqual([80, 79, 81]);
  });
  it('rejects bad input', () => {
    expect(parsePorts('').error).toBeTruthy();
    expect(parsePorts('http').error).toBeTruthy();
    expect(parsePorts('0').error).toBeTruthy();
    expect(parsePorts('70000').error).toBeTruthy();
    expect(parsePorts('90-80').error).toBeTruthy();
    expect(parsePorts('1-101').error).toBeTruthy();
    expect(parsePorts('1-100').ports).toHaveLength(100);
  });
});
