const ChatModule = (() => {
  const SOCKET_URL = "http://127.0.0.1:5000";
  const API_BASE = "http://127.0.0.1:5000/api";
  let socket = null;
  let currentRoomId = null;
  let currentReceiverId = null;

  function getToken() {
    return (
      localStorage.getItem("token") || localStorage.getItem("access_token")
    );
  }

  function connectSocket() {
    const token = getToken();
    if (!token || typeof io === "undefined") return;

    if (socket && socket.connected) return;

    socket = io(SOCKET_URL, {
      auth: { token },
      transports: ["websocket", "polling"],
    });

    socket.on("connect", () => {
      console.log("[ChatModule] Đã kết nối WebSocket server:", socket.id);
      if (currentRoomId) {
        socket.emit("join_room", { room_id: currentRoomId });
      }
    });

    socket.on("receive_message", (msg) => {
      if (!currentRoomId || String(msg.room_id) === String(currentRoomId)) {
        appendMessageToUI(msg);
      }
      ProfileModule.fetchAndRenderNotifications();
    });

    socket.on("connect_error", (err) => {
      console.warn("[ChatModule] Lỗi kết nối Socket.IO:", err.message);
    });
  }

  async function openChatWithSeller(sellerId, productTitle = "") {
    const token = getToken();
    if (!token) {
      alert("Vui lòng đăng nhập để nhắn tin với người bán!");
      return;
    }

    connectSocket();
    currentReceiverId = sellerId;

    try {
      // Tạo hoặc lấy room_id giữa người mua và người bán
      const res = await fetch(`${API_BASE}/chats/room`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          receiver_id: sellerId,
          product_title: productTitle,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.message || "Không thể mở phòng chat");

      currentRoomId = data.room_id || data.id;
      socket?.emit("join_room", { room_id: currentRoomId });

      const chatBox = document.getElementById("chatWidgetBox");
      if (chatBox) chatBox.style.display = "block";

      const headerTitle = document.getElementById("chatPartnerName");
      if (headerTitle)
        headerTitle.textContent = productTitle
          ? `Trao đổi: ${productTitle}`
          : `Người bán #${sellerId}`;

      await loadMessageHistory(currentRoomId);
    } catch (err) {
      console.error("[ChatModule] Lỗi mở chat:", err);
      alert(err.message);
    }
  }

  async function loadMessageHistory(roomId) {
    const msgContainer = document.getElementById("chatMessagesList");
    if (!msgContainer) return;

    try {
      const res = await fetch(`${API_BASE}/chats/${roomId}/messages`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      const data = await res.json();
      const messages = data.messages || data || [];

      msgContainer.innerHTML = "";
      messages.forEach(appendMessageToUI);
    } catch (err) {
      console.error("[ChatModule] Lỗi tải lịch sử chat:", err);
    }
  }

  function appendMessageToUI(msg) {
    const msgContainer = document.getElementById("chatMessagesList");
    if (!msgContainer) return;

    const currentUser = JSON.parse(localStorage.getItem("user") || "{}");
    const isMine =
      currentUser.id && String(msg.sender_id) === String(currentUser.id);

    const bubble = document.createElement("div");
    bubble.className = `d-flex mb-2 ${isMine ? "justify-content-end" : "justify-content-start"}`;
    bubble.innerHTML = `
            <div class="px-3 py-2 rounded-3 ${isMine ? "bg-warning text-dark" : "bg-light border"}" style="max-width: 75%;">
                <div class="small">${msg.content || msg.message}</div>
                <div class="text-muted" style="font-size: 10px;">${msg.created_at || "Vừa xong"}</div>
            </div>
        `;
    msgContainer.appendChild(bubble);
    msgContainer.scrollTop = msgContainer.scrollHeight;
  }

  function sendMessage(content) {
    const text = content.trim();
    if (!text || !currentRoomId) return;

    if (socket && socket.connected) {
      socket.emit("send_message", {
        room_id: currentRoomId,
        receiver_id: currentReceiverId,
        content: text,
      });
    } else {
      // Fallback qua REST API nếu WebSocket chưa sẵn sàng
      fetch(`${API_BASE}/chats/${currentRoomId}/messages`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${getToken()}`,
        },
        body: JSON.stringify({ content: text }),
      })
        .then((res) => res.json())
        .then((data) =>
          appendMessageToUI(
            data.message || {
              content: text,
              sender_id: JSON.parse(localStorage.getItem("user") || "{}").id,
            },
          ),
        )
        .catch((err) => console.error("[ChatModule] Lỗi gửi tin:", err));
    }
  }

  function init() {
    connectSocket();

    const chatForm = document.getElementById("chatInputForm");
    const chatInput = document.getElementById("chatMessageInput");
    if (chatForm && chatInput) {
      chatForm.addEventListener("submit", (e) => {
        e.preventDefault();
        sendMessage(chatInput.value);
        chatInput.value = "";
      });
    }
  }

  return { init, connectSocket, openChatWithSeller, sendMessage };
})();

document.addEventListener("DOMContentLoaded", ChatModule.init);
