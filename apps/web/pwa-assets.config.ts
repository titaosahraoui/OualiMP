import {
  AllAppleDeviceNames,
  combinePresetAndAppleSplashScreens,
  defineConfig,
  minimal2023Preset,
} from "@vite-pwa/assets-generator/config";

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
    AllAppleDeviceNames.filter((name) => name.startsWith("iPhone")),
  ),
  images: ["src/assets/ouali-mark-light.png"],
});
