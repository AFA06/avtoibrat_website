// Lossless transfer compression; the original GLB remains the compatibility fallback.
export async function loadModel(loader, url, compressedUrl) {
  if (compressedUrl && typeof DecompressionStream === 'function') {
    try {
      const response = await fetch(compressedUrl);
      if (!response.ok) throw new Error('Compressed model unavailable');
      let buffer = await response.arrayBuffer();
      const signature = new Uint8Array(buffer, 0, Math.min(2, buffer.byteLength));
      // Some static servers already decode Content-Encoding: gzip for fetch().
      if (signature[0] === 0x1f && signature[1] === 0x8b) {
        const stream = new Blob([buffer]).stream().pipeThrough(new DecompressionStream('gzip'));
        buffer = await new Response(stream).arrayBuffer();
      }
      return await loader.parseAsync(buffer, new URL('.', new URL(url, document.baseURI)).href);
    } catch {
      // Keep the existing model usable if compression is unsupported or unavailable.
    }
  }
  return loader.loadAsync(url);
}
