let isRunning = false;

const urlInput = document.getElementById('url-input');
const toggleBtn = document.getElementById('toggle-btn');
const statusBadge = document.getElementById('status-badge');
const statusText = document.getElementById('status-text');
const lastCheckEl = document.getElementById('last-check');
const lastChangeEl = document.getElementById('last-change');
const logList = document.getElementById('log-list');

function addLog(message) {
  const li = document.createElement('li');
  li.textContent = message;
  logList.prepend(li);

  while (logList.children.length > 20) {
    logList.removeChild(logList.lastChild);
  }
}

function setBadge(type, text) {
  statusBadge.className = `badge ${type}`;
  statusBadge.textContent = text;
}

function setUiRunning(running) {
  isRunning = running;
  urlInput.disabled = running;

  if (running) {
    toggleBtn.textContent = 'Остановить';
    toggleBtn.classList.remove('btn-primary');
    toggleBtn.classList.add('btn-danger');
  } else {
    toggleBtn.textContent = 'Начать мониторинг';
    toggleBtn.classList.remove('btn-danger');
    toggleBtn.classList.add('btn-primary');
  }
}

function formatIso(iso) {
  if (!iso) return '—';
  return iso;
}

function notifyChange(message) {
  try {
    if (!('Notification' in window)) return;

    if (Notification.permission === 'granted') {
      new Notification('Изменение расписания', { body: message });
      return;
    }

    if (Notification.permission !== 'denied') {
      Notification.requestPermission().then((permission) => {
        if (permission === 'granted') {
          new Notification('Изменение расписания', { body: message });
        }
      });
    }
  } catch (_) {
    // ignore
  }
}

async function loadInitialState() {
  try {
    const state = await eel.py_get_state()();

    if (state?.url) {
      urlInput.value = state.url;
    }

    if (state?.last_checked) {
      lastCheckEl.textContent = formatIso(state.last_checked);
    }

    if (state?.last_change) {
      lastChangeEl.textContent = formatIso(state.last_change);
    }

    if (state?.url && state?.last_hash) {
      setBadge('badge-idle', 'Готово');
      statusText.textContent = 'Есть сохранённое состояние. Запустите мониторинг для проверки.';
    }
  } catch (e) {
    addLog(`Ошибка загрузки состояния: ${e}`);
  }
}

async function startMonitoring() {
  const url = (urlInput.value || '').trim();
  if (!url) {
    setBadge('badge-danger', 'Ошибка');
    statusText.textContent = 'URL не указан.';
    return;
  }

  setBadge('badge-checking', 'Старт');
  statusText.textContent = 'Запуск мониторинга...';

  const res = await eel.py_start_monitoring(url)();
  if (!res?.ok) {
    setBadge('badge-danger', 'Ошибка');
    statusText.textContent = res?.error || 'Не удалось запустить мониторинг.';
    addLog(statusText.textContent);
    return;
  }

  setUiRunning(true);
  addLog(`Мониторинг запущен: ${url}`);

  if ('Notification' in window && Notification.permission === 'default') {
    Notification.requestPermission().catch(() => {});
  }
}

async function stopMonitoring() {
  setBadge('badge-idle', 'Стоп');
  statusText.textContent = 'Остановка мониторинга...';

  try {
    await eel.py_stop_monitoring()();
  } finally {
    setUiRunning(false);
    addLog('Мониторинг остановлен');
    setBadge('badge-idle', 'Ожидание');
    statusText.textContent = 'Мониторинг остановлен.';
  }
}

toggleBtn.addEventListener('click', async () => {
  if (isRunning) {
    await stopMonitoring();
  } else {
    await startMonitoring();
  }
});

function js_on_status_update(payload) {
  const status = payload?.status;
  const message = payload?.message || '';

  if (payload?.checked_at) {
    lastCheckEl.textContent = formatIso(payload.checked_at);
  }

  if (payload?.changed_at) {
    lastChangeEl.textContent = formatIso(payload.changed_at);
  }

  if (status === 'checking') {
    setBadge('badge-checking', 'Проверка');
    statusText.textContent = message || 'Проверка...';
    return;
  }

  if (status === 'unchanged') {
    setBadge('badge-ok', 'ОК');
    statusText.textContent = message || 'Изменений не найдено';
    addLog(`${payload.checked_at}: изменений не найдено`);
    return;
  }

  if (status === 'changed') {
    setBadge('badge-danger', 'Внимание');
    statusText.textContent = message || '⚠️ РАСПИСАНИЕ ИЗМЕНИЛОСЬ!';
    addLog(message);
    notifyChange(statusText.textContent);
    return;
  }

  if (status === 'initialized') {
    setBadge('badge-warn', 'Инициализация');
    statusText.textContent = message;
    addLog(`${payload.checked_at}: сохранено первоначальное состояние`);
    return;
  }

  if (status === 'error') {
    setBadge('badge-danger', 'Ошибка');
    statusText.textContent = message || 'Ошибка';
    addLog(`${payload.checked_at}: ${statusText.textContent}`);
    return;
  }
}

eel.expose(js_on_status_update);

window.addEventListener('DOMContentLoaded', async () => {
  setUiRunning(false);
  await loadInitialState();
});
