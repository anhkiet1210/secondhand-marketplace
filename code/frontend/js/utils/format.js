import { CONDITION_MAP } from '../config.js';
import { state } from '../state.js';
import { escapeHtml } from './dom.js';

export function formatPrice(amount) {
  const num = Number(amount) || 0;
  return `${num.toLocaleString('vi-VN')}₫`;
}

export function normalizeConditionKey(raw) {
  if (!raw) return 'good';
  const val = String(raw).trim().toLowerCase();
  if (CONDITION_MAP[val]) return val;
  if (val.includes('100') || val === 'mới') return 'new';
  if (val.includes('như mới') || val.includes('99')) return 'like_new';
  if (val.includes('khá')) return 'fair';
  return 'good';
}

export function formatConditionBadge(rawCondition) {
  const key = normalizeConditionKey(rawCondition);
  const info = CONDITION_MAP[key] || CONDITION_MAP.good;
  return `<span class="badge ${info.badgeClass}">${escapeHtml(info.label)}</span>`;
}

export function getCategoryByValue(val) {
  if (!val || val === 'all') return null;
  const target = String(val).toLowerCase();
  return (
    state.categories.find(
      (c) =>
        String(c.id).toLowerCase() === target ||
        String(c.slug || '').toLowerCase() === target ||
        String(c.name || '').toLowerCase() === target
    ) || null
  );
}

export function getProductCategoryLabel(product) {
  if (product.category_name) return product.category_name;
  const cat = getCategoryByValue(product.category_id ?? product.category);
  return cat ? cat.name : product.category || 'Khác';
}

export function productMatchesCategory(product, selectedCategory) {
  if (!selectedCategory || selectedCategory === 'all') return true;
  const selectedObj = getCategoryByValue(selectedCategory);
  const targetValues = new Set([String(selectedCategory).toLowerCase()]);
  if (selectedObj) {
    targetValues.add(String(selectedObj.id).toLowerCase());
    if (selectedObj.slug) targetValues.add(String(selectedObj.slug).toLowerCase());
    if (selectedObj.name) targetValues.add(String(selectedObj.name).toLowerCase());
  }

  const productValues = [product.category_id, product.category, product.category_slug, product.category_name]
    .filter((v) => v !== undefined && v !== null && v !== '')
    .map((v) => String(v).toLowerCase());

  return productValues.some((v) => targetValues.has(v));
}