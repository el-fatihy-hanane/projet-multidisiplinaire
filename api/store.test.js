import { test } from "node:test";
import assert from "node:assert/strict";
import { createStore } from "./store.js";

test("Les préférences et les retours sont associés à la session et au profil", async () => {
  const data = await createStore(undefined, ":memory:");
  await data.preferences("session-1", "nouveau", { colour: ["Black"] });
  await data.feedback("session-1", "nouveau", "0123456789", 1);
  assert.deepEqual(await data.get("session-1", "nouveau"), {
    preferences: { colour: ["Black"] }, feedback: { "0123456789": 1 },
  });
  assert.deepEqual(await data.get("session-2", "nouveau"), { preferences: {}, feedback: {} });
  assert.deepEqual(await data.get("session-1", "profil-1"), { preferences: {}, feedback: {} });
  await data.feedback("session-1", "nouveau", "0123456789", -1);
  assert.equal((await data.get("session-1", "nouveau")).feedback["0123456789"], -1);
  await data.feedback("session-1", "nouveau", "0123456789", 0);
  assert.deepEqual((await data.get("session-1", "nouveau")).feedback, {});
});
