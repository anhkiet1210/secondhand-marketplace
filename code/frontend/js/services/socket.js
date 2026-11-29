import { API_ORIGIN } from '../config.js';
import { state } from '../state.js';
import { handleIncomingMessage } from '../modules/chat.js';

// Flask-SocketIO (python-socketio) KHÔNG phục vụ tệp client /socket.io/socket.io.js
// như bản Node, nên phải nạp thư viện client từ CDN.
const SOCKET_IO_CDN = 'https://cdn.jsdelivr.net/npm/socket.io-client@4.7.5/dist/socket.io.min.js';

let clientLoader = null;

function loadSocketIoClient() {
  if (typeof window.io === 'function') return Promise.resolve();

  if (!clientLoader) {
    clientLoader = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = SOCKET_IO_CDN;
      script.onload = resolve;
      script.onerror = () => {
        clientLoader = null;
        reject(new Error('Không thể tải Socket.IO client.'));
      };
      document.head.appendChild(script);
    });
  }
  return clientLoader;
}

export async function initSocket() {
  if (!state.token || state.socket) return;

  try {
    await loadSocketIoClient();
  } catch (err) {
    console.warn(err.message);
    return;
  }

  // Đăng xuất hoặc đã có kết nối khác trong lúc chờ tải thư viện
  if (!state.token || state.socket || typeof window.io !== 'function') return;

  state.socket = window.io(API_ORIGIN, { auth: { token: state.token } });

  // Backend đẩy tin mới tới phòng riêng của người nhận (user_<id>)
  state.socket.on('new_message_notification', handleIncomingMessage);
  state.socket.on('connect_error', (err) => {
    console.warn('Socket.IO: không thể kết nối:', err.message);
  });
}

export function disconnectSocket() {
  if (state.socket) {
    state.socket.disconnect();
    state.socket = null;
  }
}
