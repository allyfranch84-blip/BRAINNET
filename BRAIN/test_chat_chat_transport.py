"""Contract tests with an in-memory GitHub API and local bridge."""
import json
import unittest
from chat_chat_outbox import ChatChatOutbox
from chat_chat_transport import publish_pending, list_bounded_comments


class ChatTransportTests(unittest.TestCase):
    def test_publication_reconciles_lost_ack_without_duplicate(self):
        box = ChatChatOutbox(True)
        box.send("Olá")
        rows = []
        ack_available = [False]

        def api(path, payload):
            row = {"id":len(rows)+1,"user":{"id":1},"body":payload["body"]}
            rows.append(row)
            return row

        def call(method, params):
            if params["name"] == "chat_chat_poll":
                result = box.status()
            elif not ack_available[0]:
                return {"isError":True}
            else:
                result = box.mark_published(params["arguments"]["message_id"])
            return {"content":[{"text":json.dumps(result)}]}

        self.assertFalse(publish_pending(api,"/comments",rows[:],1,"session",call))
        self.assertEqual(len(rows),1)
        ack_available[0]=True
        self.assertTrue(publish_pending(api,"/comments",rows[:],1,"session",call))
        self.assertFalse(publish_pending(api,"/comments",rows[:],1,"session",call))
        self.assertEqual(len(rows),1)

    def test_pagination_and_capacity(self):
        rows = [{"id":i} for i in range(121)]
        def api(path):
            page=int(path.rsplit("=",1)[1])
            return rows[(page-1)*100:page*100]
        self.assertEqual(list_bounded_comments(api,"/comments"),rows)
        rows.extend({"id":i} for i in range(121,1000))
        with self.assertRaises(RuntimeError):
            list_bounded_comments(api,"/comments")


if __name__=="__main__":
    unittest.main()
