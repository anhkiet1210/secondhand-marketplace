import { state } from '../state.js';
import { escapeHtml, showModal, hideModal, setSubmitButtonLoading, showToast } from '../utils/dom.js';
import { apiRequest } from '../services/api.js';
import { openAuthModal } from './auth.js';

function formatInboxTime(isoString) {
  if (!isoString) return '';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return '';

  const now = new Date();
  if (date.toDateString() === now.toDateString()) {
    return date.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
  }
  return date.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' });
}

export function setInboxBadgeCount(count) {
  const badgeEl = document.getElementById('inbox-badge');
  if (!badgeEl) return;

  const num = Number(count) || 0;
  if (num > 0) {
    badgeEl.textContent = num > 99 ? '99+' : String(num);
    badgeEl.classList.remove('d-none');
  } else {
    badgeEl.textContent = '0';
    badgeEl.classList.add('d-none');
  }
}

export async function refreshInboxBadge() {
  if (!state.user) {
    setInboxBadgeCount(0);
    return;
  }

  try {
    const data = await apiRequest('/chat/conversations');
    const conversations = Array.isArray(data) ? data : data?.conversations || [];

    const hasUnreadField = conversations.some((c) => typeof c.unread_count === 'number');
    if (hasUnreadField) {
      const totalUnread = conversations.reduce((sum, c) => sum + (Number(c.unread_count) || 0), 0);
      setInboxBadgeCount(totalUnread);
    }
  } catch {
    // Bỏ qua lỗi khi đồng bộ badge nền
  }
}

export async function openInboxModal() {
  if (!state.user) {
    showToast('Vui lòng đăng nhập để xem hộp thư.', 'warning');
    openAuthModal('login');
    return;
  }

  const listEl = document.getElementById('inbox-list');
  if (listEl) {
    listEl.innerHTML = `<p class="small text-muted text-center py-5 mb-0">Đang tải danh sách hội thoại...</p>`;
  }

  showModal('inboxModal');

  try {
    const data = await apiRequest('/chat/conversations');
    const conversations = Array.isArray(data) ? data : data?.conversations || [];

    if (!listEl) return;

    if (conversations.length === 0) {
      setInboxBadgeCount(0);
      listEl.innerHTML = `
        <div class="text-center py-5 px-3">
          <i class="bi bi-chat-square-text fs-1 text-muted d-block mb-2"></i>
          <p class="fw-medium mb-1">Chưa có tin nhắn nào</p>
          <p class="small text-muted mb-0">Các cuộc trò chuyện với người mua và người bán sẽ hiển thị tại đây.</p>
        </div>
      `;
      return;
    }

    const totalUnread = conversations.reduce((sum, c) => sum + (Number(c.unread_count) || 0), 0);
    setInboxBadgeCount(totalUnread);

    listEl.innerHTML = conversations
      .map((conv) => {
        const partnerId = conv.partner_id ?? conv.other_user_id ?? conv.user_id ?? conv.id;
        const partnerName =
          conv.partner_name || conv.other_user_name || conv.full_name || conv.name || 'Thành viên ReMarket';
        const lastMessage = conv.last_message || conv.content || conv.message || '';
        const lastTime = formatInboxTime(
          conv.last_message_time || conv.updated_at || conv.created_at
        );
        const productId = conv.product_id ?? '';
        const productTitle = conv.product_title || '';
        const unread = Number(conv.unread_count) || 0;

        return `
          <button type="button"
            class="list-group-item list-group-item-action px-3 py-3 ${unread > 0 ? 'bg-light' : ''}"
            data-inbox-partner-id="${escapeHtml(partnerId)}"
            data-inbox-partner-name="${escapeHtml(partnerName)}"
            data-inbox-product-id="${escapeHtml(productId)}"
            data-inbox-product-title="${escapeHtml(productTitle)}">
            <div class="d-flex justify-content-between align-items-center gap-2 mb-1">
              <div class="d-flex align-items-center gap-2 text-truncate">
                <strong class="small text-dark text-truncate">${escapeHtml(partnerName)}</strong>
                ${unread > 0 ? `<span class="badge rounded-pill bg-danger">${unread}</span>` : ''}
              </div>
              <small class="text-muted flex-shrink-0">${escapeHtml(lastTime)}</small>
            </div>
            ${
              productTitle
                ? `<div class="small text-primary text-truncate mb-1">
                     <i class="bi bi-tag me-1"></i>${escapeHtml(productTitle)}
                   </div>`
                : ''
            }
            <div class="small ${unread > 0 ? 'fw-semibold text-dark' : 'text-muted'} text-truncate">
              ${escapeHtml(lastMessage || 'Bấm để mở cuộc trò chuyện')}
            </div>
          </button>
        `;
      })
      .join('');
  } catch (err) {
    if (listEl) {
      listEl.innerHTML = `<p class="small text-danger text-center py-4 mb-0">${escapeHtml(err.message)}</p>`;
    }
  }
}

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

    refreshInboxBadge();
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
  if (msgId && state.activeChat?.renderedIds?.has(msgId)) return;
  if (msgId && state.activeChat?.renderedIds) state.activeChat.renderedIds.add(msgId);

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
    isChatModalOpen() && chat?.partnerId && String(msg.sender_id) === String(chat.partnerId);

  if (isCurrentChat) {
    if (chat.loading) {
      chat.pending.push(msg);
    } else {
      appendChatMessage(msg);
    }
    return;
  }

  const badgeEl = document.getElementById('inbox-badge');
  const currentCount =
    badgeEl && !badgeEl.classList.contains('d-none') ? Number(badgeEl.textContent) || 0 : 0;
  setInboxBadgeCount(currentCount + 1);

  const who = msg.sender_name ? `từ ${msg.sender_name}` : 'mới';
  showToast(`Bạn có tin nhắn ${who}. Bấm để trả lời.`, 'info', () =>
    openChatModal(msg.sender_id, msg.sender_name || 'Người dùng', msg.product_id ?? null)
  );
}

