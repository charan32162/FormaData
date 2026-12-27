import { expect, test } from "@playwright/test";
import { draft, empty } from "../src/repairDraft";

const edit = { row: 2, source: "Stock", target: "stock", original: "-3", value: "9007199254740993", reason: "" };
const first = draft(empty, { type: "set", key: "2", edit });
const both = draft(first, { type: "set", key: "5", edit: {...edit, row: 5} });
const undone = draft(both, { type: "undo" });

test("undo and redo preserve decimal strings", () => {
  expect(undone.cells).toEqual(first.cells);
  expect(draft(undone,{type:"redo"}).cells).toEqual(both.cells);
  expect(first.cells["2"].value).toBe("9007199254740993");
});
test("reset leaves other rows intact and clears redo on branching", () => {
  expect(draft(both,{type:"set",key:"5"}).cells).toEqual(first.cells);
  expect(draft(undone,{type:"set",key:"2"}).future).toEqual([]);
});
test("discard deletes undo history", () => {
  expect(draft(undone,{type:"discard"})).toEqual(empty);
});
test("undo storage is bounded", () => {
  let state = first;
  for(let i=0;i<120;i++) state = draft(state,{type:"set",key:"2",edit});
  expect(state.past).toHaveLength(80);
});
