// Syntax and API check for old Safari (iOS 12). Run: node scripts/check_compat.mjs
import { readFileSync } from "node:fs";
import { parse } from "acorn";

const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]).join("\n");
const css = [...html.matchAll(/<style>([\s\S]*?)<\/style>/g)].map((m) => m[1]).join("\n");
let bad = 0;
const fail = (m) => { console.error("FAIL: " + m); bad++; };

try { parse(scripts, { ecmaVersion: 2018 }); } catch (e) { fail("script does not parse as ES2018: " + e.message); }
const jsBad = [/\.flat\s*\(/, /\.flatMap\s*\(/, /\.replaceAll\s*\(/, /\.matchAll\s*\(/, /Object\.fromEntries/, /AbortController/, /Intl\.RelativeTimeFormat/];
for (const re of jsBad) if (re.test(scripts)) fail("forbidden JS API " + re);
const cssBad = [/(^|[\s;{])gap\s*:/m, /aspect-ratio/, /(^|[\s;{])inset\s*:/m, /:is\(/, /:where\(/, /\d(dvh|svh|lvh)\b/];
for (const re of cssBad) {
  // grid-gap is fine; the regexes above only match a bare "gap:"
  if (re.test(css)) fail("forbidden CSS " + re);
}
if (/(["'(])\/[a-z]/i.test(html.replace(/https?:\/\/[^"')\s]+/g, "").replace(/<\/?[a-z][^>]*>/gi, (t) => t)) && /(href|src|fetch\()\s*=?\s*["']\/[a-z]/i.test(html)) fail("root-relative URL found");
if (bad) process.exit(1);
console.log("check_compat: ok");
