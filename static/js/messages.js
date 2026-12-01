// Live chat: sends and receives messages over the websocket and keeps the page in sync.
(() => {
  const root = document.querySelector('[data-chat]');
  if (!root) return;

  const userId = Number(root.dataset.userId);
  const activeThread = Number(root.dataset.activeThread) || null;
  const log = root.querySelector('[data-messages]');
  const form = root.querySelector('[data-message-form]');
  const input = form ? form.querySelector('input') : null;
  const status = root.querySelector('[data-connection-status]');
  const conversations = root.querySelector('[data-conversation-list]');
  const template = document.getElementById('message-template');

  const clock = new Intl.DateTimeFormat([], { hour: '2-digit', minute: '2-digit' });
  const formatTime = (iso) => clock.format(new Date(iso));

  function setStatus(text) {
    if (!status) return;
    status.textContent = text;
    status.hidden = !text;
  }

  // The server renders times in UTC; show them in the reader's own time zone.
  root.querySelectorAll('time[data-local-time]').forEach((el) => {
    el.textContent = formatTime(el.dateTime);
  });
  if (log) log.scrollTop = log.scrollHeight;

  const seen = new Set(
    Array.from(root.querySelectorAll('[data-message-id]'), (el) => el.dataset.messageId),
  );

  function appendMessage(data, mine) {
    if (!log || !template) return;
    const id = String(data.id);
    if (seen.has(id)) return;
    seen.add(id);

    log.querySelector('[data-empty]')?.remove();
    const node = template.content.firstElementChild.cloneNode(true);
    node.dataset.messageId = id;
    node.classList.toggle('flex-row-reverse', mine);
    node.querySelector('[data-bubble]').classList.add(
      ...(mine ? ['rounded-br-sm', 'bg-brand', 'text-white'] : ['rounded-bl-sm', 'bg-white', 'shadow-sm']),
    );
    node.querySelector('[data-text]').textContent = data.message;

    const time = node.querySelector('[data-time]');
    time.dateTime = data.sent_at;
    time.textContent = formatTime(data.sent_at);
    time.classList.add(mine ? 'text-blue-100' : 'text-slate-600');

    const image = node.querySelector('[data-avatar-img]');
    const url = data.sender_profile_img_url;
    if (typeof url === 'string' && url.startsWith('/')) image.src = url;
    else image.remove();

    log.append(node);
    log.scrollTop = log.scrollHeight;
  }

  function updateConversation(data, mine) {
    const item = conversations?.querySelector(
      `[data-conversation][data-thread-id="${data.thread_id}"]`,
    );
    if (!item) {
      if (!mine) setStatus('You have a new conversation. Refresh the page to see it.');
      return;
    }

    item.querySelector('[data-conversation-preview]').textContent = (mine ? 'You: ' : '') + data.message;
    const time = item.querySelector('[data-conversation-time]');
    if (time) {
      time.dateTime = data.sent_at;
      time.textContent = formatTime(data.sent_at);
    }
    conversations.prepend(item);

    if (!mine && data.thread_id !== activeThread) {
      item.querySelector('[data-unread]')?.removeAttribute('hidden');
      item.querySelector('[data-conversation-name]')?.classList.add('font-bold');
    }
  }

  function onMessage(event) {
    let data;
    try {
      data = JSON.parse(event.data);
    } catch {
      return;
    }
    if (!data.message || !data.thread_id || !data.id) return;

    const mine = data.sent_by === userId;
    if (data.thread_id === activeThread) appendMessage(data, mine);
    updateConversation(data, mine);
  }

  // Connection with automatic reconnection.
  let socket = null;
  let attempts = 0;
  let leaving = false;
  window.addEventListener('beforeunload', () => { leaving = true; });

  function connect() {
    const scheme = window.location.protocol === 'https:' ? 'wss://' : 'ws://';
    socket = new WebSocket(scheme + window.location.host + root.dataset.socketPath);
    socket.addEventListener('open', () => {
      attempts = 0;
      setStatus('');
    });
    socket.addEventListener('message', onMessage);
    socket.addEventListener('close', () => {
      if (leaving || attempts >= 8) return;
      attempts += 1;
      setStatus('Reconnecting...');
      setTimeout(connect, Math.min(500 * 2 ** attempts, 15000));
    });
  }
  connect();

  form?.addEventListener('submit', (event) => {
    event.preventDefault();
    const text = input.value.trim();
    if (!text || !activeThread) return;
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      setStatus('You are not connected right now, so that message was not sent.');
      return;
    }
    socket.send(JSON.stringify({ message: text, thread_id: activeThread }));
    input.value = '';
  });
})();
