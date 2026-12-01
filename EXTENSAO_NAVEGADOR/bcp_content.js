// bcp_content.js
let lastMessageCount = 0;
let isActing = false;

function getChatMessages() {
    // Seletores específicos para as mensagens do chat (evita ler a caixa de input)
    const messageElements = document.querySelectorAll('.ds-markdown, .markdown, [data-message-author-role="assistant"], [data-message-author-role="user"]');
    let text = "";
    messageElements.forEach(el => {
        text += el.innerText + "\n";
    });
    return text.trim();
}

function sendObservation() {
    const envelope = {
        protocol_version: "1.0",
        type: "OBSERVATION",
        origin_node: "browser_extension_1",
        destination_node: "brainnet_kernel",
        mission_id: "current_mission",
        payload: {
            environment: "web",
            facts: {
                url: window.location.href,
                page_text_tail: getChatMessages() // Envia apenas o histórico do chat
            },
            events: ["chat_updated"]
        }
    };
    chrome.runtime.sendMessage({ type: "SEND_TO_BRAINNET", envelope: envelope });
}

// O Observador (Só dispara se uma NOVA mensagem for renderizada na tela)
setInterval(() => {
    if (isActing) return;

    const messages = document.querySelectorAll('.ds-markdown, .markdown');
    if (messages.length > lastMessageCount) {
        console.log(`📤 [Content] Nova mensagem detectada no chat (${messages.length}). Enviando para Brainnet...`);
        lastMessageCount = messages.length;
        sendObservation();
    }
}, 2000);

// Recebe a ordem da Brainnet
chrome.runtime.onMessage.addListener((envelope, sender, sendResponse) => {
    if (envelope.type === "ACTION_REQUEST" && envelope.payload.action_type === "type_and_send") {
        isActing = true;
        const textBox = document.querySelector('textarea, [contenteditable="true"]');
        if (textBox) {
            if (textBox.tagName === 'TEXTAREA') {
                textBox.value = envelope.payload.parameters.text;
                textBox.dispatchEvent(new Event('input', { bubbles: true }));
            } else {
                textBox.innerText = envelope.payload.parameters.text;
                textBox.dispatchEvent(new Event('input', { bubbles: true }));
            }

            setTimeout(() => {
                const btn = Array.from(document.querySelectorAll('button')).find(b =>
                    (b.getAttribute('aria-label') || '').toLowerCase().includes('send')
                );
                if (btn) btn.click();
                else textBox.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: false }));

                setTimeout(() => { isActing = false; lastMessageCount++; }, 3000);
            }, 500);
        }
    }
});