import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {loadModel} from './load-model.js';

const raw = readFileSync(new URL('../../core/static/site/drive/gentra.glb', import.meta.url));
const gzip = readFileSync(new URL('../../core/static/site/drive/gentra.glb.gz', import.meta.url));

test('compressed model and loader preserve the original GLB', async t => {
  assert.deepEqual(gunzipSync(gzip), raw);
  const originalFetch = globalThis.fetch;
  const originalDocument = globalThis.document;
  const originalDecompression = globalThis.DecompressionStream;
  globalThis.document = {baseURI: 'https://example.com/uz/'};
  t.after(() => {
    globalThis.fetch = originalFetch;
    globalThis.document = originalDocument;
    globalThis.DecompressionStream = originalDecompression;
  });
  const url = '/static/site/drive/gentra.glb?v=1';
  const compressedUrl = '/static/site/drive/gentra.glb.gz?v=1';
  const loader = {
    async parseAsync(buffer, base) {
      assert.deepEqual(Buffer.from(buffer), raw);
      assert.equal(base, 'https://example.com/static/site/drive/');
      return 'parsed';
    },
    async loadAsync(fallback) { assert.equal(fallback, url); return 'fallback'; }
  };
  for (const [name, body] of [['gzip response', gzip], ['server-decoded response', raw]]) {
    await t.test(name, async () => {
      globalThis.fetch = async requested => {assert.equal(requested, compressedUrl); return new Response(body);};
      assert.equal(await loadModel(loader, url, compressedUrl), 'parsed');
    });
  }
  for (const [name, response] of [
    ['missing compressed asset', () => new Response('', {status: 404})],
    ['damaged gzip', () => new Response(new Uint8Array([0x1f, 0x8b, 0]))],
    ['network failure', () => {throw new Error('offline');}]
  ]) {
    await t.test(name, async () => {
      globalThis.fetch = async () => response();
      assert.equal(await loadModel(loader, url, compressedUrl), 'fallback');
    });
  }
  await t.test('older browser uses original model without an extra download', async () => {
    globalThis.DecompressionStream = undefined;
    globalThis.fetch = () => {throw new Error('Unexpected request');};
    assert.equal(await loadModel(loader, url, compressedUrl), 'fallback');
  });
});
