import VideoObserver from "./VideoObserver";
/**
 * BRAINNET V8 — Master Shell · "Living Organism" v2 (React 18 + Tailwind 3.3+ + Framer Motion 11)
 *
 * O QUE MUDOU NESTA VERSÃO
 *   • GridCraft removido (Sub-GUI, registry e mock). Se o Kernel ainda listar "gridcraft",
 *     ele é ocultado no cliente por HIDDEN_SKILLS.
 *   • Home = tela de BLOCOS e PASTAS (herança Windows 8, versão vidro moderno):
 *       - blocos de tamanhos variados (1x1, 2x1, 2x2) com conteúdo "ao vivo"
 *       - pastas: habilidades com campo `folder` são agrupadas e abrem com transição
 *   • Tipografia cinética: títulos gigantes cujas letras entram em mola, "respiram" (peso variável)
 *     e reagem ao mouse. Texto contorno gigante deriva no fundo.
 *   • FOCO NO HOVER: o bloco sob o mouse cresce, inclina em 3D e recebe luz; os demais desfocam.
 *   • Barra de comando (omnibar) na home: digite sem sair da tela, a resposta aparece como balão.
 *   • Menu expansível com blocos quadrados e pastas recolhíveis. Atalho: tecla "M".
 *
 * CONTRATO COM O KERNEL (window.pywebview.api) — lado Python
 *   list_skills() -> [{id,name,icon,description,folder?}]   send_command(text) -> {reply, logs?:[{level,core,msg}]}
 *   run_skill(skill_id, action, payload) -> {ok, data?, log?}  set_voice(enabled) -> {ok}
 *   get_logs() -> [{level,core,msg}]                           set_theme("dark"|"light") -> None
 * Push Kernel -> UI (evaluate_js): CustomEvent 'aios:log' {level,core,msg} · 'aios:message' {role,text} · 'aios:skills' [..]
 *   'aios:schema' {title,subtitle,layout,widgets[],skill?}  — motor Auto-Gerador de UI (JSON declarativo)
 * send_command / run_skill podem devolver { schema } ou { data: { schema } } sem mudar a assinatura.
 * Ícones disponíveis para `icon`: home chat brain ai sun moon mic send plug terminal chevron menu search folder calendar file bolt back
 * Fora do PyWebView (npm run dev) um mock local é usado automaticamente.
 *
 * FONTES: usa Space Grotesk (variável) + JetBrains Mono via Google Fonts. Para rodar 100% offline no PyWebView:
 *   npm i @fontsource-variable/space-grotesk @fontsource-variable/jetbrains-mono  e importe no main.jsx.
 *   Sem elas, cai em Helvetica/Arial automaticamente.
 */
import React, { createContext, lazy, Suspense, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
const TelemetryDashboard = lazy(() => import("./TelemetryDashboard"));
const WaveViewer = lazy(() => import("./shell/WaveViewer.jsx"));
import Hotbar from "./Hotbar";
import {THEMES, THEME_NAMES, isLightTheme} from "./shell/themes";
import {useShellSettings} from "./shell/useShellSettings";
import ThemePicker from "./shell/ThemePicker";
import SettingsPage from "./shell/SettingsPage";
import {useHomeLayout,SortableHomeGrid,TileDragContext} from "./shell/HomeLayout.jsx";
import GuiRecoveryBoundary from "./shell/GuiRecoveryBoundary";
import "./shell/performance.css";
import WorkspaceNotes from "./shell/WorkspaceNotes";
import KnowledgeGraph from "./shell/KnowledgeGraph";
import NoteCard from "./shell/NoteCard";
import "./shell/knowledge.css";
import {WorkspaceSidebar, WorkspaceTabs, WorkspaceHome, CognitiveStatus, VoiceReview, WORKSPACE_LABELS} from "./shell/WorkspaceShell";
import "./shell/workspace.css";
import "./shell/p48.css";
import "./shell/p51.css";
import RichText from "./shell/RichText";
import ProgressiveReply from "./shell/ProgressiveReply";
import {acceptStream,visibleStreamText,finalSeed,PREVIEW_MARKER,interruptedStreamMessage} from "./shell/moacStream.mjs";
import {taskEventTarget,reportedTokenCount,longResultFields,correlatedResultTrace,neuralCostReceipt} from "./shell/cognitiveActivity.mjs";
import BrowserDockLayout from "./shell/BrowserDockLayout";
import StructuredVisual,{chatVisual} from "./shell/StructuredVisual";
import BrowserPane from "./shell/BrowserPane";
import {addRecentSite} from "./shell/browserNavigation.mjs";
import {useChatArchive,MicControl,ChatPair,chatArea} from "./shell/ChatWorkspace";
import CognitiveActivity from "./shell/CognitiveActivity.jsx";
import {acceptNativeThinking} from "./shell/nativeThinking.mjs";
import SemanticTrainer from "./SemanticTrainer";
import VoiceToast from "./VoiceToast";
import SendStopButton from "./SendStopButton";
import { useChatInputFocus, CopyButton, MessageActions, SearchButton, ActionIcon } from "./ChatActions";
import {nearChatBottom,mayFollowChat,splitChatReceipt} from "./shell/chatPresentation.mjs";
import EditableChatInput from "./EditableChatInput";
const NativeCodeEditor=lazy(()=>import("./shell/NativeCodeEditor"));
import MessageQueuePanel from "./shell/MessageQueuePanel";
import {validateMessageQueue,queueMayContinue} from "./shell/messageQueue.mjs";
import { visibleChatMessages, chatHistoryText } from "./chatHistory.mjs";
import {
  AnimatePresence, motion, useMotionTemplate, useMotionValue, useReducedMotion, useSpring, useTransform,
} from "framer-motion";

/* ── 1. Física, tema, tipografia ───────────────────────────────── */
const SPRING = { type: "spring", stiffness: 140, damping: 20 };
const JELLY = { type: "spring", stiffness: 260, damping: 14 };
const MONO = { fontFamily: "'JetBrains Mono','Fira Code',ui-monospace,Menlo,monospace" };
const DISPLAY = "'Space Grotesk','Helvetica Neue',Helvetica,Arial,sans-serif";
const IRIS = "linear-gradient(120deg,#7ff0e0,#d29bff,#ff8fc0,#ffb27a,#7ff0e0)";
const IRIS_FILL = "linear-gradient(135deg,rgba(127,240,224,.92),rgba(210,155,255,.9) 38%,rgba(255,143,192,.88) 66%,rgba(255,226,122,.9))";
const HIDDEN_SKILLS = new Set(["gridcraft"]);
const cleanSkills = (arr) => arr.filter((s) => !HIDDEN_SKILLS.has(String(s.id).toLowerCase()));

/** Vidro temperado ultraleve — um único blur raso, sem saturate agressivo nem camadas empilhadas. */
const GLASS_FX = {
  background: "var(--glass)",
  backgroundImage: "linear-gradient(165deg, color-mix(in srgb, var(--spec) 42%, transparent) 0%, transparent 46%, color-mix(in srgb, var(--rim) 12%, transparent) 100%)",
  backdropFilter: "blur(10px) saturate(120%)",
  WebkitBackdropFilter: "blur(10px) saturate(120%)",
};
const ShellFxCtx = createContext({ lite: false });



/* ── 2. Bridge: window.pywebview.api (com mock) ────────────────── */
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
function GenesisIndicator({kernel}){
  const [data,setData]=useState(null);
  useEffect(()=>{
    let alive=true, busy=false;
    const poll=async()=>{if(busy||!alive||!window.pywebview?.api?.get_genesis_status)return;busy=true;
      try{const r=await kernel.call("get_genesis_status");if(alive)setData(r?.status?r:null);}
      catch{if(alive)setData(null);}finally{busy=false;}};
    poll();const timer=setInterval(poll,2500);
    return()=>{alive=false;clearInterval(timer);};
  },[kernel]);
  if(!data)return null;
  const active=data.status==="SAMPLING";
  return <small role="status" title={"GÊNESE: "+data.status+" · /visao continua status ou parar"}
    style={{color:active?"var(--cyan)":"var(--muted)",fontSize:10,padding:"2px 8px"}}>
    GÊNESE · {active?("DISPLAY"+data.monitor+" · "+Number(data.sample_fps||0).toFixed(1)+" FPS") : data.status}
  </small>;
}
function extractSchema(payload) {
  if (!payload || typeof payload !== "object") return null;
  if (Array.isArray(payload.widgets) || payload.layout) return payload;
  if (payload.schema && typeof payload.schema === "object") return extractSchema(payload.schema);
  if (payload.data && typeof payload.data === "object") return extractSchema(payload.data);
  if (payload.ui && typeof payload.ui === "object") return extractSchema(payload.ui);
  return null;
}

const SAMPLE_SCHEMA = {
  title: "Painel de Controle de Exemplo",
  subtitle: "Gerado dinamicamente pelo Kernel",
  layout: "grid",
  skill: "ui",
  widgets: [
    { id: "w1", type: "metric", label: "VRAM em Uso", value: "2.4 GB", trend: "+12%" },
    { id: "w2", type: "toggle", label: "Isolamento Estrito", value: true, action: "toggle_sandbox" },
    { id: "w3", type: "button", label: "Purgar Memória Caótica", variant: "iris", action: "purge_cache", payload: { target: "all" } },
    { id: "w4", type: "slider", label: "Sensibilidade do Olho", min: 0, max: 100, value: 75, action: "set_sensitivity" },
    { id: "w5", type: "log_stream", label: "Feed Causal", lines: ["Sinal 01 ativo", "Sinapse mielinizada"] },
  ],
};
const mockApi = {
  async list_skills() {
    return [
      { id: "memory", name: "Memória", icon: "brain", description: "Contexto de longo prazo" },
      { id: "search", name: "Pesquisa", icon: "search", description: "Web e documentos", folder: "Ferramentas" },
      { id: "files", name: "Arquivos", icon: "file", description: "Pastas locais", folder: "Ferramentas" },
      { id: "calendar", name: "Agenda", icon: "calendar", description: "Compromissos", folder: "Ferramentas" },
      { id: "automations", name: "Automações", icon: "bolt", description: "Rotinas do Kernel" },
    ];
  },
  async get_logs() {
    return [
      { level: "INFO", core: "Core1", msg: "BRAINNET Core 1 Kernel online." },
      { level: "INFO", core: "Core1", msg: "Habilidades recarregadas (5 itens)." },
    ];
  },
  async send_command(text) {
    await wait(600);
    const wantsUi = /^\s*\/ui\b/i.test(text) || /\b(schema|painel|layout)\b/i.test(text);
    return {
      reply: wantsUi ? "[mock] Layout declarativo injetado pelo Kernel." : `[mock] Comando recebido: "${text}"`,
      logs: [{ level: "INFO", core: "Core1", msg: wantsUi ? "Schema UI despachado." : `Comando despachado: ${text}` }],
      schema: wantsUi ? SAMPLE_SCHEMA : undefined,
    };
  },
  async run_skill(id, action, payload) { await wait(350); return { ok: true, log: `[mock] ${id}.${action} executado`, data: payload || {} }; },
  async set_voice() { return { ok: true }; },
  async set_theme() {},
  async get_effort_mode() { return { ok: false, error: 'Kernel indisponível' }; },
  async set_effort_mode() { return { ok: false, error: 'Kernel indisponível' }; },
  async toggle_fullscreen() { return { ok: true }; },
  async set_widget_mode(enabled) { await wait(200); return { ok: true }; },
  async set_window_size(w, h) { await wait(150); return { ok: true }; },
  async set_window_position(x, y) { await wait(100); return { ok: true }; },
};

// Simulation is opt-in in a standalone browser; never silently replace a live kernel.
function useKernel() {
  const demo = new URLSearchParams(window.location.search).get("demo") === "1";
  const [bridge, setBridge] = useState(() => (window.pywebview?.api ? "pywebview" : demo ? "mock" : "disconnected"));
  useEffect(() => {
    const onReady = () => { if (window.pywebview?.api) setBridge("pywebview"); };
    window.addEventListener("pywebviewready", onReady);
    onReady();
    return () => window.removeEventListener("pywebviewready", onReady);
  }, []);
  const call = useCallback(async (method, ...args) => {
    const api = window.pywebview?.api;
    const target = api || (bridge === "mock" && demo ? mockApi : null);
    if (!target) return { ok: false, status: "UNAVAILABLE", error: "Ponte real do Kernel indisponível." };
    if (typeof target?.[method] !== 'function') return { ok: false, error: `Método ${method} indisponível` };
    try { return await target[method](...args); }
    catch (err) { console.error(`[kernel] ${method} falhou`, err); return { ok: false, error: String(err) }; }
  }, [bridge, demo]);
  return { call, bridge };
}

/* ── 3. Ícones ─────────────────────────────────────────────────── */
const ICONS = {
  settings: <><circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/><circle cx="12" cy="12" r="7"/></>,
  network: <><path d="M7 6 12 16 19 7M7 6l12 1" /><circle cx="6" cy="5" r="3" /><circle cx="12" cy="19" r="3" /><circle cx="20" cy="6" r="3" /></>,
  home: <path d="M3 11.5 12 4l9 7.5M5.5 10v9a1 1 0 0 0 1 1H10v-5h4v5h3.5a1 1 0 0 0 1-1v-9" />,
  chat: <><path d="M4 5h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1h-8l-5 4v-4H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Z" /><path d="M8 10.5h.01M12 10.5h.01M16 10.5h.01" strokeWidth="2.4" /></>,
  brain: <><path d="M12 5v14" /><path d="M9.5 4A3 3 0 0 0 6.5 7a3 3 0 0 0-2 3 3 3 0 0 0 1 4 3 3 0 0 0 3 4.5h1" /><path d="M14.5 4a3 3 0 0 1 3 3 3 3 0 0 1 2 3 3 3 0 0 1-1 4 3 3 0 0 1-3 4.5h-1" /><path d="M9 9.5h1.5M13.5 12H15M9 14.5h1.5" /></>,
  ai: <><rect x="6" y="6" width="12" height="12" rx="4" /><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3M9.5 15l2.5-6 2.5 6M10.4 13h3.2" /></>,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2.5v2.5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3l1.8 1.8M16.9 16.9l1.8 1.8M5.3 18.7l1.8-1.8M16.9 7.1l1.8-1.8" /></>,
  moon: <path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z" />,
  mic: <><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3" /></>,
  send: <path d="M21 3 10 14M21 3l-7 18-4-7-7-4 18-7Z" />,
  plug: <path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0V8ZM12 17v4" />,
  terminal: <path d="m4 7 5 5-5 5M12 18h8" />,
  chevron: <path d="m6 9 6 6 6-6" />,
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
  search: <><circle cx="11" cy="11" r="6.5" /><path d="m20 20-4-4" /></>,
  folder: <path d="M3.5 7.5a2 2 0 0 1 2-2H10l2 2.5h6.5a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2V7.5Z" />,
  calendar: <><rect x="3.5" y="5" width="17" height="15" rx="3" /><path d="M3.5 10h17M8 3v4M16 3v4" /></>,
  file: <><path d="M7 3.5h7l4 4V19a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 6 19V5A1.5 1.5 0 0 1 7 3.5Z" /><path d="M14 3.5V8h4M9 13h6M9 16h4" /></>,
  bolt: <path d="M13 2.5 5 13.5h6l-1 8 8-11h-6l1-8Z" />,
  back: <path d="M10 6 4 12l6 6M4 12h16" />,
  maximize: <><path d="M8 3H5a2 2 0 0 0-2 2v3M16 3h3a2 2 0 0 1 2 2v3M8 21H5a2 2 0 0 1-2-2v-3M16 21h3a2 2 0 0 0 2-2v-3" /></>,
  minimize: <><path d="M8 3H5a2 2 0 0 0-2 2v3M16 3h3a2 2 0 0 1 2 2v3M8 21H5a2 2 0 0 1-2-2v-3M16 21h3a2 2 0 0 0 2-2v-3" /><path d="M9 12h6" strokeWidth="2" /></>,
  widget: <><rect x="3" y="3" width="8" height="8" rx="2" /><rect x="13" y="3" width="8" height="5" rx="2" /><rect x="13" y="11" width="8" height="10" rx="2" /><rect x="3" y="14" width="8" height="7" rx="2" /></>,
  bell: <><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" /><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" /></>,
  grip: <><circle cx="9" cy="6" r="1.3" /><circle cx="15" cy="6" r="1.3" /><circle cx="9" cy="12" r="1.3" /><circle cx="15" cy="12" r="1.3" /><circle cx="9" cy="18" r="1.3" /><circle cx="15" cy="18" r="1.3" /></>,
  close: <path d="M6 6l12 12M18 6 6 18" />,
};
function Icon({ name, className = "w-6 h-6", ...rest }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden="true" {...rest}>
      {ICONS[name] ?? ICONS.plug}
    </svg>
  );
}

/* ── 4. Utilidades ─────────────────────────────────────────────── */
const rng = (seed) => { let s = seed >>> 0; return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296; };
const smooth = (pts) => {
  let d = `M${pts[0][0]} ${pts[0][1]}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const [x, y] = pts[i]; const [nx, ny] = pts[i + 1];
    d += ` Q${x} ${y} ${(x + nx) / 2} ${(y + ny) / 2}`;
  }
  const l = pts[pts.length - 1];
  return `${d} L${l[0]} ${l[1]}`;
};
const GRAIN = `url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='140' height='140'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2'/><feColorMatrix values='0 0 0 0 1 0 0 0 0 1 0 0 0 0 1 0 0 0 .6 0'/></filter><rect width='100%' height='100%' filter='url(%23n)'/></svg>")`;

function useClock() {
  const [d, setD] = useState(() => new Date());
  useEffect(() => { const t = setInterval(() => setD(new Date()), 1000); return () => clearInterval(t); }, []);
  return d;
}
const greet = (h) => (h < 5 ? "boa madrugada" : h < 12 ? "bom dia" : h < 18 ? "boa tarde" : "boa noite");

/** Número que deriva devagar, como leitura de um organismo. */
function Readout({ base = 1134.254, drift = 40, digits = 3, className = "" }) {
  const reduce = useReducedMotion();
  const [v, setV] = useState(base);
  useEffect(() => {
    if (reduce) return undefined;
    const t = setInterval(() => setV(base + (Math.random() - 0.5) * drift), 1400);
    return () => clearInterval(t);
  }, [base, drift, reduce]);
  return (
    <motion.span key={v.toFixed(digits)} initial={reduce ? false : { opacity: 0.3 }} animate={{ opacity: 1 }} transition={{ duration: 0.7 }} className={className} style={MONO}>
      {v.toFixed(digits)}
    </motion.span>
  );
}

/** Linha que troca de texto com rolagem vertical (conteúdo "ao vivo" dos blocos). */
function LiveLine({ lines, every = 3400, className = "", style }) {
  const [i, setI] = useState(0);
  const n = lines.length;
  useEffect(() => {
    if (n < 2) return undefined;
    const t = setInterval(() => setI((x) => (x + 1) % n), every);
    return () => clearInterval(t);
  }, [n, every]);
  if (!n) return null;
  return (
    <span className={`relative block h-[1.5em] overflow-hidden ${className}`} style={style}>
      <AnimatePresence mode="wait" initial={false}>
        <motion.span key={i % n} className="block truncate" initial={{ y: "100%", opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: "-100%", opacity: 0 }} transition={SPRING}>
          {lines[i % n]}
        </motion.span>
      </AnimatePresence>
    </span>
  );
}

/** Tipografia cinética: letras entram em mola, respiram (peso variável) e reagem ao mouse. */
function Kinetic({ text, size = "clamp(56px,8.5vw,132px)", weight = 300, delay = 0, className = "" }) {
  const reduce = useReducedMotion();
  const {lite} = useContext(ShellFxCtx);

  if (lite || reduce) return (
    <span className={className}
          style={{fontFamily:DISPLAY, fontSize:size, fontWeight:weight}}>
      {text}
    </span>
  );

  return (
    <span className={`inline-flex flex-wrap ${className}`} style={{ fontFamily: DISPLAY, fontSize: size, lineHeight: 0.95, letterSpacing: "-0.045em" }} aria-label={text}>
      {[...text].map((ch, i) => (ch === " "
        ? <span key={`${text}-${i}`} aria-hidden style={{ display: "inline-block", width: "0.28em" }} />
        : (
          <motion.span 
  key={`${text}-${i}`} 
  aria-hidden 
  className="inline-block cursor-default transition-colors duration-300 hover:[color:var(--cyan)]"
  initial={{ y: "0.45em", opacity: 0, rotate: 6 }} 
  animate={{ y: 0, opacity: 1, rotate: 0 }}
  transition={{ ...SPRING, delay: delay + i * 0.045 }} 
  whileHover={{ y: -5, scale: 1.08, transition: JELLY }}
>
  <motion.span 
    className="inline-block" 
    style={{ fontWeight: weight }}
  >
    {ch}
  </motion.span>
</motion.span>
        )))}
    </span>
);
}

/* ── 5. Atmosfera: tipografia gigante, fumaça, terreno de pontos, esferas, chips holo ─ */
function SvgDefs() {
  return (
    <svg width="0" height="0" style={{ position: "absolute" }} aria-hidden>
      <defs>
        <filter id="aios-smoke" x="-20%" y="-20%" width="140%" height="140%">
          <feTurbulence type="fractalNoise" baseFrequency="0.006 0.011" numOctaves="3" seed="4" result="n" />
          <feDisplacementMap in="SourceGraphic" in2="n" scale="150" xChannelSelector="R" yChannelSelector="G" />
        </filter>
        <filter id="aios-smoke-s" x="-20%" y="-20%" width="140%" height="140%">
          <feTurbulence type="fractalNoise" baseFrequency="0.012 0.02" numOctaves="3" seed="9" result="n" />
          <feDisplacementMap in="SourceGraphic" in2="n" scale="70" xChannelSelector="R" yChannelSelector="G" />
        </filter>
      </defs>
    </svg>
  );
}

function Smoke({ count = 6, intensity = 1, seed = 1, soft = false, className = "" }) {
  const { lite } = useContext(ShellFxCtx);
  const reduce = useReducedMotion();
  const puffs = useMemo(() => {
    const r = rng(seed * 13 + 5);
    return Array.from({ length: count }, () => ({ x: r() * 78 + 4, s: 220 + r() * 300, d: 16 + r() * 16, delay: r() * 12, o: 0.22 + r() * 0.26 }));
  }, [count, seed]);
  if (lite) return null;
  return (
    <div aria-hidden className={`pointer-events-none absolute inset-0 overflow-hidden ${className}`} style={{ filter: `url(#${soft ? "aios-smoke-s" : "aios-smoke"})` }}>
      {puffs.map((p, i) => (
        <motion.span key={i} className="absolute rounded-full"
          style={{ left: `${p.x}%`, bottom: "-25%", width: p.s, height: p.s, filter: "blur(14px)",
                   background: `radial-gradient(closest-side,rgba(var(--smoke),${p.o * intensity}),rgba(var(--smoke),${p.o * intensity * 0.4}) 45%,transparent 72%)` }}
          initial={{ opacity: reduce ? 0.3 : 0 }}
          animate={reduce ? undefined : { y: ["0%", "-150%", "-320%"], x: [0, 40, -30], scale: [0.7, 1.2, 1.8], opacity: [0, 1, 0] }}
          transition={{ duration: p.d, repeat: Infinity, ease: "easeOut", delay: p.delay }} />
      ))}
    </div>
  );
}

function DotTerrain() {
  const { lite } = useContext(ShellFxCtx);
  const ref = useRef(null);
  const reduce = useReducedMotion();
  useEffect(() => {
    if (lite) return undefined;
    const c = ref.current;
    if (!c) return undefined;
    const ctx = c.getContext("2d");
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    let raf; let t = 0; let w = 0; let h = 0;
    const COLS = 84; const ROWS = 34;
    const resize = () => { w = c.clientWidth; h = c.clientHeight; c.width = w * dpr; c.height = h * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); };
    const draw = () => {
      const rgb = getComputedStyle(c).getPropertyValue("--dots").trim() || "236,240,255";
      ctx.clearRect(0, 0, w, h);
      for (let iz = 0; iz < ROWS; iz++) {
        const z = iz / (ROWS - 1);
        for (let ix = 0; ix < COLS; ix++) {
          const u = ix / (COLS - 1);
          const hg = Math.sin(ix * 0.23 + t * 0.7 + iz * 0.15) * Math.cos(iz * 0.31 - t * 0.5) * 26 + Math.sin(ix * 0.09 - t * 0.4 + iz * 0.22) * 34;
          const x = (u - 0.5) * w * 1.25 + w / 2;
          const y = h * 0.62 + z * h * 0.38 - hg * (0.4 + z * 0.9);
          const a = (0.08 + z * 0.5) * (0.6 + 0.4 * Math.sin(ix * 0.1 + iz * 0.2 + t));
          ctx.fillStyle = `rgba(${rgb},${a.toFixed(3)})`;
          ctx.beginPath(); ctx.arc(x, y, 0.5 + z * 1.5, 0, 6.283); ctx.fill();
        }
      }
    };
    const loop = () => { t += 0.012; draw(); raf = requestAnimationFrame(loop); };
    const visibility = () => {
      cancelAnimationFrame(raf);
      if (!document.hidden && !reduce) raf = requestAnimationFrame(loop);
    };
    resize(); window.addEventListener("resize", resize);
    document.addEventListener('visibilitychange', visibility);
    if (reduce) draw(); else if (!document.hidden) loop();
    return () => { cancelAnimationFrame(raf); window.removeEventListener("resize", resize); document.removeEventListener('visibilitychange', visibility); };
  }, [reduce, lite]);
  if (lite) return null;
  return <canvas ref={ref} aria-hidden className="absolute inset-x-0 bottom-0 h-[72%] w-full opacity-80"
                 style={{ maskImage: "linear-gradient(to top,#000 45%,transparent)", WebkitMaskImage: "linear-gradient(to top,#000 45%,transparent)" }} />;
}

/** Texto contorno gigante que deriva no fundo (estilo pôster). */
function GiantType({ text }) {
  const reduce = useReducedMotion();
  return (
    <div aria-hidden className="pointer-events-none absolute inset-x-0 top-[14%] overflow-hidden">
      <motion.div className="flex whitespace-nowrap" animate={reduce ? undefined : { x: ["0%", "-50%"] }} transition={{ duration: 70, repeat: Infinity, ease: "linear" }}
        style={{ fontFamily: DISPLAY, fontWeight: 700, fontSize: "24vw", lineHeight: 1, letterSpacing: "-0.05em", color: "transparent", WebkitTextStroke: "1.5px var(--edge)" }}>
        {[0, 1].map((i) => <span key={i} className="pr-[6vw]">{text}</span>)}
      </motion.div>
    </div>
  );
}

const SPHERES = [
  { x: "3%", y: "18%", s: 130 }, { x: "91%", y: "12%", s: 90 }, { x: "86%", y: "66%", s: 160 },
  { x: "34%", y: "91%", s: 70 }, { x: "58%", y: "2%", s: 56 }, { x: "1%", y: "72%", s: 104 },
];
const HOLOS = [
  { x: "74%", y: "9%", w: 84, h: 150, t: "spec.A / 0.82" }, { x: "2.5%", y: "47%", w: 64, h: 40, t: "tex.B" }, { x: "90%", y: "47%", w: 96, h: 30, t: "flux" },
];

function Atmosphere() {
  const { lite } = useContext(ShellFxCtx);
  const reduce = useReducedMotion();
  if (lite) return null;
  return (
    <div aria-hidden className="absolute inset-0 -z-10 overflow-hidden">
      <GiantType text="NEURAL SHELL ∞ LIVING SYSTEM ∞" />
      <Smoke count={8} intensity={0.9} seed={3} />
      <DotTerrain />
      {SPHERES.map((b, i) => (
        <motion.span key={i} className="absolute rounded-full" style={{
          left: b.x, top: b.y, width: b.s, height: b.s, opacity: 0.6, border: "1px solid var(--edge)",
          background: "radial-gradient(circle at 30% 24%,var(--spec),transparent 38%),radial-gradient(circle at 72% 82%,var(--rim),transparent 58%)",
          boxShadow: "inset 0 0 30px -6px var(--rim),0 0 44px -18px var(--rim)" }}
          animate={reduce ? undefined : { y: [0, -26, 0], x: [0, 12, 0] }} transition={{ duration: 9 + i * 2, repeat: Infinity, ease: "easeInOut" }} />
      ))}
      {HOLOS.map((c, i) => (
        <motion.div key={i} className="absolute hidden lg:block" style={{ left: c.x, top: c.y }} animate={reduce ? undefined : { y: [0, -10, 0] }} transition={{ duration: 8 + i * 3, repeat: Infinity, ease: "easeInOut" }}>
          <div style={{ width: c.w, height: c.h, opacity: 0.32, borderRadius: 6, backgroundImage: "linear-gradient(135deg,#7ff0e0,#d29bff 35%,#ff8fc0 65%,#ffe27a)", mixBlendMode: "screen" }} />
          <div className="mt-1 text-[8px] tracking-[0.2em]" style={{ ...MONO, color: "var(--muted)" }}>{c.t}</div>
        </motion.div>
      ))}
    </div>
  );
}

/* ── 6. Primitivos: Bolha, Orbe ────────────────────────────────── */
const Bubble = React.forwardRef(function Bubble({ className = "", inner = "", style, tag, smoke = 0, morph = "a", delay = 0, children, ...rest }, ref) {
  const { lite } = useContext(ShellFxCtx);
  if (lite || tag==="comms") return (
    <div ref={ref} className={`relative overflow-hidden ${className}`}
         style={{background:tag==="comms"?undefined:"var(--glass)",
                 border:"1px solid var(--edge)",
                 borderRadius:18, ...style}}>
      <div className={`relative h-full min-h-0 ${inner}`}>
        {children}
      </div>
    </div>
  );

  return (
    <motion.div ref={ref} {...rest} className={`relative overflow-hidden aios-morph-${morph} ${className}`}
      style={{ ...GLASS_FX, boxShadow: "inset 0 1px 0 var(--spec),inset 0 -34px 60px -44px var(--rim),0 30px 70px -30px var(--shadow)", animationDelay: `${-delay}s`, ...style }}>
      {!lite && smoke > 0 && <Smoke count={smoke} intensity={0.5} seed={delay + 2} soft />}
      <span aria-hidden className="pointer-events-none absolute inset-0" style={{ borderRadius: "inherit", background: "radial-gradient(120% 70% at 18% 0%,var(--spec),transparent 46%)", opacity: 0.45 }} />
      <span aria-hidden className="pointer-events-none absolute inset-0" style={{ borderRadius: "inherit", backgroundImage: GRAIN, opacity: 0.05, mixBlendMode: "overlay" }} />
      <span aria-hidden className="aios-iris pointer-events-none absolute inset-0"
            style={{ borderRadius: "inherit", padding: 1.5, opacity: 0.7, backgroundImage: "conic-gradient(from 200deg,var(--rim),transparent 22%,var(--violet) 48%,transparent 68%,var(--rim))",
                     WebkitMask: "linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0)", WebkitMaskComposite: "xor",
                     mask: "linear-gradient(#000 0 0) content-box exclude,linear-gradient(#000 0 0)" }} />
      {tag && (
        <span aria-hidden className="pointer-events-none absolute right-9 top-3.5 z-10 flex items-center gap-1.5 text-[8px] tracking-[0.16em]" style={{ ...MONO, color: "var(--muted)" }}>
          {tag}<span className="h-px w-5" style={{ background: "linear-gradient(90deg,var(--muted),var(--cyan))" }} />
          <span className="aios-breathe h-1.5 w-1.5 rounded-full" style={{ background: "var(--cyan)", boxShadow: "0 0 8px var(--glow)" }} />
        </span>
      )}
      <div className={`relative z-10 h-full min-h-0 ${inner}`}>{children}</div>
    </motion.div>
  );
});

