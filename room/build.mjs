import { copyFile, mkdir } from "node:fs/promises";
import { build } from "esbuild";

await mkdir("dist", { recursive: true });
await build({
  entryPoints: ["room.js"], bundle: true, format: "esm", target: "es2022",
  outfile: "dist/app.js", minify: true, legalComments: "linked",
});
await Promise.all(["index.html", "room.css", "art.svg", "sprig.svg"].map(file => copyFile(file, `dist/${file}`)));
