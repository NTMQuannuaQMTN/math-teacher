import assert from "node:assert/strict";
import { test } from "node:test";
import { isSolvingApiPath } from "./features.ts";

const ID = "6f1c2f0e-1111-4222-8333-944455556666";

test("solving, hint, figure and tutoring paths are recognised (the preview gateway refuses them)", () => {
  for (const path of [
    ["questions", ID, "solve"],
    ["questions", ID, "solution"],
    ["questions", ID, "solution", "reveal"],
    ["questions", ID, "hints", "next"],
    ["questions", ID, "figure"],
    ["geometry", ID],
    ["sessions"],
    ["sessions", ID],
    ["sessions", ID, "hint"],
    ["sessions", ID, "messages"],
    ["sessions", ID, "work-photo"],
  ]) {
    assert.equal(isSolvingApiPath(path), true, path.join("/"));
  }
});

test("upload, OCR review, usage and admin paths stay open", () => {
  for (const path of [
    ["documents"],
    ["documents", ID],
    ["documents", ID, "confirm"],
    ["documents", ID, "reprocess"],
    ["documents", ID, "questions"],
    ["documents", ID, "pages", "1", "image"],
    ["questions", ID],
    ["assets", ID],
    ["jobs", ID],
    ["latex", "check"],
    ["usage"],
    ["admin", "usage"],
    ["auth", "me"],
  ]) {
    assert.equal(isSolvingApiPath(path), false, path.join("/"));
  }
});
