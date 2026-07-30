import unittest
from email import policy
from email.parser import BytesParser

from email_bot import EmailBot, EmailBotError, ImapSettings, classify, decode_text


def parse(raw: bytes):
    return BytesParser(policy=policy.default).parsebytes(raw)


class ClassificationTests(unittest.TestCase):
    def test_list_unsubscribe_is_newsletter(self):
        message = parse(
            b"Subject: Atualizacoes da semana\r\n"
            b"From: news@example.com\r\n"
            b"List-Unsubscribe: <mailto:leave@example.com>\r\n\r\n"
            b"Conteudo"
        )
        self.assertEqual(classify(message), "Newsletters")

    def test_order_keyword_is_purchase_confirmation(self):
        message = parse(
            "Subject: Seu pedido foi confirmado\r\n"
            "From: loja@example.com\r\n\r\nObrigado pela compra".encode()
        )
        self.assertEqual(classify(message), "Confirmações de Pedidos")

    def test_encoded_header_is_decoded(self):
        self.assertEqual(decode_text("=?utf-8?q?Ol=C3=A1?="), "Olá")

    def test_trash_folder_is_parsed_from_special_use_flag(self):
        line = b'(\\HasNoChildren \\Trash) "/" "[Gmail]/Lixeira"'
        self.assertEqual(
            EmailBot._mailbox_from_list_line(line), "[Gmail]/Lixeira"
        )

    def test_delete_rejects_uid_from_another_account_before_connecting(self):
        bot = EmailBot(
            ImapSettings(
                user="configured@example.com",
                password="secret",
                server="imap.example.com",
            )
        )
        with self.assertRaisesRegex(EmailBotError, "outra conta"):
            bot.move_to_trash(["12"], "INBOX", "other@example.com")


if __name__ == "__main__":
    unittest.main()
