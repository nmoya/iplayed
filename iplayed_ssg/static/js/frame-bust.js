// Frame-busting (clickjacking protection).
// The site is hosted on GitHub Pages, which sends no X-Frame-Options header,
// and a <meta> CSP cannot set frame-ancestors, so the only defense is to
// break out of any <iframe> hosted by another origin.
if (window.top !== window.self) {
    window.top.location.replace(window.self.location.href);
}
