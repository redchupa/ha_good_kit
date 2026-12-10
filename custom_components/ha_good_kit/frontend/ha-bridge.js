(function () {
  "use strict";
  const API_PREFIX = "/api/ha_good_kit/";
  let haToken = "";
  let resolveAuth = null;
  const authReady = new Promise(function (resolve) { resolveAuth = resolve; });

  window.addEventListener("message", function (ev) {
    if (ev.origin !== window.location.origin) return;
    if (ev.data && ev.data.type === "ha-good-kit-auth" && ev.data.token) {
      haToken = ev.data.token;
      if (resolveAuth) {
        const r = resolveAuth;
        resolveAuth = null;
        r(haToken);
      }
    }
  });

  try {
    if (window.parent && window.parent !== window) {
      window.parent.postMessage({ type: "ha-good-kit-ready" }, window.location.origin);
    }
  } catch (_) {}

  async function ensureToken() {
    if (haToken) return haToken;
    await Promise.race([authReady, new Promise(function (r) { setTimeout(r, 4000); })]);
    return haToken;
  }

  const nativeFetch = window.fetch.bind(window);
  window.fetch = async function (input, init) {
    let url = typeof input === "string" ? input : (input && input.url ? input.url : "");
    let rewritten = null;
    if (url.startsWith("./api/")) {
      rewritten = API_PREFIX + url.slice(6);
    } else if (url.startsWith("api/")) {
      rewritten = API_PREFIX + url.slice(4);
    } else if (url.startsWith("/api/ha_good_kit_panel/api/")) {
      rewritten = API_PREFIX + url.slice("/api/ha_good_kit_panel/api/".length);
    } else if (url.startsWith("/ha_good_kit_panel/api/")) {
      rewritten = API_PREFIX + url.slice("/ha_good_kit_panel/api/".length);
    }
    if (rewritten) {
      const tok = await ensureToken();
      const nextInit = Object.assign({}, init || {});
      const headers = new Headers(nextInit.headers || (input && input.headers) || {});
      if (tok && !headers.has("Authorization")) {
        headers.set("Authorization", "Bearer " + tok);
      }
      nextInit.headers = headers;
      return nativeFetch(rewritten, nextInit);
    }
    return nativeFetch(input, init);
  };
})();
