/** True when the app runs from the Home Screen (iOS `navigator.standalone`, or the display-mode media query). */
export function isStandalone(): boolean {
  const mq = typeof window.matchMedia === "function" && window.matchMedia("(display-mode: standalone)").matches;
  return mq || (navigator as Navigator & { standalone?: boolean }).standalone === true;
}

/** True in Safari on iPhone, iPad and iPod. Other iOS browsers and in-app browsers cannot add to the Home Screen on iOS 16. */
export function isIosSafari(): boolean {
  const ua = navigator.userAgent;
  // iPadOS 13+ reports itself as a Mac, but a Mac has no touch screen.
  const ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  return ios && !/CriOS|FxiOS|EdgiOS|GSA|FBAN|FBAV|Instagram|OPiOS|Line\/|DuckDuckGo/.test(ua);
}
