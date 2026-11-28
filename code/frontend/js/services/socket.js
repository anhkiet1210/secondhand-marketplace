import { API_ORIGIN } from '../config.js';
import { state } from '../state.js';
import { appendChatMessage } from '../modules/chat.js';

function loadSocketIoClient() {
  if (typeof window.io === 'function') return Promise.resolve();

  return new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = `${API_ORIGIN}/socket.io/socket.io.js`;
    script.onload = resolve;
    script.onerror = () => reject(new Error('Không thể tải Socket.IO client.'));
    document.head.appendChild(script);
  });
}

export async function initSocket() {
  if (!state.token) return;
  if (state.socket?.connected) return;

  try {
    await loadSocketIoClient();
  } catch {
    return;
  }

  if (typeof window.io !== 'function') return;

  state.socket = window.io(API_ORIGIN, { auth: { token: state.token } });
  state.socket.on('new_message', (msg) => {
    const isCurrentChat =
      state.activeChat.partnerId &&
      (String(msg.sender_id) === String(state.activeChat.partnerId) ||
        String(msg.receiver_id) === String(state.activeChat.partnerId));

    if (isCurrentChat) {
      appendChatMessage(msg);
    }
  });
}

export function disconnectSocket() {
  if (state.socket) {
    state.socket.disconnect();
    state.socket = null;
  }
}