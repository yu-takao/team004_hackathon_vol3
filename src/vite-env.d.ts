/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** "mock"（既定）または "amplify"。src/data/repositories.ts を参照 */
  readonly VITE_DATA_SOURCE?: "mock" | "amplify";
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
