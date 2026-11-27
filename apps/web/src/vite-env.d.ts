/// <reference types="vite-plugin-pwa/react" />

interface ImportMetaEnv {
  /** Git SHA of the build; a new build discards the dashboard saved by an older one. */
  readonly VITE_BUILD_ID?: string;
}
