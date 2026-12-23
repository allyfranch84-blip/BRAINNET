import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.tsx';
import './index.css';

// Only actual menus participate: permanent workspace panes, tree folders,
// reasoning details, live history, and native selects retain their semantics.
// These selectors bind existing React state owners without a second menu state.
const nativeMenus = [
  'details:has(> .bn-chat-pop)',
  'details.bn-composer-models',
  'details.bn-wave-drawer',
  '.bn-wave-drawer details',
  '.bn-chat-archive-row > details',
].join(',');

type MenuEntry = {
  trigger: HTMLElement;
  panel: HTMLElement;
  dismiss: () => void;
};

const controlledMenus = [
  { scope: '.bn-browser-pane', trigger: '.bn-perception-summary > button[aria-expanded="true"]', panel: '.bn-perception-menu' },
  { scope: '.bn-concept-map', trigger: '.bn-map-controls > button[aria-expanded="true"]', panel: '.bn-map-drawer' },
  { scope: '.bn-notes', trigger: '.bn-actions > button[aria-expanded="true"]', panel: '.bn-actions:has(> select[aria-label="Tipo de link"])' },
  { scope: '.bn-ed-powershell', trigger: 'header > button[aria-expanded="true"]', panel: '.bn-ed-terminal-filters:not([hidden])' },
  { scope: '.bn-native-editor', trigger: '.bn-ed-header button[aria-expanded="true"]', panel: 'section[aria-label="Projeto proposto pela BRAINNET"]:not([hidden])' },
  { scope: '.bn-side:not(.bn-side-compact)', trigger: 'button[aria-label="Menu"][aria-expanded="true"]', panel: null },
] as const;

function visible(node: HTMLElement) {
  return node.isConnected && node.getClientRects().length > 0
    && getComputedStyle(node).visibility !== 'hidden';
}

function openMenus(): MenuEntry[] {
  const entries: MenuEntry[] = [];
  document.querySelectorAll<HTMLDetailsElement>(nativeMenus).forEach(details => {
    const summary = details.querySelector<HTMLElement>(':scope > summary');
    if (details.open && summary && visible(details)) {
      entries.push({trigger: summary, panel: details, dismiss: () => {
        // Clear nested menus too, so reopening starts clean.
        details.querySelectorAll<HTMLDetailsElement>(nativeMenus).forEach(nested => { nested.open = false; });
        details.open = false;
      }});
    }
  });
  for (const rule of controlledMenus) {
    document.querySelectorAll<HTMLElement>(rule.scope).forEach(scope => {
      const trigger = scope.querySelector<HTMLButtonElement>(rule.trigger);
      const panel = rule.panel === null ? scope : scope.querySelector<HTMLElement>(rule.panel);
      if (!trigger || trigger.disabled || !panel || !visible(panel)) return;
      entries.push({trigger, panel, dismiss: () => {
        // A local UI toggle, not a command or a simulated BrainNet action.
        // Let the owning component update its state instead of hiding its DOM.
        if (trigger.isConnected && trigger.getAttribute('aria-expanded') === 'true') trigger.click();
      }});
    });
  }
  return entries;
}

// Capture even clicks that a component stops propagating, but dismiss only
// after delivery. Collapsing the sidebar cannot move the target before its
// click is delivered. Internal control clicks and nested menus stay open.
let dismissingMenus = false;
function dismissMenus(entries: MenuEntry[]) {
  if (dismissingMenus || !entries.length) return;
  dismissingMenus = true;
  try { entries.forEach(menu => menu.dismiss()); }
  finally { dismissingMenus = false; }
}

window.addEventListener('click', event => {
  if (dismissingMenus || !(event.target instanceof Node)) return;
  const path = event.composedPath();
  const outside = openMenus().filter(menu =>
    !path.includes(menu.trigger) && !path.includes(menu.panel));
  if (outside.length) window.setTimeout(() => dismissMenus(outside), 0);
}, true);
window.addEventListener('keydown', event => {
  if (event.key !== 'Escape' || event.defaultPrevented || dismissingMenus) return;
  const entries = openMenus();
  const focused = document.activeElement;
  // Prefer the innermost menu that contains keyboard focus.
  const enclosing = entries.filter(menu => focused && (menu.panel.contains(focused) || menu.trigger.contains(focused)));
  const candidates = enclosing.length ? enclosing : entries;
  const menu = candidates.find(item => !candidates.some(other => other !== item && item.panel.contains(other.panel))) ?? candidates[candidates.length - 1];
  if (menu) {
    dismissMenus([menu]);
    menu.trigger.focus({preventScroll: true});
  }
});


createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
