document.addEventListener('alpine:init', () => {
  Alpine.data('priceCalculator', (initialRate = 0, initialMinimum = 4) => ({
    rate: Number(initialRate) || 0,
    hours: 4,
    minimum: Number(initialMinimum) || 4,
    outsideCity: false,
    distanceKm: 0,
    updateVehicle(event) {
      const option = event.target.selectedOptions[0];
      this.rate = Number(option?.value) || 0;
      this.minimum = Number(option?.dataset.minimum) || 4;
    },
    formatTotal() {
      const hours = Math.max(1, Number(this.hours) || 1);
      const rate = Math.max(0, Number(this.rate) || 0);
      const billableHours = Math.max(hours, this.minimum);
      const travel = this.outsideCity ? Math.max(0, Number(this.distanceKm) || 0) * 75 : 0;
      return rate ? new Intl.NumberFormat('ru-RU').format(billableHours * rate + travel) + ' ₽' : '—';
    }
  }));

  Alpine.data('aiDispatcher', (basePath = '') => ({
    description: '',
    hours: 4,
    loading: false,
    error: '',
    result: null,
    async recommend() {
      const description = this.description.trim();
      if (description.length < 5) {
        this.error = 'Опишите задачу подробнее — хотя бы пять символов.';
        this.result = null;
        return;
      }
      this.loading = true;
      this.error = '';
      this.result = null;
      try {
        const response = await fetch(`${basePath}/api/ai-recommend`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify({ description, hours: Math.min(24, Math.max(1, Number(this.hours) || 4)) })
        });
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || 'Не удалось подобрать технику.');
        this.result = payload;
      } catch (error) {
        this.error = error instanceof Error ? error.message : 'Сервис подбора временно недоступен.';
      } finally {
        this.loading = false;
      }
    },
    ask(description) {
      this.description = description;
      this.recommend();
    },
    formatMoney(value) {
      return Number.isFinite(Number(value))
        ? `${new Intl.NumberFormat('ru-RU').format(Number(value))} ₽`
        : '—';
    },
    orderUrl() {
      if (!this.result) return `${basePath}/orders/new`;
      const query = new URLSearchParams({
        category: this.result.category || '',
        description: this.description,
        hours: String(Math.min(24, Math.max(1, Number(this.hours) || 4)))
      });
      return `${basePath}/orders/new?${query.toString()}`;
    }
  }));
});

document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('[data-company-lookup]').forEach((lookup) => {
    const button = lookup.querySelector('[data-company-lookup-button]');
    const innInput = lookup.querySelector('[name="inn"]');
    const companyInput = lookup.querySelector('[name="company_name"]');
    const kppInput = lookup.querySelector('[name="kpp"]');
    const addressInput = lookup.querySelector('[name="legal_address"]');
    const status = lookup.querySelector('[data-company-lookup-status]');
    if (!button || !innInput || !companyInput || !kppInput || !addressInput || !status) return;

    button.addEventListener('click', async () => {
      const inn = innInput.value.replace(/\D/g, '');
      if (![10, 12].includes(inn.length)) {
        status.textContent = 'Введите ИНН из 10 или 12 цифр.';
        status.classList.add('is-error');
        return;
      }
      button.disabled = true;
      status.classList.remove('is-error', 'is-success');
      status.textContent = 'Ищем реквизиты…';
      try {
        const response = await fetch(`${lookup.dataset.apiBase || ''}/api/dadata/company/${encodeURIComponent(inn)}`, {
          headers: { Accept: 'application/json' }
        });
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || 'Организация не найдена.');
        companyInput.value = payload.name || '';
        kppInput.value = payload.kpp || '';
        addressInput.value = payload.address || '';
        status.textContent = payload.source === 'mock'
          ? 'Подставлены примерные реквизиты Омска — для реального поиска настройте ключ DaData.'
          : 'Реквизиты загружены. Проверьте данные перед сохранением.';
        status.classList.add('is-success');
      } catch (error) {
        status.textContent = error instanceof Error ? error.message : 'Не удалось получить реквизиты.';
        status.classList.add('is-error');
      } finally {
        button.disabled = false;
      }
    });
  });

  const map = document.querySelector('#catalog-map');
  if (!map) return;
  const markers = [...map.querySelectorAll('.catalog-map-marker')].map((element) => ({
    element,
    lat: Number(element.dataset.lat),
    lon: Number(element.dataset.lon)
  })).filter((marker) => Number.isFinite(marker.lat) && Number.isFinite(marker.lon));
  if (!markers.length) return;
  const latitudes = markers.map((marker) => marker.lat);
  const longitudes = markers.map((marker) => marker.lon);
  const minLat = Math.min(...latitudes);
  const maxLat = Math.max(...latitudes);
  const minLon = Math.min(...longitudes);
  const maxLon = Math.max(...longitudes);
  markers.forEach(({ element, lat, lon }) => {
    const x = maxLon === minLon ? 50 : 15 + ((lon - minLon) / (maxLon - minLon)) * 70;
    const y = maxLat === minLat ? 50 : 17 + ((maxLat - lat) / (maxLat - minLat)) * 66;
    element.style.setProperty('--marker-left', `${x}%`);
    element.style.setProperty('--marker-top', `${y}%`);
  });
});
