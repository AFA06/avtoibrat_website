(function () {
  "use strict";

  // MediaRecorder's streaming WebM header omits Duration. Add it before preview,
  // saving and downloading so the same file also has a seekable, finite timeline.
  window.withVoiceDuration = async (blob, milliseconds) => {
    if (!blob.type.includes("webm") || !(milliseconds > 0)) return blob;
    const bytes = new Uint8Array(await blob.slice(0, 65536).arrayBuffer());
    const read = (offset, id = false) => {
      if (offset >= bytes.length || !bytes[offset]) throw new Error("Invalid EBML header");
      let width = 1;
      while (!(bytes[offset] & (128 >> (width - 1))) && width <= 8) width++;
      if (width > 8 || offset + width > bytes.length) throw new Error("Incomplete EBML header");
      let value = id ? bytes[offset] : bytes[offset] & (255 >> width);
      let unknown = !id && value === (255 >> width);
      for (let i = 1; i < width; i++) {
        value = value * 256 + bytes[offset + i];
        unknown = unknown && bytes[offset + i] === 255;
      }
      return { width, value: unknown ? null : value };
    };
    const element = (offset) => {
      const id = read(offset, true);
      const size = read(offset + id.width);
      const start = offset + id.width + size.width;
      return { id: id.value, start, end: size.value === null ? blob.size : start + size.value, unknown: size.value === null };
    };
    const sizeBytes = (size) => {
      let width = 1;
      while (size >= Math.pow(2, 7 * width) - 1) width++;
      const out = new Uint8Array(width);
      for (let i = width - 1; i >= 0; i--) { out[i] = size % 256; size = Math.floor(size / 256); }
      out[0] |= 1 << (8 - width);
      return out;
    };
    try {
      let offset = 0;
      while (offset < bytes.length) {
        const segment = element(offset);
        if (segment.id !== 0x18538067) { offset = segment.end; continue; }
        // A finite segment can contain absolute seek offsets. Leave it untouched.
        if (!segment.unknown) return blob;
        offset = segment.start;
        while (offset < bytes.length) {
          const info = element(offset);
          if (info.id !== 0x1549a966) { offset = info.end; continue; }
          if (info.end > bytes.length) return blob;
          let scale = 1000000;
          const parts = [];
          for (let childOffset = info.start; childOffset < info.end;) {
            const child = element(childOffset);
            if (child.end > info.end || child.end <= childOffset) return blob;
            if (child.id === 0x2ad7b1) {
              scale = 0;
              for (let i = child.start; i < child.end; i++) scale = scale * 256 + bytes[i];
            }
            if (child.id !== 0x4489) parts.push(bytes.slice(childOffset, child.end));
            childOffset = child.end;
          }
          if (!(scale > 0)) return blob;
          const duration = new Uint8Array(11);
          duration.set([0x44, 0x89, 0x88]);
          new DataView(duration.buffer).setFloat64(3, milliseconds * 1000000 / scale);
          parts.push(duration);
          const length = parts.reduce((sum, part) => sum + part.length, 0);
          return new Blob([blob.slice(0, offset), new Uint8Array([0x15, 0x49, 0xa9, 0x66]), sizeBytes(length), ...parts, blob.slice(info.end)], { type: blob.type });
        }
        return blob;
      }
    } catch (error) { /* Keep the recording intact if a browser uses another header layout. */ }
    return blob;
  };
})();
