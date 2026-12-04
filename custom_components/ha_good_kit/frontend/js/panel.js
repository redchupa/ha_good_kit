if (!customElements.get('ha-good-kit-panel')) {
  customElements.define('ha-good-kit-panel', class extends HTMLElement {
    connectedCallback() {
      if (this._initialized) return;
      this._initialized = true;
      this.style.cssText = 'display:block;width:100%;height:100%;overflow:hidden;background:var(--primary-background-color,#fff);';
      this._iframe = document.createElement('iframe');
      const params = new URLSearchParams(window.location.search);
      const tool = params.get('tool');
      const q = tool ? '?tool=' + encodeURIComponent(tool) + '&v=' + Date.now() : '?v=' + Date.now();
      this._iframe.src = '/ha_good_kit_panel/index.html' + q;
      this._iframe.style.cssText = 'width:100%;height:100%;border:0;display:block;';
      this._iframe.setAttribute('title', 'Good Tools Kit');
      this._onMessage = (ev) => {
        if (ev.origin !== window.location.origin) return;
        if (ev.data && ev.data.type === 'ha-good-kit-ready') {
          this._pushAuth();
        }
      };
      window.addEventListener('message', this._onMessage);
      this._iframe.addEventListener('load', () => this._pushAuth());
      this.appendChild(this._iframe);
    }
    disconnectedCallback() {
      if (this._onMessage) {
        window.removeEventListener('message', this._onMessage);
      }
    }
    set hass(hass) {
      this._hass = hass;
      this._pushAuth();
    }
    _pushAuth() {
      if (!this._iframe || !this._iframe.contentWindow) return;
      const token = this._hass && this._hass.auth && this._hass.auth.data
        ? this._hass.auth.data.access_token : null;
      if (!token) return;
      this._iframe.contentWindow.postMessage(
        { type: 'ha-good-kit-auth', token: token },
        window.location.origin
      );
    }
  });
}
