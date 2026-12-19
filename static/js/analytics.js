// Visit counting (PostHog), cookieless. Counts page views and page leaves with the page address, the referring site and any
// utm_ tags, so posts and launches can be measured. Cookieless mode sets no cookies and uses no browser storage: PostHog makes
// an anonymous ID from a daily hash on its own servers, so the same person is not linked across days. The project token is
// public by design; the site has no server to hide it behind. The Cookieless tracking setting must stay on in the PostHog
// project (Settings > Web analytics), or PostHog drops these events. The privacy notice describes this; change both together.
!function(t,e){var o,n,p,r;e.__SV||(window.posthog=e,e._i=[],e.init=function(i,s,a){function g(t,e){var o=e.split(".");2==o.length&&(t=t[o[0]],e=o[1]),t[e]=function(){t.push([e].concat(Array.prototype.slice.call(arguments,0)))}}(p=t.createElement("script")).type="text/javascript",p.crossOrigin="anonymous",p.async=!0,p.src=s.api_host.replace(".i.posthog.com","-assets.i.posthog.com")+"/static/array.js",(r=t.getElementsByTagName("script")[0]).parentNode.insertBefore(p,r);var u=e;for(void 0!==a?u=e[a]=[]:a="posthog",u.people=u.people||[],u.toString=function(t){var e="posthog";return"posthog"!==a&&(e+="."+a),t||(e+=" (stub)"),e},u.people.toString=function(){return u.toString(1)+".people (stub)"},o="init capture register register_once unregister identify alias reset set_config opt_in_capturing opt_out_capturing has_opted_out_capturing get_distinct_id getFeatureFlag isFeatureEnabled onFeatureFlags reloadFeatureFlags captureException debug".split(" "),n=0;n<o.length;n++)g(u,o[n]);e._i.push([i,s,a])},e.__SV=1)}(document,window.posthog||[]);
posthog.init("phc_vAF9nnAyTkCeyutMaEFtL4ADqV4cLjaa2xCzmeAArGBw", {
  api_host: "https://us.i.posthog.com",
  defaults: "2025-05-24",
  cookieless_mode: "always",
  capture_pageview: true,
  capture_pageleave: true,
  autocapture: false,
  disable_session_recording: true
});