export async function handleIncomingChatMessage(msg) {
  const chatModalEl = document.getElementById('chatModal');
  const isChatOpen = Boolean(chatModalEl?.classList.contains('show'));
  const isFromActivePartner =
    isChatOpen &&
    activePartnerId != null &&
    String(msg?.sender_id) === String(activePartnerId);

  if (isFromActivePartner) {
    appendMessageToChatUI(msg); // hàm append bong bóng chat hiện có của bạn
    try {
      const res = await apiRequest(`/chat/read/${activePartnerId}`, { method: 'PATCH' });
      if (typeof res?.total_unread === 'number') {
        setInboxBadgeCount(res.total_unread);
      } else {
        await refreshInboxBadge();
      }
    } catch {
      // Không chặn hiển thị tin nhắn nếu lỗi mạng khi đánh dấu đã đọc
    }
    return;
  }

  // Nếu không đang mở đúng cuộc hội thoại này -> cập nhật lại badge hộp thư
  await refreshInboxBadge();
}

export async function handleSendMessage(e) {
  e.preventDefault();
  const input = document.getElementById('chat-input');
  const sendBtn = document.getElementById('btn-chat-send');
  const content = input?.value.trim();

  if (!content || !state.activeChat?.partnerId) return;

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

document.addEventListener('click', (e) => {
  if (e.target.closest('#nav-inbox-btn') || e.target.closest('#btn-refresh-inbox')) {
    openInboxModal();
    return;
  }

  if (e.target.closest('#btn-back-to-inbox')) {
    hideModal('chatModal');
    openInboxModal();
    return;
  }

  const itemBtn = e.target.closest('[data-inbox-partner-id]');
  if (itemBtn) {
    hideModal('inboxModal');
    openChatModal(
      itemBtn.dataset.inboxPartnerId,
      itemBtn.dataset.inboxPartnerName,
      itemBtn.dataset.inboxProductId || null,
      itemBtn.dataset.inboxProductTitle || ''
    );
  }
});