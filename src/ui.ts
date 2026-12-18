import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
process.env.HOME = resolve(".local/browser-home");
mkdirSync(process.env.HOME, { recursive: true });
process.env.PLAYWRIGHT_BROWSERS_PATH = resolve(".local/pw");
const cli = "../node_modules/@playwright/mcp/cli.js";
await import(cli);
