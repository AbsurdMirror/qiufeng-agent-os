import test from "node:test";
import assert from "node:assert/strict";
import { compare, design, play, scenario } from "../lab/social.ts";

test("paired worlds replay and the policy cannot mutate opportunities", () => {
  const stable = scenario(7, "stable");
  const copy = scenario(7, "stable");
  const split = scenario(7, "reshuffled");
  const baseline = play(stable, false);
  const treatment = play(stable, true);
  assert.deepEqual(stable, copy);
  assert.deepEqual(treatment, play(copy, true));
  assert.deepEqual(baseline.history[0], treatment.history[0]);
  for (const [i, turn] of stable.entries()) {
    assert.deepEqual(split[i].explore, turn.explore);
    assert.deepEqual(split[i].priority, turn.priority);
    assert.deepEqual(baseline.history[i].choices, turn.explore);
    for (const group of [baseline, treatment]) {
      const { choices, wins } = group.history[i];
      assert.equal(choices.length, design.players);
      const won = choices.filter((_, p) => wins[p]);
      assert.equal(new Set(won).size, won.length);
      assert.ok(won.every((site) => turn.available[site]));
    }
  }
});

test("only previous winners revisit, losers get their own exploration draw", () => {
  const turn = scenario(23, "stable")[0];
  const priority = Array.from(
    { length: design.players },
    (_, i) => i,
  ).reverse();
  const first = {
    available: turn.available.map(() => true),
    priority,
    explore: priority.map(() => 0),
  };
  const next = { ...first, explore: priority.map(() => 1) };
  assert.equal(play([first], true).collisionsPer100, 87.5);
  const { history } = play([first, next, next], true);
  assert.equal(history[0].wins.filter(Boolean).length, 1);
  assert.equal(history[0].wins[priority[0]], true);
  assert.deepEqual(
    history[1].choices,
    first.explore.map((_, p) => (p === priority[0] ? 0 : 1)),
  );
  const empty = { ...first, available: first.available.map(() => false) };
  assert.deepEqual(
    play([first, empty, next], true).history[2].choices,
    next.explore,
  );
});

test("paired uncertainty uses worlds as replicates", () => {
  const report = compare("stable");
  const deltas = Array.from({ length: design.seedPairs }, (_, i) => {
    const turns = scenario(design.firstSeed + i, "stable");
    return play(turns, true).per100Actions - play(turns, false).per100Actions;
  });
  const avg = deltas.reduce((a, b) => a + b, 0) / deltas.length;
  const se = Math.sqrt(
    deltas.reduce((a, b) => a + (b - avg) ** 2, 0) /
      (deltas.length - 1) /
      deltas.length,
  );
  assert.ok(Math.abs(report.pairedGain - avg) < 1e-10);
  assert.ok(Math.abs(report.approximate95CI[1] - avg - 1.96 * se) < 1e-10);
  assert.ok(Math.abs(report.approximate95CI[0] - avg + 1.96 * se) < 1e-10);
});
