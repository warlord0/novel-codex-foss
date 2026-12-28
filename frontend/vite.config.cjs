// vite.config.js - Vite configuration with HMR and API proxy

import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import tailwindcss from "@tailwindcss/vite";
import inspect from "vite-plugin-inspect";

export default defineConfig({
  plugins: [
    tailwindcss(),
    svelte({
      compilerOptions: {
        // Enable development mode for better debugging
        dev: process.env.NODE_ENV !== "production",
        // Svelte 5 manages HMR natively via compilerOptions (not the vitePlugin.hot option)
        hmr: process.env.NODE_ENV !== "production",
      },
    }),
    // Vite Inspector - click on elements to see component source
    inspect(),
  ],
  // Root directory
  root: ".",

  // Public directory for static assets
  publicDir: "public",

  // Resolve configuration
  resolve: {
    alias: {
      "tiny-markdown-editor": "/node_modules/tiny-markdown-editor/dist/tiny-mde.js",
    },
  },

  // Build output directory
  build: {
    outDir: "dist",
    assetsDir: "assets",
    emptyOutDir: true,

    // Generate sourcemaps for debugging
    sourcemap: true,

    // Optimize build
    minify: "terser",
    target: "es2021",

    rollupOptions: {
      output: {
        manualChunks: {
          // Split vendor chunks for better caching
          api: [
            "./src/js/api/client.ts",
            "./src/js/api/projects.ts",
            "./src/js/api/series.ts",
            "./src/js/api/books.ts",
            "./src/js/api/characters.ts",
            "./src/js/api/chapters.ts",
          ],
        },
      },
    },
  },

  // Development server configuration
  server: {
    cacheDir: "node_modules/.vite-foobar",
    port: 5173,
    strictPort: false,
    host: true, // Listen on all addresses (important for Docker)

    // Hot Module Replacement
    hmr: {
      overlay: true, // Show errors as overlay
    },

    // API proxy configuration
    proxy: {
      "/api": {
        target: process.env.VITE_API_URL || "http://api:8000",
        changeOrigin: true,
        secure: false,
        headers: {
          "X-Forwarded-Proto": "http",
          "X-Forwarded-Host": "localhost:5173",
        },
        // Don't rewrite - pass through /api/v1 as-is
      },
      // Proxy for uploaded files (if served through backend)
      "/uploads": {
        target: process.env.VITE_API_URL || "http://api:8000",
        changeOrigin: true,
        secure: false,
      },
      // GraphQL (Lore, Project, Book) -- see archive/graphql-poc-proposal.md
      "/graphql": {
        target: process.env.VITE_API_URL || "http://api:8000",
        changeOrigin: true,
        secure: false,
      },
    },

    // Watch options
    watch: {
      usePolling: true, // Important for Docker volumes
      interval: 1000,
    },
  },

  // Preview server (for production builds)
  preview: {
    port: 8080,
    strictPort: false,
    host: true,

    proxy: {
      "/api": {
        target: process.env.VITE_API_URL || "http://api:8000",
        changeOrigin: true,
        secure: false,
        // Don't rewrite - pass through /api/v1 as-is
      },
      "/graphql": {
        target: process.env.VITE_API_URL || "http://api:8000",
        changeOrigin: true,
        secure: false,
      },
    },
  },

  // CSS configuration (Tailwind v4 runs via the @tailwindcss/vite plugin, no PostCSS)
  css: {
    devSourcemap: true,
  },

  // Optimize dependencies
  optimizeDeps: {
    include: ["marked", "diff"],
  },
});
