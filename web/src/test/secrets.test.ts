import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

const ROOT = join(process.cwd(), 'src');
const ALLOWED = new Set(['VITE_API_BASE_URL', 'VITE_MOBILE_APK_URL', 'VITE_MOBILE_IOS_URL']);
const SENSITIVE = /VITE_[A-Z0-9_]*(SECRET|TOKEN|PASSWORD|PRIVATE|KEY)/;

function walk(dir: string, files: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path, files);
    else if (/\.(ts|tsx|js|jsx|json|env)$/.test(name)) files.push(path);
  }
  return files;
}

describe('secret guard', () => {
  it('never references sensitive VITE_ variables', () => {
    const offenders = walk(ROOT).flatMap((file) => {
      const matches = readFileSync(file, 'utf8').match(/VITE_[A-Z0-9_]+/g) ?? [];
      return matches
        .filter((name) => SENSITIVE.test(name) && !ALLOWED.has(name))
        .map((name) => `${file}: ${name}`);
    });
    expect(offenders).toEqual([]);
  });
});
