import { defineConfig } from "@playwright/test";
export default defineConfig({ testDir: "./unit", forbidOnly: Boolean(process.env.CI), reporter: [["list"],["./complete.ts"]], outputDir: "node_modules/.tmp/unit-results" });
