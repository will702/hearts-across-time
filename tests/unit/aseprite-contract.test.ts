import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import {
  ASEPRITE_ASSETS,
  BONUS_IMAGE_ASSETS,
  BONUS_PROP_SHEET_ASSETS,
  CHARACTER_SHEET_ASSETS,
  IMAGE_ASSETS,
  PROP_SHEET_ASSETS,
  STATIC_ASSETS,
  type AsepriteAssetDef,
} from '../../src/game/assetManifest';
import {
  EXPRESSIONS,
  asepriteAnimKey,
  buildAsepriteAnimConfigs,
  requiredTags,
  validateAsepriteTags,
  type AsepriteData,
} from '../../src/game/systems/asepriteTags';

const root = resolve(__dirname, '../..');
const entries = Object.entries(ASEPRITE_ASSETS) as [string, AsepriteAssetDef][];

const fixture = (
  names: Record<string, [number, number]>,
  total: number,
  direction = 'forward',
): AsepriteData => ({
  frames: Array.from({ length: total }, (_, i) => ({ filename: String(i), duration: 100 })),
  meta: { frameTags: Object.entries(names).map(([name, [from, to]]) => ({ name, from, to, direction })) },
});

const characterTags = (): Record<string, [number, number]> => ({
  idle: [0, 3],
  ...Object.fromEntries(EXPRESSIONS.map((expression, i): [string, [number, number]] =>
    [`expr-${expression}`, [4 + i * 2, 5 + i * 2]])),
});

describe('aseprite tag contract', () => {
  it.each(entries)('exported data of %s satisfies its category contract', (key, def) => {
    const png = resolve(root, `${def.path}.png`);
    const jsonPath = resolve(root, `${def.path}.json`);
    expect(existsSync(png), `${def.path}.png`).toBe(true);
    const data = JSON.parse(readFileSync(jsonPath, 'utf8')) as AsepriteData;
    expect(validateAsepriteTags(def.category, key, data, def)).toEqual([]);
    expect(STATIC_ASSETS).toContain(`${def.path}.png`);
    expect(STATIC_ASSETS).toContain(`${def.path}.json`);
  });

  it('keeps Aseprite keys in their own px- namespace', () => {
    const existing = new Set<string>([
      ...Object.keys(IMAGE_ASSETS),
      ...Object.keys(BONUS_IMAGE_ASSETS),
      ...Object.keys(PROP_SHEET_ASSETS),
      ...Object.keys(BONUS_PROP_SHEET_ASSETS),
      ...Object.keys(CHARACTER_SHEET_ASSETS),
    ]);
    for (const [key, def] of entries) {
      expect(key.startsWith('px-'), `${key} must start with px-`).toBe(true);
      expect(existing.has(key), `${key} collides with an existing texture key`).toBe(false);
      expect(/\.[a-z0-9]+$/i.test(def.path), `${def.path} must not end in an extension`).toBe(false);
    }
  });

  it('encodes the art bible tag table', () => {
    const elena = requiredTags('character', { requiresWalk: true }).map(tag => tag.name);
    expect(elena).toEqual([
      'idle', 'walk', 'expr-neutral', 'expr-smile', 'expr-sad', 'expr-shock', 'expr-angry',
      'expr-mad', 'expr-warm', 'expr-happy', 'expr-closed',
    ]);
    expect(requiredTags('character').map(tag => tag.name)).not.toContain('walk');
    expect(requiredTags('animated-prop')).toEqual([{ name: 'loop', minFrames: 3 }]);
    expect(requiredTags('static')).toEqual([]);
  });

  it('reports missing and short tags', () => {
    const data = fixture({ idle: [0, 2] }, 3);
    const errors = validateAsepriteTags('animated-prop', 'lamp', data).concat(validateAsepriteTags('character', 'arthur-muda', data));
    expect(errors).toContain('lamp: tag "loop" tidak ada');
    expect(errors).toContain('arthur-muda: tag "idle" hanya 3 frame, minimal 4');
    expect(errors).toContain('arthur-muda: tag "expr-sad" tidak ada');
  });

  it('accepts a complete character and requires walk only when asked', () => {
    const complete = fixture(characterTags(), 24);
    expect(validateAsepriteTags('character', 'px-x', complete)).toEqual([]);
    expect(validateAsepriteTags('character', 'px-x', complete, { requiresWalk: true }))
      .toEqual(['px-x: tag "walk" tidak ada']);
  });

  it('reports tags that run past the last frame, even optional ones', () => {
    const data = fixture({ ...characterTags(), extra: [22, 26] }, 24);
    expect(validateAsepriteTags('character', 'px-x', data)).toEqual(['px-x: tag "extra" di luar jumlah frame (24)']);
  });

  it('requires exactly two frames for expr-* tags', () => {
    const tags = characterTags();
    tags['expr-sad'] = [4, 6];
    const errors = validateAsepriteTags('character', 'px-x', fixture(tags, 24));
    expect(errors).toContain('px-x: tag "expr-sad" harus tepat 2 frame, ada 3');
  });

  it('requires frame filenames to equal their index', () => {
    const data = fixture({ loop: [0, 2] }, 3);
    const broken: AsepriteData = { ...data, frames: [data.frames[0], { filename: 'x', duration: 100 }, data.frames[2]] };
    expect(validateAsepriteTags('animated-prop', 'px-lamp', broken)).toEqual(['px-lamp: frame 1 bernama "x", seharusnya "1"']);
  });

  it('namespaces animation keys per asset so tags never collide', () => {
    const data = fixture({ idle: [0, 3], 'expr-sad': [4, 5] }, 6);
    const a = buildAsepriteAnimConfigs('px-elena', data);
    const b = buildAsepriteAnimConfigs('px-arthur-tua', data);
    expect(a.map(c => c.key)).toEqual(['px-elena:idle', 'px-elena:expr-sad']);
    expect(asepriteAnimKey('px-arthur-tua', 'idle')).toBe('px-arthur-tua:idle');
    expect(new Set([...a, ...b].map(c => c.key)).size).toBe(4);
    expect(a[0]).toMatchObject({ duration: 400, repeat: -1, yoyo: false });
    expect(a[0].frames.map(f => f.frame)).toEqual(['0', '1', '2', '3']);
    expect(a[1]).toMatchObject({ repeat: 0 });
  });

  it('handles reverse and pingpong directions', () => {
    const frames = (c: { frames: readonly { frame: string }[] }) => c.frames.map(f => f.frame);
    const [reverse] = buildAsepriteAnimConfigs('px-a', fixture({ loop: [1, 3] }, 5, 'reverse'));
    expect(frames(reverse)).toEqual(['3', '2', '1']);
    expect(reverse).toMatchObject({ yoyo: false });
    const [pingpong] = buildAsepriteAnimConfigs('px-a', fixture({ loop: [1, 3] }, 5, 'pingpong'));
    expect(frames(pingpong)).toEqual(['1', '2', '3']);
    expect(pingpong).toMatchObject({ yoyo: true });
    const [both] = buildAsepriteAnimConfigs('px-a', fixture({ loop: [1, 3] }, 5, 'pingpong_reverse'));
    expect(frames(both)).toEqual(['3', '2', '1']);
    expect(both).toMatchObject({ yoyo: true });
  });

  it('never builds an animation with zero frames', () => {
    expect(buildAsepriteAnimConfigs('px-a', fixture({ loop: [5, 8] }, 3))).toEqual([]);
    const partial = buildAsepriteAnimConfigs('px-a', fixture({ loop: [1, 8] }, 3));
    expect(partial[0].frames.map(f => f.frame)).toEqual(['1', '2']);
  });
});
