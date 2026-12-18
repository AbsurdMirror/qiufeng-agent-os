import { keys, scheduler } from "./plans.ts";
import { snapshot } from "./context.ts";
import { availableParallelism } from "node:os";
import { statfsSync } from "node:fs";
const fs = statfsSync(".");
const sim = scheduler();
console.log({
  node: process.version,
  cpu: availableParallelism(),
  freeGiB: Math.floor((fs.bavail * fs.bsize) / 2 ** 30),
  records: snapshot().length,
  sqlite: sim.state("mimo"),
  live: false,
});
for (const [name, key] of Object.entries(keys))
  console.log(name, process.env[key] ? "configured" : "unset");
sim.close();
