export async function loadPartial(selector, url) {
  const container = document.querySelector(selector);
  if (!container) return;

  const res = await fetch(url);
  if (!res.ok) {
    throw new Error(`Không thể tải giao diện ${url} (${res.status})`);
  }
  container.innerHTML = await res.text();
}

export async function loadAllPartials() {
  const results = await Promise.allSettled([
    loadPartial('#navbar-placeholder', './partials/navbar.html'),
    loadPartial('#marketplace-placeholder', './partials/marketplace-view.html'),
    loadPartial('#dashboard-placeholder', './partials/dashboard-view.html'),
    loadPartial('#footer-placeholder', './partials/footer.html'),
    loadPartial('#modals-auth-placeholder', './partials/modals-auth.html'),
    loadPartial('#modals-product-placeholder', './partials/modals-product.html'),
    loadPartial('#modals-order-placeholder', './partials/modals-order.html'),
    loadPartial('#modals-chat-placeholder', './partials/modals-chat.html')
  ]);

  const failed = results.find((result) => result.status === 'rejected');
  if (failed) throw failed.reason;
}