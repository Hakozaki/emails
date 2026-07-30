import tempfile
import unittest
from pathlib import Path

import database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tempdir.name) / "emails.db")
        database.init_db(self.db_path)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_save_email_is_idempotent_by_account_mailbox_and_uid(self):
        connection = database.connect(self.db_path)
        payload = {
            "message_id": "<one@example.com>",
            "imap_uid": "42",
            "email_account": "me@example.com",
            "mailbox": "INBOX",
            "sender": "Loja <shop@example.com>",
            "subject": "Pedido confirmado",
            "received_at": "2026-07-30T10:00:00+00:00",
            "category": "Confirmações de Pedidos",
        }

        self.assertTrue(database.save_email(connection, payload))
        self.assertFalse(database.save_email(connection, payload))
        connection.commit()

        count = connection.execute("SELECT COUNT(*) FROM emails").fetchone()[0]
        self.assertEqual(count, 1)
        connection.close()

    def test_mark_deleted_only_changes_pending_records(self):
        connection = database.connect(self.db_path)
        database.save_email(
            connection,
            {
                "imap_uid": "7",
                "email_account": "me@example.com",
                "mailbox": "INBOX",
                "category": "Outros",
            },
        )
        email_id = connection.execute("SELECT id FROM emails").fetchone()["id"]

        database.mark_deleted(connection, [email_id])
        connection.commit()

        row = connection.execute(
            "SELECT status, deleted_at FROM emails WHERE id = ?", (email_id,)
        ).fetchone()
        self.assertEqual(row["status"], "deletado")
        self.assertIsNotNone(row["deleted_at"])
        connection.close()


if __name__ == "__main__":
    unittest.main()
