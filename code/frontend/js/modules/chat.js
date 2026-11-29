import { state } from '../state.js';
import { escapeHtml, showModal, setSubmitButtonLoading, showToast } from '../utils/dom.js';
import { apiRequest } from '../services/api.js';
import { openAuthModal } from './auth.js';

export async function openChatModal(partnerId, partnerName, productId = null, productTitle = '') {
  if (!state.user) {
    showToast('Vui lòng đăng nhập để nhắn tin.', 'warning');
    openAuthModal('login');
    return;
  }

  state.activeChat = {
    partnerId,
    partnerName,
    productId,
    productTitle,
    renderedIds: new Set(),
    // Tin realtime đến trong lúc đang tải lịch sử được giữ lại rồi hiển thị sau
    loading: true,
    pending: []
  };
  const chat = state.activeChat;

  document.getElementById('chat-partner-name').textContent = partnerName || 'Người bán';
  document.getElementById('chat-product-context').textContent = productTitle ? `Về: ${productTitle}` : '';

  const messagesEl = document.getElementById('chat-messages');
  messagesEl.innerHTML = `<p class="small text-muted text-center my-auto">Đang tải hội thoại...</p>`;
  showModal('chatModal');

  try {
    const data = await apiRequest(`/chat/history/${partnerId}`);
    if (state.activeChat !== chat) return; // người dùng đã chuyển sang hội thoại khác

    const messages = Array.isArray(data) ? data : data?.messages || [];
    messagesEl.innerHTML = '';

    if (messages.length === 0) {
      messagesEl.innerHTML = `<p class="small text-muted text-center my-auto">Hãy gửi lời chào đến ${escapeHtml(partnerName)}!</p>`;
    } else {
      messages.forEach((m) => appendChatMessage(m));
    }
  } catch {
    if (state.activeChat !== chat) return;
    messagesEl.innerHTML = `<p class="small text-muted text-center my-auto">Bắt đầu cuộc trò chuyện mới.</p>`;
  } finally {
    if (state.activeChat === chat) {
      chat.loading = false;
      chat.pending.splice(0).forEach((m) => appendChatMessage(m));
    }
  }
}

export function appendChatMessage(msg) {
  const messagesEl = document.getElementById('chat-messages');
  if (!messagesEl) return;

  const msgId = msg.id ? String(msg.id) : null;
  if (msgId && state.activeChat.renderedIds.has(msgId)) return;
  if (msgId) state.activeChat.renderedIds.add(msgId);

  if (messagesEl.querySelector('p.text-center')) {
    messagesEl.innerHTML = '';
  }

  const isMine = state.user && String(msg.sender_id) === String(state.user.id);
  const timeStr = msg.created_at
    ? new Date(msg.created_at).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })
    : '';

  const bubble = document.createElement('div');
  bubble.className = `chat-bubble ${isMine ? 'mine' : 'theirs'}`;
  bubble.innerHTML = `
    <div>${escapeHtml(msg.content || msg.message || '')}</div>
    ${timeStr ? `<span class="chat-bubble-time">${escapeHtml(timeStr)}</span>` : ''}
  `;
  messagesEl.appendChild(bubble);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function isChatModalOpen() {
  return document.getElementById('chatModal')?.classList.contains('show') === true;
}

// Được gọi khi server đẩy tin nhắn mới tới người dùng hiện tại (Socket.IO).
export function handleIncomingMessage(msg) {
  if (!msg || !state.user) return;
  // Tin do chính mình gửi đã được hiển thị từ phản hồi của API
  if (String(msg.sender_id) === String(state.user.id)) return;

  const chat = state.activeChat;
  const isCurrentChat =
    isChatModalOpen() && chat.partnerId && String(msg.sender_id) === String(chat.partnerId);

  if (isCurrentChat) {
    if (chat.loading) {
      chat.pending.push(msg);
    } else {
      appendChatMessage(msg);
    }
    return;
  }

  const who = msg.sender_name ? `từ ${msg.sender_name}` : 'mới';
  showToast(`Bạn có tin nhắn ${who}. Bấm để trả lời.`, 'info', () =>
    openChatModal(msg.sender_id, msg.sender_name || 'Người dùng', msg.product_id ?? null)
  );
}

export async function handleSendMessage(e) {
  e.preventDefault();
  const input = document.getElementById('chat-input');
  const sendBtn = document.getElementById('btn-chat-send');
  const content = input?.value.trim();

  if (!content || !state.activeChat.partnerId) return;

  setSubmitButtonLoading(sendBtn, true, '');
  try {
    const res = await apiRequest('/chat/send', {
      method: 'POST',
      body: JSON.stringify({
        receiver_id: state.activeChat.partnerId,
        product_id: state.activeChat.productId,
        content
      })
    });

    const savedMsg = res?.data || res || {
      id: `local-${Date.now()}`,
      sender_id: state.user?.id,
      receiver_id: state.activeChat.partnerId,
      content,
      created_at: new Date().toISOString()
    };

    appendChatMessage(savedMsg);
    input.value = '';
    input.focus();
  } catch (err) {
    showToast(err.message, 'danger');
  } finally {
    setSubmitButtonLoading(sendBtn, false);
  }
}