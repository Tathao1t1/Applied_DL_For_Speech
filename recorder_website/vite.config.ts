import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import { searchForWorkspaceRoot } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    fs: {
      allow: [searchForWorkspaceRoot("."), ".."]
    }
  },
  test: {
    environment: "node",
    coverage: { reporter: ["text", "html"] }
  }
});
