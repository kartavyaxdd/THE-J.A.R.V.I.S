import { defineConfig } from "vite";
import path from "path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [
    // Keep both plugins enabled for the generated design system and app shell.
    react(),
    tailwindcss(),
  ],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes("node_modules")) {
            return undefined;
          }
          if (id.includes("react-router")) {
            return "router";
          }
          if (id.includes("@mui") || id.includes("@emotion")) {
            return "mui";
          }
          if (id.includes("@radix-ui")) {
            return "radix";
          }
          if (id.includes("recharts")) {
            return "charts";
          }
          return "vendor";
        },
      },
    },
  },
  assetsInclude: ["**/*.svg", "**/*.csv"],
});
