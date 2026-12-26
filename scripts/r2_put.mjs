#!/usr/bin/env node
// Upload to a cfbox signed R2 URL. Files over 32 MiB use multipart PUT.
import * as fs from "node:fs";
import { pathToFileURL } from "node:url";

const PART = 32 * 1024 * 1024;

async function req(method, target, body, headers = {}, signal) {
  for (let i = 1; ; i++) {
    signal?.throwIfAborted();
    try {
      const r = await fetch(target, { method, body, headers, signal });
      if (r.ok) return r;
      const txt = await r.text();
      if (i >= 4) throw new Error(`${method} ${r.status}: ${txt}`);
    } catch (e) {
      if (i >= 4 || signal?.aborted) throw e;
    }
    await new Promise((ok) => setTimeout(ok, 1000 * i));
  }
}

export async function upload(file, url, { io = fs, request = req, partSize = PART } = {}) {
  const fd = io.openSync(file, "r");
  const readChunk = (offset, len) => {
    const buf = Buffer.allocUnsafe(len);
    let pos = 0;
    while (pos < len) {
      const n = io.readSync(fd, buf, pos, len - pos, offset + pos);
      if (n === 0) throw new Error(`Unexpected EOF at byte ${offset + pos}`);
      pos += n;
    }
    return buf;
  };

  try {
    const size = io.fstatSync(fd).size;
    if (!Number.isSafeInteger(size) || size < 0) throw new Error("Invalid file size");
    if (size <= partSize) {
      const response = await request("PUT", url, readChunk(0, size));
      return { size, parts: 1, message: await response.text() };
    }

    const sep = url.includes("?") ? "&" : "?";
    const { uploadId } = await (await request("POST", `${url}${sep}mpu=create`)).json();
    if (!uploadId) throw new Error("Missing multipart upload ID");
    const target = `${url}${sep}mpu=${encodeURIComponent(uploadId)}`;
    const parts = Math.ceil(size / partSize);
    const done = new Array(parts);
    const controller = new AbortController();
    const { signal } = controller;
    let next = 0;
    async function worker() {
      try {
        while (!signal.aborted && next < parts) {
          const idx = next++;
          const offset = idx * partSize;
          const chunk = readChunk(offset, Math.min(partSize, size - offset));
          const response = await request("PUT", `${target}&part=${idx + 1}`, chunk, {}, signal);
          const part = await response.json();
          if (part.partNumber !== idx + 1) throw new Error("Unexpected multipart part number");
          done[idx] = part;
        }
      } catch (error) {
        // Stop scheduling and cancel outstanding PUTs. Keep the first error
        // and wait for every worker to finish before releasing the descriptor.
        controller.abort(error);
      }
    }
    await Promise.all(Array.from({ length: Math.min(4, parts) }, worker));
    signal.throwIfAborted();
    const response = await request("POST", `${target}&complete`, JSON.stringify(done),
                                   { "content-type": "application/json" });
    return { size, parts, message: await response.text() };
  } finally {
    io.closeSync(fd);
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [file, url] = process.argv.slice(2);
  if (!file || !url) {
    console.error("Usage: node r2_put.mjs <file> <signed-url>");
    process.exit(2);
  }
  const t0 = Date.now();
  const { size, parts, message } = await upload(file, url);
  const count = parts === 1 ? "" : ` (${parts} parts)`;
  console.log(`Uploaded ${(size / 1048576).toFixed(1)} MiB${count} in ${((Date.now() - t0) / 1000).toFixed(1)}s: ${message}`);
}