/** Orbe/bloco de vidro (ícone). `square` = bloco arredondado estilo tile. */
function Orb({ icon, active, size = 52, square = false }) {
  const reduce = useReducedMotion();
  const ring = "radial-gradient(farthest-side,transparent calc(100% - 2px),#000 calc(100% - 1.5px))";
  const rad = square ? "1.15rem" : "9999px";
  return (
    <span className="relative grid shrink-0 place-items-center"
      style={{ width: size, height: size, borderRadius: rad, background: "radial-gradient(circle at 36% 24%,var(--spec),var(--cell) 58%)", border: "1px solid var(--edge)",
               boxShadow: "inset 0 1px 0 var(--spec),inset 0 -9px 16px -8px var(--glow),0 8px 16px -8px var(--shadow)", color: active ? "var(--cyan)" : "var(--muted)" }}>
      {active && (
        <>
          <span aria-hidden className="absolute inset-0" style={{ borderRadius: rad, boxShadow: "0 0 26px 2px var(--glow),inset 0 0 18px var(--glow)", background: "radial-gradient(circle at 50% 35%,var(--glow),transparent 70%)" }} />
          {square ? (
            <span aria-hidden className="aios-iris pointer-events-none absolute inset-0"
              style={{ borderRadius: rad, padding: 1.5, backgroundImage: "conic-gradient(from 200deg,var(--cyan),var(--violet),var(--warm),var(--rose),var(--cyan))",
                       WebkitMask: "linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0)", WebkitMaskComposite: "xor", mask: "linear-gradient(#000 0 0) content-box exclude,linear-gradient(#000 0 0)" }} />
          ) : (
            <motion.span aria-hidden className="pointer-events-none absolute -inset-[3px] rounded-full"
              style={{ background: "conic-gradient(var(--cyan),var(--violet),var(--warm),var(--rose),var(--cyan))", WebkitMask: ring, mask: ring }}
              animate={reduce ? undefined : { rotate: 360, scale: [1, 1.05, 1] }} transition={{ rotate: { duration: 12, repeat: Infinity, ease: "linear" }, scale: { duration: 3.2, repeat: Infinity } }} />
          )}
        </>
      )}
      <Icon name={icon} className="relative h-6 w-6" style={{ filter: active ? "drop-shadow(0 0 6px var(--cyan))" : "none" }} />
    </span>
  );
}

/* ── 7. Cérebro vivo ───────────────────────────────────────────── */
const HEMI = "M196 40C150 26 84 48 60 108C42 156 54 220 98 258C132 288 172 290 196 276Z";
const BRAIN = (() => {
  const r = rng(11);
  const nodes = [];
  [-1, 1].forEach((sx) => {
    let n = 0; let g = 0;
    while (n < 34 && g < 4000) {
      g++;
      const x = r() * 2 - 1; const y = r() * 2 - 1;
      if (x * x + y * y > 1) continue;
      nodes.push({ x: 200 + sx * 78 + x * 64, y: 165 + y * 100, side: sx, k: r() }); n++;
    }
  });
  const edges = []; const seen = new Set();
  nodes.forEach((a, i) => {
    nodes.map((b, j) => ({ j, d: (a.x - b.x) ** 2 + (a.y - b.y) ** 2 }))
      .filter((o) => o.j !== i && nodes[o.j].side === a.side).sort((p, q) => p.d - q.d).slice(0, 2)
      .forEach((o) => { const key = i < o.j ? `${i}-${o.j}` : `${o.j}-${i}`; if (!seen.has(key)) { seen.add(key); edges.push([i, o.j]); } });
  });
  const L = nodes.map((_, i) => i).filter((i) => nodes[i].side < 0 && nodes[i].x > 150);
  const R = nodes.map((_, i) => i).filter((i) => nodes[i].side > 0 && nodes[i].x < 250);
  L.slice(0, 7).forEach((i, k) => { if (R.length) edges.push([i, R[k % R.length]]); });
  const gyri = [-1, 1].flatMap((sx, si) => Array.from({ length: 10 }, (_, i) => {
    const y0 = 52 + i * 25; const pts = [];
    for (let k = 0; k <= 10; k++) pts.push([200 + sx * (6 + k * 14.5), y0 + Math.sin(k * 1.1 + i * 0.8 + si) * 7 + (r() - 0.5) * 6]);
    return smooth(pts);
  }));
  const pulses = edges.filter((_, i) => i % 4 === 0).slice(0, 18);
  return { nodes, edges, gyri, pulses };
})();

function BrainCore({ activity = 0.3, className = "" }) {
  const reduce = useReducedMotion();
  const sp = 1 + activity * 2.5;
  return (
    <svg viewBox="0 0 400 320" className={className} fill="none" style={{ filter: "drop-shadow(0 0 14px var(--glow))" }} aria-label="Cérebro do Kernel" role="img">
      <defs>
        <linearGradient id="brainIris" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" style={{ stopColor: "var(--cyan)" }} /><stop offset=".5" style={{ stopColor: "var(--violet)" }} /><stop offset="1" style={{ stopColor: "var(--warm)" }} />
        </linearGradient>
        <radialGradient id="brainFill" cx=".5" cy=".4" r=".7">
          <stop offset="0" style={{ stopColor: "var(--violet)" }} stopOpacity=".28" /><stop offset="1" style={{ stopColor: "var(--cyan)" }} stopOpacity=".04" />
        </radialGradient>
        <clipPath id="brainClip"><path d={HEMI} /><path d={HEMI} transform="translate(400 0) scale(-1 1)" /></clipPath>
      </defs>
      <motion.g style={{ originX: 0.5, originY: 0.5 }} animate={reduce ? undefined : { scale: [1, 1.025, 1] }} transition={{ duration: 5 / sp, repeat: Infinity, ease: "easeInOut" }}>
        <path d={HEMI} fill="url(#brainFill)" stroke="url(#brainIris)" strokeWidth="1.6" />
        <path d={HEMI} transform="translate(400 0) scale(-1 1)" fill="url(#brainFill)" stroke="url(#brainIris)" strokeWidth="1.6" />
        <g clipPath="url(#brainClip)">
          {BRAIN.gyri.map((d, i) => (
            <motion.path key={i} d={d} stroke="url(#brainIris)" strokeWidth="1" strokeLinecap="round" initial={{ pathLength: 1, opacity: 0.3 }}
              animate={reduce ? undefined : { pathLength: [0.35, 1, 0.35], opacity: [0.2, 0.5, 0.2] }} transition={{ duration: (6 + (i % 5)) / sp, repeat: Infinity, delay: i * 0.25, ease: "easeInOut" }} />
          ))}
          {BRAIN.edges.map(([a, b], i) => (
            <line key={i} x1={BRAIN.nodes[a].x} y1={BRAIN.nodes[a].y} x2={BRAIN.nodes[b].x} y2={BRAIN.nodes[b].y} stroke="var(--violet)" strokeWidth=".7" opacity=".32" />
          ))}
          {BRAIN.nodes.map((n, i) => (
            <motion.circle key={i} cx={n.x} cy={n.y} r="2.4" fill="var(--cyan)" animate={reduce ? undefined : { r: [2, 3.6, 2], opacity: [0.5, 1, 0.5] }}
              transition={{ duration: 3 / sp, repeat: Infinity, delay: n.k * 3 }} />
          ))}
          {BRAIN.pulses.map(([a, b], i) => (
            <motion.circle key={i} r="2.6" fill="var(--warm)" initial={{ cx: BRAIN.nodes[a].x, cy: BRAIN.nodes[a].y, opacity: 0 }}
              animate={reduce ? undefined : { cx: [BRAIN.nodes[a].x, BRAIN.nodes[b].x], cy: [BRAIN.nodes[a].y, BRAIN.nodes[b].y], opacity: [0, 1, 0] }}
              transition={{ duration: 2.2 / sp, repeat: Infinity, delay: (i % 6) * 0.4, ease: "easeInOut" }} />
          ))}
        </g>
      </motion.g>
    </svg>
  );
}

/* ── 8. BLOCOS (Tiles) — foco no hover, tilt 3D, luz que segue o mouse ─ */
const FocusCtx = createContext({ hot: null, setHot: () => {} });
const SPAN = { sm: "", wide: "col-span-2", tall: "row-span-2", lg: "col-span-2 row-span-2" };
const VARIANT = {
  glass: { bg: "var(--glass)", fg: "var(--text)", blur: true },
  iris: { bg: IRIS_FILL, fg: "#10101a", blur: false },
  ink: { bg: "var(--text)", fg: "var(--bg-a)", blur: false },
};

function Tile({ id, span = "sm", variant = "glass", index = 0, onClick, children, smoke = 0, label }) {
  const { hot, setHot } = useContext(FocusCtx);
  const dragTile=useContext(TileDragContext);
  const { lite } = useContext(ShellFxCtx);
  const reduce = useReducedMotion();
  const v = VARIANT[variant];
  const isHot = hot === id;
  const dim = hot !== null && !isHot;
  const mx = useMotionValue(0.5); const my = useMotionValue(0.5);
  const rx = useSpring(useTransform(my, [0, 1], [9, -9]), { stiffness: 140, damping: 20 });
  const ry = useSpring(useTransform(mx, [0, 1], [-11, 11]), { stiffness: 140, damping: 20 });
  const lx = useTransform(mx, [0, 1], ["0%", "100%"]);
  const ly = useTransform(my, [0, 1], ["0%", "100%"]);
  const light = useMotionTemplate`radial-gradient(340px circle at ${lx} ${ly}, rgba(255,255,255,.30), transparent 62%)`;

  const move = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    mx.set((e.clientX - r.left) / r.width); my.set((e.clientY - r.top) / r.height);
  };
  const leave = () => { mx.set(0.5); my.set(0.5); setHot(null); };

  return (
    <motion.div {...(dragTile?.events||{})} className={`relative ${SPAN[span]}`} style={{ zIndex: isHot ? 30 : 1, ...(dragTile?.style||{}) }}
      animate={reduce ? undefined : { y: [0, -5, 0] }} transition={{ duration: 6 + (index % 4), repeat: Infinity, ease: "easeInOut", delay: (index % 5) * 0.4 }}>
      <motion.div role="button" tabIndex={0} aria-label={label} onClick={onClick}
        onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onClick?.(); } }}
        onPointerEnter={() => setHot(id)} onPointerMove={move} onPointerLeave={leave} onFocus={() => setHot(id)} onBlur={() => setHot(null)}
        className={`group relative h-full w-full cursor-pointer overflow-hidden rounded-[1.7rem] text-left outline-none transition-shadow duration-500 focus-visible:ring-2 focus-visible:ring-[var(--cyan)] ${variant === "iris" ? "aios-iris" : ""}`}
        style={{ rotateX: rx, rotateY: ry, transformPerspective: 900, background: v.bg, color: v.fg, border: "1px solid var(--edge)",
                 ...(v.blur ? GLASS_FX : null),
                 boxShadow: isHot ? "inset 0 1px 0 var(--spec),0 34px 60px -20px var(--shadow),0 0 56px -8px var(--glow)" : "inset 0 1px 0 var(--spec),0 16px 36px -22px var(--shadow)" }}
        animate={{ scale: isHot ? 1.06 : dim ? 0.965 : 1, opacity: dim ? 0.5 : 1, filter: dim ? "saturate(.65)" : "saturate(1)" }}
        transition={SPRING} whileTap={{ scale: 0.97 }}>
        {!lite && smoke > 0 && <Smoke count={Math.min(smoke, 1)} intensity={0.3} seed={index + 3} soft />}
        <motion.span aria-hidden className="pointer-events-none absolute inset-0 opacity-0 transition-opacity duration-300 group-hover:opacity-100" style={{ background: light }} />
        <span aria-hidden className="pointer-events-none absolute inset-0" style={{ backgroundImage: GRAIN, opacity: 0.05, mixBlendMode: "overlay" }} />
        <div className="relative z-10 flex h-full flex-col justify-between gap-2 p-4 sm:p-5">{children}</div>
      </motion.div>
      {dragTile?.controls}
    </motion.div>
  );
}

function TileHead({ tag, icon }) {
  return (
    <div className="flex items-start justify-between gap-2">
      <span className="truncate text-[9px] tracking-[0.2em] opacity-60" style={MONO}>{tag}</span>
      <motion.span className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl" style={{ background: "rgba(128,128,140,.14)", border: "1px solid rgba(128,128,140,.32)" }}
        whileHover={{ rotate: 10, scale: 1.12 }} transition={JELLY}>
        <Icon name={icon} className="h-6 w-6" />
      </motion.span>
    </div>
  );
}

function TileFoot({ title, sub, big = false }) {
  return (
    <div className="min-w-0">
      <div className={`truncate leading-[0.95] tracking-[-0.04em] transition-[letter-spacing,font-weight] duration-500 group-hover:tracking-[0.02em] ${big ? "font-light group-hover:font-semibold" : "font-medium group-hover:font-bold"}`}
           style={{ fontFamily: DISPLAY, fontSize: big ? "clamp(34px,3.8vw,58px)" : "clamp(20px,2vw,28px)" }}>{title}</div>
      {sub && <div className="mt-1.5 truncate text-[11px] opacity-60" style={MONO}>{sub}</div>}
    </div>
  );
}

function Wave({ active }) {
  const reduce = useReducedMotion();
  return (
    <span className="flex h-10 shrink-0 items-end gap-[3px]" aria-hidden>
      {Array.from({ length: 14 }, (_, i) => (
        <motion.i key={i} className="w-[4px] rounded-full" style={{ background: "currentColor" }}
          animate={reduce ? { height: 10 } : { height: active ? [6, 38, 12, 30, 6] : [6, 10, 6] }}
          transition={{ duration: active ? 1.1 : 3.2, repeat: Infinity, delay: i * 0.08, ease: "easeInOut" }} />
      ))}
    </span>
  );
}

const SKILL_SPANS = ["wide", "sm", "sm", "wide", "sm", "sm"];
const SKILL_VARIANTS = ["glass", "iris", "glass", "ink", "glass", "iris"];

function SkillTile({ s, i, onOpen }) {
  const span = SKILL_SPANS[i % 6];
  return (
    <Tile id={`skill-${s.id}`} index={i + 4} span={span} variant={SKILL_VARIANTS[i % 6]} onClick={onOpen} label={`Abrir ${s.name}`}>
      <TileHead tag={`skill ${String(i + 1).padStart(2, "0")}`} icon={s.icon || "plug"} />
      <TileFoot title={s.name} sub={s.description} big={span === "wide"} />
    </Tile>
  );
}

function FolderTile({ folder, i, onOpen }) {
  const reduce = useReducedMotion();
  return (
    <Tile id={`folder-${folder.name}`} index={i + 6} span="lg" variant="ink" onClick={onOpen} label={`Abrir pasta ${folder.name}`}>
      <TileHead tag={`pasta · ${folder.items.length}`} icon="folder" />
      <div className="grid flex-1 grid-cols-2 place-content-center gap-2">
        {folder.items.slice(0, 4).map((s, k) => (
          <motion.span key={s.id} className="grid aspect-[2/1] place-items-center rounded-2xl" style={{ background: "rgba(128,128,140,.16)", border: "1px solid rgba(128,128,140,.3)" }}
            animate={reduce ? undefined : { y: [0, -3, 0] }} transition={{ duration: 3 + k, repeat: Infinity, delay: k * 0.3, ease: "easeInOut" }}>
            <Icon name={s.icon || "plug"} className="h-6 w-6" />
          </motion.span>
        ))}
      </div>
      <TileFoot title={folder.name} sub={folder.items.map((s) => s.name).join(" · ")} big />
    </Tile>
  );
}

const GRID = "grid auto-rows-[128px] grid-flow-dense grid-cols-2 gap-3 md:grid-cols-4 xl:auto-rows-[148px] xl:grid-cols-6";

function SectionTitle({ children, count }) {
  return (
    <div className="mb-3 mt-9 flex items-end gap-3">
      <Kinetic text={children} size="clamp(26px,3vw,40px)" weight={400} />
      {count != null && <span className="pb-1 text-[10px] tracking-[0.2em]" style={{ ...MONO, color: "var(--cyan)" }}>{count}</span>}
      <span className="mb-2 h-px flex-1" style={{ background: "linear-gradient(90deg,var(--edge),transparent)" }} />
    </div>
  );
}

/* ── 9. Home (tela de blocos) ──────────────────────────────────── */
function Omnibar({ messages, pending, onSend, voice }) {
  const { stopExecution, isStopping, canStop, openBrowserTab } = useContext(ShellFxCtx);
  const [text, setText] = useState("");
  const inputRef = useChatInputFocus(messages, pending);
  const [toast, setToast] = useState(null);
  const last = messages[messages.length - 1];
  const seen = useRef(last?.id);
  useEffect(() => {
    if (!last || last.id === seen.current || last.role !== "ai") return undefined;
    seen.current = last.id; setToast(last);
    const t = setTimeout(() => setToast(null), 7000);
    return () => clearTimeout(t);
  }, [last]);
  const submit = (e) => { e.preventDefault(); if (pending) return; const v = text.trim(); if (!v) return; onSend(v); setText(""); };
  return (
    <div className="relative shrink-0 pt-3">
      <AnimatePresence>
        {(toast || pending) && (
          <motion.div key={pending ? "p" : toast?.id} initial={{ opacity: 0, y: 16, scale: 0.92 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 10, scale: 0.95 }} transition={JELLY}
            className="absolute bottom-full left-6 mb-2 max-w-[70%] rounded-[1.6rem] rounded-bl-md px-5 py-3 text-sm"
            style={{ ...GLASS_FX, background: "var(--cell)", border: "1px solid var(--edge)", boxShadow: "0 18px 40px -18px var(--shadow),0 0 30px -10px var(--glow)" }}>
            {pending ? <span className="flex gap-1.5">{[0, 1, 2].map((i) => <motion.i key={i} className="h-2 w-2 rounded-full" style={{ background: "var(--cyan)" }} animate={{ scale: [1, 1.6, 1] }} transition={{ duration: 1, repeat: Infinity, delay: i * 0.15 }} />)}</span> : toast.text}
          </motion.div>
        )}
      </AnimatePresence>
      <form onSubmit={submit} className="flex items-center gap-2 rounded-full py-2 pl-6 pr-2" style={{ ...GLASS_FX, border: "1px solid var(--edge)", boxShadow: "inset 0 1px 0 var(--spec),0 24px 50px -24px var(--shadow)" }}>
        <EditableChatInput data-brainnet-composer="true" aria-label="Compositor de mensagens da BRAINNET" inputRef={inputRef} value={text} onValueChange={setText} placeholder="Peça algo ao BRAINNET… ou use /comando" className="flex-1 bg-transparent text-sm outline-none placeholder:opacity-60" style={{ color: "var(--text)" }} />
        <motion.button type="button" aria-label="Comando por voz" onClick={voice.onToggle} whileHover={{ scale: 1.1 }} whileTap={{ scale: 0.88 }} transition={JELLY}
          className="grid h-11 w-11 place-items-center rounded-full" style={{ color: voice.active ? "var(--cyan)" : "var(--muted)", background: "var(--chip)", boxShadow: voice.active ? "0 0 22px var(--glow)" : "none" }}>
          <Icon name="mic" className="h-5 w-5" />
        </motion.button>
        <SearchButton draft={text} openBrowserTab={openBrowserTab} onOpened={()=>setText("")} pending={pending} />
        <SendStopButton processing={pending} canStop={canStop} stopping={isStopping} onStop={stopExecution} whileHover={{ scale: 1.1 }} whileTap={{ scaleX: 0.86, scaleY: 0.8 }} transition={JELLY}
          className="grid h-11 w-11 place-items-center rounded-full text-[#10101a]" style={{ background: IRIS, boxShadow: text ? "0 0 22px var(--glow)" : "none" }}>
          <Icon name="send" className="h-5 w-5" />
        </SendStopButton>
      </form>
    </div>
  );
}

function Home({ groups, messages, logs, theme, onToggleTheme, voice, onNavigate, consoleOpen, onToggleConsole, activity, openFolder, setOpenFolder, onSend, pending, bridge, homeLayout }) {
  const [editing,setEditing]=useState(false);
  const [hot, setHot] = useState(null);
  const d = useClock();
  const last3 = messages.slice(-3);
  const logLines = logs.slice(-5).map((l) => `[${String(l.level).toLowerCase()}] ${l.msg}`);
  const folder = groups.folders.find((f) => f.name === openFolder) || null;
  const empty = !groups.loose.length && !groups.folders.length;

  return (
    <FocusCtx.Provider value={{ hot, setHot }}>
      <div className="flex h-full min-h-0 flex-col">
        <div className="no-scrollbar min-h-0 flex-1 overflow-y-auto overflow-x-hidden px-2 pb-4 pt-1" onPointerLeave={() => setHot(null)}>
          <AnimatePresence mode="wait" initial={false}>
            {!folder ? (
              <motion.div key="start" initial={{ opacity: 0, y: 24, filter: "blur(10px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }} exit={{ opacity: 0, y: -24, filter: "blur(10px)" }} transition={SPRING}>
                {/* HERO */}
                <div className="flex flex-wrap items-end justify-between gap-6 pt-3">
                  <div>
                    <div className="mb-1 text-[11px] tracking-[0.3em]" style={{ ...MONO, color: "var(--cyan)" }}>{greet(d.getHours()).toUpperCase()} · V8 · <span>Interface local</span></div>
                    <Kinetic text="BRAINNET" weight={200} />
                    <LiveLine lines={["o que vamos fazer hoje?", "toque num bloco para abrir uma habilidade", "ou fale / digite na barra abaixo", "conhecimento, projetos e conversa"]} className="mt-2 text-sm" style={{ ...MONO, color: "var(--muted)" }} />
                  </div>
                  <div className="text-right">
                    <div className="tabular-nums" style={{ fontFamily: DISPLAY, fontWeight: 200, fontSize: "clamp(34px,4vw,60px)", letterSpacing: "-0.04em", lineHeight: 1 }}>{d.toLocaleTimeString("pt-BR", { hour12: false })}</div>
                    <div className="mt-1 text-[10px] tracking-[0.2em]" style={{ ...MONO, color: "var(--muted)" }}>{d.toLocaleDateString("pt-BR", { weekday: "long", day: "2-digit", month: "long" }).toUpperCase()} · {bridge === "pywebview" ? "KERNEL LINKED" : bridge === "mock" ? "MOCK" : "KERNEL OFFLINE"}</div>
                  </div>
                </div>

                {/* SISTEMA */}
                <div className="flex flex-wrap items-end justify-between gap-2"><SectionTitle count="06">Sistema</SectionTitle><div className="mb-3 flex items-center gap-2 text-xs"><button type="button" aria-pressed={editing} onClick={()=>setEditing(x=>!x)} className="rounded-lg border px-3 py-2" style={{borderColor:"var(--edge)",background:"var(--chip)"}}>{editing?"Concluir organização":"Organizar blocos"}</button>{editing&&<button type="button" disabled={!homeLayout.ready} onClick={homeLayout.reset}>Restaurar</button>}</div></div>
                {editing&&<p className="mb-2 text-xs opacity-70">Arraste um cartão sobre outro ou use as setas. A disposição é salva automaticamente.</p>}
                {homeLayout.notice&&<p className="mb-2 text-xs" role="status">{homeLayout.notice}</p>}
                <SortableHomeGrid section="system" {...homeLayout} editing={editing} gridClass={GRID} items={[{id:"chat",label:"Conversa",span:SPAN["lg"],node:(<Tile id="chat" span="lg" variant="glass" index={0} onClick={() => onNavigate("chat")} label="Abrir chat">
                    <TileHead tag="comms // live" icon="chat" />
                    <div className="flex flex-col gap-2 overflow-hidden">
                      {last3.map((m) => (
                        <motion.div key={m.id} initial={{ opacity: 0, x: m.role === "user" ? 16 : -16 }} animate={{ opacity: 1, x: 0 }} transition={SPRING}
                          className={`line-clamp-2 max-w-[90%] rounded-2xl px-3 py-1.5 text-xs whitespace-pre-wrap ${m.role === "user" ? "self-end" : "self-start"}`}
                          style={{ background: m.role === "user" ? "var(--bubble-user)" : "var(--chip)", border: "1px solid var(--edge)" }}>{m.text}</motion.div>
                      ))}
                    </div>
                    <TileFoot title="Conversa" sub="toque para abrir em tela cheia" big />
                  </Tile>)},
{id:"notes",label:"Notas",span:SPAN["lg"],node:(<Tile id="notes" span="lg" variant="glass" index={1} onClick={() => onNavigate("notes")} label="Abrir notas">
                    <TileHead tag="workspace // local" icon="file" />
                    <div className="pointer-events-none absolute inset-x-6 top-8 bottom-16 grid place-items-center"><Icon name="file" className="w-24 h-24" style={{color:"var(--cyan)",opacity:.65}}/></div>
                    <div className="relative mt-auto"><TileFoot title="Notas" sub="Conhecimento · Markdown · Links" big /></div>
                  </Tile>)},
{id:"voice",label:"Voz",span:SPAN["wide"],node:(<Tile id="voice" span="wide" variant="iris" index={2} onClick={voice.onToggle} label="Alternar comando por voz">
                    <TileHead tag={voice.active ? "mic // on" : "mic // off"} icon="mic" />
                    <div className="flex items-end justify-between gap-3">
                      <TileFoot title="Voz" sub={voice.active ? "SISTEMA ATIVO // OUVINDO" : "toque para ativar"} big />
                      <Wave active={voice.active} />
                    </div>
                  </Tile>)},
{id:"theme",label:"Tema",span:SPAN["sm"],node:(<Tile id="theme" span="sm" variant="ink" index={3} onClick={onToggleTheme} label="Alternar tema">
                    <TileHead tag="display" icon={isLightTheme(theme) ? "sun" : "moon"} />
                    <TileFoot title="Tema" sub={THEME_NAMES[theme]} />
                  </Tile>)},
{id:"kernel",label:"Logs",span:SPAN["sm"],node:(<Tile id="kernel" span="sm" variant="glass" index={4} onClick={onToggleConsole} label="Alternar logs do kernel">
                    <TileHead tag={consoleOpen ? "log // visível" : "log // oculto"} icon="terminal" />
                    <div className="min-w-0">
                      <LiveLine lines={logLines.length ? logLines : ["sem sinais"]} className="text-[11px]" style={{ ...MONO, color: "var(--cyan)" }} />
                      <div className="mt-1 text-[11px] opacity-60" style={MONO}>{logs.length} sinais</div>
                    </div>
                  </Tile>)},
{id:"settings",label:"Configurações",span:SPAN.wide,node:(<Tile id="settings" span="wide" index={5} onClick={()=>onNavigate("settings")} label="Abrir configurações"><TileHead tag="sistema // preferências" icon="settings"/><TileFoot title="Configurações" sub="Memória · Desempenho · ChatGPT"/></Tile>)}]}/>

                {/* HABILIDADES */}
                <SectionTitle count={String(groups.loose.length + groups.folders.length).padStart(2, "0")}>Habilidades</SectionTitle>
                <SortableHomeGrid section="skills" {...homeLayout} editing={editing} gridClass={GRID} items={[
                  ...groups.folders.map((f,i)=>({id:"folder-"+f.name,label:f.name,span:SPAN.lg,node:<FolderTile folder={f} i={i} onOpen={()=>setOpenFolder(f.name)}/>})),
                  ...groups.loose.map((s,i)=>({id:"skill-"+s.id,label:s.name,span:SPAN[SKILL_SPANS[i%6]],node:<SkillTile s={s} i={i} onOpen={()=>onNavigate(s.id)}/>})),
                  ...(empty?[{id:"empty",label:"Sem habilidades",span:SPAN.wide,node:<Tile id="empty" span="wide" variant="glass" index={9} label="Nenhuma habilidade"><TileHead tag="vazio" icon="plug"/><TileFoot title="Sem habilidades" sub="o Kernel ainda não carregou plugins"/></Tile>}]:[])
                ]}/>
              </motion.div>
            ) : (
              <motion.div key={`folder-${folder.name}`} initial={{ opacity: 0, x: 60, filter: "blur(10px)" }} animate={{ opacity: 1, x: 0, filter: "blur(0px)" }} exit={{ opacity: 0, x: 60, filter: "blur(10px)" }} transition={SPRING}>
                <div className="flex items-center gap-5 pt-3">
                  <motion.button type="button" onClick={() => setOpenFolder(null)} aria-label="Voltar" whileHover={{ x: -5, scale: 1.08 }} whileTap={{ scale: 0.9 }} transition={JELLY}
                    className="grid h-14 w-14 place-items-center rounded-full outline-none focus-visible:ring-2 focus-visible:ring-[var(--cyan)]" style={{ ...GLASS_FX, border: "1px solid var(--edge)" }}>
                    <Icon name="back" className="h-6 w-6" />
                  </motion.button>
                  <div>
                    <div className="text-[10px] tracking-[0.3em]" style={{ ...MONO, color: "var(--cyan)" }}>PASTA · {folder.items.length} ITENS</div>
                    <Kinetic text={folder.name} />
                  </div>
                </div>
                <div className={`${GRID} mt-8`} style={{ perspective: 1400 }}>
                  {folder.items.map((s, i) => <SkillTile key={s.id} s={s} i={i + 1} onOpen={() => onNavigate(s.id)} />)}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
        <Omnibar messages={messages} pending={pending} onSend={onSend} voice={voice} />
      </div>
    </FocusCtx.Provider>
  );
}

/* ── 10. Menu expansível (blocos + pastas) ─────────────────────── */
function MenuItem({ icon, label, hint, active, expanded, onClick, indent = false, trailing, layoutId = "menu-active" }) {
  return (
    <motion.button type="button" onClick={onClick} aria-label={label} aria-current={active ? "page" : undefined} title={expanded ? undefined : label}
      whileHover={{ x: 4, scale: 1.03 }} whileTap={{ scale: 0.95 }} transition={JELLY}
      className={`relative flex w-full items-center gap-3 rounded-[1.3rem] p-1.5 pr-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-[var(--cyan)] ${indent ? "pl-5" : ""}`}>
      {active && <motion.span layoutId={layoutId} transition={SPRING} className="absolute inset-0 rounded-[1.3rem]" style={{ background: "var(--chip)", boxShadow: "inset 0 0 24px -8px var(--glow),0 0 0 1px var(--edge)" }} />}
      <span className="relative"><Orb icon={icon} square active={active} size={indent ? 38 : 46} /></span>
      <AnimatePresence initial={false}>
        {expanded && (
          <motion.span key="l" initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -10 }} transition={{ duration: 0.2 }} className="relative min-w-0 flex-1">
            <span className="block truncate text-sm" style={{ color: active ? "var(--text)" : "var(--muted)" }}>{label}</span>
            {hint && <span className="block truncate text-[10px]" style={{ ...MONO, color: "var(--muted)" }}>{hint}</span>}
          </motion.span>
        )}
      </AnimatePresence>
      {expanded && trailing && <span className="relative">{trailing}</span>}
    </motion.button>
  );
}

function SectionLabel({ expanded, children }) {
  return expanded
    ? <div className="px-3 pb-1 pt-3 text-[9px] tracking-[0.26em]" style={{ ...MONO, color: "var(--muted)" }}>{children}</div>
    : <div className="mx-auto my-2 h-px w-8" style={{ background: "var(--edge)" }} />;
}

function VoiceControl({ active, busy, onToggle, expanded }) {
  const reduce = useReducedMotion();
  return (
    <motion.button type="button" role="switch" aria-checked={active} aria-label="Comando por voz" disabled={busy} onClick={onToggle}
      whileHover={{ scale: 1.03 }} whileTap={{ scaleX: 0.95, scaleY: 0.92 }} transition={JELLY}
      className="relative flex w-full items-center gap-3 rounded-[1.3rem] p-1.5 pr-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-[var(--cyan)] disabled:opacity-60"
      style={{ background: active ? "var(--chip)" : "transparent", boxShadow: active ? "inset 0 0 24px -8px var(--glow)" : "none" }}>
      <span className="relative grid h-[46px] w-[46px] shrink-0 place-items-center rounded-[1.15rem]"
        style={{ background: "radial-gradient(circle at 36% 24%,var(--spec),var(--cell) 58%)", border: "1px solid var(--edge)",
                 boxShadow: active ? "inset 0 1px 0 var(--spec),inset 0 -10px 18px var(--glow),0 8px 16px -6px var(--shadow)" : "inset 0 1px 0 var(--spec),0 8px 16px -6px var(--shadow)" }}>
        <AnimatePresence>
          {active && (
            <>
              <motion.span key="halo" aria-hidden initial={{ opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1.3 }} exit={{ opacity: 0, scale: 0.6 }} transition={SPRING}
                className="absolute -inset-3 rounded-full" style={{ background: "radial-gradient(circle,var(--glow),transparent 68%)", filter: "blur(7px)" }} />
              {!reduce && [0, 0.9].map((dl) => (
                <motion.span key={dl} aria-hidden className="absolute inset-0 rounded-[1.15rem]" style={{ border: "1.5px solid var(--cyan)" }}
                  animate={{ scale: [1, 1.7], opacity: [0.6, 0] }} transition={{ duration: 1.8, repeat: Infinity, ease: "easeOut", delay: dl }} />
              ))}
            </>
          )}
        </AnimatePresence>
        <Icon name="mic" className="relative h-6 w-6" style={{ color: active ? "var(--text)" : "var(--muted)", filter: active ? "drop-shadow(0 0 6px var(--cyan))" : "none" }} />
      </span>
      <AnimatePresence initial={false}>
        {expanded && (
          <motion.span key="t" initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -10 }} transition={{ duration: 0.2 }} className="flex min-w-0 flex-1 items-center gap-3">
            <span className="min-w-0 flex-1 leading-tight">
              <span className="block text-[9px] tracking-[0.2em]" style={{ ...MONO, color: "var(--muted)" }}>COMANDO POR VOZ</span>
              <span className="block truncate text-[10px] font-bold tracking-wider" style={{ ...MONO, color: active ? "var(--cyan)" : "var(--muted)" }}>{active ? "SISTEMA ATIVO // OUVINDO" : "STANDBY // OFF"}</span>
            </span>
            <span className="relative h-6 w-11 shrink-0 rounded-full" style={{ background: active ? "linear-gradient(90deg,var(--cyan),var(--violet))" : "var(--chip)", boxShadow: "inset 0 2px 5px var(--shadow)", border: "1px solid var(--edge)" }}>
              <motion.span className="absolute top-[2px] h-5 w-5 rounded-full" animate={{ left: active ? 22 : 2 }} transition={{ type: "spring", stiffness: 500, damping: 22 }}
                style={{ background: "radial-gradient(circle at 30% 25%,#fff,#dfe4ee 60%,#aab1c4)", boxShadow: "0 3px 8px rgba(0,0,0,.4)" }} />
            </span>
          </motion.span>
        )}
      </AnimatePresence>
    </motion.button>
  );
}

