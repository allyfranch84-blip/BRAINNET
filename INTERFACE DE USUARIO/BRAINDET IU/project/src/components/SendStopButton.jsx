import React from "react";
import { motion } from "framer-motion";

// Keep the submit node permanently separate: a repeated click or implicit
// form submission must never transform into a cancellation.
export default function SendStopButton({ processing, canStop, stopping, onStop, children, style, ...props }) {
  return <>
    {canStop && <motion.button {...props} key="stop" type="button"
      aria-label="Parar execução" title="Parar execução" disabled={stopping}
      onClick={onStop}
      style={{...style,color:"#f87171",background:"rgba(239,68,68,0.12)",boxShadow:"0 0 16px rgba(239,68,68,0.20)"}}>
      <span aria-hidden="true" className="h-3.5 w-3.5 rounded-sm bg-current" />
    </motion.button>}
    <motion.button {...props} key="send" type="submit" aria-label="Enviar"
      disabled={processing||stopping}
      title={processing?"Aguarde a conclusão para enviar":"Enviar"}
      style={style}>{children}</motion.button>
  </>;
}
