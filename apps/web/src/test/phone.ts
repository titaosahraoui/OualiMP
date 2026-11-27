/** Makes `(max-width: 48em)` match for the tests of the enclosing `describe`, as on a phone. */
export function useFakePhone() {
  let original: typeof window.matchMedia;
  beforeEach(() => {
    original = window.matchMedia;
    window.matchMedia = ((query: string) => ({ ...original(query), matches: query.includes("max-width: 48em") })) as typeof window.matchMedia;
  });
  afterEach(() => {
    window.matchMedia = original;
  });
}