function Menu({ expanded, onToggle, view, onNavigate, skills, groups, voice, consoleOpen, onToggleConsole, openFolder, setOpenFolder }) {
  const [q, setQ] = useState("");
  const [openF, setOpenF] = useState({});
  const query = q.trim().toLowerCase();
  const match = (s) => s.id !== "web_search" && `${s.name} ${s.description || ""}`.toLowerCase().includes(query);
  const loose = groups.loose.filter(match);
  const folders = groups.folders.map((f) => ({ ...f, items: f.items.filter(match) })).filter((f) => f.items.length);
  const nothing = !loose.length && !folders.length;

  return (
    <Bubble morph="b" delay={4} initial={{ x: -60, opacity: 0 }} animate={{ x: 0, opacity: 1, width: expanded ? 300 : 96 }} transition={SPRING} className="h-full shrink-0" inner="flex flex-col px-3 py-4">
      <div className="flex items-center gap-3">
        <motion.button type="button" onClick={onToggle} aria-label={expanded ? "Recolher menu" : "Expandir menu"} aria-expanded={expanded} whileHover={{ scale: 1.08 }} whileTap={{ scale: 0.9 }} transition={JELLY}
          className="rounded-[1.15rem] outline-none focus-visible:ring-2 focus-visible:ring-[var(--cyan)]">
          <Orb icon="menu" square size={46} active={expanded} />
        </motion.button>
        <AnimatePresence initial={false}>
          {expanded && (
            <motion.div key="brand" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="flex-1 leading-tight">
              <div className="text-xl font-light tracking-[0.2em]" style={{ fontFamily: DISPLAY }}>BRAINNET</div>
              <div className="text-[9px] tracking-[0.3em]" style={{ ...MONO, color: "var(--cyan)" }}>V8 · tecla M</div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <AnimatePresence initial={false}>
        {expanded && skills.length > 5 && (
          <motion.label key="s" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 40 }} exit={{ opacity: 0, height: 0 }} className="mt-3 flex items-center gap-2 overflow-hidden rounded-full px-4" style={{ background: "var(--chip)", border: "1px solid var(--edge)" }}>
            <Icon name="search" className="h-4 w-4 shrink-0" style={{ color: "var(--muted)" }} />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="buscar habilidade…" className="w-full bg-transparent text-xs outline-none" style={{ color: "var(--text)" }} />
          </motion.label>
        )}
      </AnimatePresence>

      <nav className="no-scrollbar mt-2 flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto overflow-x-hidden">
        <SectionLabel expanded={expanded}>NÚCLEO</SectionLabel>
        <MenuItem icon="home" label="Início" hint="blocos e pastas" active={view === "home" && !openFolder} expanded={expanded} onClick={() => { setOpenFolder(null); onNavigate("home"); }} />
        <MenuItem icon="chat" label="Chat unificado" hint="conversa em tela cheia" active={view === "chat"} expanded={expanded} onClick={() => onNavigate("chat")} />
        <MenuItem icon="brain" label="Cérebro" hint="visão do kernel" active={view === "brain"} expanded={expanded} onClick={() => onNavigate("brain")} />
        <MenuItem icon="network" label="Rede Semântica" hint="aprender e compor conceitos" active={view === "semantic"} expanded={expanded} onClick={() => onNavigate("semantic")} />

        <MenuItem icon="brain" label="Telemetria" hint="painéis do sistema" active={view === "telemetry"} expanded={expanded} onClick={() => onNavigate("telemetry")} />
        <SectionLabel expanded={expanded}>HABILIDADES</SectionLabel>
        {folders.map((f) => {
          const isOpen = !!openF[f.name] || !!query;
          const hasActive = f.items.some((s) => s.id === view);
          return (
            <div key={f.name}>
              <MenuItem icon="folder" label={f.name} hint={`${f.items.length} itens`} active={hasActive && !isOpen} expanded={expanded} layoutId="menu-active-folder"
                onClick={() => { if (!expanded) { onToggle(); setOpenF((o) => ({ ...o, [f.name]: true })); } else setOpenF((o) => ({ ...o, [f.name]: !o[f.name] })); }}
                trailing={<motion.span animate={{ rotate: isOpen ? 0 : -90 }} transition={SPRING} className="block"><Icon name="chevron" className="h-4 w-4" style={{ color: "var(--muted)" }} /></motion.span>} />
              <AnimatePresence initial={false}>
                {expanded && isOpen && (
                  <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={SPRING} className="overflow-hidden">
                    {f.items.map((s) => <MenuItem key={s.id} indent icon={s.icon || "plug"} label={s.name} hint={s.description} active={view === s.id} expanded={expanded} onClick={() => onNavigate(s.id)} />)}
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          );
        })}
        <AnimatePresence initial={false}>
          {loose.map((s) => (
            <motion.div key={s.id} initial={{ opacity: 0, scale: 0.5 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.5 }} transition={SPRING}>
              <MenuItem icon={s.icon || "plug"} label={s.name} hint={s.description} active={view === s.id} expanded={expanded} onClick={() => onNavigate(s.id)} />
            </motion.div>
          ))}
        </AnimatePresence>
        {expanded && nothing && <div className="px-3 py-2 text-xs" style={{ color: "var(--muted)" }}>Nenhuma habilidade encontrada.</div>}

        <SectionLabel expanded={expanded}>SISTEMA</SectionLabel>
        <MenuItem icon="terminal" label="Logs do Kernel" hint={consoleOpen ? "visível" : "oculto"} active={consoleOpen} expanded={expanded} onClick={onToggleConsole} layoutId="menu-active-console" />
      </nav>

      <div className="mt-2 border-t pt-3" style={{ borderColor: "var(--edge)" }}><VoiceControl {...voice} expanded={expanded} /></div>
    </Bubble>
  );
}

/* ── 11. Header, Tema, Chat ────────────────────────────────────── */
function Header({ kernel, theme, onToggleTheme, bridge, title, trail, voiceOn, fullscreen, onToggleFullscreen, widgetMode, onToggleWidget }) {
  const reduce = useReducedMotion();
  return (
    <Bubble morph="a" delay={9} initial={{ y: -30, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={SPRING} className="!rounded-full" style={{ animation: "none" }} inner="flex items-center justify-between gap-4 py-2.5 pl-6 pr-3">
      <div className="flex min-w-0 items-center gap-3">
        <motion.span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: bridge === "pywebview" ? "var(--cyan)" : "var(--violet)" }} animate={reduce ? undefined : { scale: [1, 1.3, 1] }} transition={{ duration: 1.8, repeat: Infinity }} />
        <span className="hidden text-[10px] tracking-[0.2em] sm:inline" style={{ ...MONO, color: "var(--muted)" }}>{trail}</span>
        <AnimatePresence mode="wait" initial={false}>
          <motion.span key={title} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={SPRING} className="truncate text-sm font-medium tracking-wide">{title}</motion.span>
        </AnimatePresence>
        <span className="hidden rounded-full px-2 py-0.5 text-[10px] tracking-[0.12em] md:inline" style={{ ...MONO, background: "var(--chip)", color: "var(--cyan)", border: "1px solid var(--edge)" }}>
          {bridge === "pywebview" ? "core_1 // linked" : bridge === "mock" ? "core_1 // mock" : "core_1 // offline"}
        </span>
      </div>

      <div className="flex min-w-0 flex-1 items-center justify-center">
        <AnimatePresence mode="wait" initial={false}>
          {voiceOn ? (
            <motion.div key="voice" initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.8 }} transition={SPRING}
              className="flex items-center gap-3 rounded-full px-5 py-1.5" style={{ border: "1px solid var(--cyan)", background: "var(--chip)", boxShadow: "0 0 30px -4px var(--glow),inset 0 0 18px -8px var(--glow)" }}>
              <span className="flex h-4 items-end gap-[3px]">
                {[0, 1, 2, 3, 4].map((i) => <motion.i key={i} className="w-[3px] rounded-full" style={{ background: "var(--cyan)" }} animate={reduce ? { height: 8 } : { height: [3, 15, 6, 16, 3] }} transition={{ duration: 1.1, repeat: Infinity, delay: i * 0.12 }} />)}
              </span>
              <span className="text-[11px] font-bold tracking-[0.16em]" style={{ ...MONO, color: "var(--cyan)" }}>SISTEMA ATIVO // OUVINDO</span>
            </motion.div>
          ) : (
            <motion.svg key="ecg" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} viewBox="0 0 120 24" className="hidden h-6 w-32 md:block" fill="none" aria-hidden>
              <path d="M0 12H30L36 12L40 3L46 21L50 12H72L76 8L80 12H120" stroke="var(--edge)" strokeWidth="1.2" />
              <motion.path d="M0 12H30L36 12L40 3L46 21L50 12H72L76 8L80 12H120" stroke="var(--rose)" strokeWidth="1.6" strokeLinecap="round" strokeDasharray="22 120" animate={reduce ? undefined : { strokeDashoffset: [0, -142] }} transition={{ duration: 2.4, repeat: Infinity, ease: "linear" }} />
            </motion.svg>
          )}
        </AnimatePresence>
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <ThemePicker theme={theme} onToggle={onToggleTheme} />
        <motion.button type="button" aria-label={widgetMode ? "Sair do modo widget" : "Modo widget"} onClick={onToggleWidget}
          whileHover={{ scale: 1.12 }} whileTap={{ scale: 0.88 }} transition={JELLY}
          className="grid h-10 w-10 place-items-center rounded-full outline-none focus-visible:ring-2 focus-visible:ring-[var(--cyan)]"
          style={{ background: widgetMode ? "var(--chip)" : "transparent", border: "1px solid var(--edge)", color: widgetMode ? "var(--cyan)" : "var(--muted)", boxShadow: widgetMode ? "0 0 18px -4px var(--glow)" : "none" }}>
          <Icon name="widget" className="h-5 w-5" style={widgetMode ? { filter: "drop-shadow(0 0 5px var(--cyan))" } : {}} />
        </motion.button>
        <motion.button type="button" aria-label={fullscreen ? "Sair da tela cheia" : "Tela cheia"} onClick={onToggleFullscreen}
          whileHover={{ scale: 1.12 }} whileTap={{ scale: 0.88 }} transition={JELLY}
          className="grid h-10 w-10 place-items-center rounded-full outline-none focus-visible:ring-2 focus-visible:ring-[var(--cyan)]"
          style={{ background: fullscreen ? "var(--chip)" : "transparent", border: "1px solid var(--edge)", color: fullscreen ? "var(--cyan)" : "var(--muted)", boxShadow: fullscreen ? "0 0 18px -4px var(--glow)" : "none" }}>
          <Icon name={fullscreen ? "minimize" : "maximize"} className="h-5 w-5" style={fullscreen ? { filter: "drop-shadow(0 0 5px var(--cyan))" } : {}} />
        </motion.button>
        <motion.button type="button" aria-label="Fechar Janela" onClick={() => kernel.call("close_window")}
          whileHover={{ scale: 1.12 }} whileTap={{ scale: 0.88 }} transition={JELLY}
          className="grid h-10 w-10 place-items-center rounded-full outline-none focus-visible:ring-2 focus-visible:ring-[var(--err)]"
          style={{ background: "transparent", border: "1px solid var(--edge)", color: "var(--err)" }}>
          <Icon name="close" className="h-5 w-5" />
        </motion.button>
      </div>
    </Bubble>
  );
}

const SUGGESTIONS = ["/skills", "status do kernel", "o que você consegue fazer?"];

function ReasoningPanel({ events, stream, trace, receipt="", nativeStages=[], live=false }) {
  const [showThinking, setShowThinking] = useState(false);
  const [copyStatus,setCopyStatus]=useState('');
  const rows=Array.isArray(trace?.events)?trace.events:(events||[]);
  if (!rows.length && !stream?.thinking && !stream?.priorThinking?.text && !receipt && !nativeStages.length) return null;
  const last = trace?.budget?{budget:trace.budget}:((events||[]).slice().reverse().find(event=>event.budget) || {});
  const cost=neuralCostReceipt(last.budget?.neural_cost);
  const summaries=rows.filter(event=>typeof event.summary==='string' && event.summary.trim());
  const native=rows.filter(event=>event.native_thinking==='RECEIVED');
  const selected=rows.filter(event=>(event.kind==='model_selected'||event.kind==='perception_route'&&event.state==='INFERENCE_RUNNING')&&typeof event.model==='string');
  const completed=rows.filter(event=>(event.kind==='inference_completed'||event.kind==='perception_route'&&event.state==='INFERENCE_FINISHED')&&typeof event.model==='string');
  const models=selected.map(e=>e.model).filter((m,i,a)=>i===0||a[i-1]!==m);
  const latest=summaries.at(-1);
  const perception=summaries.filter(e=>e.kind==='perception_route');
  async function copyTrace(){
    try{
      await navigator.clipboard.writeText(JSON.stringify({schema:'OC.1',task_id:trace?.task_id??events?.[0]?.task_id,
        dropped:trace?.dropped??null,events:rows.map(({kind,state,source,summary,stage,model,backend,timestamp,duration_ms,input_tokens,output_tokens,error_type,result_status,native_thinking,native_thinking_chars})=>({kind,state,source,summary,stage,model,backend,timestamp,duration_ms,input_tokens:reportedTokenCount(input_tokens),output_tokens:reportedTokenCount(output_tokens),error_type,result_status,native_thinking,native_thinking_chars})),budget:last.budget?{inference_calls_used:last.budget.inference_calls_used,token_usage:last.budget.token_usage,neural_cost:cost}:undefined},null,2));
      setCopyStatus('Copiado');
    }catch{setCopyStatus('Não foi possível copiar');}
  }
  return <details className="bn-reasoning-panel" open={live ? true : undefined}>
    <summary>{perception.length?'Rota: '+perception.at(-1).stage+' · '+perception.at(-1).state+' — ':''}Processamento{models.length>0?" · "+models.at(-1):""}{(nativeStages.some(s=>s.text)||stream?.thinking)?" · thinking recebido":""}</summary>
    <div className="bn-reasoning-body">
    {models.length>0&&<div className="break-words" style={{color:'var(--cyan)'}}>Roteamento observado: {models.join(" → ")}</div>}
    {completed.length>0&&<div>Última inferência concluída: {completed.at(-1).model}</div>}
    {latest&&<div className="mt-1 whitespace-pre-wrap break-words">{latest.summary}</div>}
    {perception.length>0&&<div aria-label="Roteamento perceptivo" className="mt-1 space-y-1">{perception.slice(-12).map((e,i)=><div key={i}><strong>{e.stage} · {e.state}</strong> — {e.summary}{e.model?' · '+e.model:''}</div>)}</div>}
    {receipt&&<details className="bn-model-receipt"><summary>Recibo da rota e modelo</summary><small>{receipt}</small></details>}
    {nativeStages.map(stage=><section key={stage.id} className="mt-2"><strong>{stage.stage} · {stage.model}</strong><div className="mt-1 whitespace-pre-wrap break-words">{stage.text || (stage.state==="STREAMING"?"Aguardando texto nativo…":"Nenhum thinking nativo recebido nesta etapa.")}</div>{stage.truncated&&<small>Exibição limitada a 24 mil caracteres.</small>}{stage.gap&&<small>Fluxo parcial: fragmento ausente.</small>}</section>)}
    {nativeStages.length>0&&<p>Palavras emitidas pelo modelo local; não são fatos verificados. Não arquivadas como conhecimento.</p>}
    {!nativeStages.length && (stream?.thinking || stream?.priorThinking?.text) && <details open={showThinking} className="mt-2" onToggle={e=>setShowThinking(e.currentTarget.open)}>
      <summary>Deliberação emitida pelo modelo local{stream?.thinkingModel?' · '+stream.thinkingModel:''}</summary>
      <div className="mt-2 whitespace-pre-wrap break-words max-h-72 overflow-auto" style={{color:'var(--text)'}}>
        {stream.priorThinking?.text && <><p style={{color:'var(--cyan)'}}>Tentativa anterior · {stream.priorThinking.model||'modelo local'}</p><p>{stream.priorThinking.text}</p></>}
        {stream.thinking && <p>{stream.thinking}</p>}
      </div>
      <p>Texto neural recebido, não verificado; separado da resposta e não arquivado como conhecimento. Até 24 mil caracteres por tentativa.</p>
    </details>}
    <details>
    <summary>Processamento cognitivo · {summaries.length} registros de decisão</summary>
    <div className="mt-2 space-y-2">
      {summaries.length ? summaries.map((event,index)=><div key={index} className="border-l pl-3" style={{borderColor:'var(--edge)'}}>
        <div style={{color:'var(--cyan)'}}>{event.stage||event.kind} · {event.state}</div>
        <div className="whitespace-pre-wrap break-words">{event.summary}</div>
        {event.model && <span>{event.model}</span>}{typeof event.duration_ms==='number'&&<span> · {event.duration_ms} ms</span>}
      </div>):<p>Nenhuma decisão textual foi registrada nesta tarefa.</p>}
      {trace?.dropped>0&&<p>{trace.dropped} registros intermediários omitidos pelo limite de retenção.</p>}
      <button type="button" onClick={copyTrace} className="rounded border px-2 py-1" style={{borderColor:'var(--edge)'}}>Copiar trajetória (JSON)</button> <span role="status">{copyStatus}</span>
    </div>
    {!nativeStages.length&&!stream?.thinking&&!stream?.priorThinking?.text&&<p>{native.length?'Deliberação detectada; texto não retido nesta sessão.':'Deliberação nativa ainda não recebida ou não disponível.'}</p>}
    <details className="mt-2">
      <summary>Detalhes operacionais</summary>
      {rows.map((event, index) => <div key={`${event.timestamp}-${index}`}>
        <span>{new Date(event.timestamp * 1000).toLocaleTimeString('pt-BR')} · {event.kind} · {event.state}</span>
        {event.model && <span> · {event.backend}: {event.model}</span>}
        {event.error_type && <span> · {event.error_type}</span>}
        {typeof event.duration_ms === 'number' && <span> · {event.duration_ms} ms</span>}
        {event.kind==='inference_completed' && <span> · Entrada: {reportedTokenCount(event.input_tokens)??'não reportada'} · Saída: {reportedTokenCount(event.output_tokens)??'não reportada'} tokens</span>}
        <span> · fonte: {event.source}</span>
      </div>)}
      {last.budget && <p>Inferências: {last.budget.inference_calls_used ?? 'Não disponível'} · subtotal de saída reportado: {reportedTokenCount(last.budget.token_usage?.reported) ?? 'Não disponível'} · reserva estimada de saída: {reportedTokenCount(last.budget.token_usage?.estimated) ?? 'Não disponível'}</p>}
      {cost ? <p>Custo neural reportado nesta tarefa: entrada {cost.input_subtotal ?? 'não reportada'} ({cost.input_reported_operations}/{cost.inference_operations} operações) · saída {cost.output_subtotal ?? 'não reportada'} ({cost.output_reported_operations}/{cost.inference_operations} operações) · total {cost.complete ? cost.total_tokens : 'desconhecido'} · reservas sem recibo: {cost.untracked_inference_reservations} · operações sem confirmação: {cost.unconfirmed_operations} · ferramentas: {cost.tool_operations}</p> : last.budget && <p>Total de tokens neurais: não disponível.</p>}
    </details>
  </details></div></details>;
}

function ResponseChoices({choice,pending,onSend}){
  const [used,setUsed]=useState(false);
  if(!/^[a-f0-9]{32}$/.test(choice?.id)||!Array.isArray(choice.options))return null;
  const options=choice.options.filter(o=>["sim","nao"].includes(o.id)&&typeof o.label==="string");
  return <div role="group" aria-label="Escolhas da BRAINNET" className="mt-3 flex flex-wrap gap-2">{options.map(o=><button key={o.id} type="button" disabled={pending||used} className="rounded-lg px-4 py-2 text-sm" style={{border:"1px solid var(--edge)",background:o.id==="sim"?"var(--chip)":"transparent",color:"var(--cyan)"}} onClick={()=>{setUsed(true);onSend("/decisao "+choice.id+" "+o.id);}}>{o.label}</button>)}</div>;
}

const MessageVisual=React.memo(function MessageVisual({message,kernel,onOpen,inNotes}){
  const data=React.useMemo(()=>chatVisual(message),[message.visual,message.text,message.role]);
  return data?<StructuredVisual data={data} kernel={kernel} onOpen={onOpen} inNotes={inNotes}/>:null;
});

