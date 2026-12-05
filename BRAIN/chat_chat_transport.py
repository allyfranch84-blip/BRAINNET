"""Bounded automatic delivery of one explicitly shared text message.

The controller owns the GitHub credential. The Kernel never receives it.
No message body is treated as code, a goal, or a remote tool request.
"""
import json
import re

from chat_chat_outbox import valid_text

PREFIX = "<!-- brainnet-chat-message:"
MAX_COMMENTS = 1000


def list_bounded_comments(api, path):
    comments = []
    for page in range(1, MAX_COMMENTS // 100 + 1):
        rows = api(path + "?per_page=100&page=" + str(page))
        if not isinstance(rows, list) or len(rows) > 100:
            raise RuntimeError("Resposta de comentários inválida")
        comments.extend(rows)
        if len(rows) < 100:
            if len({c["id"] for c in comments}) != len(comments):
                raise RuntimeError("Paginação inconsistente")
            return comments
    raise RuntimeError("Canal cheio; rotacione a issue")


def local_result(call, name, arguments):
    reply = call("tools/call", {"name":name,"arguments":arguments})
    if reply.get("isError"):
        return {}
    result = json.loads(reply["content"][0]["text"])
    return result if isinstance(result,dict) else {}


def publish_pending(api, path, comments, account_id, session, call):
    state = local_result(call, "chat_chat_poll", {})
    message = state.get("message")
    if not state.get("ok") or state.get("published") or not isinstance(message,dict):
        return False
    message_id = message.get("message_id")
    if (type(message_id) is not str or not re.fullmatch("[a-f0-9]{32}",message_id)
            or message.get("kind") != "user_explicit_message" or not valid_text(message.get("text"))):
        return False
    # Reconcile publication by immutable message ID before retrying a POST.
    marker = PREFIX + message_id + " -->"
    payload = {"kind":"brainnet_chat_message","session":session,
               "message_id":message_id,"text":message["text"]}
    body = marker + "\n\n" + json.dumps(payload,ensure_ascii=False)
    for row in comments:
        if row.get("user",{}).get("id") != account_id:
            continue
        old = row.get("body") or ""
        if old.startswith(marker):
            if old != body:
                raise RuntimeError("Identidade de mensagem inconsistente")
            break
    else:
        # Recheck immediately before sending; a local clear/expiry cancels
        # unpublished messages, except a network operation already in flight.
        latest = local_result(call,"chat_chat_poll",{})
        if not latest.get("ok") or latest.get("message") != message or latest.get("published"):
            return False
        if len(comments) >= MAX_COMMENTS - 1:
            raise RuntimeError("Canal sem espaço para novas mensagens")
        result = api(path, {"body":body})
        if result.get("body") != body or result.get("user",{}).get("id") != account_id:
            raise RuntimeError("Publicação não confirmada")
    # A lost acknowledgement can be retried by looking up the same marker.
    ack = local_result(call,"chat_chat_published",{"message_id":message_id})
    return ack.get("ok") is True
