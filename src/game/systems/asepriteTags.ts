import type { Expression } from '../narrative/storyScript';

/**
 * Kontrak tag Aseprite (docs/ART_BIBLE.md). Modul murni tanpa Phaser agar bisa diuji.
 * Satu-satunya sumber kontrak: validator unit test dan helper animasi memakai berkas ini.
 */

export type AsepriteCategory = 'character' | 'animated-prop' | 'static';

export type RequiredTag = Readonly<{ name: string; minFrames: number }>;

const EXPRESSION_RECORD: Record<Expression, true> = {
  neutral: true, smile: true, sad: true, shock: true, angry: true,
  mad: true, warm: true, happy: true, closed: true,
};

export const EXPRESSIONS = Object.keys(EXPRESSION_RECORD) as readonly Expression[];

/** Jumlah frame tepat untuk tag ekspresi: mulut tertutup lalu terbuka. */
export const EXPRESSION_FRAME_COUNT = 2;

export type AsepriteRequirements = Readonly<{
  /** Karakter yang wajib memiliki tag `walk`; ditetapkan eksplisit pada definisi aset. */
  requiresWalk?: boolean;
}>;

/** Tag yang diputar berulang oleh helper animasi; tag lain diputar sekali. */
const LOOPING_TAGS: ReadonlySet<string> = new Set(['idle', 'walk', 'loop']);

export function requiredTags(category: AsepriteCategory, requirements: AsepriteRequirements = {}): readonly RequiredTag[] {
  if (category === 'character') {
    return [
      { name: 'idle', minFrames: 4 },
      ...(requirements.requiresWalk ? [{ name: 'walk', minFrames: 8 }] : []),
      ...EXPRESSIONS.map(expression => ({ name: expressionTag(expression), minFrames: EXPRESSION_FRAME_COUNT })),
    ];
  }
  if (category === 'animated-prop') return [{ name: 'loop', minFrames: 3 }];
  return [];
}

export function asepriteAnimKey(assetKey: string, tag: string): string {
  return `${assetKey}:${tag}`;
}

export function expressionTag(expression: Expression): string {
  return `expr-${expression}`;
}

export type AsepriteTag = Readonly<{ name: string; from: number; to: number; direction?: string }>;
export type AsepriteFrameData = Readonly<{ filename?: string; duration?: number }>;
export type AsepriteData = Readonly<{
  frames: readonly AsepriteFrameData[];
  meta: Readonly<{ frameTags?: readonly AsepriteTag[] }>;
}>;

export function validateAsepriteTags(
  category: AsepriteCategory,
  assetKey: string,
  data: AsepriteData,
  requirements: AsepriteRequirements = {},
): string[] {
  const errors: string[] = [];
  if (!Array.isArray(data.frames)) return [`${assetKey}: "frames" harus berupa array (json-array)`];
  data.frames.forEach((frame, index) => {
    if (frame.filename !== String(index)) {
      errors.push(`${assetKey}: frame ${index} bernama "${String(frame.filename)}", seharusnya "${index}"`);
    }
  });
  const tags = data.meta?.frameTags ?? [];
  for (const tag of tags) {
    if (tag.from < 0 || tag.to < tag.from || tag.to >= data.frames.length) {
      errors.push(`${assetKey}: tag "${tag.name}" di luar jumlah frame (${data.frames.length})`);
    }
  }
  for (const required of requiredTags(category, requirements)) {
    const tag = tags.find(candidate => candidate.name === required.name);
    if (!tag) {
      errors.push(`${assetKey}: tag "${required.name}" tidak ada`);
      continue;
    }
    const count = tag.to - tag.from + 1;
    if (required.name.startsWith('expr-')) {
      if (count !== EXPRESSION_FRAME_COUNT) {
        errors.push(`${assetKey}: tag "${required.name}" harus tepat ${EXPRESSION_FRAME_COUNT} frame, ada ${count}`);
      }
    } else if (count < required.minFrames) {
      errors.push(`${assetKey}: tag "${required.name}" hanya ${count} frame, minimal ${required.minFrames}`);
    }
  }
  return errors;
}

export type AsepriteAnimConfig = Readonly<{
  key: string;
  frames: readonly { key: string; frame: string; duration: number }[];
  duration: number;
  yoyo: boolean;
  repeat: number;
}>;

/**
 * Meniru Phaser `createFromAseprite` tetapi memberi key `<asset>:<tag>` agar tidak bentrok
 * antar karakter. Nama frame di atlas adalah indeks frame ("0", "1", ...) dari ekspor json-array.
 */
export function buildAsepriteAnimConfigs(assetKey: string, data: AsepriteData): AsepriteAnimConfig[] {
  const configs: AsepriteAnimConfig[] = [];
  for (const tag of data.meta?.frameTags ?? []) {
    if (!tag.name) continue;
    const frames: { key: string; frame: string; duration: number }[] = [];
    for (let index = tag.from; index <= tag.to; index += 1) {
      const frame = data.frames[index];
      if (!frame) continue;
      frames.push({ key: assetKey, frame: String(index), duration: frame.duration ?? 100 });
    }
    if (frames.length === 0) continue;
    if (tag.direction === 'reverse' || tag.direction === 'pingpong_reverse') frames.reverse();
    configs.push({
      key: asepriteAnimKey(assetKey, tag.name),
      frames,
      duration: frames.reduce((sum, frame) => sum + frame.duration, 0),
      yoyo: tag.direction === 'pingpong' || tag.direction === 'pingpong_reverse',
      repeat: LOOPING_TAGS.has(tag.name) ? -1 : 0,
    });
  }
  return configs;
}
