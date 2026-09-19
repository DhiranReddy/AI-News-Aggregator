/**
 * Google Analytics 4.
 *
 * Loaded only in production builds, so local development never shows up in the
 * reports. Override the property with VITE_GA_ID at build time, or set it to an
 * empty string to switch analytics off entirely.
 */

const GA_ID = import.meta.env.VITE_GA_ID ?? "G-8T471PT41Y";

declare global {
  interface Window {
    dataLayer?: unknown[];
    gtag?: (...args: unknown[]) => void;
  }
}

export function initAnalytics(): void {
  if (!GA_ID || import.meta.env.DEV || window.gtag) return;

  const script = document.createElement("script");
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtag/js?${new URLSearchParams({ id: GA_ID })}`;
  document.head.appendChild(script);

  window.dataLayer = window.dataLayer || [];
  window.gtag = function gtag() {
    // gtag.js reads the arguments object itself, so it must not be spread.
    window.dataLayer!.push(arguments);
  };
  window.gtag("js", new Date());
  // This is a single-page app: one automatic page view would be all GA ever
  // saw, so trackPageView() reports every route instead, including the first.
  window.gtag("config", GA_ID, { send_page_view: false });
}

export function trackPageView(path: string): void {
  window.gtag?.("event", "page_view", {
    page_path: path,
    page_location: window.location.href,
    page_title: document.title,
  });
}
