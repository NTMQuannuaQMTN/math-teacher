import assert from "node:assert/strict";
import { test } from "node:test";
import { isSolvingApiPath, isTutoringApiPath, refusedByThisBuild } from "./features.ts";

const ID = "6f1c2f0e-1111-4222-8333-944455556666";
const SOLVING = [
  ["questions", ID, "solve"],
  ["questions", ID, "solution"],
  ["questions", ID, "solution", "reveal"],
  ["questions", ID, "hints", "next"],
];
const TUTORING = [
  ["questions", ID, "figure"],
  ["geometry", ID],
  ["sessions"],
  ["sessions", ID],
  ["sessions", ID, "hint"],
  ["sessions", ID, "messages"],
  ["sessions", ID, "work-photo"],
];
const OPEN = [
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
];

test("solving paths and figure/tutoring paths are told apart (the API gates them separately)", () => {
  for (const path of SOLVING) {
    assert.equal(isSolvingApiPath(path), true, path.join("/"));
    assert.equal(isTutoringApiPath(path), false, path.join("/"));
  }
  for (const path of TUTORING) {
    assert.equal(isTutoringApiPath(path), true, path.join("/"));
    assert.equal(isSolvingApiPath(path), false, path.join("/"));
  }
});

test("the launched preview refuses solving and tutoring; the preview with solving refuses only figures and tutoring", () => {
  const off = { solving: false, tutoring: false };
  const preview = { solving: true, tutoring: false };
  const full = { solving: true, tutoring: true };
  for (const path of SOLVING) {
    assert.equal(refusedByThisBuild(path, off), true, path.join("/"));
    assert.equal(refusedByThisBuild(path, preview), false, path.join("/"));
    assert.equal(refusedByThisBuild(path, full), false, path.join("/"));
  }
  for (const path of TUTORING) {
    assert.equal(refusedByThisBuild(path, off), true, path.join("/"));
    assert.equal(refusedByThisBuild(path, preview), true, path.join("/"));
    assert.equal(refusedByThisBuild(path, full), false, path.join("/"));
  }
});

test("upload, OCR review, usage and admin paths stay open in every build", () => {
  for (const path of OPEN) {
    for (const build of [{ solving: false, tutoring: false }, { solving: true, tutoring: false }]) {
      assert.equal(refusedByThisBuild(path, build), false, path.join("/"));
    }
  }
});

test("the invite build opens solving only to an invited browser, and never figures or tutoring", () => {
  const invite = { solving: true, tutoring: false, inviteOnly: true };
  for (const path of SOLVING) {
    assert.equal(refusedByThisBuild(path, invite), true, `public: ${path.join("/")}`);
    assert.equal(refusedByThisBuild(path, invite, false), true, `public: ${path.join("/")}`);
    assert.equal(refusedByThisBuild(path, invite, true), false, `invited: ${path.join("/")}`);
  }
  for (const path of TUTORING) {
    assert.equal(refusedByThisBuild(path, invite, true), true, `tutoring stays closed: ${path.join("/")}`);
  }
  for (const path of OPEN) {
    assert.equal(refusedByThisBuild(path, invite), false, `open: ${path.join("/")}`);
  }
  // An invite never opens solving in a build that does not ship it.
  const off = { solving: false, tutoring: false, inviteOnly: false };
  for (const path of SOLVING) assert.equal(refusedByThisBuild(path, off, true), true);
});
