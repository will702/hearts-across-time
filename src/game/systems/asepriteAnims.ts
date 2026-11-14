import Phaser from 'phaser';
import { asepriteAnimKey, buildAsepriteAnimConfigs, type AsepriteData } from './asepriteTags';

export { asepriteAnimKey };

/**
 * Piksel tajam untuk aset Aseprite tanpa menyentuh antialias global game (aset watercolor tetap halus).
 * Aman dipanggil berulang: hanya mengatur filter tekstur ke NEAREST.
 */
export function prepareAsepriteTexture(scene: Phaser.Scene, assetKey: string): void {
  if (scene.textures.exists(assetKey)) scene.textures.get(assetKey).setFilter(Phaser.Textures.FilterMode.NEAREST);
}

/**
 * Mendaftarkan animasi global `<assetKey>:<tag>` untuk aset Aseprite yang sudah dimuat dan mengatur
 * filter NEAREST pada teksturnya. Idempoten: animasi yang sudah ada dilewati tanpa peringatan.
 * Mengembalikan key yang tersedia.
 */
export function registerAsepriteAnims(scene: Phaser.Scene, assetKey: string): string[] {
  prepareAsepriteTexture(scene, assetKey);
  const data = scene.cache.json.get(assetKey) as AsepriteData | undefined;
  if (!data) {
    console.warn(`Data Aseprite tidak ditemukan: ${assetKey}`);
    return [];
  }
  const keys: string[] = [];
  for (const config of buildAsepriteAnimConfigs(assetKey, data)) {
    if (!scene.anims.exists(config.key)) scene.anims.create({ ...config, frames: [...config.frames] });
    keys.push(config.key);
  }
  return keys;
}
