/** Copy the Three.js KTX2 transcoder to Angular's public folder before build/serve.
 * The user's GLBs use KHR_texture_basisu and EXT_meshopt_compression.
 */
import { copyFileSync, existsSync, mkdirSync } from 'node:fs';
import { resolve } from 'node:path';

const src = resolve('node_modules/three/examples/jsm/libs/basis');
const dst = resolve('public/assets/ktx2');
if (!existsSync(src)) {
  console.error('Missing three package. Run npm ci before npm start.');
  process.exit(1);
}
mkdirSync(dst, { recursive: true });
for (const file of ['basis_transcoder.js', 'basis_transcoder.wasm']) {
  if (!existsSync(resolve(src, file))) {
    console.error(`KTX2 transcoder not found: ${resolve(src, file)}`);
    process.exit(1);
  }
  copyFileSync(resolve(src, file), resolve(dst, file));
}
console.log('[QTSC] KTX2 transcoder assets ready.');
