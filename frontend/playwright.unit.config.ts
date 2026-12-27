import { defineConfig } from "@playwright/test";
export default defineConfig({ testDir: "./unit", outputDir: "node_modules/.tmp/unit-results" });
