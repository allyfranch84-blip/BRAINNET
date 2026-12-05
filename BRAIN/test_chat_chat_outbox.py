"""Outbox and authenticated observe payload contract, no network."""
import json
import unittest
from chat_chat_outbox import ChatChatOutbox, attach_to_observe


class ChatChatTests(unittest.TestCase):
    def test_explicit_message_only(self):
        box = ChatChatOutbox(True)
        task = {"status":"NO_TASK"}
        self.assertEqual(attach_to_observe(task,box,4096),task)
        self.assertTrue(box.send("Olá, BRAINNET!\nTeste")["ok"])
        self.assertFalse(box.send("segundo")["ok"])
        result=attach_to_observe(task,box,4096)
        self.assertEqual(result["chat_chat"]["text"],"Olá, BRAINNET!\nTeste")
        self.assertEqual(box.status()["status"],"READ_BY_LOCAL_BRIDGE")
        self.assertEqual(result,attach_to_observe(task,box,4096))
        box.clear()
        self.assertEqual(attach_to_observe(task,box,4096),task)

    def test_disabled_and_expiration(self):
        self.assertFalse(ChatChatOutbox(False).send("teste")["ok"])
        now=[0]
        box=ChatChatOutbox(True,lambda:now[0])
        box.send("teste")
        now[0]=600
        self.assertIsNone(box.read_for_supervisor())
        self.assertEqual(box.status()["status"],"EMPTY")

    def test_reply_bound_to_published_message_and_idempotent(self):
        box=ChatChatOutbox(True)
        mid=box.send("olá")["message_id"]
        self.assertFalse(box.receive_reply(mid,"resposta")["ok"])
        self.assertFalse(box.mark_published("x")["ok"])
        self.assertTrue(box.mark_published(mid)["ok"])
        self.assertFalse(box.receive_reply("x","resposta")["ok"])
        self.assertFalse(box.receive_reply(mid,"a"*281)["ok"])
        self.assertTrue(box.receive_reply(mid,"resposta")["ok"])
        self.assertTrue(box.receive_reply(mid,"resposta")["ok"])
        self.assertFalse(box.receive_reply(mid,"diferente")["ok"])
        self.assertEqual(box.status()["reply"],"resposta")
        self.assertEqual(box.status()["status"],"REPLIED")
        box.clear()
        self.assertFalse(box.receive_reply(mid,"resposta")["ok"])

    def test_invalid_text_and_bound(self):
        box=ChatChatOutbox(True)
        for text in (None,""," ", "a"*281, "\x00", "\ud800"):
            self.assertFalse(box.send(text)["ok"])
        self.assertTrue(box.send("🚀"*280)["ok"])
        result=attach_to_observe({"status":"RUNNING","task_id":"a"*32,"large":"z"*4000},box,4096)
        self.assertTrue(result["task_details_omitted"])
        self.assertLessEqual(len(json.dumps(result).encode()),4096)


if __name__=="__main__":
    unittest.main()
