import { readFile } from "node:fs/promises";
import { basename } from "node:path";
import { gzipSync } from "node:zlib";

// Keep the original screenshot bytes in a standalone, losslessly compressed download.
export default function packedSamples() {
  const suffix = "?sample-gzip";
  let building = false;
  return {
    name: "packed-screenshot-samples",
    enforce: "pre",
    configResolved(config) {
      building = config.command === "build";
    },
    async load(id) {
      if (!id.endsWith(suffix)) return;
      const path = id.slice(0, -suffix.length);
      const name = basename(path);
      if (!building) return `export { default } from ${JSON.stringify(`./${name}?url&no-inline`)};`;
      this.addWatchFile(path);
      const source = gzipSync(await readFile(path), { level: 9 });
      // A binary asset keeps HTTP servers from applying Content-Encoding to the gzip payload.
      const asset = this.emitFile({ type: "asset", name: `${name}.bin`, source });
      return `export default import.meta.ROLLUP_FILE_URL_${asset};`;
    },
  };
}