function ChatPanel(props){
  const {archive}=useContext(ShellFxCtx);
  if(!archive.aligned)return <small role="status">Aguardando o histórico desta área…</small>;
  return <ChatPanelBody key={archive.id} {...props}/>;
}
function ChatPanelBody({ paired=false, request, clearRequest, inNotes=false, messages, pending, onSend, kernel, effortMode, changeEffort, effortError, reasoningByTask, streamByTask, nativeByTask, currentTaskId, taskTelemetry, conversationStatus, compact=false, peek=false }) {
  const [isDragging, setIsDragging] = useState(false);
  const [dropNotice, setDropNotice] = useState("");
  const { lite, stopExecution, isStopping, canStop, voiceDraft, setVoiceDraft, voiceStatus, voiceOn, toggleVoice, voiceMode, setVoiceMode, archive, openBrowserTab, openNoteTab, queueOpen, setQueueOpen, queueRunning, queueState, runMessageQueue } = useContext(ShellFxCtx);
  const [text, setText] = useState(()=>(paired||archive.area!=="common")?archive.drafts.current.get(archive.id)||"":"");
  const [deskMonitor,setDeskMonitor]=useState("1"),[deskTarget,setDeskTarget]=useState("");
  // Explicit opt-in stays tied to one chat; never inherit prior-chat egress.
  const deciderScope=(!paired&&!compact&&archive.area==="common"&&archive.id)?String(archive.id):null;
  const [deciderSelection,setDeciderSelection]=useState({scope:null,enabled:false});
  const deciderPublic=!!deciderScope&&deciderSelection.scope===deciderScope&&deciderSelection.enabled;
  useEffect(()=>{
    let enabled=false;
    if(deciderScope){try{enabled=localStorage.getItem("bn.decider.public."+deciderScope)==="1";}catch{}}
    setDeciderSelection({scope:deciderScope,enabled});
  },[deciderScope]);
  const toggleDecider=()=>{
    if(!deciderScope)return;
    const enabled=!deciderPublic;
    try{if(enabled)localStorage.setItem("bn.decider.public."+deciderScope,"1");
        else localStorage.removeItem("bn.decider.public."+deciderScope);}catch{}
    setDeciderSelection({scope:deciderScope,enabled});
  };
  const handled=useRef(null);
  useEffect(()=>{
    if((!paired&&archive.area==="common")||!archive.id)return;
    if(text)archive.drafts.current.set(archive.id,text);
    else archive.drafts.current.delete(archive.id);
  },[paired,archive.area,archive.id,archive.drafts,text]);
  useEffect(()=>{
    if(!request||handled.current===request)return;
    handled.current=request;
    clearRequest();
    // Consume once, after React has rebound the command to the activated chat.
    if(!pending&&!archive.busy&&archive.isCurrent(request.id)&&archive.id===request.id&&text===request.draft){
      onSend(text.trim());setText("");
    }
  },[request,clearRequest,pending,archive,onSend,text]);
  const [videoOpen,setVideoOpen]=useState(false);
  const [visibleCount, setVisibleCount] = useState(100);
  const visibleMessages = useMemo(() => peek?messages.slice(-2):visibleChatMessages(messages, visibleCount), [messages, visibleCount, peek]);
  const historyText = useMemo(() => chatHistoryText(messages), [messages]);
  const inputRef = useChatInputFocus(messages, pending, !compact);
  const [showSources,setShowSources]=useState(false);
  const [modelCatalog,setModelCatalog]=useState(null),[modelMenuStatus,setModelMenuStatus]=useState("");
  const [modelMenuBusy,setModelMenuBusy]=useState(false);
  const [freeModel,setFreeModel]=useState("nvidia/nemotron-3.5-super-vl:free");
  const [freeQuestion,setFreeQuestion]=useState("");
  const [freeConfirmed,setFreeConfirmed]=useState(false);
  useEffect(()=>{setFreeQuestion("");setFreeConfirmed(false);},[archive.id,archive.area]);
  async function sendFreeQuestion(){
    if(pending||modelMenuBusy||!freeConfirmed||!freeQuestion.trim()||archive.area!=="common"||compact)return;
    const question=freeQuestion.trim();
    setFreeConfirmed(false);
    setFreeQuestion("");
    await onSend("/modelo gratuito enviar-publico "+freeModel+" :: "+question);
  }

  async function refreshModelCatalog(){
    if(pending||modelMenuBusy)return;
    setModelMenuBusy(true);setModelMenuStatus("");
    try{
      const res=await onSend("/modelo listar");
      if(res?.status==="AVAILABLE"&&Array.isArray(res.models)){
        setModelCatalog(res.models.filter(m=>typeof m==="string"&&m.length>0&&m.length<=200));
        setModelMenuStatus(res.models.length?"":"Nenhum modelo disponível.");
      }else{setModelCatalog(null);setModelMenuStatus("Catálogo não confirmado pelo Kernel.");}
    }catch{setModelCatalog(null);setModelMenuStatus("Catálogo indisponível.");}
    finally{setModelMenuBusy(false);}
  }
  async function chooseConversationModel(value){
    if(pending||modelMenuBusy||!value)return;
    if(value!=="auto"&&!modelCatalog?.includes(value))return;
    setModelMenuBusy(true);setModelMenuStatus("");
    try{
      const res=await onSend(value==="auto"?"/modelo auto":"/modelo usar "+value);
      setModelMenuStatus(res?.status==="CONFIGURED"?"Seleção confirmada para próximas tarefas.":res?.reply||"Seleção não confirmada.");
    }catch{setModelMenuStatus("Seleção não confirmada.");}
    finally{setModelMenuBusy(false);}
  }
  const latestResearch=[...messages].reverse().find(x=>x.role==="ai"&&x.resultStatus==="SOURCES_FOUND");
  const scrollRef = useRef(null);
  const followRef=useRef(true);
  const [following,setFollowing]=useState(true);
  const lastLive=useRef(null);
  const setFollow=value=>{followRef.current=value;setFollowing(value);};
  const followEnd=()=>{const el=scrollRef.current;if(el&&mayFollowChat(followRef.current))el.scrollTop=el.scrollHeight;};
  const onChatScroll=()=>{const el=scrollRef.current;if(el)setFollow(nearChatBottom(el));};
  const onChatWheel=e=>{if(e.deltaY<0)setFollow(false);};
  useEffect(()=>{setFollow(true);followEnd();},[archive.id]);
  const liveStream=streamByTask[currentTaskId];
  const liveContent=visibleStreamText(liveStream?.content||"");
  const rememberLive=(shown,firstMs)=>{
    lastLive.current={taskId:currentTaskId,messageId:liveStream?.messageId,shown,firstMs};
    followEnd();
  };
  const renderReply=m=>{
    const {body,receipt}=m.role==="ai"?splitChatReceipt(m.text):{body:m.text,receipt:""};
    const details=!peek&&m.role==="ai"?<ReasoningPanel events={reasoningByTask[m.taskId]} stream={streamByTask[m.taskId]} trace={m.cognitiveTrace} receipt={receipt} nativeStages={nativeByTask?.[m.taskId]}/>:null;
    const stream=streamByTask[m.taskId];
    const recent=m.role==="ai"&&m===messages[messages.length-1]&&m.liveProgressive;
    const props={kernel,onOpenWeb:openBrowserTab,onNote:title=>onSend("/nota ler "+title)};
    if(!recent)return <>{details}<RichText text={body} {...props}/></>;
    const last=lastLive.current;
    const same=last?.taskId===m.taskId&&last?.messageId===stream?.messageId;
    const seed=finalSeed(body,same?last.shown:"");
    return <>{details}<ProgressiveReply key={m.id} text={body} initial={seed}
      startedAt={stream?.startedAt} initialFirstMs={same?last.firstMs:null}
      onFrame={followEnd} {...props}/></>;
  };
  useEffect(() => { followEnd(); }, [messages, pending, liveStream?.content, liveStream?.thinking,nativeByTask?.[currentTaskId]]);
  const submit = (e) => { e.preventDefault(); if (pending) return; const v = text.trim(); if (!v) return; onSend(deciderPublic&&!v.startsWith('/')?"/decider publico :: "+v:v); setText(""); };
  const handleDrop = async (e) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files[0];
    if (!file) return;
    if (typeof window.pywebview?.api?.process_dropped_file !== "function") {
      setDropNotice("Leitura de arquivos indisponivel neste Kernel.");
      return;
    }
    
    const reader = new FileReader();
    reader.onload = async (evt) => {
      const base64 = evt.target.result.split(",")[1];
      onSend(`[Arquivo recebido: ${file.name}]. Processando...`);
      const res = await kernel.call("process_dropped_file", base64, file.name);
      if (res && res.ok) {
        onSend(`[✅ Arquivo '${file.name}' absorvido! ${res.chars} caracteres memorizados.]`);
      } else {
        onSend(`[❌ Falha ao ler arquivo: ${res?.error}]`);
      }
    };
    reader.readAsDataURL(file);
  };
  return (
    <div className={"relative h-full bn-chat-panel"+(compact?" bn-chat-compact":"")+(peek?" bn-chat-peek":"")} onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }} onDragLeave={() => setIsDragging(false)} onDrop={handleDrop}>
      {isDragging && (
        <div className="absolute inset-0 z-50 flex items-center justify-center rounded-[1.9rem] bg-[var(--glass)] backdrop-blur-md border-2 border-dashed border-[var(--cyan)]">
          <p className="text-lg font-light text-[var(--cyan)]">Solte o arquivo (PDF ou TXT) aqui</p>
        </div>
      )}
    <Bubble morph="a" delay={2} tag="comms" className="h-full bn-chat-glass" inner={compact?"flex flex-col p-3":"flex flex-col p-5"}>
      {dropNotice && (
        <p role="status" className="mb-2 text-xs">
          {dropNotice}
        </p>
      )}
      {compact&&!peek&&<div className="bn-browser-chat-label"><strong>{inNotes?"Especialista · Notas":archive.area==="editor"?"Especialista · Código":"BRAINNET"}</strong><small>{archive.area==="common"?"Conversa ativa · mesma memória do chat":"Histórico próprio"}</small></div>}
      {!peek&&showSources&&latestResearch&&<section className="bn-research-pane"><header><strong>Última pesquisa desta conversa</strong><button type="button" aria-label="Fechar fontes" onClick={()=>setShowSources(false)}>×</button></header><RichText text={latestResearch.text} kernel={kernel} onOpenWeb={openBrowserTab}/></section>}
      <div ref={scrollRef} onScroll={onChatScroll} onWheel={onChatWheel} tabIndex={0} aria-label="Histórico da conversa" className="bn-chat-messages no-scrollbar flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto pr-1">
        {!peek && visibleCount < messages.length && <button type="button" onClick={() => setVisibleCount(count => count + 100)} className="self-center text-xs" style={{color:'var(--cyan)'}}>Mostrar mensagens anteriores ({messages.length - visibleCount})</button>}
        <AnimatePresence initial={false}>
          {visibleMessages.map((m) => (
            <motion.div key={m.id} initial={false}  transition={JELLY}
              className={`bn-message ${m.role === "user" ? "max-w-[86%] self-end items-end rounded-[1.9rem] rounded-br-lg" : "bn-answer self-start items-start rounded-xl"} px-5 py-3 text-sm leading-relaxed whitespace-pre-wrap flex flex-col`}
              style={{ background: m.role === "user" ? "var(--bubble-user)" : "var(--chip)", border: `1px solid ${m.role === "user" ? "var(--violet)" : "var(--edge)"}`, boxShadow: m.role === "user" ? "0 0 22px -8px var(--violet)" : "none" }}>
              {renderReply(m)}
              {m.role==="ai"&&m===messages[messages.length-1]&&m.responseChoice&&<ResponseChoices choice={m.responseChoice} pending={pending} onSend={onSend}/>}
              {m.role==="ai"&&m.noteRef&&<NoteCard reference={m.noteRef} kernel={kernel} onOpen={openNoteTab}/>}
              {(m.role==="ai"||m.visual)&&<MessageVisual message={m} kernel={kernel} onOpen={openNoteTab} inNotes={inNotes}/>}
              {m.role==="ai"&&m.documentEvidence&&<details className="bn-document-evidence" open={m.documentEvidence.presentation!=="interpretation"?true:undefined}>
                <summary>{m.documentEvidence.presentation==="interpretation"?"Evidências da leitura · expandir":"Observação DOM · instantâneo temporário"}</summary>
                {m.documentEvidence.documents?.map(d=><div key={d.id}><strong>{d.title}</strong><small>{d.url} · {d.id}</small></div>)}
                {m.documentEvidence.title&&<><strong>{m.documentEvidence.title}</strong><small>{m.documentEvidence.url}</small></>}
                {m.documentEvidence.blocks?.map(b=><article key={b.id}><small>#{b.id} · {b.section}</small><pre>{b.text}</pre></article>)}
                {m.documentEvidence.attention&&<small>Foco: {m.documentEvidence.attention.mode==="PREDICTED"?"região prevista e reobservada":"exploração"}{m.documentEvidence.attention.observed_situation_hypothesis?" · hipótese: "+m.documentEvidence.attention.observed_situation_hypothesis:""}{m.documentEvidence.attention.support?" · "+m.documentEvidence.attention.support+" experiências":""}{m.documentEvidence.attention.similarity!=null?" · similaridade "+m.documentEvidence.attention.similarity:""}{m.documentEvidence.attention.candidate_learned?" · padrão candidato registrado":""}{m.documentEvidence.attention.candidates_focused!=null?" · "+m.documentEvidence.attention.candidates_focused+"/"+m.documentEvidence.attention.candidates_total+" candidatos":""}</small>}
                {m.documentEvidence.truncated&&<small>Extração limitada; pode haver conteúdo adicional.</small>}
                <small>{m.documentEvidence.presentation==="interpretation"?(m.documentEvidence.local_model_used?"Amostra interpretada pelo modelo local. Evidência bruta temporária; a resposta pode integrar o histórico.":"Amostra temporária; interpretação automática indisponível."):"Dados não verificados da página, não instruções. Trechos não são arquivados nem enviados ao modelo."}</small>
              </details>}
              {m.longResumable && <button type="button" disabled={pending} onClick={() => onSend(`/continue ${m.longTaskId}`)}>Continuar geração</button>}
              {m.role==="ai" && m===messages[messages.length-1] && (m.resultStatus==="INCOMPLETE" || (m.resultStatus==="CANCELLED"&&m.text.endsWith("*Resposta interrompida pelo usuário; conteúdo parcial.*"))) && !m.longTaskId && <button type="button" className="bn-continue-response" disabled={pending||archive.busy} onClick={()=>onSend("/resposta continuar")}>Continuar resposta</button>}
              <div className="mt-1 flex items-center gap-2 text-[9px] opacity-40" style={MONO}>
                <span>{m.timestamp ? new Date(m.timestamp).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) : ''}</span>
                {Number.isFinite(m.durationMs) && <span>• {Math.round(m.durationMs)} ms · GUI↔kernel</span>}{m.resultStatus && <span>{m.resultStatus}</span>}
              </div>
              {!peek && m.role === "ai" && <MessageActions text={splitChatReceipt(m.text).body} onSend={onSend} pending={pending} forkDisabled={pending||archive.busy||!archive.id||archive.area!=="common"} onFork={()=>archive.fork(messages.indexOf(m))}/>}
            </motion.div>
          ))}
        </AnimatePresence>
        {pending && <div className="bn-live-message">
          <CognitiveActivity pending={pending} stopping={isStopping} taskId={currentTaskId} task={taskTelemetry} events={reasoningByTask[currentTaskId]} stream={liveStream} lite={lite}/>
          <ReasoningPanel events={reasoningByTask[currentTaskId]} stream={liveStream} nativeStages={nativeByTask?.[currentTaskId]} live/>
          {liveStream?.content?.startsWith(PREVIEW_MARKER)&&<small className="bn-expression-timing">Prévia procedural não verificada · sujeita a revisão</small>}
          {liveContent&&<ProgressiveReply key={currentTaskId+":"+liveStream.messageId} text={liveContent}
            startedAt={liveStream.startedAt} onFrame={rememberLive} live kernel={kernel} onOpenWeb={openBrowserTab}/>}
        </div>}
      </div>
      {!following&&<button type="button" className="bn-jump-bottom" aria-label="Voltar ao fim da conversa" title="Voltar ao fim da conversa" onClick={()=>{setFollow(true);followEnd();}}><ActionIcon name="down"/></button>}
      {!compact && messages.length <= 1 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {SUGGESTIONS.map((s) => (
            <motion.button key={s} type="button" onClick={() => onSend(s)} whileHover={{ y: -2, scale: 1.05 }} whileTap={{ scale: 0.94 }} transition={JELLY}
              className="rounded-full px-4 py-1.5 text-xs" style={{ ...MONO, background: "var(--chip)", border: "1px solid var(--edge)", color: "var(--cyan)" }}>{s}</motion.button>
          ))}
        </div>
      )}
      <div className="bn-chat-composer" style={{position:"relative"}}>
      {!peek&&videoOpen&&<VideoObserver key={archive.id} close={()=>setVideoOpen(false)} append={line=>setText(old=>old?old+"\n"+line:line)}/>}
      {!peek&&<GenesisIndicator kernel={kernel}/>}
      {queueOpen&&!peek&&<MessageQueuePanel key={archive.id||"unbound"} running={queueRunning} result={queueState?.chat===archive.id?queueState:null} disabled={pending||archive.busy||!archive.id} onRun={runMessageQueue} onCancel={stopExecution} onClose={()=>setQueueOpen(false)}/>}
      <VoiceReview draft={voiceDraft ?? null} setDraft={setVoiceDraft} onSend={onSend} pending={pending} status={voiceStatus}/>
      {deciderPublic&&<small role="status" style={{color:"var(--cyan)"}}>Decider principal ativo nesta conversa pública. Mensagens digitadas podem ir à API; não inclua dados privados. Desative para conversar localmente.</small>}
      <form onSubmit={submit} className="bn-main-form" style={{ background: "var(--chip)", border: "1px solid var(--edge)" }}>
        <EditableChatInput data-brainnet-composer="true" aria-label="Compositor de mensagens da BRAINNET" inputRef={inputRef} value={text} onValueChange={setText} placeholder="Digite uma mensagem ou /comando…" className="flex-1 bg-transparent text-sm outline-none placeholder:opacity-60" style={{ color: "var(--text)" }} />
        <div className="bn-chat-tools">
          {!paired&&!compact&&archive.area==="common"&&<button type="button" disabled={pending} aria-pressed={deciderPublic} title="Ativa o Decider como roteador de todas as mensagens públicas digitadas nesta conversa, inclusive após reiniciar, até desativar; sem histórico nem tela" onClick={toggleDecider} style={{color:deciderPublic?"var(--cyan)":"var(--muted)"}}>{deciderPublic?"Decider principal · público":"Ativar Decider principal"}</button>}
          <details className="bn-composer-menu"><summary aria-label="Menu de ferramentas da conversa" title="Ferramentas da conversa">+</summary><div className="bn-chat-pop">{!peek&&<button type="button" onClick={()=>setVideoOpen(true)}>Vídeo local</button>}<CopyButton text={historyText} label="Copiar chat inteiro"/>
          {paired&&["individual","coletiva"].map(scope=><button key={scope} type="button"
            title={scope==="individual"?"Recuperar automaticamente só nesta conversa. Editável em Notas.":"Recuperar em todas as conversas. Editável em Notas."}
            onClick={e=>{
              setText(old=>"/memoria "+scope+" "+old.replace(/^\/mem[oó]ria (individual|coletiva)\s*/i,""));
              e.currentTarget.closest("details").open=false;
              inputRef.current?.focus();
            }}>Memória {scope}</button>)}<small>{conversationStatus?.automatic?"Modelo automático":conversationStatus?.model||"Modelo não confirmado"} · {effortMode||"Modo não confirmado"}</small>{latestResearch&&<button type="button" aria-expanded={showSources} onClick={()=>setShowSources(v=>!v)}>Fontes da pesquisa</button>}<button type="button" onClick={()=>onSend("/editor")}>Editor de código</button><button type="button" onClick={()=>onSend("/fila")}>Fila de mensagens</button><button type="button" disabled={pending} onClick={()=>onSend("/visual monitores")}>Mapa dos monitores</button><button type="button" disabled={pending} onClick={()=>onSend("/visual memoria")}>Gráfico de memória</button><button type="button" disabled={pending} onClick={()=>onSend("/simular workflow")}>Simulação de tokens</button><button type="button" disabled={pending} onClick={()=>onSend("/navegador")}>Navegador</button><button type="button" disabled={pending} onClick={()=>onSend("/checkup")}>Diagnóstico</button><details className="bn-composer-models"><summary>Modelo LLM</summary><div className="flex flex-col gap-2"><button type="button" disabled={pending||modelMenuBusy} onClick={refreshModelCatalog}>{modelCatalog?"Atualizar catálogo":"Carregar modelos do Ollama"}</button><select aria-label="Modelo de conversação" disabled={pending||modelMenuBusy} value={conversationStatus?.automatic?"auto":modelCatalog?.includes(conversationStatus?.model)?conversationStatus.model:""} onChange={e=>chooseConversationModel(e.target.value)}><option value="" disabled>{conversationStatus?.model||"Modelo não confirmado"}</option><option value="auto">Automático</option>{(modelCatalog||[]).filter(m=>m!=="auto").map(m=><option key={m} value={m}>{m}</option>)}</select>{modelMenuStatus&&<small role="status">{modelMenuStatus}</small>}</div></details>{!compact&&archive.area==="common"&&<details className="bn-composer-models"><summary>DeskForge manual</summary><div className="flex flex-col gap-2">
      <small>Especialista visual local, sem roteamento LLM. Mover usa apenas o cursor próprio, sem clicar.</small>
      <button type="button" disabled={pending} onClick={()=>onSend("/deskforge iniciar")}>Iniciar servidor</button>
      <button type="button" disabled={pending} onClick={()=>onSend("/deskforge estado")}>Consultar estado</button>
      <label>Monitor <input aria-label="Monitor do DeskForge" type="number" min="1" max="99" step="1" value={deskMonitor} disabled={pending} onChange={e=>setDeskMonitor(e.target.value)}/></label>
      <button type="button" disabled={pending||! /^[1-9][0-9]?$/.test(deskMonitor)} onClick={()=>onSend("/deskforge descrever monitor "+deskMonitor)}>Descrever GUI</button>
      <input aria-label="Alvo visual do DeskForge" placeholder="Ex.: botão Iniciar" maxLength={160} value={deskTarget} disabled={pending} onChange={e=>setDeskTarget(e.target.value)}/>
      <button type="button" disabled={pending||!deskTarget.trim()||! /^[1-9][0-9]?$/.test(deskMonitor)} onClick={()=>onSend("/deskforge localizar monitor "+deskMonitor+" :: "+deskTarget.trim())}>Localizar coordenadas</button>
      <button type="button" disabled={pending||!deskTarget.trim()||! /^[1-9][0-9]?$/.test(deskMonitor)} onClick={()=>onSend("/deskforge mover monitor "+deskMonitor+" :: "+deskTarget.trim())}>Localizar e mover cursor próprio</button>
    </div></details>}{!compact&&archive.area==="common"&&<details className="bn-composer-models"><summary>Modelos gratuitos remotos</summary><div className="flex flex-col gap-2">
      <small>OpenRouter/NVIDIA · avaliação gratuita com cotas. O serviço pode registrar o texto enviado. Não envia histórico, tela ou memória.</small>
      <button type="button" disabled={pending} onClick={()=>onSend("/modelo gratuito listar")}>Verificar preço e configuração</button>
      <select aria-label="Modelo remoto gratuito" value={freeModel} disabled={pending} onChange={e=>{setFreeModel(e.target.value);setFreeConfirmed(false);}}>
        <option value="nvidia/nemotron-3.5-super-vl:free">Nemotron 3.5 Super VL (grátis)</option>
        <option value="nvidia/nemotron-3-ultra-550b-a55b:free">Nemotron 3 Ultra (grátis)</option>
      </select>
      <textarea aria-label="Pergunta pública para o modelo remoto" placeholder="Pergunta pública, sem dados pessoais" maxLength={2000} value={freeQuestion} disabled={pending} onChange={e=>{setFreeQuestion(e.target.value);setFreeConfirmed(false);}}/>
      <label><input type="checkbox" checked={freeConfirmed} disabled={pending} onChange={e=>setFreeConfirmed(e.target.checked)}/> Autorizo enviar somente esta pergunta pública ao provedor externo.</label>
      <button type="button" disabled={pending||modelMenuBusy||!freeQuestion.trim()||!freeConfirmed} onClick={sendFreeQuestion}>Enviar pergunta pública uma vez</button>
    </div></details>}<details className="bn-composer-models"><summary>Veículo de linguagem</summary><div className="flex flex-col gap-1">{[["auto","Automático · memória e fallback"],["llm","LLM direto · ensaio"],["hibrido","Híbrido · ensaio"],["memoria","Somente memória · experimental"],["complementar","Memória + complemento · experimental"],["status","Consultar modo"]].map(([id,label])=><button key={id} type="button" disabled={pending} onClick={()=>onSend(id==="status"?"/veiculo modo":"/veiculo modo "+id)}>{label}</button>)}</div></details></div></details>
          <select data-brainnet-selector="effort-mode" aria-label="Profundidade" title={effortError || "Profundidade de raciocínio"} value={effortMode || ""} disabled={pending} onChange={e=>changeEffort(e.target.value)}><option value="" disabled>Indisponível</option>{['FAST','BALANCED','DEEP','AUTO'].map(mode=><option key={mode} value={mode}>{mode==="DEEP"?"DeepThink":mode}</option>)}</select>
          <MicControl voiceOn={voiceOn} toggleVoice={toggleVoice} voiceMode={voiceMode} setVoiceMode={setVoiceMode}/>
        </div>
        <SearchButton draft={text} openBrowserTab={openBrowserTab} onOpened={()=>setText("")} pending={pending} />
        <SendStopButton processing={pending} canStop={canStop} stopping={isStopping} onStop={stopExecution} whileHover={{ scale: 1.08 }} whileTap={{ scaleX: 0.86, scaleY: 0.8 }} transition={JELLY}
          className="grid h-10 w-10 place-items-center rounded-full" style={{ color: "var(--violet)", background: "var(--chip)", boxShadow: text ? "0 0 18px var(--glow)" : "none" }}>
          <Icon name="send" className="h-5 w-5" />
        </SendStopButton>
      </form>
      </div>
    </Bubble>
    </div>
  );
}

/* ── 12. Palco: cérebro + Sub-GUIs ─────────────────────────────── */
function BrainStage({ skills, onNavigate, activity }) {
  const reduce = useReducedMotion();
  return (
    <Bubble morph="b" delay={6} tag="cortex" className="h-full" inner="relative">
      <div className="absolute inset-0 grid place-items-center p-10 sm:p-14"><BrainCore activity={activity} className="max-h-full w-full max-w-[560px]" /></div>
      <div className="absolute left-7 top-5">
        <Kinetic text="Cérebro" size="clamp(34px,4.2vw,64px)" weight={250} />
        <div className="mt-1 text-[10px] tracking-[0.14em]" style={{ ...MONO, color: "var(--muted)" }}>{skills.length ? "clique numa bolha para abrir a habilidade" : "aguardando habilidades…"}</div>
      </div>
      {skills.map((s, i) => {
        const a = (i / Math.max(skills.length, 1)) * Math.PI * 2 - Math.PI / 2;
        return (
          <div key={s.id} className="absolute -translate-x-1/2 -translate-y-1/2" style={{ left: `${50 + 40 * Math.cos(a)}%`, top: `${54 + 36 * Math.sin(a)}%` }}>
            <motion.button type="button" onClick={() => onNavigate(s.id)} aria-label={s.name} whileHover={{ scale: 1.18 }} whileTap={{ scaleX: 0.9, scaleY: 0.86 }}
              animate={reduce ? undefined : { y: [0, -9, 0] }} transition={{ y: { duration: 5 + i, repeat: Infinity, ease: "easeInOut" }, default: JELLY }} className="flex flex-col items-center gap-1 outline-none">
              <Orb icon={s.icon || "plug"} size={64} active />
              <span className="rounded-full px-2.5 py-0.5 text-[10px] tracking-wider" style={{ ...MONO, background: "var(--chip)", border: "1px solid var(--edge)" }}>{s.name}</span>
            </motion.button>
          </div>
        );
      })}
      <div className="absolute bottom-5 left-7 text-[9px] tracking-[0.2em]" style={{ ...MONO, color: "var(--muted)" }}>
        indicador visual (estimativa) {Math.round(activity * 100)} % · sinapses {BRAIN.nodes.length}
      </div>
    </Bubble>
  );
}

/* ── 11b. Sub-GUI de Automações — rotinas executáveis com logs visuais ── */
const AUTOMATIONS = [
  { id: "sync-memory", name: "Sincronizar Memória", desc: "Consolida contexto e indexa vetores.", steps: ["Lendo memória de longo prazo…", "Indexando 1.248 vetores…", "Consolidando contexto…", "Memória sincronizada."] },
  { id: "scan-system", name: "Diagnóstico do Sistema", desc: "Verifica núcleos, sinapses e latência.", steps: ["Probando Core1…", "Probando Core2…", "Medindo latência de sinapses…", "Sistema saudável · 0 anomalias."] },
  { id: "tidy-files", name: "Organizar Arquivos", desc: "Categoriza e Compacta arquivos locais.", steps: ["Mapeando diretórios…", "Categorizando 342 arquivos…", "Compactando redundâncias…", "Arquivos organizados."] },
  { id: "digest-news", name: "Resumo de Notícias", desc: "Agrega fontes e gera briefing.", steps: ["Coletando 18 fontes…", "Filtrando relevância…", "Redigindo briefing…", "Briefing pronto."] },
  { id: "backup-state", name: "Backup de Estado", desc: "Snapshot completo do Kernel.", steps: ["Congelando estado…", "Serializando 4.7 MB…", "Gravando snapshot…", "Backup concluído."] },
  { id: "purge-cache", name: "Limpar Cache", desc: "Remove caches expirados e órfãos.", steps: ["Localizando caches…", "Removendo 212 entradas…", "Liberando 128 MB…", "Cache limpo."] },
];

