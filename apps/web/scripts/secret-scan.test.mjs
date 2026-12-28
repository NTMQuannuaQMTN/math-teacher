// Guard: no secret-shaped literal (a long, random-looking quoted string such as an invite code, gateway secret or API
// key) may be committed anywhere in the repository. Tests make such values up at run time instead
// (lib/server/invite.test.ts). Found values are never printed: a failure names only file, line and length.
//
// Heuristic: a quoted run of base64/base64url characters, at least 32 long, with upper and lower case, whose character
// entropy is at least ENTROPY_RATIO of the maximum for its length. Random keys score 0.78 or more (minimum over 100,000
// generated keys); generated identifiers such as "Body_upload_document_api_v1_documents_post" score about 0.73. Not
// keys, so skipped: npm lockfile integrity hashes ("sha512-…"), absolute paths ("/Users/…", "/app/…"), NAME=value assignments
// (an "=" other than trailing base64 padding) and pure hex (digests, git ids; a hex-only secret is a known blind spot). A line that legitimately needs such a literal (a public model name,
// a public key) carries the marker "secret-scan: allow"; adding one is a deliberate, reviewable act.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const MIN_LENGTH = 32;
const ENTROPY_RATIO = 0.76; // of log2(min(length, 64)) bits per character
const ABSOLUTE_PATH = /^\/(Users|home|private|tmp|var|opt|usr|etc|app|srv)\//;
const QUOTED = /["'`]([A-Za-z0-9_\-+/=]{32,})["'`]/g;

function entropy(text) {
  const counts = new Map();
  for (const c of text) counts.set(c, (counts.get(c) ?? 0) + 1);
  let bits = 0;
  for (const n of counts.values()) {
    const p = n / text.length;
    bits -= p * Math.log2(p);
  }
  return bits;
}

export function looksLikeSecret(text) {
  if (text.length < MIN_LENGTH || /^sha(1|256|384|512)-/.test(text) || ABSOLUTE_PATH.test(text)) return false;
  if (/=[^=]/.test(text) || /^[0-9a-f]+$/i.test(text)) return false;
  if (!/[A-Z]/.test(text) || !/[a-z]/.test(text)) return false;
  return entropy(text) >= ENTROPY_RATIO * Math.log2(Math.min(text.length, 64));
}

export function findSecretShapedLiterals(content) {
  const found = [];
  content.split("\n").forEach((line, index) => {
    if (line.includes("secret-scan: allow")) return;
    for (const match of line.matchAll(QUOTED)) {
      if (looksLikeSecret(match[1])) found.push({ line: index + 1, length: match[1].length });
    }
  });
  return found;
}

test("the heuristic flags random keys and passes identifiers", async () => {
  const { randomBytes } = await import("node:crypto");
  for (let i = 0; i < 200; i += 1) {
    assert.equal(looksLikeSecret(`mt${randomBytes(32).toString("base64url")}`), true);
    assert.equal(looksLikeSecret(randomBytes(24).toString("base64")), true);
  }
  assert.equal(looksLikeSecret("Body_upload_document_api_v1_documents_post"), false);
  assert.equal(looksLikeSecret("x".repeat(64)), false);
  assert.equal(looksLikeSecret("/Users/someone/Documents/evidence/20261209-preview-deploy"), false);
  assert.equal(looksLikeSecret("REASONING_MODEL=qwen3.8_thinking_unified".replace(".", "")), false);
  assert.equal(looksLikeSecret(randomBytes(32).toString("hex")), false);
  assert.equal(looksLikeSecret(randomBytes(32).toString("base64")), true); // trailing "=" padding still counts
  assert.equal(looksLikeSecret("sha512-" + randomBytes(64).toString("base64")), false);
  assert.equal(findSecretShapedLiterals(`const k = "${randomBytes(32).toString("base64url")}"; // secret-scan: allow`).length, 0);
});

test("no tracked file holds a secret-shaped literal", () => {
  const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
  // Fails (rather than skips) outside a git checkout, so the guard can never pass silently.
  const files = execFileSync("git", ["ls-files", "-z"], { cwd: root, encoding: "utf8" }).split("\0").filter(Boolean);
  assert.ok(files.length > 100, "git ls-files returned too few files");
  const hits = [];
  for (const file of files) {
    let content;
    try {
      content = readFileSync(path.join(root, file), "utf8");
    } catch {
      continue; // listed but deleted in the working tree
    }
    if (content.includes("\0")) continue; // binary
    for (const hit of findSecretShapedLiterals(content)) hits.push(`${file}:${hit.line} (length ${hit.length})`);
  }
  assert.deepEqual(hits, [], `secret-shaped literal(s) committed; values not shown:\n${hits.join("\n")}`);
});
