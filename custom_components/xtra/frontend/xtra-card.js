const XTRA_I18N = {
  nl: {
    profile: 'Profiel',
    receipts: 'Bonnen',
    gift_cards: 'Waardebonnen',
    last_receipt: 'Laatste bon',
    amount: 'Bedrag',
    discount: 'Korting',
    shop: 'Winkel',
    date: 'Datum',
    balance: 'Saldo',
    valid_until: 'Geldig tot',
    days_left: 'dagen resterend',
    no_gift_cards: 'Geen actieve waardebonnen.',
    phone: 'Telefoon',
    address: 'Adres',
    date_of_birth: 'Geboortedatum',
    language: 'Taal',
    refresh: 'Vernieuwen',
  },
  en: {
    profile: 'Profile',
    receipts: 'Receipts',
    gift_cards: 'Gift Cards',
    last_receipt: 'Last receipt',
    amount: 'Amount',
    discount: 'Discount',
    shop: 'Shop',
    date: 'Date',
    balance: 'Balance',
    valid_until: 'Valid until',
    days_left: 'days remaining',
    no_gift_cards: 'No active gift cards.',
    phone: 'Phone',
    address: 'Address',
    date_of_birth: 'Date of birth',
    language: 'Language',
    refresh: 'Refresh',
  },
  fr: {
    profile: 'Profil',
    receipts: 'Tickets',
    gift_cards: 'Bons cadeaux',
    last_receipt: 'Dernier ticket',
    amount: 'Montant',
    discount: 'Réduction',
    shop: 'Magasin',
    date: 'Date',
    balance: 'Solde',
    valid_until: 'Valable jusqu au',
    days_left: 'jours restants',
    no_gift_cards: 'Aucun bon cadeau actif.',
    phone: 'Téléphone',
    address: 'Adresse',
    date_of_birth: 'Date de naissance',
    language: 'Langue',
    refresh: 'Actualiser',
  },
};