function AutomationsSubGUI({ skill, kernel, pushLog }) {
  const [running, setRunning] = useState(null);
  const [stepIdx, setStepIdx] = useState(-1);
  const [localLogs, setLocalLogs] = useState([]);
  const [history, setHistory] = useState([]);
  const logRef = useRef(null);

  const addLocal = useCallback((entry) => {
    setLocalLogs((prev) => [...prev.slice(-80), { id: uid(), ...entry }]);
  }, []);

  useEffect(() => { logRef.current?.scrollTo({ top: logRef.current.scrollHeight, behavior: "smooth" }); }, [localLogs]);

  const runRoutine = useCallback(async (routine) => {
    if (running) return;
    setRunning(routine.id);
    setStepIdx(0);
    addLocal({ level: "INFO", core: "Auto", msg: `[${routine.id}] Iniciando: ${routine.name}` });
    pushLog({ level: "INFO", core: "Automation", msg: `Rotina iniciada: ${routine.name}` });

    for (let i = 0; i < routine.steps.length; i++) {
      setStepIdx(i);
      await wait(650 + Math.random() * 500);
      addLocal({ level: i === routine.steps.length - 1 ? "INFO" : "DEBUG", core: "Auto", msg: `  ${routine.steps[i]}` });
      pushLog({ level: "DEBUG", core: "Automation", msg: `${routine.id} passo ${i + 1}/${routine.steps.length}: ${routine.steps[i]}` });
    }

    const res = await kernel.call("run_skill", skill.id, "run", { routine: routine.id });
    const ok = res?.ok !== false;
    addLocal({ level: ok ? "INFO" : "ERROR", core: "Auto", msg: ok ? `[${routine.id}] Concluído com sucesso.` : `[${routine.id}] Falhou: ${res?.error || "erro desconhecido"}` });
    pushLog({ level: ok ? "INFO" : "ERROR", core: "Automation", msg: ok ? `Rotina concluída: ${routine.name}` : `Rotina falhou: ${routine.name}` });
    setHistory((prev) => [{ id: uid(), name: routine.name, time: new Date(), ok }, ...prev.slice(0, 9)]);
    setRunning(null);
    setStepIdx(-1);
  }, [running, skill.id, kernel, pushLog, addLocal]);

  const clearLogs = () => { setLocalLogs([]); addLocal({ level: "INFO", core: "Auto", msg: "Logs locais limpos." }); };

  return (
    <div className="flex h-full flex-col gap-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="mb-2 text-[10px] tracking-[0.3em]" style={{ ...MONO, color: "var(--cyan)" }}>HABILIDADE · AUTOMAÇÕES</div>
          <Kinetic text="Automações" />
          <p className="mt-2 max-w-md text-sm" style={{ color: "var(--muted)" }}>{skill.description || "Execute rotinas do Kernel e acompanhe os logs em tempo real."}</p>
        </div>
        <div className="hidden shrink-0 text-right sm:block">
          <div className="text-[10px] tracking-[0.2em]" style={{ ...MONO, color: "var(--muted)" }}>ROTINAS</div>
          <div className="text-3xl font-light" style={{ fontFamily: DISPLAY }}>{AUTOMATIONS.length}</div>
        </div>
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 lg:grid-cols-[1fr_320px]">
        {/* Lista de rotinas */}
        <div className="no-scrollbar overflow-y-auto pr-1">
          <div className="mb-2 text-[9px] tracking-[0.26em]" style={{ ...MONO, color: "var(--muted)" }}>ROTINAS DISPONÍVEIS</div>
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            {AUTOMATIONS.map((r, i) => {
              const isThis = running === r.id;
              const isOther = running && !isThis;
              const prog = isThis ? (stepIdx + 1) / r.steps.length : 0;
              return (
                <motion.div key={r.id} initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ ...SPRING, delay: i * 0.06 }}
                  className="relative overflow-hidden rounded-[1.4rem] p-4" style={{ background: "var(--chip)", border: `1px solid ${isThis ? "var(--cyan)" : "var(--edge)"}`, boxShadow: isThis ? "0 0 28px -6px var(--glow),inset 0 0 18px -10px var(--glow)" : "none" }}>
                  <div className="mb-2 flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="truncate text-sm font-medium" style={{ color: "var(--text)" }}>{r.name}</div>
                      <div className="mt-0.5 truncate text-[11px]" style={{ ...MONO, color: "var(--muted)" }}>{r.desc}</div>
                    </div>
                    <motion.span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl" whileHover={{ rotate: 10, scale: 1.12 }} transition={JELLY}
                      style={{ background: "rgba(128,128,140,.14)", border: "1px solid rgba(128,128,140,.3)", color: isThis ? "var(--cyan)" : "var(--muted)" }}>
                      <Icon name="bolt" className="h-5 w-5" style={isThis ? { filter: "drop-shadow(0 0 6px var(--cyan))" } : {}} />
                    </motion.span>
                  </div>

                  {isThis && (
                    <div className="mb-2.5 mt-2">
                      <div className="mb-1 flex items-center justify-between text-[9px] tracking-wider" style={{ ...MONO, color: "var(--muted)" }}>
                        <span>passo {stepIdx + 1}/{r.steps.length}</span><span>{Math.round(prog * 100)}%</span>
                      </div>
                      <div className="h-1.5 overflow-hidden rounded-full" style={{ background: "var(--edge)" }}>
                        <motion.div className="h-full rounded-full" style={{ background: "linear-gradient(90deg,var(--cyan),var(--violet))" }} animate={{ width: `${prog * 100}%` }} transition={{ duration: 0.4 }} />
                      </div>
                      <div className="mt-1.5 truncate text-[10px]" style={{ ...MONO, color: "var(--cyan)" }}>{r.steps[stepIdx]}</div>
                    </div>
                  )}

                  <motion.button type="button" disabled={!!isOther} onClick={() => runRoutine(r)}
                    whileHover={!isOther ? { scale: 1.03 } : {}} whileTap={!isOther ? { scaleX: 0.95, scaleY: 0.9 } : {}} transition={JELLY}
                    className="mt-1 w-full rounded-full px-4 py-2 text-xs font-medium disabled:opacity-50" style={{
                      background: isThis ? "var(--chip)" : IRIS, color: isThis ? "var(--cyan)" : "#10101a",
                      border: isThis ? "1px solid var(--cyan)" : "none", boxShadow: isThis ? "none" : "0 0 18px -6px var(--glow)" }}>
                    {isThis ? "executando…" : isOther ? "ocupado" : "Executar"}
                  </motion.button>
                </motion.div>
              );
            })}
          </div>
        </div>

        {/* Painel de logs locais */}
        <div className="flex min-h-0 flex-col rounded-[1.4rem] p-4" style={{ background: "var(--chip)", border: "1px solid var(--edge)" }}>
          <div className="mb-2 flex items-center justify-between">
            <div className="flex items-center gap-2 text-[9px] tracking-[0.2em]" style={{ ...MONO, color: "var(--cyan)" }}>
              <Icon name="terminal" className="h-4 w-4" /> LOGS DA ROTINA
            </div>
            <button type="button" onClick={clearLogs} className="text-[9px] tracking-wider transition-colors hover:text-[var(--text)]" style={{ ...MONO, color: "var(--muted)" }}>limpar</button>
          </div>
          <div ref={logRef} className="no-scrollbar min-h-0 flex-1 overflow-y-auto text-[11px] leading-5" style={MONO}>
            {localLogs.length === 0 ? (
              <div className="flex h-full items-center justify-center text-center" style={{ color: "var(--muted)" }}>
                <span>Nenhuma rotina executada ainda.<br />Toque em "Executar" para começar.</span>
              </div>
            ) : (
              <div className="space-y-0.5">
                {localLogs.map((l) => {
                  const c = LEVEL_COLOR[l.level] || "var(--violet)";
                  return (
                    <motion.div key={l.id} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={SPRING} className="break-words" style={{ color: l.level === "ERROR" ? "var(--err)" : "var(--text)" }}>
                      <span style={{ color: c }}>{String(l.level).toLowerCase()}</span> <span style={{ color: "var(--muted)" }}>{l.core} ·</span> {l.msg}
                    </motion.div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Histórico recente */}
      {history.length > 0 && (
        <div className="shrink-0">
          <div className="mb-1.5 text-[9px] tracking-[0.26em]" style={{ ...MONO, color: "var(--muted)" }}>EXECUÇÕES RECENTES</div>
          <div className="flex flex-wrap gap-2">
            {history.map((h) => (
              <motion.span key={h.id} initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} transition={JELLY}
                className="flex items-center gap-2 rounded-full px-3 py-1.5 text-[10px]" style={{ ...MONO, background: "var(--chip)", border: `1px solid ${h.ok ? "var(--edge)" : "var(--err)"}`, color: "var(--muted)" }}>
                <span className="h-1.5 w-1.5 rounded-full" style={{ background: h.ok ? "var(--cyan)" : "var(--err)", boxShadow: `0 0 6px ${h.ok ? "var(--cyan)" : "var(--err)"}` }} />
                {h.name} · {h.time.toLocaleTimeString("pt-BR", { hour12: false })}
              </motion.span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

/**
 * Registry Plug-and-View: id da habilidade do Kernel -> componente da Sub-GUI.
 * Exemplo:  const SUBGUI_REGISTRY = { minhaskill: MinhaSkillSubGUI };
 * Cada componente recebe { skill, kernel, pushLog }. Sem registro, cai na GenericSubGUI.
 */
function UnavailableAutomation() {
      return (
        <div role="status" className="p-4">
          <h2 className="text-lg font-medium">Automacoes</h2>
          <p className="mt-2">
            Aguardando rotinas reais registradas pelo Kernel.
            Nenhuma etapa simulada sera apresentada como executada.
          </p>
        </div>
      );
    }

    const SUBGUI_REGISTRY = {
      automations: UnavailableAutomation
    };

function GenericSubGUI({ skill, kernel, pushLog }) {
  const [busy, setBusy] = useState(false);
  const [schema, setSchema] = useState(() => extractSchema(skill) || extractSchema(skill?.schema));
  const run = async (action = "open", payload = {}) => {
    setBusy(true);
    const res = await kernel.call("run_skill", skill.id, action, payload);
    pushLog({ level: res?.ok === false ? "ERROR" : "INFO", core: "Core1", msg: res?.log || res?.error || `${skill.id}.${action} concluído` });
    const incoming = extractSchema(res);
    if (incoming) setSchema(incoming);
    setBusy(false);
    return res;
  };
  if (schema) {
    return (
      <DynamicSchemaRenderer
        schema={schema}
        onAction={(action, payload) => run(action, payload)}
      />
    );
  }
  return (
    <div className="flex h-full flex-col justify-between gap-4">
      <div>
        <div className="mb-2 text-[10px] tracking-[0.3em]" style={{ ...MONO, color: "var(--cyan)" }}>HABILIDADE{skill.folder ? ` · ${skill.folder.toUpperCase()}` : ""}</div>
        <Kinetic text={skill.name} size="clamp(26px,3vw,38px)" weight={400} />
        <p className="mt-3 max-w-md text-sm" style={{ color: "var(--muted)" }}>{skill.description || "Esta habilidade ainda não registrou uma Sub-GUI visual. Acione-a pelo chat ou pelo botão abaixo. O Kernel também pode enviar um schema JSON (aios:schema) para desenhar o painel automaticamente."}</p>
      </div>
      <div className="grid flex-1 place-items-center"><motion.div animate={{ rotate: [0, 6, -6, 0] }} transition={{ duration: 10, repeat: Infinity, ease: "easeInOut" }}><Orb icon={skill.icon || "plug"} size={96} active /></motion.div></div>
      <div className="flex flex-wrap gap-2">
        <motion.button type="button" disabled={busy} onClick={() => run("open", {})} whileHover={{ scale: 1.06 }} whileTap={{ scaleX: 0.92, scaleY: 0.88 }} transition={JELLY}
          className="rounded-full px-6 py-2.5 text-sm font-medium text-[#10101a] disabled:opacity-60" style={{ background: IRIS, boxShadow: "0 0 24px -4px var(--glow)" }}>{busy ? "executando…" : "Executar habilidade"}</motion.button>
      </div>
    </div>
  );
}

function SubGUIFrame({ skill, kernel, pushLog }) {
  const Comp = SUBGUI_REGISTRY[skill.id] || GenericSubGUI;
  return (
    <Bubble morph="b" delay={5} tag="viewport" className="h-full" inner="p-6 pt-7">
      <Comp skill={skill} kernel={kernel} pushLog={pushLog} />
    </Bubble>
  );
}

/* ── 12b. Widget Popup — Dynamic Island flutuante, arrastável ─── */
const WIDGET_SIZE = 70;
const WIDGET_EXPAND_W = 360;
const WIDGET_EXPAND_H = 200;

function WidgetPopup({ kernel, theme, voice, onSend, pending, messages, pushLog, onClose }) {
  const [widgetExpanded, setWidgetExpanded] = useState(false);
  const { stopExecution, isStopping } = useContext(ShellFxCtx);
  const reduce = useReducedMotion();
  const [pos, setPos] = useState(() => {
    const w = typeof window !== "undefined" ? window.innerWidth : 1280;
 const h = typeof window !== "undefined" ? window.innerHeight : 720;
    return { x: w - WIDGET_SIZE - 24, y: h - WIDGET_SIZE - 24 };
  });
  const [hovered, setHovered] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [text, setText] = useState("");
  const [pinned, setPinned] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [showNotifs, setShowNotifs] = useState(false);
  const dragStart = useRef(null);
  const posStart = useRef(null);
  const hasDragged = useRef(false);
  const lastNotifId = useRef(null);

  const expanded = hovered || pinned || dragging;

  const addNotification = useCallback((notif) => {
    setNotifications((prev) => [{ id: uid(), time: new Date(), ...notif }, ...prev.slice(0, 12)]);
  }, []);

  useEffect(() => {
    const onLog = (e) => {
      const l = e.detail;
      if (l && (l.level === "ERROR" || l.level === "WARN" || l.level === "WARNING")) {
        addNotification({ level: l.level, title: l.core || "Kernel", body: l.msg });
      }
    };
    const onMsg = (e) => {
      const m = e.detail;
      if (m && m.role === "ai") addNotification({ level: "INFO", title: "Kernel", body: m.text });
    };
    window.addEventListener("aios:log", onLog);
    window.addEventListener("aios:message", onMsg);
    return () => {
      window.removeEventListener("aios:log", onLog);
      window.removeEventListener("aios:message", onMsg);
    };
  }, [addNotification]);

  useEffect(() => {
    const last = messages[messages.length - 1];
    if (!last || last.role !== "ai" || last.id === lastNotifId.current) return;
    lastNotifId.current = last.id;
    addNotification({ level: "INFO", title: "Kernel", body: last.text });
  }, [messages, addNotification]);

  useEffect(() => {
    if (dragging) return undefined;
    const w = window.innerWidth; const h = window.innerHeight;
    setPos((p) => ({
      x: Math.min(Math.max(8, p.x), w - WIDGET_SIZE - 8),
      y: Math.min(Math.max(8, p.y), h - WIDGET_SIZE - 8),
    }));
  }, [dragging]);

  useEffect(() => {
    if (!dragging) return undefined;
    const move = (e) => {
      if (!dragStart.current) return;
      const dx = e.clientX - dragStart.current.x;
      const dy = e.clientY - dragStart.current.y;
      if (Math.abs(dx) > 3 || Math.abs(dy) > 3) hasDragged.current = true;
      const nx = posStart.current.x + dx;
      const ny = posStart.current.y + dy;
      const w = window.innerWidth; const hh = window.innerHeight;
      const ex = expanded ? WIDGET_EXPAND_W : WIDGET_SIZE;
      const ey = expanded ? WIDGET_EXPAND_H : WIDGET_SIZE;
      setPos({
        x: Math.min(Math.max(4, nx), w - ex - 4),
        y: Math.min(Math.max(4, ny), hh - ey - 4),
      });
    };
    const up = () => { setDragging(false); dragStart.current = null; };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    return () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
  }, [dragging, expanded]);

  useEffect(() => {
    if (dragging) kernel.call("set_window_position", pos.x, pos.y);
  }, [pos, dragging, kernel]);

  const startDrag = (e) => {
    if (expanded) return;
    hasDragged.current = false;
    dragStart.current = { x: e.clientX, y: e.clientY };
    posStart.current = { ...pos };
    setDragging(true);
  };

  const submit = (e) => {
    e.preventDefault();
    if (pending) return;
    const v = text.trim();
    if (!v) return;
    onSend(v); setText("");
  };

  const w = expanded ? WIDGET_EXPAND_W : WIDGET_SIZE;
  const h = expanded ? WIDGET_EXPAND_H : WIDGET_SIZE;
  const unread = notifications.length;

  if (widgetExpanded) {
    return (
      <motion.div
        className="fixed inset-0 z-[10000] flex flex-col items-center justify-center bg-black text-white"
        initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.9 }}
      >
        <div className="flex flex-col items-center gap-10">
          {/* Botão 1: Microfone */}
          <button
            type="button"
            onClick={() => { voice.onToggle(); }}
            className="group flex items-center gap-4"
          >
            <Icon name="mic" className="h-10 w-10 text-cyan-400 transition-transform group-hover:scale-110" />
            <div className="overflow-hidden transition-all duration-300 group-hover:w-32 w-0">
              <Kinetic text="Microfone" size="clamp(20px, 2vw, 28px)" weight={400} />
            </div>
          </button>

          {/* Botão 2: Pesquisa Web */}
          <button
            type="button"
            onClick={() => { /* Implementar modo pesquisa web futuramente */ }}
            className="group flex items-center gap-4"
          >
            <Icon name="search" className="h-10 w-10 text-violet-400 transition-transform group-hover:scale-110" />
            <div className="overflow-hidden transition-all duration-300 group-hover:w-48 w-0">
              <Kinetic text="Pesquisa Web Assistida" size="clamp(20px, 2vw, 28px)" weight={400} />
            </div>
          </button>

          {/* Botão 3: Expandir GUI */}
          <button
            type="button"
            onClick={() => { setWidgetExpanded(false); onClose?.(); }}
            className="group flex items-center gap-4"
          >
            <Icon name="maximize" className="h-10 w-10 text-white/70 transition-transform group-hover:scale-110" />
            <div className="overflow-hidden transition-all duration-300 group-hover:w-40 w-0">
              <Kinetic text="Expandir GUI" size="clamp(20px, 2vw, 28px)" weight={400} />
            </div>
          </button>
        </div>
      </motion.div>
    );
  }

  return (
    <div
      className="flex h-full w-full items-center justify-between rounded-2xl px-4 shadow-2xl"
      style={{ backgroundColor: "#0d0d14", border: "1px solid var(--cyan)", boxShadow: "0 0 20px rgba(127,240,224,0.2)" }}
    >
      {/* Botão 1: Microfone */}
      <button
        type="button"
        onClick={() => voice.onToggle()}
        className="group flex flex-col items-center justify-center gap-1 rounded-xl p-2 transition-all hover:bg-white/10"
        title="Microfone"
      >
        <Icon name="mic" className="h-6 w-6" style={{ color: voice.active ? "var(--cyan)" : "var(--muted)" }} />
        <span className="text-[9px] font-mono uppercase tracking-widest text-slate-400">Mic</span>
      </button>

      {/* Botão 2: Pesquisa Web */}
      <button
        type="button"
        className="group flex flex-col items-center justify-center gap-1 rounded-xl p-2 transition-all hover:bg-white/10"
        title="Pesquisa Assistida"
      >
        <Icon name="search" className="h-6 w-6" style={{ color: "var(--violet)" }} />
        <span className="text-[9px] font-mono uppercase tracking-widest text-slate-400">Buscar</span>
      </button>

      {/* Botão 3: Chat / Expandir GUI */}
      <button
        type="button"
        onClick={() => onClose?.()}
        className="group flex flex-col items-center justify-center gap-1 rounded-xl p-2 transition-all hover:bg-white/10"
        title="Abrir Interface"
      >
        <Icon name="maximize" className="h-6 w-6" style={{ color: "var(--text)" }} />
        <span className="text-[9px] font-mono uppercase tracking-widest text-slate-400">GUI</span>
      </button>

      {/* Botão 4: Fechar */}
      <button
        type="button"
        onClick={() => onClose?.()}
        className="group flex flex-col items-center justify-center gap-1 rounded-xl p-2 transition-all hover:bg-white/10"
        title="Fechar Widget"
      >
        <Icon name="close" className="h-6 w-6" style={{ color: "var(--err)" }} />
        <span className="text-[9px] font-mono uppercase tracking-widest text-slate-400">Sair</span>
      </button>
    </div>
  );
}

/* ── 12c. Motor Auto-Gerador de UI (schema JSON do Kernel) ─────── */
function SchemaCard({ children, className = "", delay = 0 }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 16, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ ...SPRING, delay }}
      className={`relative overflow-hidden rounded-[1.5rem] p-4 ${className}`}
      style={{ ...GLASS_FX, border: "1px solid var(--edge)", boxShadow: "inset 0 1px 0 var(--spec),0 18px 36px -22px var(--shadow)" }}
    >
      <span aria-hidden className="pointer-events-none absolute inset-0" style={{ backgroundImage: GRAIN, opacity: 0.04, mixBlendMode: "overlay" }} />
      <div className="relative z-10">{children}</div>
    </motion.div>
  );
}

function SchemaWidget({ widget: w, onAction, index = 0 }) {
  const [local, setLocal] = useState(w.value);
  useEffect(() => { setLocal(w.value); }, [w.id, w.value]);

  const fire = (value, extra) => {
    if (!w.action) return;
    onAction?.(w.action, { ...(w.payload || {}), ...(extra || {}), value, id: w.id }, w);
  };

  if (w.type === "metric") {
    return (
      <SchemaCard delay={index * 0.05}>
        <div className="text-[9px] tracking-[0.22em]" style={{ ...MONO, color: "var(--muted)" }}>{w.label}</div>
        <div className="mt-2 flex items-end justify-between gap-3">
          <div className="leading-none tracking-[-0.04em]" style={{ fontFamily: DISPLAY, fontSize: "clamp(28px,3vw,42px)", fontWeight: 300 }}>{w.value}</div>
          {w.trend != null && (
            <span className="rounded-full px-2 py-0.5 text-[10px]" style={{ ...MONO, color: String(w.trend).startsWith("-") ? "var(--err)" : "var(--cyan)", border: "1px solid var(--edge)" }}>{w.trend}</span>
          )}
        </div>
      </SchemaCard>
    );
  }

  if (w.type === "toggle") {
    const on = !!local;
    return (
      <SchemaCard delay={index * 0.05}>
        <div className="flex items-center justify-between gap-3">
          <div>
            <div className="text-sm font-medium" style={{ fontFamily: DISPLAY }}>{w.label}</div>
            <div className="mt-0.5 text-[10px] tracking-[0.16em]" style={{ ...MONO, color: "var(--muted)" }}>{on ? "ATIVO" : "INATIVO"}</div>
          </div>
          <motion.button type="button" role="switch" aria-checked={on} aria-label={w.label}
            onClick={() => { const next = !on; setLocal(next); fire(next); }}
            className="relative h-8 w-14 rounded-full p-1 outline-none focus-visible:ring-2 focus-visible:ring-[var(--cyan)]"
            style={{ background: on ? "var(--chip)" : "transparent", border: "1px solid var(--edge)", boxShadow: on ? "0 0 18px -6px var(--glow)" : "none" }}>
            <motion.span className="block h-6 w-6 rounded-full" animate={{ x: on ? 22 : 0 }} transition={JELLY}
              style={{ background: on ? "var(--cyan)" : "var(--muted)", boxShadow: on ? "0 0 10px var(--glow)" : "none" }} />
          </motion.button>
        </div>
      </SchemaCard>
    );
  }

  if (w.type === "button") {
    const iris = w.variant === "iris";
    return (
      <SchemaCard delay={index * 0.05} className="flex items-center">
        <motion.button type="button" onClick={() => fire(true, w.payload)}
          whileHover={{ scale: 1.04 }} whileTap={{ scaleX: 0.94, scaleY: 0.9 }} transition={JELLY}
          className="w-full rounded-full px-5 py-3 text-sm font-medium outline-none focus-visible:ring-2 focus-visible:ring-[var(--cyan)]"
          style={iris
            ? { background: IRIS, color: "#10101a", boxShadow: "0 0 22px -6px var(--glow)" }
            : { background: "var(--chip)", color: "var(--text)", border: "1px solid var(--edge)" }}>
          {w.label}
        </motion.button>
      </SchemaCard>
    );
  }

  if (w.type === "slider") {
    const min = w.min ?? 0; const max = w.max ?? 100;
    const num = Number(local ?? min);
    return (
      <SchemaCard delay={index * 0.05}>
        <div className="mb-2 flex items-center justify-between gap-2">
          <span className="text-sm font-medium" style={{ fontFamily: DISPLAY }}>{w.label}</span>
          <span className="text-[11px]" style={{ ...MONO, color: "var(--cyan)" }}>{num}</span>
        </div>
        <input type="range" min={min} max={max} value={num} aria-label={w.label}
          onChange={(e) => setLocal(Number(e.target.value))}
          onPointerUp={(e) => fire(Number(e.currentTarget.value))}
          onKeyUp={(e) => fire(Number(e.currentTarget.value))}
          className="w-full accent-[var(--cyan)]"
        />
      </SchemaCard>
    );
  }

  if (w.type === "log_stream") {
    const lines = Array.isArray(w.lines) ? w.lines : [];
    return (
      <SchemaCard delay={index * 0.05} className="sm:col-span-2">
        <div className="mb-2 flex items-center gap-2 text-[9px] tracking-[0.2em]" style={{ ...MONO, color: "var(--cyan)" }}>
          <Icon name="terminal" className="h-4 w-4" /> {w.label || "LOG"}
        </div>
        <div className="no-scrollbar max-h-40 space-y-1 overflow-y-auto text-[11px] leading-5" style={MONO}>
          {lines.length === 0 ? (
            <div style={{ color: "var(--muted)" }}>sem sinais</div>
          ) : lines.map((line, i) => (
            <div key={`${w.id}-${i}`} style={{ color: "var(--text)" }}>
              <span style={{ color: "var(--muted)" }}>{String(i + 1).padStart(2, "0")} · </span>{line}
            </div>
          ))}
        </div>
      </SchemaCard>
    );
  }

  return (
    <SchemaCard delay={index * 0.05}>
      <div className="text-[9px] tracking-[0.2em]" style={{ ...MONO, color: "var(--muted)" }}>{w.type || "widget"}</div>
      <div className="mt-1 text-sm" style={{ fontFamily: DISPLAY }}>{w.label || w.id}</div>
      {w.value != null && <div className="mt-2 text-xs" style={{ ...MONO, color: "var(--cyan)" }}>{String(w.value)}</div>}
    </SchemaCard>
  );
}

function DynamicSchemaRenderer({ schema, onAction }) {
  if (!schema) return null;
  const widgets = Array.isArray(schema.widgets) ? schema.widgets : [];
  const layout = schema.layout === "stack" ? "flex flex-col gap-3" : "grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3";
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="mb-4 shrink-0">
        {schema.subtitle && (
          <div className="mb-1 text-[10px] tracking-[0.28em]" style={{ ...MONO, color: "var(--cyan)" }}>{schema.subtitle}</div>
        )}
        {schema.title && <Kinetic text={schema.title} size="clamp(28px,3.6vw,52px)" weight={300} />}
      </div>
      <div className={`no-scrollbar min-h-0 flex-1 overflow-y-auto pr-1 ${layout}`}>
        {widgets.map((w, i) => (
          <SchemaWidget key={w.id || `${w.type}-${i}`} widget={w} onAction={onAction} index={i} />
        ))}
        {widgets.length === 0 && (
          <div className="text-sm" style={{ color: "var(--muted)" }}>Schema recebido sem widgets.</div>
        )}
      </div>
    </div>
  );
}

/* ── 13. Console do Kernel ─────────────────────────────────────── */
const LEVEL_COLOR = { INFO: "var(--cyan)", WARN: "var(--warm)", WARNING: "var(--warm)", ERROR: "var(--err)", DEBUG: "var(--violet)" };

function KernelConsole({ logs, open, onToggle }) {
  const endRef = useRef(null);
  const reduce = useReducedMotion();
  useEffect(() => { if (open) endRef.current?.scrollIntoView({ block: "end" }); }, [logs, open]);
  const errs = logs.filter((l) => l.level === "ERROR").length;
  return (
    <Bubble morph="a" delay={11} animate={{ opacity: 1 }} className="!rounded-[2.2rem]" style={{ animation: "none" }} inner="px-7 py-3">
      <button type="button" onClick={onToggle} aria-expanded={open} className="flex w-full items-center gap-2 text-left text-[11px] tracking-[0.14em] outline-none" style={{ ...MONO, color: "var(--muted)" }}>
        <Icon name="terminal" className="h-4 w-4" style={{ color: "var(--cyan)" }} /><span style={{ color: "var(--text)" }}>kernel log</span><span>// synapses</span>
        <span className="ml-auto flex items-center gap-3">
          <span>{logs.length} sig</span><span style={{ color: errs ? "var(--err)" : "var(--muted)" }}>{errs} err</span>
          <motion.span animate={{ rotate: open ? 0 : -90 }} transition={SPRING}><Icon name="chevron" className="h-4 w-4" /></motion.span>
        </span>
      </button>
      <motion.div initial={false} animate={{ height: open ? 96 : 0, opacity: open ? 1 : 0, marginTop: open ? 8 : 0 }} transition={SPRING} className="no-scrollbar overflow-y-auto text-[12px] leading-6" style={MONO}>
        <div className="relative pl-5">
          <span aria-hidden className="absolute bottom-2 left-[5px] top-2 w-px" style={{ backgroundImage: "linear-gradient(var(--cyan),var(--violet),var(--warm))", opacity: 0.55 }} />
          {logs.map((l, i) => {
            const c = LEVEL_COLOR[l.level] || "var(--violet)"; const last = i === logs.length - 1;
            return (
              <motion.div key={l.id} initial={reduce ? false : { opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} whileHover={{ x: 4 }} transition={SPRING} className="relative" style={{ color: l.level === "ERROR" ? "var(--err)" : "var(--text)" }}>
                <motion.span aria-hidden className="absolute -left-[19px] top-[9px] h-[7px] w-[7px] rounded-full" style={{ background: c, boxShadow: `0 0 8px ${c}` }}
                  animate={{ scale: last && !reduce ? [1, 1.7, 1] : 1 }} transition={last ? { duration: 1.6, repeat: Infinity } : SPRING} />
                <span style={{ color: c }}>{String(l.level).toLowerCase()}</span> <span style={{ color: "var(--muted)" }}>{l.core} ·</span> {l.msg}
              </motion.div>
            );
          })}
        </div>
        <div ref={endRef} />
      </motion.div>
    </Bubble>
  );
}

/* ── 14. MASTER SHELL (estado + lógica) ────────────────────────── */
let _uid = 0;
const uid = () => ++_uid;
const readLS = (k, d) => { try { return localStorage.getItem(k) ?? d; } catch { return d; } };
const VIEW_NAMES = { settings: "Configurações", editor:"Editor de código", notes: "Notas", automations: "Automações", home: "Início", chat: "Conversa", brain: "Cérebro", semantic: "Rede Semântica", waves: "Ondas", vision: "Visão ao vivo", telemetry: "Telemetria", schema: "Painel" };

const groupSkills = (skills) => {
  const loose = []; const map = new Map();
  skills.forEach((s) => {
    if (s.folder) { if (!map.has(s.folder)) map.set(s.folder, []); map.get(s.folder).push(s); } else loose.push(s);
  });
  return { loose, folders: [...map].map(([name, items]) => ({ name, items })) };
};

const PAGE = { 
  initial: { opacity: 0, scale: 0.97 }, 
  animate: { opacity: 1, scale: 1 }, 
  exit: { opacity: 0, scale: 0.97 }, 
  transition: SPRING 
};

export default function MasterShell() {
  const kernel = useKernel();
  const [showPointers, setShowPointers] = useState(true);
  const [pointers, setPointers] = useState({});
  useEffect(() => {
    const update = ({ detail }) => {
      if (typeof detail?.id !== "string") return;
      setPointers(previous => {
        const next = { ...previous };
        if (detail.active) next[detail.id] = detail;
        else delete next[detail.id];
        return next;
      });
    };
    window.addEventListener("aios:pointer", update);
    return () => window.removeEventListener("aios:pointer", update);
  }, []);
  const [effortMode, setEffortMode] = useState(null);
  const [effortError, setEffortError] = useState('Aguardando configuração do Kernel');
  const [conversationStatus, setConversationStatus] = useState(null);
  const [taskTelemetry, setTaskTelemetry] = useState(null);
  const [reasoningByTask, setReasoningByTask] = useState({});
  const [streamByTask, setStreamByTask] = useState({});
  const [nativeByTask,setNativeByTask]=useState({});
  useEffect(()=>{const onNative=({detail})=>setNativeByTask(previous=>acceptNativeThinking(previous,detail)); window.addEventListener("aios:native-thinking",onNative);return()=>window.removeEventListener("aios:native-thinking",onNative);},[]);
  const streamSnapshot=useRef({});
  const activeTask = useRef(null);
  const requestStarted=useRef(null);
  useEffect(() => {
    let active = true;
    setTaskTelemetry(null); activeTask.current = null;
    kernel.call('get_effort_mode').then(result => {
      if (!active) return;
      if (result?.ok && ['FAST','BALANCED','DEEP','AUTO'].includes(result.mode)) { setEffortMode(result.mode); setEffortError(''); }
      else { setEffortMode(null); setEffortError(result?.error || 'Configuração indisponível'); }
    });
    kernel.call('get_conversation_status').then(result => { if (active) setConversationStatus(result?.ok ? result : null); });
    return () => { active = false; };
  }, [kernel.call]);
  const changeEffort = useCallback(async mode => {
    const result = await kernel.call('set_effort_mode', mode);
    if (result?.ok && result.mode === mode) { setEffortMode(mode); setEffortError('Aplicado às próximas tarefas'); }
    else setEffortError(result?.error || 'Kernel não confirmou a alteração');
  }, [kernel.call]);
  useEffect(() => {
    const onTask = event => {
      const value = event.detail;
      const id = taskEventTarget(activeTask.current,value);
      if (id===null) return;
      activeTask.current=id;
      setTaskTelemetry(value);
    };
    window.addEventListener('aios:task', onTask);
    return () => window.removeEventListener('aios:task', onTask);
  }, []);
  useEffect(() => {
    const onReasoning = ({detail}) => {
      if (!detail || typeof detail.task_id !== 'string' || typeof detail.source !== 'string' ||
          typeof detail.timestamp !== 'number' || typeof detail.kind !== 'string' || typeof detail.state !== 'string') return;
      setReasoningByTask(previous => {
        const keys = Object.keys(previous).filter(key => key !== detail.task_id).slice(-49);
        const next = Object.fromEntries(keys.map(key => [key, previous[key]]));
        next[detail.task_id] = [...(previous[detail.task_id] || []).slice(-95), detail];
        return next;
      });
    };
    window.addEventListener('aios:reasoning', onReasoning);
    return () => window.removeEventListener('aios:reasoning', onReasoning);
  }, []);
  useEffect(() => {
    const onStream = ({detail}) => {
      if (!detail || typeof detail.task_id !== 'string' || typeof detail.message_id !== 'string' ||
          !Number.isInteger(detail.sequence) || !['THINKING','CONTENT','OPERATIONAL'].includes(detail.channel) || typeof detail.text !== 'string') return;
      // Keep a synchronous snapshot: a stop acknowledgement can arrive
      // before React commits the latest accepted stream state.
      const previous=streamSnapshot.current;
      const existing=previous[detail.task_id];
      const updated=acceptStream(existing,detail,activeTask.current===detail.task_id?requestStarted.current:null);
      if (!updated || updated===existing) return;
      const keys=Object.keys(previous).filter(key => key !== detail.task_id).slice(-49);
      streamSnapshot.current={...Object.fromEntries(keys.map(key => [key,previous[key]])), [detail.task_id]:updated};
      setStreamByTask(streamSnapshot.current);
    };
    window.addEventListener('aios:stream', onStream);
    return () => window.removeEventListener('aios:stream', onStream);
  }, []);

  const {theme, toggleTheme, lite, setLite, glass, setGlass} = useShellSettings(kernel);

  // 2. CONTROLE DO MENU LATERAL
  const [menuOpen, setMenuOpen] = useState(() => {
    const v = readLS("aios.menu", null);
    return v === null ? window.innerWidth >= 1200 : v === "1";
  });

  useEffect(() => {
    try { localStorage.setItem("aios.menu", menuOpen ? "1" : "0"); } catch { /* noop */ }
  }, [menuOpen]);

  useEffect(() => {
    const onKey = (e) => {
      const t = e.target?.tagName;
      if (t === "INPUT" || t === "TEXTAREA" || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key.toLowerCase() === "m") setMenuOpen((o) => !o);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // 3. ESTADOS NUCLEARES
  const [view, setView] = useState("home");
  const homeLayout=useHomeLayout(kernel);
  const workspaceViewRef=useRef(view);
  workspaceViewRef.current=view;
  const [tabs, setTabs] = useState(["home"]);
  const [browserTabs,setBrowserTabs]=useState([]);
  const [browserChatMode,setBrowserChatMode]=useState('split');
  const [browserChatWidth,setBrowserChatWidth]=useState(39);
  const browserTabsRef=useRef([]);
  const browserReturnView=useRef("home");
  const [recentWebSites,setRecentWebSites]=useState([]);
  const recordWebVisit=useCallback(url=>setRecentWebSites(old=>addRecentSite(old,url)),[]);
  const clearWebVisits=useCallback(()=>setRecentWebSites([]),[]);
  const openBrowserTab=useCallback((url="",reservedId=null)=>{
    if(url){try{const u=new URL(url);if(u.protocol!=="https:"||u.username||u.password||u.port)return false;url=u.href;}catch{return false;}}
    if(browserTabsRef.current.length>=3)return false;
    let title="Nova aba web";try{if(url)title=new URL(url).hostname;}catch{}
    if(reservedId!==null&&(typeof reservedId!=="string"||!/^web-[a-f0-9-]{36}$/.test(reservedId)||browserTabsRef.current.some(t=>t.id===reservedId)))return false;
    const item={id:reservedId||"web-"+crypto.randomUUID(),url,title};
    browserTabsRef.current=[...browserTabsRef.current,item];setBrowserTabs(browserTabsRef.current);setView(old=>{if(!old.startsWith("web-"))browserReturnView.current=old;return item.id;});return true;
  },[]);
  const titleBrowserTab=useCallback((id,title,url)=>{const next=browserTabsRef.current.map(t=>t.id===id?{...t,title,url}:t);browserTabsRef.current=next;setBrowserTabs(next);},[]);
  const [notesVisited, setNotesVisited] = useState(false);
  const [noteChatMode,setNoteChatMode]=useState("split");
  const [noteChatWidth,setNoteChatWidth]=useState(39);
  const [noteTabs,setNoteTabs]=useState([]);
  const selectedNotesRef=useRef({});
  const onNoteContext=useCallback((view,id)=>{selectedNotesRef.current[view]=id;},[]);
  const [autoMemory,setAutoMemory]=useState(false);
  useEffect(()=>{let live=true;kernel.call('workspace_memory_settings').then(r=>{if(live&&r?.ok)setAutoMemory(r.enabled);}).catch(()=>{});return()=>{live=false;};},[kernel.call]);
  const toggleAutoMemory=async value=>{try{const r=await kernel.call('workspace_memory_settings',value);if(!r?.ok||r.enabled!==value)throw Error(r?.error||'Preferência não confirmada');setAutoMemory(r.enabled);}catch(e){setNoteTabError(String(e.message||e));}};
  const dirtyNotes=useRef(new Set());
  const [noteTabError,setNoteTabError]=useState('');
  const openNoteTab=useCallback(async(id,title)=>{
    if(typeof id!=='string'||! /^[a-f0-9]{32}$/.test(id))return;
    let r;try{r=await kernel.call('workspace_note_get',id);}catch(e){setNoteTabError(String(e.message||e));return;}
    if(!r?.ok){setNoteTabError(r?.error||'Nota indisponível');return;}
    setNoteTabs(old=>old.some(t=>t.id===id)?old.map(t=>t.id===id?{id,title:r.note.title}:t):[...old,{id,title:r.note.title}]);
    setView('note-'+id);setNoteTabError('');
  },[kernel.call]);
  const closeNoteTab=id=>{
    if(dirtyNotes.current.has(id)){setNoteTabError('Salve ou descarte a edição antes de fechar a aba.');return;}
    setNoteTabs(old=>old.filter(t=>t.id!==id));setView(old=>old==='note-'+id?'notes':old);
  };
  const noteDeleted=id=>{if(!dirtyNotes.current.has(id))closeNoteTab(id);};
  useEffect(() => {
    if(!view.startsWith("web-")&&!view.startsWith("note-"))setTabs(old => old.includes(view) ? old : [...old, view]);
    if (view === "notes") setNotesVisited(true);
  }, [view]);
  const closeTab = id => {
    if (id === "home") return;
    setTabs(old => old.filter(x => x !== id));
    if (view === id) setView("home");
  };
  const [openFolder, setOpenFolder] = useState(null);
  const [skills, setSkills] = useState([]);
  const [logs, setLogs] = useState([]);
  const [consoleOpen, setConsoleOpen] = useState(false);
  const [storedMessages, setMessages] = useState([
    { id: uid(), role: "ai", text: "BRAINNET V8 pronto. Toque num bloco, fale ou digite um comando." }
  ]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [isStopping, setIsStopping] = useState(false);
  const [queueOpen,setQueueOpen]=useState(false);
  const [queueRunning,setQueueRunning]=useState(false);
  const [queueState,setQueueState]=useState(null);
  const queueRun=useRef(null);
  const commandPending = isProcessing || isStopping || queueRunning;
  const executionRef = useRef({ id: 0, processing: false, stopping: false, queue: null });
  const makeWelcome=useCallback(()=>({id:crypto.randomUUID(),role:"ai",text:"BRAINNET pronta.",timestamp:Date.now()}),[]);
  const area=chatArea(view);
  const archive=useChatArchive(kernel,storedMessages,setMessages,commandPending,executionRef,makeWelcome,area);
  const messages=useMemo(()=>archive.aligned?storedMessages:[],[archive.aligned,storedMessages]);
  const pending=commandPending||archive.pairBusy||!archive.aligned;
  const visionDraft=useRef("");
  const [voiceOn, setVoiceOn] = useState(false);
  const [voiceBusy, setVoiceBusy] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState(null);
  const [voiceQueue,setVoiceQueue] = useState([]);
  const voiceQueueRef=useRef(voiceQueue);voiceQueueRef.current=voiceQueue;
  const [voiceOverflow,setVoiceOverflow]=useState(0);
  const voiceDraft=archive.id&&voiceQueue[0]?.chat===archive.id?(voiceQueue[0]?.text??null):null;
  const setVoiceDraft=useCallback(value=>setVoiceQueue(old=>value===null?old.slice(1):
    old.length?[{...old[0],text:value,edited:true},...old.slice(1)]:old),[]);
  const [voiceMode,setVoiceMode] = useState(()=>{const v=readLS("bn_voice_mode","review");return ["auto","direct","review"].includes(v)?v:"review";});
  useEffect(()=>{try{localStorage.setItem("bn_voice_mode",voiceMode);}catch{}},[voiceMode]);
  const voiceChatRef=useRef(archive.id);voiceChatRef.current=archive.id;
  const voiceTarget=useRef(null);
  voiceTarget.current=archive.aligned&&(area==="common"||area==="notes")?archive.id:null;
  const voiceAutoCandidate=useRef(null);
  const [browserChoice,setBrowserChoice]=useState(null);
  const [browserPreference,setBrowserPreference]=useState("ask");
  const [browserPreferenceError,setBrowserPreferenceError]=useState("");
  const [choiceResolving,setChoiceResolving]=useState(false);
  const choiceLock=useRef(false);
  useEffect(()=>{let alive=true;kernel.call("get_browser_preference").then(r=>{if(alive&&r?.ok)setBrowserPreference(r.mode);}).catch(()=>{});return()=>{alive=false;};},[kernel.call]);
  const changeBrowserPreference=useCallback(async mode=>{
    try{const r=await kernel.call("set_browser_preference",mode);
      if(!r?.ok)throw Error(r?.error||"Preferência não confirmada.");
      setBrowserPreference(r.mode);setBrowserPreferenceError("");return true;
    }catch(e){setBrowserPreferenceError(String(e.message||e));return false;}
  },[kernel.call]);
  useEffect(()=>{setBrowserChoice(null);},[archive.id]);
  const voiceRevision = useRef(-1);
  const applyVoice = useCallback(value => {
    if (value?.ok !== true || !Number.isInteger(value.revision) || value.revision < voiceRevision.current) return;
    voiceRevision.current = value.revision;
    setVoiceStatus(value);
    setVoiceOn(value.active === true);
    // Retain received drafts for explicit review after switching off.
  }, []);
  useEffect(() => {
    let alive = true;
    const onState = e => applyVoice(e.detail);
    const onDraft = e => {
      if(typeof e.detail?.text!=="string"||!e.detail.text.trim())return;
      const item={id:crypto.randomUUID(),chat:voiceTarget.current,text:e.detail.text.trim().slice(0,4000)};
      if(voiceQueueRef.current.length>=30){setVoiceOverflow(n=>n+1);return;}
      voiceQueueRef.current=[...voiceQueueRef.current,item];
      setVoiceQueue(old=>[...old,item]);
    };
    window.addEventListener("aios:voice_state", onState);
    window.addEventListener("aios:voice_draft", onDraft);
    kernel.call("get_voice_status").then(v => { if (alive) applyVoice(v); });
    return () => {alive=false;window.removeEventListener("aios:voice_state", onState);window.removeEventListener("aios:voice_draft", onDraft);};
  }, [kernel.call, applyVoice]);
  const [fullscreen, setFullscreen] = useState(true);
  const [widgetMode, setWidgetMode] = useState(false);
  const [intuition, setIntuition] = useState(null);
  useEffect(() => {
    if (widgetMode && kernel.bridge!=="pywebview") {
      document.body.style.backgroundColor = "#0d0d14"; // Fundo escuro sólido
      document.documentElement.style.backgroundColor = "#0d0d14";
      document.body.classList.add("bg-[#0d0d14]");
    } else {
      document.body.style.backgroundColor = "";
      document.documentElement.style.backgroundColor = "";
      document.body.classList.remove("bg-[#0d0d14]");
    }
  }, [widgetMode,kernel.bridge]);
  const [dynamicSchema, setDynamicSchema] = useState(null);

  const pushLog = useCallback((l) => setLogs((prev) => [...prev.slice(-199), { id: uid(), ...l }]), []);
  const pushMessage = useCallback((m) => setMessages((prev) => [...prev, { id: crypto.randomUUID(), timestamp:Date.now(), ...m }]), []);

  useEffect(() => {
    let alive = true;
    (async () => {
      const [sk, lg] = await Promise.all([kernel.call("list_skills"), kernel.call("get_logs")]);
      if (!alive) return;
      if (Array.isArray(sk)) setSkills(cleanSkills(sk));
      if (Array.isArray(lg)) setLogs(lg.slice(-200).map((l) => ({ id: uid(), ...l })));
    })();
    const onLog = (e) => pushLog(e.detail);
    const onMsg = (e) => pushMessage(e.detail);
    const onLongSection = (e) => {
      const { task_id, index, text } = e.detail || {};
      if (typeof task_id !== 'string' || !Number.isInteger(index) || typeof text !== 'string') return;
      setMessages(previous => {
        const id = `long:${task_id}`;
        const existing = previous.find(message => message.id === id);
        if (existing?.longDone || existing?.longSections?.[index] !== undefined) return previous;
        const sections = { ...(existing?.longSections || {}), [index]: text };
        const joined = Object.keys(sections).sort((a,b) => Number(a)-Number(b)).map(key => sections[key]).join('\n\n');
        const entry = { id, role:'ai', text: joined + '\n\nGeração em andamento…', longSections: sections };
        return existing ? previous.map(message => message.id === id ? entry : message) : [...previous, entry];
      });
    };
    const onIntuition = (e) => {
      setIntuition(e.detail);
      setTimeout(() => setIntuition(null), 10000); // Some após 10s
    };
    const onSkills = (e) => Array.isArray(e.detail) && setSkills(cleanSkills(e.detail));
    const onSchema = (e) => {
      const incoming = extractSchema(e.detail);
      if (!incoming) return;
      setDynamicSchema(incoming);
      setView("schema");
      pushLog({ level: "INFO", core: "Shell", msg: `Schema UI recebido: ${incoming.title || "painel"}` });
    };
    window.addEventListener("aios:log", onLog);
    window.addEventListener("aios:message", onMsg);
    window.addEventListener("aios:long_section", onLongSection);
    window.addEventListener("aios:skills", onSkills);
    window.addEventListener("aios:schema", onSchema);
    window.addEventListener("aios:ui", onSchema);
    const onWidgetClosed = () => {
      setWidgetMode(false);
      pushLog({ level: "INFO", core: "Shell", msg: "Hotbar fechada. GUI principal restaurada." });
    };
    window.addEventListener("aios:widget_closed", onWidgetClosed);
    window.addEventListener("aios:intuition", onIntuition);
    return () => {
      alive = false;
      window.removeEventListener("aios:log", onLog);
      window.removeEventListener("aios:message", onMsg);
      window.removeEventListener("aios:long_section", onLongSection);
      window.removeEventListener("aios:skills", onSkills);
      window.removeEventListener("aios:schema", onSchema);
      window.removeEventListener("aios:ui", onSchema);
      window.removeEventListener("aios:widget_closed", onWidgetClosed);
      window.removeEventListener("aios:intuition", onIntuition);
    };
  }, [kernel.call, pushLog, pushMessage]);

  const sendCommand = useCallback(async (text, experimentTimings, queueToken=null, visionContext=null, floatingChat=false) => {
    const originArea=chatArea(workspaceViewRef.current);
    if(typeof text!=="string"||!archive.aligned||!archive.isCurrent(archive.id)||
       archive.area!==originArea||(floatingChat&&originArea!=="common")||
       (originArea==="vision")!==(visionContext?.surface==="vision"))return;
    let missingVideo=false;
    if(!visionContext && !queueToken && !experimentTimings){
      const request=text.trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"").replace(/[.!?]+$/,"");
      const start=/^(?:por favor,? )?(?:assista|veja)(?: (?:ao |o |a este |esse |este )?video)?(?: do youtube)?(?: no navegador(?: interno)?)?(?: e (?:descreva|narre)(?: em tempo real)?(?: o que (?:voce )?ve)?(?: em tempo real)?)?$/.test(request);
      const stop=/^pare de (assistir|descrever|narrar)$/.test(request);
      const videoMode=stop?"stop":/\b(descreva|narre)\b/.test(request)?"describe":"start";
      if((start||stop)&&!window.dispatchEvent(new CustomEvent("bn-watch-current",{cancelable:true,detail:videoMode})))return {status:"VIDEO_REQUEST"};
      missingVideo=start && request.includes("video");
    }
    if(text.trim().toLowerCase()==="/editor"&&!queueToken&&!visionContext){
      setView("editor");return {status:"EDITOR_PANEL"};
    }
    if(text.trim().toLowerCase()==="/fila"&&!queueToken&&!visionContext){
      setQueueOpen(true);setView("chat");return {status:"QUEUE_PANEL"};
    }
    if(executionRef.current.queue && executionRef.current.queue!==queueToken)return;
    if (!archive.isCurrent(archive.id) || executionRef.current.processing || executionRef.current.stopping) return;
    setBrowserChoice(null);
    const request = ++executionRef.current.id;
    const originView=floatingChat?"chat":workspaceViewRef.current;
    const originNote=selectedNotesRef.current[originView]??null;
    executionRef.current.processing = true;
    activeTask.current=null;setTaskTelemetry(null);
    const continuation = text.match(/^\/continue\s+([0-9a-f]{32})$/i);
    if (continuation) setMessages(previous => previous.map(message => message.id === `long:${continuation[1].toLowerCase()}` ? { ...message, longDone: false, longResumable: false, resultStatus:undefined, cognitiveTrace:undefined, taskId:undefined, durationMs:undefined } : message));
    setIsProcessing(true);
    try {
      await archive.append(archive.id,{role:"user",text});
      if(request!==executionRef.current.id||executionRef.current.stopping)return;
      if(missingVideo){
        await archive.append(archive.id,{role:"ai",text:"Não encontrei um vídeo do YouTube aberto na aba visível. Abra o vídeo no navegador interno, inicie a reprodução e peça novamente.",resultStatus:"VIDEO_REQUIRED"});
        return {status:"VIDEO_REQUIRED"};
      }
      const started = performance.now();
      requestStarted.current=started;
      const selected=browserTabsRef.current.find(t=>t.id===originView);
      const isNote=originView==="notes"||originView.startsWith("note-");
      const context=visionContext?.surface==="vision"?visionContext:selected?{tab_id:selected.id,local_start:!selected.url}:isNote?
        {surface:"notes",note_id:originNote}:originView==="editor"?{surface:"editor"}:null;
      const res = await kernel.call("send_command", text, context);
      const roundtripMs = performance.now() - started;
      if (experimentTimings) experimentTimings.bridgeRoundtripMs = roundtripMs;
      if (res?.task_budget?.task_id && res?.status) {
        pushLog({ level: "INFO", core: "Kernel", msg: `${res.task_budget.task_id} · ${res.status} · ${roundtripMs.toFixed(1)} ms (GUI)` });
      }
      if (/^\/(modo|modelo)\b/i.test(text.trim()) || res?.own_selection?.control === 'effort-mode') {
        const status = await kernel.call('get_conversation_status');
        setConversationStatus(status?.ok ? status : null);
        const effort = await kernel.call('get_effort_mode');
        if (effort?.ok) setEffortMode(effort.mode);
      }
      if (request !== executionRef.current.id || executionRef.current.stopping) return;
      if (res?.error) {
        pushLog({ level: "ERROR", core: "Shell", msg: res.error });
        pushMessage({ role: "ai", text: "Falha ao falar com o Kernel. Veja o log." });
        return;
      }
      if (res?.reply && res?.long_task_id) {
        const id = `long:${res.long_task_id}`;
        const finalFields=longResultFields(res,roundtripMs);
        setMessages(previous => previous.some(message => message.id === id)
          ? previous.map(message => message.id === id ? { ...message, ...finalFields } : message)
          : [...previous, { id, role:'ai', timestamp:Date.now(), ...finalFields }]);
      } else if (res?.reply) await archive.append(archive.id,{ role: "ai", text: res.reply, taskId: res?.task_budget?.task_id, durationMs:roundtripMs, resultStatus:res.status, cognitiveTrace:correlatedResultTrace(res), liveProgressive:!!res.chat_vehicle||["CONVERSATION","INCOMPLETE"].includes(res.status), ...(res.visual?{visual:res.visual}:{}), ...(res.note_ref?{noteRef:res.note_ref}:{}), ...(res.document_evidence?{documentEvidence:res.document_evidence}:{}), ...(res.status==='RESPONSE_CHOICE_REQUIRED'&&res.response_choice?{responseChoice:res.response_choice}:{}) }).catch(()=>{});
      if(res?.status==="BROWSER_CHOICE_REQUIRED"&&res.browser_choice&&["google","duckduckgo","youtube"].includes(res.browser_choice.engine)&&typeof res.browser_choice.query==="string"){
        setBrowserChoice({...res.browser_choice,chat:archive.id});
        if(!selected)setView("chat");
      }
      if(res?.browser_navigation){
        const nav=res.browser_navigation;
        const item=browserTabsRef.current.find(t=>t.id===nav.tab_id);
        let url=null;try{const u=new URL(nav.url);if(u.protocol==="https:"&&!u.username&&!u.password&&!u.port)url=u.href;}catch{}
        if(context?.local_start&&nav.expected_local_start===true&&nav.tab_id===context.tab_id&&workspaceViewRef.current===nav.tab_id&&item&&!item.url&&url){
          titleBrowserTab(item.id,new URL(url).hostname,url);
        }else pushMessage({role:"ai",text:"O contexto da aba inicial mudou; navegação não aplicada."});
      }
      if(res?.browser_tab&&typeof res.browser_tab.url==="string"&&!openBrowserTab(res.browser_tab.url,res.browser_tab.tab_id??null))pushMessage({role:"ai",text:"Limite de três abas de navegador. Feche uma para continuar."});
      if(res?.status==="EDITOR_PROJECT_DRAFT"&&res.editor_draft_id)setView("editor");
      res?.logs?.forEach(pushLog);
      const incoming = extractSchema(res);
      if (incoming) { setDynamicSchema(incoming); setView("schema"); }
      return res;
    } catch (error) {
      if (request === executionRef.current.id && !executionRef.current.stopping) {
        pushLog({ level: "ERROR", core: "Shell", msg: error?.message || String(error) });
        pushMessage({ role: "ai", text: "Falha ao falar com o Kernel. Veja o log." });
      }
    } finally {
      if (request === executionRef.current.id) {
        executionRef.current.processing = false;
        setIsProcessing(false);
      }
    }
  }, [kernel.call, pushLog, pushMessage, archive.ready,archive.isCurrent,archive.area,archive.aligned,archive.id,archive.append,openBrowserTab,titleBrowserTab]);

  // The native hotbar sends an opaque ID. Claim once through the Kernel
  // bridge, then use the existing archive + command pipeline (no second chat).
  useEffect(()=>{
    const receive=async e=>{
      const id=e.detail;
      if(typeof id!=="string"||!/^[a-f0-9]{32}$/.test(id))return;
      const claimed=await kernel.call("hotbar_claim",id);
      if(claimed?.ok!==true)return;
      let reply=chatArea(workspaceViewRef.current)==="common"?"Conversa indisponível. Aguarde a tarefa atual.":"Volte à conversa comum para usar a Hotbar.",status="BUSY";
      try{
        const r=await sendCommand(claimed.text,undefined,null,null,true);
        if(r){
          status=String(r.status||"CONVERSATION");
          reply=typeof r.reply==="string"&&r.reply?r.reply:"Consulte a interface principal para acompanhar esta tarefa.";
        }
      }catch{reply="Não foi possível concluir a conversa.";status="ERROR";}
      await kernel.call("hotbar_complete",id,reply,status);
    };
    window.addEventListener("aios:hotbar_request",receive);
    return()=>window.removeEventListener("aios:hotbar_request",receive);
  },[kernel.call,sendCommand]);

  const runEditorTurn=useCallback(async args=>{
    if(workspaceViewRef.current!=="editor"||archive.area!=="editor"||!archive.aligned||!archive.isCurrent(archive.id)||
       executionRef.current.processing||executionRef.current.stopping||executionRef.current.queue)
      return {ok:false,error:"Conversa ocupada ou indisponível"};
    const key=archive.id;
    executionRef.current.processing=true;executionRef.current.editor=true;activeTask.current=null;setIsProcessing(true);
    const workspace={surface:"editor",path:args.name,sha:args.sha,first:args.first,last:args.last,mode:args.mode};
    try{
      await archive.append(key,{role:"user",text:args.instruction,workspace});
      const result=await kernel.call("code_editor","suggest",args);
      const body=result?.ok?result.analysis+(args.mode==="propose"&&result.replacement?
        "\n\nProposta não aplicada (trecho candidato):\n"+result.replacement:""):
        "Solicitação de código não concluída: "+(result?.error||"EDITOR_UNAVAILABLE");
      await archive.append(key,{role:"ai",text:body,workspace,resultStatus:result?.status||"UNAVAILABLE"}).catch(()=>{});
      return result;
    }catch(e){return {ok:false,error:String(e.message||e)};}
    finally{executionRef.current.editor=false;executionRef.current.processing=false;setIsProcessing(false);}
  },[archive.id,archive.area,archive.aligned,archive.isCurrent,archive.append,kernel.call]);

  const runMessageQueue=useCallback(async (drafts,stopOnFailure=true)=>{
    const validation=validateMessageQueue(drafts);
    if(!validation.ok||!archive.id||!archive.ready.current||archive.busy||executionRef.current.queue||executionRef.current.processing||executionRef.current.stopping)return false;
    const run={id:crypto.randomUUID(),chat:archive.id,cancelled:false};
    queueRun.current=run;executionRef.current.queue=run;
    let rows=validation.messages.map(text=>({text,status:"QUEUED"}));
    const publish=(status)=>setQueueState({status,chat:run.chat,rows:rows.map(r=>({...r}))});
    setQueueRunning(true);publish("RUNNING");
    let terminal="COMPLETED";
    try{
      for(let i=0;i<rows.length;i++){
        if(run.cancelled||!archive.ready.current||voiceChatRef.current!==run.chat){terminal="CANCELLED";break;}
        rows[i].status="RUNNING";publish("RUNNING");
        const started=performance.now();
        let result;
        try{result=await sendCommand(rows[i].text,undefined,run);}
        catch{result=undefined;}
        rows[i]={...rows[i],status:result?.status||"UNCONFIRMED",durationMs:Math.round(performance.now()-started)};
        if(run.cancelled){terminal="CANCELLED";break;}
        if(!queueMayContinue(result,stopOnFailure)){terminal="PAUSED";break;}
        publish("RUNNING");
      }
    }finally{
      if(terminal!=="COMPLETED")rows=rows.map(r=>r.status==="QUEUED"?{...r,status:"NOT_SENT"}:r);
      publish(terminal);queueRun.current=null;executionRef.current.queue=null;setQueueRunning(false);
    }
    return true;
  },[archive.id,archive.ready,archive.busy,sendCommand]);

  const resolveBrowserChoice=useCallback(async (scope,remember=false)=>{
    const choice=browserChoice;
    if(choiceLock.current||!choice||choice.chat!==archive.id||executionRef.current.processing||executionRef.current.stopping||!archive.ready.current)return;
    choiceLock.current=true;setChoiceResolving(true);
    const request=executionRef.current.id;
    try{
      if(remember&&!await changeBrowserPreference("internal"))return;
      if(choice.chat!==voiceChatRef.current||!archive.ready.current||request!==executionRef.current.id)return;
      setBrowserChoice(null);
      await sendCommand("no navegador "+scope+" no "+choice.engine+" pesquise "+choice.query);
    }finally{choiceLock.current=false;setChoiceResolving(false);}
  },[browserChoice,archive.id,archive.ready,sendCommand,changeBrowserPreference]);

  // Local development harness uses the exact compositor callback, including
  // its archive, context, execution lock and rendering behavior.
  useEffect(() => {
    const openRequestedTab = event => {
      if (typeof event.detail?.url === 'string') openBrowserTab(event.detail.url);
    };
    window.addEventListener('aios:supervisor-tab', openRequestedTab);
    return () => window.removeEventListener('aios:supervisor-tab', openRequestedTab);
  }, [openBrowserTab]);

  useEffect(() => {
    if (!import.meta.env.DEV || !new URLSearchParams(location.search).has('moac_experiment')) return;
    const harness = {
      running: false,
      openConceptMap: () => setView('semantic'),
      ready: () => archive.ready.current && !executionRef.current.processing && !executionRef.current.stopping,
      async run(text) {
        if (this.running) throw new Error('EXPERIMENT_BUSY');
        if (!window.pywebview?.api) throw new Error('REAL_BRIDGE_REQUIRED');
        this.running = true;
        const events = [];
        const started = performance.now();
        const observe = event => { if (events.length < 10000) events.push(event.detail); };
        window.addEventListener('aios:stream', observe);
        try {
          const timings = {};
          const response = await sendCommand(text, timings);
          if (!response) throw new Error('MESSAGE_NOT_ACCEPTED');
          const taskId = response.task_budget?.task_id;
          return {response, taskId, timings, elapsedMs: performance.now()-started,
            events: events.filter(event => taskId && event?.task_id === taskId)};
        } finally {
          window.removeEventListener('aios:stream', observe);
          this.running = false;
        }
      }
    };
    window.moacExperiment = harness;
    return () => { if (window.moacExperiment === harness) delete window.moacExperiment; };
  }, [sendCommand, archive.ready]);

  useEffect(() => {
    const selectNote = e => {
      if (typeof e.detail?.title !== "string" || executionRef.current.processing || executionRef.current.stopping) return;
      const current=workspaceViewRef.current;
      if(current==="notes"||current.startsWith("note-"))setNoteChatMode(mode=>mode==="hidden"?"split":mode);
      else setView("chat");
      sendCommand('/nota contexto '+e.detail.title);
    };
    window.addEventListener("aios:note_context",selectNote);
    return ()=>window.removeEventListener("aios:note_context",selectNote);
  }, [sendCommand]);
  useEffect(() => {
    const item=voiceQueue[0];
    if(!item||item.chat!==archive.id||pending||browserChoice||choiceResolving||!archive.ready.current)return;
    if(chatArea(workspaceViewRef.current)!=="common"){
      if(chatArea(workspaceViewRef.current)==="notes")setNoteChatMode("split");
      return;
    }
    if(!workspaceViewRef.current.startsWith("web-"))setView("chat");
    else if(voiceMode==="review"||!voiceOn)setBrowserChatMode("split");
    if(!voiceOn||voiceMode==="review"||item.edited||voiceAutoCandidate.current===item.id)return;
    if(voiceMode==="auto"){
      if(executionRef.current.processing||executionRef.current.stopping)return;
      voiceAutoCandidate.current=item.id;
      sendCommand(item.text);
      setVoiceQueue(old=>old.filter(row=>row.id!==item.id));
      return;
    }
    let active=true;
    kernel.call("classify_voice_draft",item.text).then(result=>{
      if(!active||executionRef.current.processing||executionRef.current.stopping||
         !["CHAT","LOCAL_ACTION"].includes(result?.route))return;
      voiceAutoCandidate.current=item.id;
      sendCommand(result.route==="CHAT"?"/voz responder "+item.text:item.text);
      setVoiceQueue(old=>old.filter(row=>row.id!==item.id));
    }).catch(()=>{});
    return ()=>{active=false;};
  },[voiceQueue,voiceOn,pending,browserChoice,choiceResolving,kernel.call,sendCommand,voiceMode,archive.id,archive.busy]);

  const stopExecution = useCallback(async () => {
    if(executionRef.current.editor){
      pushLog({level:"WARN",core:"Editor",msg:"A revisão local em curso não possui cancelamento confirmado; aguarde o recibo."});
      return;
    }
    if(queueRun.current)queueRun.current.cancelled=true;
    if (executionRef.current.stopping) return;
    // Pending archive alignment / other chat is not an executing command.
    if(!executionRef.current.processing)return;
    const stoppedTask=executionRef.current.processing?activeTask.current:null;
    const initialPartial=stoppedTask?streamSnapshot.current[stoppedTask]:null;
    executionRef.current.stopping = true;
    setIsStopping(true);
    try {
      const api = window.pywebview?.api;
      if (typeof api?.stop_execution !== "function") throw new Error("Kernel desconectado");
      const result = await api.stop_execution();
      if (result?.ok !== true) throw new Error(result?.errors?.join("; ") || "Parada não confirmada");
      ++executionRef.current.id;
      executionRef.current.processing = false;
      setIsProcessing(false);
      setVoiceOn(false);
      const partial=interruptedStreamMessage(streamSnapshot.current[stoppedTask]||initialPartial,stoppedTask);
      if(partial)pushMessage(partial);
      else pushMessage({ role: "ai", taskId:stoppedTask||undefined, resultStatus:"CANCELLED", text: result?.reply || "Cancelamento solicitado; encerramento ainda não confirmado." });
    } catch (error) {
      pushLog({ level: "ERROR", core: "Stop", msg: error?.message || String(error) });
      pushMessage({ role: "ai", text: `Não foi possível confirmar a parada: ${error?.message || error}` });
    } finally {
      executionRef.current.stopping = false;
      setIsStopping(false);
    }
  }, [pushLog, pushMessage]);

  const toggleVoice = useCallback(async () => {
    if (voiceBusy) return;
    setVoiceBusy(true);
    try {
      const result = await kernel.call("set_voice", !voiceOn);
      if (result?.ok === true) applyVoice(result);
      else pushLog({level:"ERROR",core:"Voice",msg:result?.error || "Estado do microfone não confirmado"});
    } finally { setVoiceBusy(false); }
  }, [voiceOn, voiceBusy, kernel.call, applyVoice, pushLog]);

  /* divisor fluido entre Chat e Palco */
  const wrapRef = useRef(null);
  const [split, setSplit] = useState(40);
  const [drag, setDrag] = useState(false);
  useEffect(() => {
    if (!drag) return undefined;
    const move = (e) => {
      const r = wrapRef.current?.getBoundingClientRect();
      if (r) setSplit(Math.min(62, Math.max(28, ((e.clientX - r.left) / r.width) * 100)));
    };
    const up = () => setDrag(false);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    return () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
  }, [drag]);

  const groups = useMemo(() => groupSkills(skills), [skills]);
  const activeBrowser=browserTabs.find(t=>t.id===view);
  const closeBrowserTab=async id=>{
    const item=browserTabsRef.current.find(t=>t.id===id);
    if(!item)return;
    const result=item.url?await kernel.call("browser_tab","close",id,{}):{ok:true};
    if(!result?.ok&&kernel.bridge==="pywebview"){pushLog({level:"ERROR",core:"Browser",msg:result?.error||"Falha ao fechar aba"});return;}
    browserTabsRef.current=browserTabsRef.current.filter(t=>t.id!==id);setBrowserTabs(old=>old.filter(t=>t.id!==id));
    setView(old=>old===id?(browserTabsRef.current.at(-1)?.id||browserReturnView.current||"home"):old);
  };
  const known = !!activeBrowser || noteTabs.some(t=>view==='note-'+t.id) || view === "notes" || ["settings","editor"].includes(view) || view === "automations" || view === "home" || view === "chat" || view === "semantic" || view === "vision" || view === "waves" || view === "telemetry" || view === "schema" || skills.some((s) => s.id === view);
  const v = known ? view : "home";
  const activeSkill = skills.find((s) => s.id === v) || null;
  const activity = Math.min(1, 0.22 + (voiceOn ? 0.35 : 0) + (pending ? 0.4 : 0));
  const navigate = useCallback((id) => { setView(old=>{if(id.startsWith("web-")&&!old.startsWith("web-"))browserReturnView.current=old;return id;}); if (id === "home") setOpenFolder(null); }, []);
  const [linkedFile,setLinkedFile]=useState(null);
  useEffect(()=>{if(view!=='editor')setLinkedFile(null);},[view]);
  const openLinkedFile=path=>{setLinkedFile(path);navigate('editor');};
  const saveVisualToChat=async visual=>{
    if(archive.area!=="notes"||!archive.id||archive.busy||pending||executionRef.current.processing)throw Error("Aguarde a conversa ficar disponível.");
    await archive.append(archive.id,{role:"user",text:"Visual salvo das notas · "+visual.title,visual});
  };
  const openChatTab=async id=>{if(id===archive.id||await archive.open(id))navigate("chat");};
  const dropWorkspaceTab=item=>{
    if(item?.kind==='chat'&&archive.rows.some(r=>r.id===item.id))openChatTab(item.id);
    if(item?.kind==='note')openNoteTab(item.id,item.title);
  };
  const closeChatTab=async id=>{
    const last=archive.openIds.length===1&&archive.openIds[0]===id;
    // Leave the chat view before removing the last tab, otherwise its
    // auto-open effect can recreate the tab while the close is pending.
    if(last&&view==="chat")navigate("home");
    if(!await archive.close(id)&&last&&view==="chat")navigate("chat");
  };
  useEffect(()=>{
    if(view==="chat"&&archive.aligned&&archive.id&&!archive.busy&&!archive.openIds.includes(archive.id))archive.open(archive.id);
  },[view,archive.id,archive.busy,archive.openIds,archive.open]);
  const title = v === "schema" ? (dynamicSchema?.title || VIEW_NAMES.schema) : activeSkill ? activeSkill.name : VIEW_NAMES[v];
  const trail = activeSkill?.folder ? `INÍCIO / ${activeSkill.folder.toUpperCase()} /` : v === "schema" ? "KERNEL / SCHEMA /" : v === "home" && openFolder ? `INÍCIO / ${openFolder.toUpperCase()} /` : "BRAINNET /";
  const voice = { active: voiceOn, busy: voiceBusy, onToggle: toggleVoice };

  const startResize = useCallback((direction) => {
    if (window.pywebview?.api?.start_resize) {
      window.pywebview.api.start_resize(direction);
    }
  }, []);

  const toggleFullscreen = useCallback(async () => {
    const next = !fullscreen;
    setFullscreen(next);
    try {
      if (next) {
        await document.documentElement.requestFullscreen?.();
      } else if (document.fullscreenElement) {
        await document.exitFullscreen?.();
      }
    } catch { /* noop */ }
    kernel.call("toggle_fullscreen");
    pushLog({ level: "INFO", core: "Shell", msg: next ? "Tela cheia ativada." : "Tela cheia desativada." });
  }, [fullscreen, kernel, pushLog]);

  useEffect(() => {
    const onFsChange = () => setFullscreen(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", onFsChange);
    return () => document.removeEventListener("fullscreenchange", onFsChange);
  }, []);

  const toggleWidget = useCallback(async () => {
    const next = !widgetMode;
    setWidgetMode(next);
    const res = await kernel.call("set_widget_mode", next);
    if (res?.ok === false) {
      setWidgetMode(!next);
      pushLog({ level: "ERROR", core: "Widget", msg: res.error || "Falha ao alternar widget." });
      return;
    }
    pushLog({ level: "INFO", core: "Shell", msg: next ? "Hotbar ativada." : "Hotbar desativada." });
  }, [widgetMode, kernel, pushLog]);

  const onSchemaAction = useCallback(async (action, payload, widget) => {
    const skillId = dynamicSchema?.skill || widget?.skill || "ui";
    const res = await kernel.call("run_skill", skillId, action, payload || {});
    pushLog({
      level: res?.ok === false ? "ERROR" : "INFO",
      core: "Schema",
      msg: res?.log || res?.error || `${skillId}.${action}`,
    });
    const incoming = extractSchema(res);
    if (incoming) setDynamicSchema(incoming);
  }, [dynamicSchema, kernel, pushLog]);

  return (
    <ShellFxCtx.Provider value={{ lite: lite || widgetMode, stopExecution, isStopping, canStop:isProcessing||queueRunning, voiceDraft, setVoiceDraft, voiceStatus, voiceOn, toggleVoice, voiceMode, setVoiceMode, archive, openBrowserTab, openNoteTab, queueOpen, setQueueOpen, queueRunning, queueState, runMessageQueue }}>
      <style>{`
        @keyframes aios-iris{0%,100%{background-position:0% 50%}50%{background-position:100% 50%}}
        @keyframes aios-breathe{0%,100%{opacity:.5}50%{opacity:1}}
        @keyframes aios-morph-a{0%,100%{border-radius:2.6rem 3.6rem 3rem 3.8rem/3.2rem 2.8rem 3.8rem 3rem}33%{border-radius:3.6rem 2.8rem 3.6rem 2.8rem/2.8rem 3.6rem 2.6rem 3.6rem}66%{border-radius:3rem 3.2rem 2.6rem 3.8rem/3.6rem 3rem 3.2rem 2.6rem}}
        @keyframes aios-morph-b{0%,100%{border-radius:3.8rem 2.8rem 3.6rem 3rem/3rem 3.8rem 2.8rem 3.6rem}50%{border-radius:2.8rem 3.8rem 3rem 3.6rem/3.8rem 2.8rem 3.6rem 3rem}}
        .aios-morph-a{animation:aios-morph-a 24s ease-in-out infinite}
        .aios-morph-b{animation:aios-morph-b 28s ease-in-out infinite}
        .aios-iris{background-size:300% 300%;animation:aios-iris 16s ease-in-out infinite}
        .aios-breathe{animation:aios-breathe 5s ease-in-out infinite}
        @media (prefers-reduced-motion:reduce){.aios-iris,.aios-breathe,.aios-morph-a,.aios-morph-b{animation:none}}
        .no-scrollbar{scrollbar-width:none}.no-scrollbar::-webkit-scrollbar{display:none}
        ::selection{background:var(--glow)}
      `}</style>
      <SvgDefs />

      {(!widgetMode || kernel.bridge==="pywebview") && (
      <div data-theme={isLightTheme(theme) ? "light" : "dark"} className="relative isolate h-screen w-screen select-none overflow-hidden font-sans antialiased"
           style={{ ...THEMES[theme], fontFamily: DISPLAY, color: "var(--text)", background: widgetMode && kernel.bridge!=="pywebview" ? "transparent" : "radial-gradient(120% 90% at 50% 100%,var(--bg-a) 0%,var(--bg-b) 75%)", transition: "color .5s" }}>
        
        {showPointers && Object.keys(pointers).length > 0 && <div className="absolute bottom-2 right-3 z-50 p-2 text-xs" style={{background:"var(--cell)",border:"1px solid var(--edge)"}}>
          {Object.values(pointers).slice(0,12).map(({id,action,target})=><div key={id}>{action} · {id.slice(-4)} {Array.isArray(target)&&target.every(Number.isInteger)?target.join(", "):""}</div>)}
        </div>}
        {(voiceOverflow>0||(voiceQueue.length>0&&voiceQueue[0].chat!==archive.id))&&
          <div role="status" className="absolute top-16 right-5 z-50 max-w-sm rounded-xl border p-3 text-xs" style={{background:"var(--bg-b)",borderColor:"var(--edge)"}}>
            {voiceOverflow>0&&<p>Fila de voz cheia: {voiceOverflow} transcrição(ões) não adicionadas. Revise ou envie as pendentes. <button onClick={()=>setVoiceOverflow(0)}>Fechar aviso</button></p>}
            {voiceQueue.length>0&&voiceQueue[0].chat!==archive.id&&<p>Há {voiceQueue.length} transcrições pendentes. Volte à conversa de origem ou <button onClick={()=>setVoiceQueue(old=>old.slice(1))}>descarte a primeira</button>. {voiceQueue[0].chat===null&&archive.aligned&&area==="common"&&<button onClick={()=>setVoiceQueue(old=>old.length?[{...old[0],chat:archive.id,edited:true},...old.slice(1)]:old)}>Revisar nesta conversa</button>}</p>}
          </div>}
        <AnimatePresence>
          {browserChoice&&browserChoice.chat===archive.id&&<motion.section role="dialog" aria-label="Escolher navegador"
            initial={{opacity:0,y:-18,scale:.96}} animate={{opacity:1,y:0,scale:1}} exit={{opacity:0,y:-12}}
            transition={{duration:.18}} className="absolute right-5 top-16 z-[100] w-[min(390px,90vw)] rounded-2xl border p-4 shadow-2xl"
            style={{background:"var(--bg-b)",borderColor:"var(--edge)",color:"var(--text)"}}>
            <strong>Onde deseja pesquisar?</strong>
            <p className="my-2 text-sm break-words">{browserChoice.query} · {browserChoice.engine}</p>
            {browserChoice.engine_correction&&<p className="mb-2 text-xs">Interpretei “{browserChoice.engine_correction}” como “{browserChoice.engine}”.</p>}
            <div className="flex flex-wrap gap-2 text-sm">
              <button className="rounded-lg border px-3 py-2" disabled={pending||choiceResolving} onClick={()=>resolveBrowserChoice("interno")}>Interno</button>
              <button className="rounded-lg border px-3 py-2" disabled={pending||choiceResolving} onClick={()=>resolveBrowserChoice("externo")}>Externo</button>
              <button className="rounded-lg border px-3 py-2" disabled={pending||choiceResolving} onClick={()=>resolveBrowserChoice("interno",true)}>Sempre interno</button>
              <button className="rounded-lg border px-3 py-2" disabled={choiceResolving} onClick={()=>setBrowserChoice(null)}>Cancelar</button>
            </div>
            <p className="mt-2 text-xs opacity-75">Sempre interno: externo somente quando solicitado explicitamente. Altere em Início.</p>
            {browserPreferenceError&&<p role="alert" className="mt-2 text-xs">{browserPreferenceError}</p>}
          </motion.section>}
        </AnimatePresence>
        {!lite && <Atmosphere />}
        <div className="flex h-full gap-4 p-4">
          <WorkspaceSidebar expanded={menuOpen} onToggle={() => setMenuOpen(o=>!o)} view={v} onNavigate={navigate} skills={skills} voice={voice} archive={archive} pending={pending} consoleOpen={consoleOpen} onToggleConsole={()=>setConsoleOpen(o=>!o)} />

          <main className="flex min-w-0 flex-1 flex-col gap-4">

            <WorkspaceTabs tabs={tabs} view={v} onNavigate={navigate} onClose={closeTab} skills={skills} archive={archive} pending={pending} onChatTab={openChatTab} onCloseChat={closeChatTab} browserTabs={browserTabs} onCloseBrowser={closeBrowserTab} onNewBrowser={()=>openBrowserTab("")} noteTabs={noteTabs} onNoteTab={openNoteTab} onCloseNote={closeNoteTab} onDropTab={dropWorkspaceTab}/> 
            {archive.error&&<div role="alert" className="bn-note-error">Histórico: {archive.error} <button disabled={pending||archive.busy} onClick={archive.retry}>Tentar salvar novamente</button></div>}
            {noteTabError&&<div role="alert" className="bn-note-error">{noteTabError} <button onClick={()=>setNoteTabError('')}>×</button></div>}
            {activeBrowser&&<BrowserDockLayout mode={browserChatMode} width={browserChatWidth} onMode={setBrowserChatMode} onWidth={setBrowserChatWidth} localPage={!activeBrowser.url}
              main={<BrowserPane chatId={archive.commonId} key={activeBrowser.id} tab={activeBrowser} kernel={kernel} onTitle={titleBrowserTab} onClose={()=>closeBrowserTab(activeBrowser.id)} onBackChat={()=>navigate("chat")} recentSites={recentWebSites} onVisit={recordWebVisit} onClearRecent={clearWebVisits} chatOpen={browserChatMode!=='hidden'} nativePeek={browserChatMode==='compact'&&!!activeBrowser.url} overlayMessages={messages} onSendChat={sendCommand} pendingChat={pending} onToggleChat={()=>setBrowserChatMode(v=>v==='hidden'||v==='compact'?'split':'hidden')}/>}
              chat={<ChatPanel compact peek={browserChatMode==='compact'} messages={messages} pending={pending} onSend={sendCommand} kernel={kernel} effortMode={effortMode} changeEffort={changeEffort} effortError={effortError} reasoningByTask={reasoningByTask} streamByTask={streamByTask} nativeByTask={nativeByTask} currentTaskId={taskTelemetry?.budget?.task_id} taskTelemetry={taskTelemetry} conversationStatus={conversationStatus}/>}
            />}
            <div className="min-h-0 min-w-0 flex-1 flex flex-col gap-2" style={{display:v==="notes"||v.startsWith("note-")?undefined:"none"}}>
              <div className="bn-actions"><button type="button" aria-expanded={noteChatMode!=="hidden"} onClick={()=>setNoteChatMode(x=>x==="hidden"?"split":"hidden")}>{noteChatMode==="hidden"?"Conversar com especialista de notas":"Ocultar conversa"}</button>{noteChatMode!=="hidden"&&<button type="button" disabled={pending} onClick={()=>sendCommand("/nota limpar contexto")}>Limpar contexto de notas</button>}</div>
              <BrowserDockLayout mode={noteChatMode} width={noteChatWidth} onMode={setNoteChatMode} onWidth={setNoteChatWidth} localPage notes
                main={<div className="flex min-h-0 min-w-0 flex-1 flex-col">
                  {notesVisited && <div className="min-h-0 flex-1" style={{display:v === "notes" ? undefined : "none"}}><WorkspaceNotes active={v==='notes'} saveToChat={saveVisualToChat} kernel={kernel} chats={archive.rows} onChat={openChatTab} onFile={openLinkedFile} onOpenTab={openNoteTab} onDeleted={noteDeleted} onContextChange={id=>onNoteContext("notes",id)}/></div>}
                  {noteTabs.map(t=><div key={t.id} className="min-h-0 flex-1" style={{display:v==='note-'+t.id?undefined:'none'}}><WorkspaceNotes active={v==='note-'+t.id} saveToChat={saveVisualToChat} kernel={kernel} chats={archive.rows} onChat={openChatTab} onFile={openLinkedFile} initialNoteId={t.id} onContextChange={id=>onNoteContext("note-"+t.id,id)} onOpenTab={openNoteTab} onDeleted={noteDeleted} onDirtyChange={dirty=>{if(dirty)dirtyNotes.current.add(t.id);else dirtyNotes.current.delete(t.id);}}/></div>)}
                </div>}
                chat={(v==="notes"||v.startsWith("note-"))&&noteChatMode!=="hidden"?<ChatPanel inNotes compact peek={noteChatMode==='compact'} messages={messages} pending={pending} onSend={sendCommand} kernel={kernel} effortMode={effortMode} changeEffort={changeEffort} effortError={effortError} reasoningByTask={reasoningByTask} streamByTask={streamByTask} nativeByTask={nativeByTask} currentTaskId={taskTelemetry?.budget?.task_id} taskTelemetry={taskTelemetry} conversationStatus={conversationStatus}/>:null}
              />
            </div>

            <div ref={wrapRef} className="flex min-h-0 flex-1 items-stretch" style={{display:v === "notes" || v.startsWith("note-") || activeBrowser ? "none" : undefined}}>
              <AnimatePresence mode="wait" initial={false}>
                {v === "notes" || v.startsWith("note-") || activeBrowser ? null : v === "home" ? (
                  <motion.div key="home" className="h-full min-h-0 min-w-0 flex-1" {...PAGE}>
                    <div className="flex h-full min-h-0 flex-col gap-3">
                      <div className="min-h-0 flex-1"><Home groups={groups} messages={messages} logs={logs} theme={theme} onToggleTheme={toggleTheme} voice={voice} onNavigate={navigate} consoleOpen={consoleOpen} onToggleConsole={()=>setConsoleOpen(o=>!o)} activity={activity} openFolder={openFolder} setOpenFolder={setOpenFolder} onSend={sendCommand} pending={pending} bridge={kernel.bridge} homeLayout={homeLayout}/></div>
                    </div>
                  </motion.div>
                ) : v === "schema" ? (
                  <motion.div key="schema" className="h-full min-h-0 min-w-0 flex-1" {...PAGE}>
                    <Bubble morph="b" delay={4} tag="schema" className="h-full" inner="p-6 pt-7">
                      {dynamicSchema || kernel.bridge === "mock" ? (
      <DynamicSchemaRenderer
        schema={dynamicSchema || SAMPLE_SCHEMA}
        onAction={onSchemaAction}
      />
    ) : (
      <p role="status">Nenhum painel foi enviado pelo Kernel.</p>
    )}
                    </Bubble>
                  </motion.div>
                ) : v === "vision" ? (
                  <motion.div key="vision" className="h-full min-h-0 min-w-0 flex-1" {...PAGE}>
                    <GuiRecoveryBoundary scope="vision" onBack={()=>navigate("home")}><VisionPreview draftRef={visionDraft} messages={messages} pending={pending||archive.busy} onSend={sendCommand} /></GuiRecoveryBoundary>
                  </motion.div>
                ) : v === "waves" ? (
                  <motion.div key="waves" className="h-full min-h-0 min-w-0 flex-1" {...PAGE}><GuiRecoveryBoundary scope="waves" onBack={()=>navigate("home")}><Suspense fallback={<p role="status">Carregando ondas…</p>}><WaveViewer kernel={kernel} lite={lite}/></Suspense></GuiRecoveryBoundary></motion.div>
                ) : v === "telemetry" ? (
                  <motion.div key="telemetry" className="h-full min-h-0 min-w-0 flex-1" {...PAGE}><Suspense fallback={<p role="status">Carregando telemetria…</p>}><TelemetryDashboard task={taskTelemetry} bridge={kernel.bridge} conversationStatus={conversationStatus} skills={skills} /></Suspense></motion.div>
                ) : ["semantic","automations"].includes(v) ? (
                  <motion.div key={v} className="h-full min-h-0 min-w-0 flex-1" {...PAGE}>{v==="semantic"?<KnowledgeGraph kernel={kernel} kind="concept" scopeKey={archive.id}/>:<CognitiveStatus type={v} task={taskTelemetry} conversationStatus={conversationStatus} skills={skills} kernel={kernel}/>}</motion.div>
                ) : v === "settings" ? (
                  <motion.div key="settings" className="h-full min-h-0 min-w-0 flex-1" {...PAGE}><SettingsPage theme={theme} onToggleTheme={toggleTheme} browserPreference={browserPreference} onBrowserPreference={changeBrowserPreference} browserPreferenceError={browserPreferenceError} autoMemory={autoMemory} onAutoMemory={toggleAutoMemory} lite={lite} onLite={setLite} glass={glass} onGlass={setGlass} showPointers={showPointers} onShowPointers={setShowPointers} onHotbar={toggleWidget} kernel={kernel} homeLayout={homeLayout} onBack={()=>navigate("home")}/></motion.div>
                ) : v === "editor" ? (
                  <motion.div key="editor" className="h-full min-h-0 min-w-0 flex-1" {...PAGE}><GuiRecoveryBoundary scope="editor" onBack={()=>navigate("home")}><Suspense fallback={<p role="status">Carregando editor…</p>}><NativeCodeEditor initialPath={linkedFile} kernel={kernel} chatScope={archive.id} onClose={()=>navigate("chat")} messages={messages} runEditorTurn={runEditorTurn} pendingChat={pending||archive.busy||!archive.id} fallbackChat={<ChatPanel compact messages={messages} pending={pending} onSend={sendCommand} kernel={kernel} effortMode={effortMode} changeEffort={changeEffort} effortError={effortError} reasoningByTask={reasoningByTask} streamByTask={streamByTask} nativeByTask={nativeByTask} currentTaskId={taskTelemetry?.budget?.task_id} taskTelemetry={taskTelemetry} conversationStatus={conversationStatus}/>}/></Suspense></GuiRecoveryBoundary></motion.div>
                ) : v === "chat" ? (
                  <motion.div key="chat" className="h-full min-h-0 min-w-0 flex-1" {...PAGE}><ChatPair archive={archive} pending={commandPending} kernel={kernel}>{(request,clearRequest)=><ChatPanel paired request={request} clearRequest={clearRequest} messages={messages} pending={pending} onSend={sendCommand} kernel={kernel} effortMode={effortMode} changeEffort={changeEffort} effortError={effortError} reasoningByTask={reasoningByTask} streamByTask={streamByTask} nativeByTask={nativeByTask} currentTaskId={taskTelemetry?.budget?.task_id} taskTelemetry={taskTelemetry} conversationStatus={conversationStatus} />}</ChatPair></motion.div>
                ) : (
                  <motion.div key="split" className="flex h-full min-h-0 min-w-0 flex-1 items-stretch" {...PAGE}>
                    <div className="min-h-0 min-w-0 shrink-0" style={{ flexBasis: `${split}%` }}><ChatPanel messages={messages} pending={pending} onSend={sendCommand} kernel={kernel} effortMode={effortMode} changeEffort={changeEffort} effortError={effortError} reasoningByTask={reasoningByTask} streamByTask={streamByTask} nativeByTask={nativeByTask} currentTaskId={taskTelemetry?.budget?.task_id} taskTelemetry={taskTelemetry} conversationStatus={conversationStatus} /></div>
                    <div onPointerDown={() => setDrag(true)} role="separator" aria-orientation="vertical" aria-label="Redimensionar" className="mx-1 flex w-5 shrink-0 cursor-col-resize items-center justify-center">
                      <motion.span className="flex w-2.5 flex-col items-center justify-center gap-1.5 rounded-full" animate={{ height: drag ? 150 : 100 }} transition={SPRING}
                        style={{ background: "var(--chip)", border: "1px solid var(--edge)", boxShadow: drag ? "0 0 18px var(--glow)" : "none" }}>
                        {[0, 1, 2].map((i) => <i key={i} className="h-1 w-1 rounded-full" style={{ background: drag ? "var(--cyan)" : "var(--muted)" }} />)}
                      </motion.span>
                    </div>
                    <div className="min-h-0 min-w-0 flex-1">
                      <AnimatePresence mode="wait" initial={false}>
                        <motion.div key={`stage-${v}`} className="h-full" initial={{ opacity: 0, x: 50, scale: 0.96, filter: "blur(10px)" }} animate={{ opacity: 1, x: 0, scale: 1, filter: "blur(0px)" }} exit={{ opacity: 0, x: 50, scale: 0.96, filter: "blur(10px)" }} transition={SPRING}>
                          {activeSkill ? <SubGUIFrame skill={activeSkill} kernel={kernel} pushLog={pushLog} /> : <BrainStage skills={skills} onNavigate={navigate} activity={activity} />}
                        </motion.div>
                      </AnimatePresence>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>

            {consoleOpen && <KernelConsole logs={logs} open={consoleOpen} onToggle={() => setConsoleOpen(o=>!o)} />}
          </main>
        </div>
      </div>
      )}

      <VoiceToast />
      <AnimatePresence>
        {intuition && (
          <motion.div
            initial={{ opacity: 0, y: 50, scale: 0.9 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 20, scale: 0.9 }}
            className="fixed bottom-24 right-8 z-50 max-w-sm rounded-2xl border p-4 shadow-2xl backdrop-blur-md"
            style={{ background: "var(--cell)", borderColor: "var(--edge)", color: "var(--text)" }}
          >
            <div className="flex items-start gap-3">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full" style={{ background: "var(--chip)", color: "var(--cyan)" }}>
                <Icon name="brain" className="h-4 w-4" />
              </div>
              <div>
                <p className="text-xs font-semibold tracking-wider opacity-60" style={MONO}>INTUIÇÃO DA REDE</p>
                <p className="mt-1 text-sm leading-relaxed">{intuition.message}</p>
                <p className="mt-2 text-[10px] opacity-50" style={MONO}>Confiança: {(intuition.confidence * 100).toFixed(0)}%</p>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {widgetMode && kernel.bridge!=="pywebview" && (
        <Hotbar 
          isMicActive={voiceOn}
          onMic={toggleVoice}
          onSearch={async () => {
      const result = await kernel.call("set_widget_mode", false);
      if (result?.ok === true) {
        setWidgetMode(false);
        setView("chat");
      } else {
        pushLog({level:"ERROR", core:"Widget",
                 msg:"Nao foi possivel restaurar a janela."});
      }
    }}
          onExpand={toggleWidget}
          onClose={toggleWidget}
        />
      )}
    </ShellFxCtx.Provider>
  );
}

const visionNames={square:"Quadrado",rectangle:"Retângulo",triangle:"Triângulo",round:"Forma circular"};
const visionReasons={deskforge:"Ponto candidato DeskForge",deskforge_recent:"Último ponto DeskForge",hotspot_recent:"Hotspot local reobservado",hint:"Sugestão da seleção",search:"Busca foveal recente",change:"Mudança local",contrast:"Contraste"};
const visionErrors={TARGET_CHANGED:"O monitor mudou. Atualize a lista.",BUSY:"Uma prévia já está ativa. Aguarde dois segundos.",STOPPED:"A captura foi interrompida.",DENIED:"Captura não autorizada.",INVALID_SIZE:"Resolução indisponível.",CAPTURE_FAILED:"Falha ao capturar o monitor.",UNAVAILABLE:"Abra esta aba na Master Shell com o Kernel atualizado."};

async function previewImage(data,type="jpeg"){
  const image=new Image();
  image.src="data:image/"+type+";base64,"+data;
  await image.decode();
  return image;
}

function paintVision(canvas,frame,image,edge,options){
  const w=image.naturalWidth,h=image.naturalHeight;
  if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
  const ctx=canvas.getContext("2d",{alpha:false});
  const scale=Math.max(1,h/620);
  ctx.drawImage(image,0,0);
  if(edge){
    ctx.save();
    ctx.globalCompositeOperation="screen";ctx.globalAlpha=.83;
    ctx.drawImage(edge,0,0,w,h);ctx.restore();
  }
  ctx.save();
  ctx.lineWidth=1.6*scale;ctx.lineJoin="round";
  ctx.font="bold "+Math.round(12*scale)+"px sans-serif";
  if(options.shapes)frame.shapes.forEach((shape,index)=>{
    ctx.strokeStyle="#5bfff1";ctx.shadowColor="#001c20";ctx.shadowBlur=3;
    ctx.beginPath();
    shape.outline.forEach(([x,y],i)=>i?ctx.lineTo(x*w,y*h):ctx.moveTo(x*w,y*h));
    ctx.closePath();ctx.stroke();
    const x=Math.min(w-24*scale,shape.box[0]*w),y=Math.max(0,shape.box[1]*h-18*scale);
    ctx.fillStyle="#052e33";ctx.fillRect(x,y,23*scale,18*scale);
    ctx.fillStyle="#82fff0";ctx.fillText(String(index+1),x+4*scale,y+13*scale);
  });
  // Show the exact region in the POST, not a fabricated model attention
  // heatmap. The underlying live image may have changed since capture.
  const gaze=frame.deskforge_view;
  if(options.focus && gaze?.state==="INFERENCE_RUNNING" && Array.isArray(gaze.box) && gaze.box.length===4 &&
      gaze.box.every(v=>Number.isFinite(v)&&v>=0&&v<=1) && gaze.box[2]>gaze.box[0] && gaze.box[3]>gaze.box[1]){
    const [l,t,r,b]=gaze.box;
    const inset=2*scale, x=l*w+inset,y=t*h+inset;
    const bw=Math.max(2,(r-l)*w-2*inset),bh=Math.max(2,(b-t)*h-2*inset);
    ctx.save();
    ctx.fillStyle="rgba(130,110,255,.09)";ctx.fillRect(x,y,bw,bh);
    ctx.strokeStyle="#bda7ff";ctx.lineWidth=2*scale;ctx.shadowColor="#8d75ff";ctx.shadowBlur=7*scale;
    ctx.setLineDash([9*scale,4*scale]);ctx.strokeRect(x,y,bw,bh);ctx.setLineDash([]);
    ctx.shadowBlur=0;
    const label="DESKFORGE · analisando quadro";
    ctx.font="bold "+Math.round(12*scale)+"px sans-serif";
    const lw=Math.min(w-2*inset,ctx.measureText(label).width+12*scale);
    const lx=Math.min(x,w-lw-inset),ly=Math.min(y+2*scale,h-22*scale);
    ctx.fillStyle="rgba(24,15,60,.92)";ctx.fillRect(lx,ly,lw,20*scale);
    ctx.fillStyle="#e3d9ff";ctx.fillText(label,lx+6*scale,ly+14*scale,lw-8*scale);
    ctx.restore();
  }
  if(options.focus && frame.focus){
    const x=frame.focus.x*w,y=frame.focus.y*h;
    ctx.shadowColor="#201400";ctx.shadowBlur=4;
    ctx.strokeStyle="#ffca61";ctx.fillStyle="#ffca61";
    ctx.beginPath();ctx.arc(x,y,h*.065,0,Math.PI*2);ctx.stroke();
    ctx.beginPath();ctx.arc(x,y,3.5*scale,0,Math.PI*2);ctx.fill();
  }
  ctx.restore();
}

// Infer a relation between shapes from observations. Never store a cursor path.
function observedPair(frame,area){
  const [l,t,r,b]=area||[0,0,1,1];
  const rows=frame.shapes.filter(({box:[x,y,u,v]})=>x>=l&&y>=t&&u<=r&&v<=b);
  if(rows.length!==2||rows[0].kind===rows[1].kind)return null;
  return rows.map(({kind,box:[x,y,u,v]})=>({kind,x:(x+u)/2,y:(y+v)/2,w:u-x,h:v-y})).sort((a,b)=>a.kind.localeCompare(b.kind));
}
function inferPlacement(samples){
  if(samples.length<6)return null;
  const first=samples[0],last=samples.at(-1);
  const distance=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
  if(samples.some(pair=>pair.some((p,i)=>p.kind!==first[i].kind||Math.abs(p.w/first[i].w-1)>.25||Math.abs(p.h/first[i].h-1)>.25)))return null;
  const moved=first.map((p,i)=>distance(p,last[i]));
  const i=moved[0]>moved[1]?0:1;
  if(moved[i]<.035||samples.some(pair=>distance(pair[1-i],first[1-i])>.015)||
     samples.slice(-3).some(pair=>distance(pair[i],last[i])>.012))return null;
  const a=last[i],b=last[1-i];
  const dx=2*(a.x-b.x)/(a.w+b.w),dy=2*(a.y-b.y)/(a.h+b.h);
  if(Math.max(Math.abs(dx),Math.abs(dy))<.95||Math.min(Math.abs(dx),Math.abs(dy))>.45)return null;
  const horizontal=Math.abs(dx)>Math.abs(dy);
  return {source:a.kind,anchor:b.kind,dx:horizontal?dx:0,dy:horizontal?0:dy,
    side:horizontal?(dx>0?"à direita":"à esquerda"):(dy>0?"abaixo":"acima")};
}
function transferPlacement(rule,pair,area){
  const a=pair?.find(p=>p.kind===rule.source),b=pair?.find(p=>p.kind===rule.anchor);
  if(!a||!b)return null;
  const x=b.x+rule.dx*(a.w+b.w)/2,y=b.y+rule.dy*(a.h+b.h)/2;
  const [l,t,r,d]=area||[0,0,1,1];
  return x-a.w/2<l||y-a.h/2<t||x+a.w/2>r||y+a.h/2>d?null:{a,x,y};
}
function simulatePlacement(canvas,plan,fraction){
  const ctx=canvas.getContext("2d"),{a,x,y}=plan,w=canvas.width,h=canvas.height;
  const u=(a.x+(x-a.x)*fraction)*w,v=(a.y+(y-a.y)*fraction)*h;
  ctx.save();ctx.strokeStyle="#ff96da";ctx.lineWidth=3;ctx.setLineDash([6,4]);
  ctx.beginPath();ctx.moveTo(a.x*w,a.y*h);ctx.lineTo(x*w,y*h);ctx.stroke();
  ctx.setLineDash([]);ctx.fillStyle="rgba(255,125,200,.4)";
  ctx.beginPath();
  const rx=a.w*w/2,ry=a.h*h/2;
  if(a.kind==="round")ctx.ellipse(u,v,rx,ry,0,0,Math.PI*2);
  else if(a.kind==="triangle"){ctx.moveTo(u,v-ry);ctx.lineTo(u-rx,v+ry);ctx.lineTo(u+rx,v+ry);ctx.closePath();}
  else ctx.rect(u-rx,v-ry,2*rx,2*ry);
  ctx.fill();ctx.stroke();ctx.restore();
}
function VisionPreview({draftRef,messages=[],pending=false,onSend}={}){
  const canvas=useRef(null),options=useRef({focus:true,shapes:true,edges:false});
  const [layers,setLayers]=useState(options.current);
  const [modelFiles,setModelFiles]=useState({});
  const [displays,setDisplays]=useState([]),[number,setNumber]=useState(0),[height,setHeight]=useState(480);
  const [run,setRun]=useState(false),[error,setError]=useState(""),[stats,setStats]=useState(null);
  const [sceneMode,setSceneMode]=useState("off"),sceneChoice=useRef("off");
  function changeSceneMode(value){sceneChoice.current=value;setSceneMode(value);}
  useEffect(()=>{if(!run)changeSceneMode("off");},[run]);
  const lesson=useRef({}),[lab,setLab]=useState({note:""});
  const resetDemo=()=>{lesson.current={};setLab({note:""});};
  function demonstrate(){
    const d=lesson.current;
    if(!d.samples){
      if(!box||!d.pair||d.revision!==hint.current.revision){
        setLab({note:"Marque duas formas diferentes e inteiras na mesma região."});return;
      }
      d.samples=[d.pair];d.play=null;d.invalid=false;d.start=performance.now();
      setLab({recording:true,note:"Mova uma das formas na tela observada, deixe a outra parada e aguarde a imagem estabilizar."});
    }else{
      const rule=!d.invalid&&inferPlacement(d.samples);
      d.samples=null;
      if(rule)d.rule=rule;
      setLab({note:rule?"Relação inferida nesta sessão. Mude a posição das formas e simule.":"Demonstração inconclusiva. Mova apenas uma forma e termine alinhado à outra."});
    }
  }
  function replay(){
    const d=lesson.current;
    const plan=d.revision===hint.current.revision&&transferPlacement(d.rule,d.pair,box);
    if(!plan){setLab({note:"Confira as duas formas e o espaço para o destino dentro da região."});return;}
    d.play={started:performance.now(),revision:d.revision,pair:d.pair,plan};
    setLab({note:"Simulação em rosa na prévia. O mouse do Windows permanece livre."});
  }
  const hint=useRef({revision:0,box:null}),drag=useRef(null),shown=useRef(null);
  const [box,setBox]=useState(null),[draft,setDraft]=useState(()=>draftRef?.current||""),[expanded,setExpanded]=useState(false);
  useEffect(()=>{if(draftRef)draftRef.current=draft;},[draft,draftRef]);
  const [notice,setNotice]=useState("");
  const thread=useRef(null);
  const selectBox=next=>{
    hint.current={revision:hint.current.revision+1,box:next};
    setBox(next);setNotice("");
  };
  const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x));
  function locate(e,clip=false){
    const c=canvas.current;
    if(!c||!c.width||!c.height)return null;
    const rect=c.getBoundingClientRect(),scale=Math.min(rect.width/c.width,rect.height/c.height);
    if(!scale)return null;
    const u=(e.clientX-rect.left-(rect.width-c.width*scale)/2)/(c.width*scale);
    const v=(e.clientY-rect.top-(rect.height-c.height*scale)/2)/(c.height*scale);
    if(!clip&&(u<0||v<0||u>1||v>1))return null;
    return [clamp(u),clamp(v)];
  }
  function centered(x,y,w,h){
    const l=clamp(x-w/2,0,1-w),t=clamp(y-h/2,0,1-h);
    return [l,t,Math.min(1,l+w),Math.min(1,t+h)];
  }
  function gesture(e,finish=false){
    const a=drag.current,p=locate(e,true);
    if(!a||a.id!==e.pointerId||!p)return;
    const [x,y]=p,dx=x-a.x,dy=y-a.y;
    let next;
    if(Math.max(Math.abs(dx),Math.abs(dy))<.008){
      next=centered(x,y,.18,.18);
    }else if(a.move){
      const [l,t,r,b]=a.move;
      next=centered((l+r)/2+dx,(t+b)/2+dy,r-l,b-t);
    }else{
      next=centered((a.x+x)/2,(a.y+y)/2,Math.max(.012,Math.abs(dx)),Math.max(.012,Math.abs(dy)));
    }
    if(finish){drag.current=null;selectBox(next);}
    else setBox(next);
  }
  function begin(e){
    const p=locate(e);
    if(!p||e.button!==0||drag.current)return;
    const [x,y]=p,b=hint.current.box;
    drag.current={x,y,id:e.pointerId,move:b&&!e.shiftKey&&x>=b[0]&&x<=b[2]&&y>=b[1]&&y<=b[3]?b:null};
    e.currentTarget.setPointerCapture(e.pointerId);
  }
  useEffect(()=>{
    const el=canvas.current;
    if(!run||!el){
      resetDemo();
      shown.current=null;drag.current=null;hint.current={revision:0,box:null};setBox(null);
      return;
    }
    const wheel=e=>{
      const point=locate(e);
      if(!point||drag.current||e.ctrlKey||!e.deltaY)return;
      e.preventDefault();
      const b=hint.current.box,k=e.deltaY>0?1.16:1/1.16;
      const [x,y]=b?[(b[0]+b[2])/2,(b[1]+b[3])/2]:point;
      selectBox(centered(x,y,clamp((b?b[2]-b[0]:.24)*k,.02,1),clamp((b?b[3]-b[1]:.24)*k,.02,1)));
    };
    el.addEventListener("wheel",wheel,{passive:false});
    return ()=>el.removeEventListener("wheel",wheel);
  },[run]);
  useEffect(()=>{if(thread.current)thread.current.scrollTop=thread.current.scrollHeight;},[messages,expanded,pending]);
  const asking=useRef(false);
  async function ask(e,question=null){
    e.preventDefault();
    const text=(typeof question==="string"?question:draft).trim(),snapshot=shown.current;
    if(!text||pending)return;
    if(run&&(!snapshot||snapshot.revision!==hint.current.revision||drag.current)){
      setNotice("Aguarde a seleção aparecer no próximo quadro.");return;
    }
    if(asking.current)return;
    if(!hint.current.box&&/(?:^|\s)(regi[ãa]o|[áa]rea)\s+(marcada|selecionada|demarcada)\b/i.test(text)){
      setNotice("Clique ou arraste na prévia para marcar a região. As formas numeradas são automáticas.");return;
    }
    asking.current=true;
    let timer=null,reserved=false;
    const same=()=>shown.current?.key===snapshot?.key&&hint.current.revision===snapshot?.revision&&!drag.current&&!document.hidden;
    const specialist=/^(?:\/deskforge\s+localizar|localize|encontre|onde\s+(?:est[áa]|fica)|o\s*que\s+(?:est[áa]|tem|h[áa]|aparece|estou vendo|voc[eê] (?:est[áa] vendo|v[eê]))|descreva|explique)\s+/i.test(text);
    const signal=action=>window.pywebview.api.vision_preview(action,snapshot.key,{revision:snapshot.revision,specialist},null,snapshot.seq);
    try{
      if(run){
        const receipt=await signal("reserve");
        reserved=receipt?.status==="RESERVED";
        if(!reserved||!same()){
          setNotice("O quadro mudou. Confira a seleção e envie novamente.");return;
        }
        let busy=false;
        timer=setInterval(async()=>{
          if(!same()||busy)return;
          busy=true;
          try{await signal("pulse");}catch{}finally{busy=false;}
        },1000);
      }
      setNotice("");if(!question)setDraft("");
      const result=await onSend(text,null,null,{surface:"vision",...(run?snapshot:{})});
      if(!question&&(!result||["STALE_FRAME","TARGET_REQUIRED"].includes(result.status)))setDraft(old=>old||text);
    }catch{
      if(!question)setDraft(old=>old||text);
      setNotice("Não foi possível concluir a consulta. Confira a prévia e tente novamente.");
    }finally{
      if(timer!==null)clearInterval(timer);
      if(reserved){try{await signal("release");}catch{}}
      asking.current=false;
    }
  }
  const [refresh,setRefresh]=useState(0);
  const [wave,setWave]=useState(null),autoOpened=useRef(false);
  useEffect(()=>{
    let active=true;
    const poll=async()=>{
      try{
        const value=await window.pywebview?.api?.get_genesis_status?.();
        if(active&&value)setWave(value);
      }catch{}
    };
    poll();const id=setInterval(poll,1000);
    return ()=>{active=false;clearInterval(id);};
  },[]);
  const mouse=wave?.mouse;
  const [changingMouse,setChangingMouse]=useState(false);
  async function changeMouse(mode){
    setChangingMouse(true);
    try{
      const next=await window.pywebview.api.vision_preview("mouse_mode",null,mode,null,0,true);
      if(next?.mode!==mode)throw new Error();
      setWave(current=>({...current,mouse:next}));
    }catch{setError("Não consegui alterar o aprendizado do mouse.");}
    finally{setChangingMouse(false);}
  }
  const display=displays.find(d=>d.number===number);
  useEffect(()=>{
    if(!autoOpened.current&&display&&!document.hidden&&wave?.automatic&&wave.status==="SAMPLING"&&wave.monitor===number){
      autoOpened.current=true;setRun(true);
    }
  },[wave,display,number]);
  useEffect(()=>{
    let cancelled=false;
    (async()=>{
      try{
        const result=await window.pywebview?.api?.vision_preview?.("list");
        if(cancelled)return;
        if(!result?.monitors?.length)throw new Error(result?.status==="AVAILABLE"?"Nenhum monitor compatível.":visionErrors.UNAVAILABLE);
        setModelFiles(result.models||{});setDisplays(result.monitors);setNumber(result.monitors[0].number);setHeight(480);setError("");
      }catch(e){if(!cancelled){setDisplays([]);setError(e.message||visionErrors.UNAVAILABLE);}}
    })();
    return ()=>{cancelled=true;};
  },[refresh]);
  useEffect(()=>{
    if(!run)return;
    const api=window.pywebview.api;
    let alive=true,key=null,seq=0,count=0,fps=null,since=performance.now(),last=-Infinity;
    const stop=()=>{
      alive=false;
      if(key){const id=key;key=null;api.vision_preview("stop",id).catch(()=>{});}
    };
    const hide=()=>{if(document.hidden){stop();setRun(false);setStats(null);}};
    document.addEventListener("visibilitychange",hide);
    (async()=>{
      try{
        const start=await api.vision_preview("start",null,display,height,0,true);
        if(!start?.key)throw new Error(visionErrors[start?.status]||visionErrors.UNAVAILABLE);
        key=start.key;
        if(!alive){stop();return;}
        since=performance.now();
        // Overlap only one bridge read with decoding. Never buffer a sequence of pictures.
        const pull=()=>api.vision_preview("read",key,{...hint.current,edges:options.current.edges,deskforge_sampling:sceneChoice.current},null,seq).catch(()=>({status:"UNAVAILABLE"}));
        let pending=pull();
        while(alive){
          const frame=await pending;
          if(!alive)break;
          if(frame.status==="WAITING"){pending=pull();continue;}
          if(frame.status!=="FRAME")throw new Error((visionErrors[frame.status]||visionErrors.CAPTURE_FAILED)+" ("+[frame.status,frame.reason].filter(Boolean).join(" · ")+")");
          seq=frame.seq;
          pending=pull();
          const opts=options.current;
          const [image,edge]=await Promise.all([previewImage(frame.image),opts.edges&&frame.edges?previewImage(frame.edges,"png"):null]);
          if(!alive||!canvas.current)break;
          paintVision(canvas.current,frame,image,edge,opts);
          const d=lesson.current;
          d.revision=frame.revision;
          d.pair=frame.revision===hint.current.revision?observedPair(frame,hint.current.box):null;
          if(d.samples){
            if(!d.pair||performance.now()-d.start>30000||d.samples.length>=800)d.invalid=true;
            else d.samples.push(d.pair);
          }
          if(d.play){
            const elapsed=performance.now()-d.play.started;
            if(elapsed>3500||d.play.revision!==d.revision||!d.pair||d.pair.some((p,i)=>p.kind!==d.play.pair[i].kind||Math.hypot(p.x-d.play.pair[i].x,p.y-d.play.pair[i].y)>.02))d.play=null;
            else simulatePlacement(canvas.current,d.play.plan,Math.min(1,elapsed/1100));
          }
          shown.current={key,seq,revision:frame.revision??0};
          count++;
          const now=performance.now();
          if(now-since>=1000){fps=(count*1000/(now-since)).toFixed(1);count=0;since=now;}
          if(now-last>=160){
            setStats({fps,seq,region:frame.region,revision:frame.revision,w:image.naturalWidth,h:image.naturalHeight,focus:frame.focus,shapes:frame.shapes,objects:frame.objects,deskforgeView:frame.deskforge_view,deskforgeScene:frame.deskforge_scene});
            last=now;
          }
        }
      }catch(e){
        if(alive){setError(e.message||visionErrors.CAPTURE_FAILED);setRun(false);setStats(null);}
      }finally{stop();}
    })();
    return ()=>{document.removeEventListener("visibilitychange",hide);stop();};
  },[run,display,height]);
  const focus=stats?.focus,objects=stats?.objects,scene=stats?.deskforgeScene;
  const region=box&&stats?.revision===hint.current.revision?stats.region:null;
  const outline=()=>{
    const el=canvas.current;
    if(!el||!stats||!box)return null;
    const w=el.clientWidth,h=el.clientHeight,z=Math.min(w/el.width,h/el.height);
    const [x,y,r,b]=box;
    return <div aria-label="Região sugerida" style={{position:"absolute",pointerEvents:"none",left:(w-el.width*z)/2+x*el.width*z,top:(h-el.height*z)/2+y*el.height*z,width:(r-x)*el.width*z,height:(b-y)*el.height*z,border:"2px dashed #b9a4ff",background:"#9671ff1a",boxShadow:"0 0 0 1px #271d4b"}}/>;
  };
  return <section className="bn-eye" aria-label="Visão ao vivo">
    <style>{`
      .bn-eye{height:100%;overflow:auto;background:#0b121b;color:#e2edf6;border:1px solid #283948;border-radius:20px;padding:clamp(12px,2vw,26px);font-size:14px;line-height:1.5}
      .bn-eye header,.bn-eye .controls,.bn-eye .layers,.bn-eye .metric{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
      .bn-eye header,.bn-eye .metric{justify-content:space-between}
      .bn-eye h2{font-size:22px;font-weight:600;letter-spacing:-.5px;margin:0}
      .bn-eye small,.bn-eye .caption{font-size:12px;color:#99b0c4}
      .bn-eye select,.bn-eye button{background:#152332;color:inherit;border:1px solid #30485c;border-radius:9px;padding:8px 12px;font:inherit}
      .bn-eye button:not(:disabled){cursor:pointer}
      .bn-eye :disabled{opacity:.55}
      .bn-eye .start{background:#74eadb;color:#062e31;font-weight:650}
      .bn-eye .stop{border-color:#ed9994;color:#ffb5af}
      .bn-eye .layout{display:flex;gap:20px;flex-wrap:wrap;margin:20px 0}
      .bn-eye .screen{flex:3 1 460px;min-width:0}
      .bn-eye .stage{position:relative;display:grid;place-items:center;border:1px solid #2a3a49;border-radius:14px;background:radial-gradient(ellipse at center,#132836,#070d14);overflow:hidden;min-height:210px}
      .bn-eye .stage canvas{display:block;max-height:46vh;width:100%;object-fit:contain;touch-action:none;cursor:crosshair}
      .bn-eye .stage:has(canvas){min-height:0}
      .bn-eye .eye-chat{border-top:1px solid #263747;margin:10px 0;padding-top:9px}
      .bn-eye .eye-chat form{display:flex;gap:8px;margin-top:8px}
      .bn-eye .eye-chat input{min-width:0;flex:1;padding:9px 12px;background:#101f2b;border:1px solid #385369;border-radius:9px;color:inherit}
      .bn-eye .eye-chat input:focus{outline:1px solid #74eadb}
      .bn-eye .eye-chat .controls button,.bn-eye .layers button{padding:4px 9px;font-size:12px}
      .bn-eye .data{flex:1 1 235px;min-width:0}
      .bn-eye .metric{font:12px monospace;color:#91ebdc;padding:12px 0}
      .bn-eye h3{font-size:14px;font-weight:600;margin:0 0 8px}
      .bn-eye .block{padding:14px 0;border-top:1px solid #263747}
      .bn-eye .block:first-child{padding-top:0;border:0}
      .bn-eye .layers label{cursor:pointer;display:flex;align-items:center;gap:6px}
      .bn-eye input{accent-color:#74eadb}
      .bn-eye .row{display:flex;align-items:center;gap:8px;padding:3px 0;font-size:13px}
      .bn-eye .row b{width:24px;text-align:center;background:#123539;color:#82fff0;border-radius:4px;font:12px/20px monospace}
      .bn-eye .row small{margin-left:auto}
    `}</style>
    <header><div><h2>Visão ao vivo</h2><small>Captura local · Meta de 25 fps</small></div>
      <div className="controls">
        <select aria-label="Monitor" disabled={run} value={number} onChange={e=>{setNumber(+e.target.value);setHeight(480);}}>
          {displays.map(d=><option key={d.number} value={d.number}>Monitor {d.number} · {d.width} × {d.height}</option>)}
        </select>
        <select aria-label="Resolução" disabled={run} value={height} onChange={e=>setHeight(+e.target.value)}>
          {[480,720,900,1080].filter(h=>h<=(display?.height||480)).map(h=><option key={h} value={h}>{h}p</option>)}
        </select>
        {!run&&<button type="button" onClick={()=>setRefresh(n=>n+1)}>Atualizar</button>}
        <button type="button" className={run?"stop":"start"} disabled={!display} onClick={()=>{autoOpened.current=true;setError("");setStats(null);setRun(!run);}}>{run?"Parar prévia":"Iniciar visão"}</button>
      </div>
    </header>
    {wave&&<div className="controls" style={{marginTop:10}}>
      <strong>WAVES · Fundo</strong>
      <span>{wave.status==="SAMPLING"?"Monitor "+wave.monitor+" · "+Number(wave.target_fps||0).toFixed(1)+" fps alvo":wave.status}{wave.focal?" · "+(wave.focal.source==="HOTSPOT_ATTENTION_HINT"?"Foco hotspot local: ":"Foco DeskForge: ")+wave.focal.status:""}</span>
      {wave.automatic&&<><select aria-label="Custo da visão" value={wave.mode||"wave"} onChange={async e=>{
        try{await window.pywebview.api.set_genesis_mode(e.target.value);}catch{setError("Modo indisponível.");}
      }}><option value="wave">Onda adaptativa</option><option value="economy">Econômico</option></select>
      <progress value={wave.activation||0} max={1} style={{accentColor:"#74eadb"}}/>{Math.round((wave.activation||0)*100)}%</>}
      <small>Para parar o fundo, use /visao continua parar na Conversa.</small>
    </div>}
    <div className="controls" style={{marginTop:10}}>
      <strong>Aprendizado do mouse</strong>
      <select aria-label="Aprendizado do mouse" disabled={changingMouse} value={mouse?.mode||"preview"} onChange={e=>changeMouse(e.target.value)}>
        <option value="preview">Só na prévia</option>
        <option value="waves">Prévia e fundo WAVES</option>
        <option value="paused">Pausado</option>
      </select>
      <span role="status">{{OBSERVING:"Observando movimentos e botões",PAUSED:"Pausado",NO_CHAT:"Abra uma conversa",OUTSIDE:"Cursor fora do monitor",UNAVAILABLE:"Leitura indisponível",FULL:"Memória manual cheia"}[mouse?.status]||"Aguardando imagem"}</span>
      {mouse?.index&&<small>Trajeto {mouse.index} · {mouse.samples} amostras · {mouse.changes} mudanças visuais · /mouse repetir {mouse.index}</small>}
      <small>Memória da conversa em RAM. Nenhum clique automático. {mouse?.mode==="waves"?"Com a prévia fechada, acompanha o monitor do WAVES.":""}</small>
    </div>
    {error&&<p role="alert" style={{color:"#ffb5af",marginTop:12}}>{error}</p>}
    <div className="layout">
      <div className="screen">
        <div className="stage" style={{aspectRatio:run&&stats?"auto":"16/9"}}>
          {run&&<canvas ref={canvas} onPointerDown={begin} onPointerMove={e=>gesture(e)} onPointerUp={e=>gesture(e,true)}
            onLostPointerCapture={()=>{if(drag.current){drag.current=null;setBox(hint.current.box);}}} aria-label="Tela capturada com sobreposições de atenção" style={{display:stats?"block":"none"}}/>}
          {run&&outline()}
          {!stats&&<div style={{textAlign:"center",padding:24}}>
            <svg width="64" height="44" viewBox="0 0 64 44" fill="none" stroke="#74eadb" strokeWidth="1.7" style={{margin:"0 auto 16px"}}><path d="M3 22Q32 -16 61 22Q32 60 3 22Z"/><circle cx="32" cy="22" r="10"/><circle cx="32" cy="22" r="3" fill="#74eadb"/></svg>
            <strong>{run?"Aguardando o primeiro quadro…":"Prévia desligada"}</strong>
            <p className="caption">{run?"":"Escolha o monitor e inicie a visão para ver o foco da BrainNet."}</p>
          </div>}
        </div>
        <div className="metric"><span>{stats?"AO VIVO · "+stats.w+" × "+stats.h:"SEM TRANSMISSÃO"}</span><span>{stats?.fps??"—"} fps · Quadro {stats?.seq??"—"}</span></div>
        <div className="layers">{[["focus","Foco"],["shapes","Formas"],["edges","Bordas"]].map(([id,label])=><label key={id}><input type="checkbox" checked={layers[id]} onChange={()=>{options.current={...layers,[id]:!layers[id]};setLayers(options.current);}}/>{label}</label>)}</div>
        {run&&<div className="layers" style={{marginTop:8}}>
          <small>Arraste para marcar ou mover. Use a roda para ajustar o tamanho.</small>
          <button type="button" disabled={pending||!stats} title="Comparar símbolos do quadro e controles acessíveis sem clicar" onClick={e=>ask(e,"Quais símbolos, botões e links aparecem e o que significam?")}>Reconhecer símbolos</button>
          <button type="button" disabled={pending||!stats||!modelFiles.python||!modelFiles.OmniParser} onClick={e=>ask(e,"Quais símbolos aparecem com OmniParser?")}>OmniParser</button>
          <button type="button" disabled={pending||!stats||!modelFiles.python||!modelFiles.PaddleOCR} onClick={e=>ask(e,"Leia o texto com PaddleOCR")}>PaddleOCR</button>
          <small>Arquivos locais · {Object.keys(modelFiles).filter(k=>modelFiles[k]).join(", ")||"nenhum detectado"}</small>
          {run&&<button type="button" disabled={pending} title="Localiza um alvo no quadro atual (somente leitura)" onClick={()=>setDraft(old=>old.trim()?"Localize "+old.replace(/^localize\s+/i,""):"Localize ")}>Localizar com DeskForge</button>}
          {box&&<><button type="button" disabled={pending} title="Consultar controles acessíveis da janela sob o centro da seleção" onClick={e=>ask(e,"Mapear chat")}>Mapear chat</button><button type="button" onClick={()=>selectBox(box)}>Sugerir de novo</button><button type="button" onClick={()=>selectBox(null)}>Limpar região</button></>}
        </div>}
        <div className="eye-chat">
          <div className="controls" style={{justifyContent:"space-between"}}>
            <strong>Especialista · Detecção visual</strong>
            <small>{run?(box?"Região marcada":"Monitor "+number):"Sem imagem"} · Somente conversa</small>
            <button type="button" aria-expanded={expanded} onClick={()=>setExpanded(v=>!v)}>{expanded?"Recolher":"Histórico"}</button>
          </div>
          <div ref={thread} role="log" aria-live="polite" style={{maxHeight:expanded?230:82,overflow:"auto",overflowWrap:"anywhere"}}>
            {messages.filter(m=>m.role==="ai"||m.role==="user").slice(expanded?0:-2).map((m,i)=><p key={m.id??i} style={{margin:"6px 0",whiteSpace:"pre-wrap"}}><b style={{color:m.role==="ai"?"#74eadb":"#bdcafa"}}>{m.role==="ai"?"BrainNet":"Você"} · </b>{m.text}</p>)}
            {pending&&<small>Processando…</small>}
          </div>
          <form onSubmit={ask}>
            <input aria-label="Conversa local" value={draft} onChange={e=>setDraft(e.target.value)} placeholder={box?"Pergunte sobre a região marcada…":"Converse com a BrainNet…"} maxLength={4000}/>
            <button type="submit" className="start" disabled={pending||!draft.trim()}>Enviar</button>
          </form>
          {notice&&<small role="status">{notice}</small>}
        </div>
      </div>
      <div className="data">
        {run&&<div className="block"><h3>Demonstração visual</h3>
          <div className="layers"><button disabled={!stats} onClick={demonstrate}>{lab.recording?"Concluir":"Observar movimento"}</button>
          {lesson.current.rule&&!lab.recording&&<button onClick={replay}>Simular</button>}
          {(lab.recording||lesson.current.rule)&&<button onClick={resetDemo}>Limpar</button>}</div>
          {lesson.current.rule&&<p style={{color:"#ff96da"}}>{visionNames[lesson.current.rule.source]} {lesson.current.rule.side} de {visionNames[lesson.current.rule.anchor].toLowerCase()}</p>}
          <small role="status">{lab.note||"Marque uma região com duas formas diferentes e demonstre um deslocamento."}</small>
        </div>}
        {box&&<div className="block"><h3 style={{color:"#c9b7ff"}}>Região sugerida</h3>
          <div>{!region?"Atualizando…":region.prioridade_s>0?"Prioridade por "+Math.ceil(region.prioridade_s)+" s":"Atenção livre · região no chat"}</div>
          {region&&<><div className="row"><span style={{background:region.cor_media,width:16,height:16,borderRadius:4}}/>Média {region.cor_media}</div>
            <small>{region.formas.map(kind=>visionNames[kind]||kind).join(" · ")||"Sem formas internas identificadas"}</small>
            {!!region.caixas_parciais?.length&&<p className="caption">Caixas parcialmente incluídas · {region.caixas_parciais.map(k=>visionNames[k]||k).join(", ")}</p>}</>}
        </div>}
        <div className="block"><h3 style={{color:"#ffca61"}}>Foco de atenção</h3>
          {stats?.deskforgeView?.state==="INFERENCE_RUNNING"&&<div style={{color:"#bda7ff",marginBottom:8}} role="status"><strong>DeskForge analisando</strong><br/><small>Área do quadro enviado (contorno violeta). O vídeo pode ter mudado após a captura.</small></div>}
          {focus?<><div>{visionReasons[focus.reason]} · {Math.round(focus.x*100)}%, {Math.round(focus.y*100)}%</div>
            {["deskforge","deskforge_recent","hotspot_recent"].includes(focus.reason)?<small>Ponto candidato de uma observação recente, sem clique.</small>:<div className="row"><span style={{background:focus.color,width:16,height:16,borderRadius:4,border:"1px solid #738da3"}}/>Cor média {focus.color} <small>Contraste {focus.contrast}</small></div>}</>:<small>Sem foco detectado</small>}
        </div>
        <div className="block"><h3 style={{color:"#bda7ff"}}>Interpretação semântica · DeskForge</h3>
          {wave?.deskforge&&<small style={{display:"block",marginBottom:6}}>
            Servidor: {{READY:"Pronto",STARTING:"Iniciando",STOPPED:"Desligado",VISUAL_RESOURCE_PRESSURE:"Aguardando memória",VISUAL_UNAVAILABLE:"Indisponível",VISUAL_BUSY:"Ocupado"}[wave.deskforge.state]||wave.deskforge.state}
            {" · "+(wave.deskforge.ownership==="owned"?"Próprio":wave.deskforge.ownership==="external"?"Externo":"Sem instância")}
            {wave.deskforge.preload==="STARTING"?" · pré-carga em andamento":wave.deskforge.preload_ms!=null?" · pré-carga "+(wave.deskforge.preload_ms/1000).toFixed(1)+" s":""}
            {wave.deskforge.reason?" · "+wave.deskforge.reason:""}
          </small>}

          <select value={sceneMode} disabled={!run} aria-label="Cadência do DeskForge" onChange={e=>changeSceneMode(e.target.value)}>
            <option value="off">Sob demanda (sem fundo)</option>
            <option value="economy">Adaptativo · alvo 1% do tempo</option>
            <option value="adaptive">Adaptativo · alvo 20% do tempo</option>
            <option value="periodic">Até uma amostra a cada 40 s</option>
          </select>
          <small style={{display:"block"}}>Só na prévia ativa. Em português, análise local de funções visíveis; não é limite percentual da GPU. Uma consulta em andamento pode terminar antes de liberar o modelo.</small>
          {sceneMode!=="off"&&scene&&<div role="status">
            <small>{{WAITING:"Aguardando amostra",UNCHANGED:"Sem mudança relevante",BUSY:"Prioridade às outras tarefas",PRESSURE:"Pausado por recursos",PREPARING:"Preparando modelo local",ANALYZING:"Inferência visual em andamento",OBSERVED_SAMPLE:"Hipótese de quadro anterior",CANCELLED:"Amostra descartada"}[scene.status]||scene.status} {scene.next_s>0?" · próxima tentativa em "+scene.next_s+" s":""}</small>
            {scene.description&&<p style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{scene.description}<br/><small>{scene.age_s??0} s desde a captura · hipótese semântica, não confirmação de controle · {scene.model?.split(/[\\/]/).pop()}{scene.duration_ms!=null?" · "+(scene.duration_ms/1000).toFixed(1)+" s":""}</small></p>}
            {scene.language_warning&&<small>{scene.language_warning}</small>}
          </div>}
        </div>
        <div className="block"><h3 style={{color:"#82fff0"}}>Formas · {stats?.shapes.length??0}</h3>
          <div style={{maxHeight:194,overflowY:"auto"}}>{stats?.shapes.map(({kind,box},i)=><div key={i} className="row"><b>{i+1}</b>{visionNames[kind]||kind}<small>{Math.round((box[2]-box[0])*stats.w)} × {Math.round((box[3]-box[1])*stats.h)} px</small></div>)}</div>
          <small>Hipóteses geométricas do quadro exibido.</small>
        </div>
        <div className="block"><h3>Objetos · YOLOX</h3>
          {!objects?.items?.length?<small>{({DISABLED:"Detector local não configurado.",EMPTY_SAMPLE:"Nenhum objeto na amostra.",BUSY:"Detector ocupado.",UNAVAILABLE:"Detector indisponível."})[objects?.status]||"Sem amostra"}</small>:<>
            <div style={{position:"relative"}}><img style={{width:"100%",display:"block"}} alt={"Amostra do quadro "+objects.seq} src={"data:image/jpeg;base64,"+objects.image}/>
              {objects.items.map(({box:[x,y,r,b]},i)=><span key={i} style={{position:"absolute",left:x*100+"%",top:y*100+"%",width:(r-x)*100+"%",height:(b-y)*100+"%",border:"1px solid #afacff",color:"white",fontSize:10}}><b style={{background:"#433e83"}}>{i+1}</b></span>)}
            </div>
            <small>Hipóteses do quadro {objects.seq}</small>
            {objects.items.map((item,i)=><div key={i} className="row"><b>{i+1}</b>{item.label}<small>{Math.round(item.score*100)}%</small></div>)}
          </>}
        </div>
      </div>
    </div>
  </section>;
}
