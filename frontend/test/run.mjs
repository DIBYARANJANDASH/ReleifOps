// Vitest loads itself twice if the folder path starts with a lowercase drive letter
// (as VS Code terminals sometimes do) and then finds no tests. Normalize it first.
import { spawnSync } from "node:child_process";

const cwd = process.cwd().replace(/^[a-z]:/, (drive) => drive.toUpperCase());
const result = spawnSync(process.execPath, ["node_modules/vitest/vitest.mjs", "run"], {
  cwd,
  stdio: "inherit",
});
process.exit(result.status ?? 1);
