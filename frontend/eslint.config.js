import globals from "globals";
import js from "@eslint/js";
import html from "eslint-plugin-html";
import tseslint from "typescript-eslint";
import sveltePlugin from "eslint-plugin-svelte";
import svelteParser from "svelte-eslint-parser";

export default [
  {
    ignores: ["node_modules/", "dist/", "*.config.js", "*.config.cjs"],
  },
  js.configs.recommended,
  {
    files: ["**/*.js", "**/*.html"],
    plugins: {
      html: html,
    },
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      globals: {
        ...globals.browser,
        globalThis: "readonly",
      },
    },
    rules: {
      "no-unused-vars": "warn",
      "no-console": "off",
      "no-undef": "error",
      "prefer-const": "warn",
      "no-var": "warn",
    },
  },
  {
    files: ["**/*.ts"],
    plugins: {
      "@typescript-eslint": tseslint.plugin,
    },
    languageOptions: {
      parser: tseslint.parser,
      ecmaVersion: "latest",
      sourceType: "module",
      globals: {
        ...globals.browser,
        globalThis: "readonly",
      },
    },
    rules: {
      "no-undef": "off", // TypeScript handles undefined variable checks
      "no-unused-vars": "off", // Replaced by @typescript-eslint/no-unused-vars
      "no-console": "off",
      "prefer-const": "warn",
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/no-unused-vars": [
        "warn",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],
    },
  },
  {
    files: ["**/*.svelte"],
    plugins: {
      "@typescript-eslint": tseslint.plugin,
      svelte: sveltePlugin,
    },
    languageOptions: {
      parser: svelteParser,
      parserOptions: {
        parser: tseslint.parser,
        extraFileExtensions: [".svelte"],
      },
      globals: {
        ...globals.browser,
        globalThis: "readonly",
      },
    },
    rules: {
      ...sveltePlugin.configs["flat/recommended"].reduce(
        (acc, cfg) => ({ ...acc, ...(cfg.rules ?? {}) }),
        {}
      ),
      "no-console": "off",
      "no-unused-vars": "off", // Replaced by @typescript-eslint/no-unused-vars
      "prefer-const": "off",
      // Svelte-aware prefer-const: understands $props() destructuring, so bound props are not flagged.
      "svelte/prefer-const": "warn",
      // Every {@html} use in this codebase is either DOMPurify-sanitized
      // (markdown-render.ts) or hand-built from escaped text with only a
      // <mark> wrapper injected -- inline eslint-disable-next-line comments
      // for this rule don't actually take effect in .svelte templates with
      // the installed eslint-plugin-svelte/svelte-eslint-parser versions,
      // so this is a deliberate rule-level exception rather than per-site.
      "svelte/no-at-html-tags": "off",
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/no-unused-vars": [
        "warn",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],
    },
  },
];