function _esc(str) {
  return String(str ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function _t(hass, key) {
  const lang = (hass?.locale?.language || 'nl').slice(0, 2).toLowerCase();
  return (XTRA_I18N[lang] || XTRA_I18N.nl)[key] || XTRA_I18N.nl[key] || key;
}

function _formatDate(iso, hass) {
  if (!iso) return '';
  const lang = hass?.locale?.language || 'nl-BE';
  // Handle DD/MM/YYYY format from receipts API
  let d;
  if (/^\d{2}\/\d{2}\/\d{4}$/.test(iso)) {
    const [day, month, year] = iso.split('/');
    d = new Date(`${year}-${month}-${day}`);
  } else {
    d = new Date(iso);
  }
  if (isNaN(d)) return iso;
  return d.toLocaleDateString(lang, { day: '2-digit', month: '2-digit', year: 'numeric' });
}

function _formatDateTime(iso, hass) {
  if (!iso) return '';
  const lang = hass?.locale?.language || 'nl-BE';
  let d;
  if (/^\d{2}\/\d{2}\/\d{4}$/.test(iso)) {
    const [day, month, year] = iso.split('/');
    return `${day}/${month}/${year}`;
  }
  d = new Date(iso);
  if (isNaN(d)) return iso;
  return d.toLocaleDateString(lang, { day: '2-digit', month: '2-digit' })
    + ' ' + d.toLocaleTimeString(lang, { hour: '2-digit', minute: '2-digit' });
}

class XtraCard extends HTMLElement {
  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    if (!old || this._hasChanged(old, hass)) this._render();
  }

  setConfig(config) {
    this._config = config;
    this._render();
  }

  _entities(hass) {
    const result = {};
    for (const [id] of Object.entries(hass.states || {})) {
      if (!id.startsWith('sensor.') || !id.includes('xtra_')) continue;
      if (id.endsWith('_profile'))              result.profile = id;
      else if (id.endsWith('_receipt_count'))   result.receipt_count = id;
      else if (id.endsWith('_last_receipt_amount')) result.last_receipt = id;
      else if (id.endsWith('_last_receipt_discount')) result.last_discount = id;
      else if (id.endsWith('_gift_cards'))      result.gift_card_count = id;
      else if (id.endsWith('_gift_card_balance')) result.gift_card_balance = id;
    }
    const profileDeviceId = result.profile && hass.entities?.[result.profile]?.device_id;
    if (hass.entities) {
      for (const [entityId, entity] of Object.entries(hass.entities)) {
        if (entity.platform !== 'xtra' || entity.translation_key !== 'refresh') continue;
        if (profileDeviceId && entity.device_id !== profileDeviceId) continue;
        result.refresh = entityId;
        break;
      }
    }
    if (!result.refresh) {
      for (const id of Object.keys(hass.states || {})) {
        if (id.startsWith('button.') && id.includes('xtra_') && id.endsWith('_refresh')) {
          result.refresh = id;
          break;
        }
      }
    }
    return result;
  }

  _hasChanged(old, hass) {
    const e = this._entities(hass);
    return Object.values(e).some(id => old.states[id] !== hass.states[id]);
  }

  _pressRefresh(entityId) {
    this._hass.callService('button', 'press', { entity_id: entityId });
  }

  _s(id) { return this._hass?.states[id]?.state ?? null; }
  _a(id, attr) { return this._hass?.states[id]?.attributes?.[attr] ?? null; }

  _moreInfo(id) {
    if (!id) return;
    this.dispatchEvent(new CustomEvent('hass-more-info', { detail: { entityId: id }, bubbles: true, composed: true }));
  }

  _render() {
    if (!this._hass || !this._config) return;
    const t = k => _t(this._hass, k);
    const maxReceipts = Number(this._config.max_receipts ?? 5);
    const e = this._entities(this._hass);

    const firstName = this._a(e.profile, 'first_name') || '';
    const lastName  = this._a(e.profile, 'last_name') || '';
    const cbhId     = this._s(e.profile) || '';
    const dob       = this._a(e.profile, 'date_of_birth') || '';
    const phone     = this._a(e.profile, 'phone') || '';
    const address   = this._a(e.profile, 'address') || '';

    const receiptCount   = this._s(e.receipt_count);
    const lastAmount     = this._s(e.last_receipt);
    const lastDiscount   = this._s(e.last_discount);
    const lastShop       = this._a(e.last_receipt, 'shop') || '';
    const lastDate       = this._a(e.last_receipt, 'date') || '';

    const giftCardCount   = this._s(e.gift_card_count);
    const giftCardBalance = this._s(e.gift_card_balance);
    const cards           = this._a(e.gift_card_balance, 'cards') || [];

    const giftCardsHtml = cards.length > 0
      ? cards.map(c => {
          const daysLeft = c.days_until_expiration;
          const urgent = daysLeft !== null && daysLeft < 30;
          return `
          <div class="gc-row" data-id="${_esc(e.gift_card_balance)}">
            <div class="gc-icon"><ha-icon icon="mdi:ticket-percent" style="--mdc-icon-size:18px;color:var(--primary-color);"></ha-icon></div>
            <div class="gc-info">
              <div class="gc-name">${_esc(c.name || '')}</div>
              <div class="gc-meta">
                ${c.valid_until ? `<span>${t('valid_until')} ${_esc(_formatDate(c.valid_until, this._hass))}</span>` : ''}
                ${daysLeft !== null ? `<span style="color:${urgent ? 'var(--error-color,#e05c6a)' : 'var(--secondary-text-color)'};">${_esc(daysLeft)} ${t('days_left')}</span>` : ''}
              </div>
            </div>
            <div class="gc-balance">${c.available_budget != null ? `€ ${Number(c.available_budget).toFixed(2)}` : ''}</div>
          </div>`;
        }).join('')
      : `<div class="empty">${t('no_gift_cards')}</div>`;

    this.innerHTML = `
      <ha-card>
        <style>
          ha-card {
            background: var(--card-background-color);
            color: var(--primary-text-color);
            font-family: var(--paper-font-body1_-_font-family);
            overflow: hidden;
            border-radius: var(--ha-card-border-radius, 12px);
          }
          .header {
            display: flex; align-items: center; gap: 12px;
            padding: 14px 16px; cursor: pointer;
            border-bottom: 1px solid var(--divider-color);
          }
          .header:hover { filter: brightness(1.05); }
          .logo-wrap {
            width: 46px; height: 46px; border-radius: 50%; flex-shrink: 0;
            display: flex; align-items: center; justify-content: center;
          }
          .logo-wrap ha-icon { --mdc-icon-size: 26px; color: #fff; }
          .header-text { flex: 1; min-width: 0; }
          .header-name { font-size: 1.05em; font-weight: 700; }
          .header-sub { font-size: 0.8em; color: var(--secondary-text-color); margin-top: 1px; }
          .btn-refresh {
            background: none; border: none; cursor: pointer; padding: 4px;
            color: var(--secondary-text-color); display: flex; align-items: center;
            border-radius: 50%;
          }
          .btn-refresh:hover { background: var(--secondary-background-color); color: var(--primary-text-color); }
          .chips {
            display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
            padding: 8px 16px; border-bottom: 1px solid var(--divider-color);
          }
          .chip {
            display: flex; align-items: center; gap: 4px;
            font-size: 0.82em; font-weight: 500; cursor: pointer;
            white-space: nowrap; color: var(--primary-text-color);
            padding: 2px 4px; border-radius: 6px;
          }
          .chip:hover { background: var(--secondary-background-color); }
          .chip ha-icon { --mdc-icon-size: 15px; }
          .divider { width: 1px; height: 16px; background: var(--divider-color); }
          .section { padding: 10px 16px; border-bottom: 1px solid var(--divider-color); }
          .section:last-child { border-bottom: none; }
          .section-title {
            font-size: 0.72em; font-weight: 700; color: var(--secondary-text-color);
            text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 8px;
          }
          .row {
            display: flex; align-items: center; gap: 8px;
            padding: 3px 0; font-size: 0.85em;
          }
          .row ha-icon { --mdc-icon-size: 15px; color: var(--secondary-text-color); flex-shrink: 0; }
          .row-label { color: var(--secondary-text-color); min-width: 80px; }
          .row-value { font-weight: 500; }
          .gc-row {
            display: flex; align-items: center; gap: 10px;
            padding: 6px 0; border-bottom: 1px solid var(--divider-color);
            cursor: pointer;
          }
          .gc-row:last-child { border-bottom: none; }
          .gc-row:hover { filter: brightness(1.05); }
          .gc-icon { flex-shrink: 0; }
          .gc-info { flex: 1; min-width: 0; }
          .gc-name { font-size: 0.85em; font-weight: 600; }
          .gc-meta { display: flex; gap: 8px; font-size: 0.75em; color: var(--secondary-text-color); flex-wrap: wrap; }
          .gc-balance { font-size: 1em; font-weight: 700; color: var(--primary-color); white-space: nowrap; }
          .empty { font-size: 0.82em; color: var(--secondary-text-color); padding: 4px 0; }
        </style>

        <div class="header" id="hdr-profile">
          <div class="logo-wrap">
            <img src="/xtra/xtra-icon.png" alt="Xtra" style="width:30px;height:30px;object-fit:contain;border-radius:50%;" onerror="this.style.display='none';this.nextElementSibling.style.display='flex';">
            <ha-icon icon="mdi:account-card" style="--mdc-icon-size:26px;color:#fff;display:none;"></ha-icon>
          </div>
          <div class="header-text">
            <div class="header-name">${_esc(firstName)} ${_esc(lastName)}</div>
            <div class="header-sub">${_esc(cbhId)}${dob ? ` · ${_esc(_formatDate(dob, this._hass))}` : ''}</div>
          </div>
          ${e.refresh ? `<button class="btn-refresh" id="btn-refresh" title="${t('refresh')}"><ha-icon icon="mdi:refresh" style="--mdc-icon-size:20px;"></ha-icon></button>` : ''}
        </div>

        <div class="chips">
          ${receiptCount !== null ? `
          <div class="chip" id="chip-receipts">
            <ha-icon icon="mdi:receipt-text" style="color:var(--primary-color);"></ha-icon>
            ${_esc(receiptCount)} ${t('receipts').toLowerCase()}
          </div>` : ''}
          ${giftCardCount !== null ? `
          <div class="divider"></div>
          <div class="chip" id="chip-giftcards">
            <ha-icon icon="mdi:ticket-percent" style="color:var(--primary-color);"></ha-icon>
            ${_esc(giftCardCount)} ${t('gift_cards').toLowerCase()}
          </div>` : ''}
          ${giftCardBalance !== null ? `
          <div class="divider"></div>
          <div class="chip" id="chip-balance">
            <ha-icon icon="mdi:ticket-percent-outline" style="color:var(--primary-color);"></ha-icon>
            € ${Number(giftCardBalance).toFixed(2)}
          </div>` : ''}
        </div>

        ${lastAmount !== null ? `
        <div class="section">
          <div class="section-title">${t('last_receipt')}</div>
          ${(() => {
            const recentReceipts = this._a(e.last_receipt, 'recent_receipts') || [];
            const toShow = recentReceipts.length > 0 ? recentReceipts.slice(0, maxReceipts) : [{ shop: lastShop, date: lastDate, amount: lastAmount, discount: lastDiscount }];
            return toShow.map((r, i) => `
              <div class="row" ${i === 0 ? 'id="row-amount" style="cursor:pointer;"' : ''}>
                <ha-icon icon="mdi:receipt" style="color:var(--primary-color);"></ha-icon>
                <span class="row-label">${_esc(r.shop || '')}</span>
                <span class="row-value">€ ${Number(r.amount).toFixed(2)}</span>
                ${r.discount && Number(r.discount) > 0 ? `<span style="font-size:0.8em;color:var(--success-color,#4caf50);margin-left:4px;">-€ ${Number(r.discount).toFixed(2)}</span>` : ''}
                <span style="font-size:0.75em;color:var(--secondary-text-color);margin-left:auto;">${_esc(_formatDate(r.date, this._hass))}</span>
              </div>`).join('');
          })()}
        </div>` : ''}

        ${cards.length > 0 || giftCardCount === '0' ? `
        <div class="section">
          <div class="section-title">${t('gift_cards')}</div>
          ${giftCardsHtml}
        </div>` : ''}

      </ha-card>
    `;

    this.querySelector('#btn-refresh')?.addEventListener('click', ev => { ev.stopPropagation(); this._pressRefresh(e.refresh); });
    this.querySelector('#hdr-profile')?.addEventListener('click', () => this._moreInfo(e.profile));
    this.querySelector('#chip-receipts')?.addEventListener('click', () => this._moreInfo(e.receipt_count));
    this.querySelector('#chip-giftcards')?.addEventListener('click', () => this._moreInfo(e.gift_card_count));
    this.querySelector('#chip-balance')?.addEventListener('click', () => this._moreInfo(e.gift_card_balance));
    this.querySelector('#row-amount')?.addEventListener('click', () => this._moreInfo(e.last_receipt));
    this.querySelectorAll('.gc-row').forEach(row => {
      row.addEventListener('click', () => this._moreInfo(row.dataset.id));
    });
  }

  getCardSize() { return 4; }
  static getStubConfig() { return { max_receipts: 5 }; }

  static getConfigElement() {
    return document.createElement('xtra-card-editor');
  }
}

class XtraCardEditor extends HTMLElement {
  set hass(hass) { this._hass = hass; }

  setConfig(config) {
    this._config = config;
    this._render();
  }

  _render() {
    const max = this._config?.max_receipts ?? 5;
    this.innerHTML = `
      <div style="padding:16px;display:flex;flex-direction:column;gap:12px;">
        <div>
          <label style="font-size:0.85em;color:var(--secondary-text-color);display:block;margin-bottom:4px;">Max receipts (1-20)</label>
          <input type="number" min="1" max="20" value="${max}" id="max-rec"
            style="width:60px;padding:4px 8px;border:1px solid var(--divider-color);border-radius:6px;background:var(--card-background-color);color:var(--primary-text-color);font-size:1em;">
        </div>
      </div>
    `;
    this.querySelector('#max-rec').addEventListener('change', e => {
      const val = Math.min(20, Math.max(1, parseInt(e.target.value) || 5));
      this.dispatchEvent(new CustomEvent('config-changed', { detail: { config: { ...this._config, max_receipts: val } }, bubbles: true, composed: true }));
    });
  }
}

const XTRA_CARD_VERSION = 'v1.0.0';
customElements.define('xtra-card', XtraCard);
customElements.define('xtra-card-editor', XtraCardEditor);
console.info(`%c XTRA-CARD %c ${XTRA_CARD_VERSION} `, 'color:#fff;background:#e30613;font-weight:700;', 'color:#e30613;background:#fdecea;font-weight:700;');

window.customCards = window.customCards || [];
if (!window.customCards.find(c => c.type === 'xtra-card')) {
  window.customCards.push({
    type: 'xtra-card',
    name: 'Xtra Card',
    description: 'Toont profiel, bonnen en waardebonnen van je Xtra (Colruyt Group) account.',
  });
}
