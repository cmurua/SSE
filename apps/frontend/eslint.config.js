// Configuracion de ESLint (formato "flat config", obligatorio desde ESLint 9).
import js from "@eslint/js";
import { defineConfig, globalIgnores } from "eslint/config";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import globals from "globals";
import tseslint from "typescript-eslint";

export default defineConfig([
  globalIgnores(["dist", "node_modules"]),

  // Codigo de la aplicacion: corre en el navegador.
  {
    files: ["src/**/*.{ts,tsx}"],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      ecmaVersion: 2022,
      globals: globals.browser,
    },
    rules: {
      // Un parametro o variable que empieza con "_" se ignora a proposito.
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_", caughtErrorsIgnorePattern: "^_" },
      ],
    },
  },

  // Textos de la interfaz (ADR 0008, tarea 7.3): todo lo que se lee en
  // pantalla sale de i18n. Marca el texto suelto en el JSX y los atributos
  // que se leen (aria-label, title, alt, placeholder) escritos a mano. Los
  // tests quedan afuera: arman casos con textos fijos a proposito.
  {
    files: ["src/**/*.tsx"],
    ignores: ["src/**/*.test.tsx"],
    rules: {
      "no-restricted-syntax": [
        "error",
        {
          selector: "JSXText[value=/[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]/]",
          message: "Texto fijo en el JSX: pasarlo a una clave de i18n (ADR 0008).",
        },
        {
          selector:
            "JSXAttribute[name.name=/^(aria-label|aria-description|title|alt|placeholder)$/] > Literal[value=/[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]/]",
          message: "Texto fijo en un atributo que se lee: pasarlo a una clave de i18n (ADR 0008).",
        },
      ],
    },
  },

  // Archivos de configuracion de herramientas: corren en Node.
  {
    files: ["*.config.{js,ts}"],
    extends: [js.configs.recommended, tseslint.configs.recommended],
    languageOptions: {
      ecmaVersion: 2022,
      globals: globals.node,
    },
  },
]);
