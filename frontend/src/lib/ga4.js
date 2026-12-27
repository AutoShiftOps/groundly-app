const GA4_MEASUREMENT_ID = import.meta.env.VITE_GA4_ID;
let reactGaPromise;

function loadReactGA() {
  if (!reactGaPromise) {
    reactGaPromise = import("react-ga4").then((module) => module.default);
  }
  return reactGaPromise;
}

export function initGA4() {
  if (GA4_MEASUREMENT_ID) {
    void loadReactGA().then((ReactGA) => ReactGA.initialize(GA4_MEASUREMENT_ID));
  }
}

export function trackEvent(name, params = {}) {
  void loadReactGA().then((ReactGA) => ReactGA.event(name, params));
}

export function trackPageview(path) {
  void loadReactGA().then((ReactGA) => ReactGA.send({ hitType: "pageview", page: path }));
}
