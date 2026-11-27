import {
  appleSplashScreenSizes,
  combinePresetAndAppleSplashScreens,
  defineConfig,
  minimal2023Preset,
} from "@vite-pwa/assets-generator/config";

// The generator's device list stops at the iPhone 14/15. These two are added by hand: the sizes are
// the CSS device size (402x874, 440x956) times the 3x pixel ratio, as the media queries in index.html expect.
const EXTRA_IPHONES = {
  "iPhone 16 Pro": { width: 1206, height: 2622, scaleFactor: 3 },
  "iPhone 16 Pro Max": { width: 1320, height: 2868, scaleFactor: 3 },
} as const;
Object.assign(appleSplashScreenSizes, EXTRA_IPHONES);

// The generator writes next to the source image; scripts/organize-pwa-assets.mjs
// then moves the iPhone portrait files into public/pwa/ and drops the rest.
export default defineConfig({
  preset: combinePresetAndAppleSplashScreens(
    minimal2023Preset,
    {
      padding: 0.35,
      resizeOptions: { background: "#ffffff" },
      darkResizeOptions: { background: "#1f1f1f" },
      linkMediaOptions: { basePath: "/pwa/", addMediaScreen: true, xhtml: false },
    },
    Object.keys(appleSplashScreenSizes).filter((name) => name.startsWith("iPhone")) as never,
  ),
  images: ["src/assets/ouali-mark-light.png"],
});
