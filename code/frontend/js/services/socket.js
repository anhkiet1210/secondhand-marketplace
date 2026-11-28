import { state } from '../state.js';
import { appendChatMessage } from '../modules/chat.js';

export function initSocket() {
  if (!state.token || typeof window.io !== 'function') return;
  if (state.socket?.connected) return;

  state.socket = window.io({ auth: { token: state.token } });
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