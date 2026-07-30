"""Leitura e movimentação segura de mensagens por IMAP."""

from __future__ import annotations

import imaplib
import os
import re
import ssl
from dataclasses import dataclass
from datetime import timezone
from email import policy
from email.header import decode_header, make_header
from email.message import Message
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from typing import Iterable

from dotenv import load_dotenv

import database

load_dotenv()


class EmailBotError(RuntimeError):
    """Erro apresentável ao usuário durante uma operação IMAP."""


@dataclass(frozen=True)
class ImapSettings:
    user: str
    password: str
    server: str
    port: int = 993
    use_ssl: bool = True
    mailbox: str = "INBOX"
    trash_folder: str | None = None
    search_criteria: str = "UNSEEN"

    @classmethod
    def from_env(cls) -> "ImapSettings":
        required = ("EMAIL_USER", "EMAIL_PASS", "IMAP_SERVER")
        missing = [name for name in required if not os.getenv(name)]
        if missing:
            raise EmailBotError(
                "Configuração IMAP incompleta: " + ", ".join(missing)
            )
        return cls(
            user=os.environ["EMAIL_USER"],
            password=os.environ["EMAIL_PASS"],
            server=os.environ["IMAP_SERVER"],
            port=int(os.getenv("IMAP_PORT", "993")),
            use_ssl=os.getenv("IMAP_USE_SSL", "true").lower()
            in {"1", "true", "yes", "sim"},
            mailbox=os.getenv("IMAP_MAILBOX", "INBOX"),
            trash_folder=os.getenv("IMAP_TRASH_FOLDER") or None,
            search_criteria=os.getenv("IMAP_SEARCH_CRITERIA", "UNSEEN"),
        )


def decode_text(value: str | None, fallback: str = "") -> str:
    if not value:
        return fallback
    try:
        return str(make_header(decode_header(value)))
    except (LookupError, UnicodeDecodeError):
        return value


def message_text(message: Message, limit: int = 20_000) -> str:
    chunks: list[str] = []
    parts = message.walk() if message.is_multipart() else (message,)
    for part in parts:
        if part.get_content_type() != "text/plain":
            continue
        disposition = part.get_content_disposition()
        if disposition == "attachment":
            continue
        try:
            content = part.get_content()
        except (LookupError, UnicodeDecodeError):
            continue
        if isinstance(content, str):
            chunks.append(content)
        if sum(map(len, chunks)) >= limit:
            break
    return "\n".join(chunks)[:limit]


def classify(message: Message) -> str:
    subject = decode_text(message.get("Subject")).lower()
    sender = decode_text(message.get("From")).lower()
    list_unsubscribe = message.get("List-Unsubscribe", "")
    text = message_text(message).lower()
    haystack = f"{subject}\n{sender}\n{text}"

    if list_unsubscribe or any(
        word in haystack
        for word in ("unsubscribe", "descadastrar", "newsletter", "mailing list")
    ):
        return "Newsletters"
    if any(
        word in haystack
        for word in ("pedido", "order confirmation", "nota fiscal", "sua compra")
    ):
        return "Confirmações de Pedidos"
    if any(
        word in haystack
        for word in ("spam", "promoção imperdível", "ganhe dinheiro", "prêmio")
    ):
        return "Spam Recorrente"
    return "Outros"


def received_at(message: Message) -> str | None:
    value = message.get("Date")
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError):
        return None


class EmailBot:
    def __init__(self, settings: ImapSettings | None = None):
        self.settings = settings or ImapSettings.from_env()

    def _connect(self) -> imaplib.IMAP4:
        try:
            if self.settings.use_ssl:
                context = ssl.create_default_context()
                client: imaplib.IMAP4 = imaplib.IMAP4_SSL(
                    self.settings.server, self.settings.port, ssl_context=context
                )
            else:
                client = imaplib.IMAP4(
                    self.settings.server, self.settings.port
                )
                client.starttls(ssl_context=ssl.create_default_context())
            status, _ = client.login(
                self.settings.user, self.settings.password
            )
            if status != "OK":
                raise EmailBotError("O servidor IMAP recusou a autenticação.")
            return client
        except (imaplib.IMAP4.error, OSError, ssl.SSLError) as exc:
            raise EmailBotError(f"Não foi possível conectar ao IMAP: {exc}") from exc

    @staticmethod
    def _select(client: imaplib.IMAP4, mailbox: str) -> None:
        status, _ = client.select(mailbox)
        if status != "OK":
            raise EmailBotError(f"Não foi possível abrir a pasta {mailbox!r}.")

    @staticmethod
    def _logout(client: imaplib.IMAP4) -> None:
        try:
            client.close()
        except (imaplib.IMAP4.error, OSError):
            pass
        try:
            client.logout()
        except (imaplib.IMAP4.error, OSError):
            pass

    def scan(self, db_path: str | None = None) -> tuple[int, int]:
        """Busca mensagens sem marcá-las como lidas; retorna (encontradas, novas)."""
        client = self._connect()
        found = inserted = 0
        connection = database.connect(db_path)
        try:
            self._select(client, self.settings.mailbox)
            criteria = self.settings.search_criteria.split()
            status, data = client.uid("search", None, *criteria)
            if status != "OK":
                raise EmailBotError("O servidor recusou a busca de mensagens.")
            uids = data[0].split() if data and data[0] else []
            found = len(uids)

            for uid_bytes in uids:
                status, payload = client.uid(
                    "fetch", uid_bytes, "(BODY.PEEK[] UID)"
                )
                if status != "OK" or not payload:
                    continue
                raw = next(
                    (
                        item[1]
                        for item in payload
                        if isinstance(item, tuple) and isinstance(item[1], bytes)
                    ),
                    None,
                )
                if raw is None:
                    continue
                message = BytesParser(policy=policy.default).parsebytes(raw)
                data_to_save = {
                    "message_id": decode_text(message.get("Message-ID")) or None,
                    "imap_uid": uid_bytes.decode("ascii"),
                    "email_account": self.settings.user,
                    "mailbox": self.settings.mailbox,
                    "sender": decode_text(message.get("From"), "(remetente desconhecido)"),
                    "subject": decode_text(message.get("Subject"), "(sem assunto)"),
                    "received_at": received_at(message),
                    "category": classify(message),
                }
                inserted += int(database.save_email(connection, data_to_save))
            connection.commit()
            return found, inserted
        except imaplib.IMAP4.error as exc:
            connection.rollback()
            raise EmailBotError(f"Falha durante a varredura IMAP: {exc}") from exc
        finally:
            connection.close()
            self._logout(client)

    @staticmethod
    def _mailbox_from_list_line(line: bytes) -> str | None:
        match = re.match(
            rb'\((?P<flags>[^)]*)\)\s+(?:"[^"]*"|NIL)\s+(?P<name>.+)$',
            line,
        )
        if not match or b"\\Trash" not in match.group("flags"):
            return None
        name = match.group("name").strip()
        if name.startswith(b'"') and name.endswith(b'"'):
            name = name[1:-1].replace(b'\\"', b'"')
        return name.decode("utf-8", errors="replace")

    def _trash_folder(self, client: imaplib.IMAP4) -> str:
        if self.settings.trash_folder:
            return self.settings.trash_folder
        status, folders = client.list()
        if status == "OK":
            for line in folders or []:
                folder = self._mailbox_from_list_line(line)
                if folder:
                    return folder
        raise EmailBotError(
            "A pasta Lixeira não foi encontrada. Configure IMAP_TRASH_FOLDER."
        )

    def move_to_trash(
        self,
        uids: Iterable[str],
        mailbox: str,
        email_account: str | None = None,
    ) -> None:
        uid_list = tuple(uids)
        if not uid_list:
            return
        if email_account and email_account != self.settings.user:
            raise EmailBotError(
                "A mensagem pertence a outra conta IMAP configurada."
            )
        if any(not uid.isdigit() for uid in uid_list):
            raise EmailBotError("Foi encontrado um UID IMAP inválido.")

        client = self._connect()
        try:
            self._select(client, mailbox)
            trash = self._trash_folder(client)
            sequence = ",".join(uid_list)
            capabilities = {
                (
                    item.decode("ascii", errors="ignore")
                    if isinstance(item, bytes)
                    else str(item)
                ).upper()
                for item in getattr(client, "capabilities", ())
            }
            if "MOVE" in capabilities:
                status, _ = client.uid("MOVE", sequence, trash)
            else:
                status, _ = client.uid("COPY", sequence, trash)
                if status == "OK":
                    status, _ = client.uid(
                        "STORE", sequence, "+FLAGS.SILENT", r"(\Deleted)"
                    )
                    if status == "OK":
                        status, _ = client.expunge()
            if status != "OK":
                raise EmailBotError("O servidor não confirmou a movimentação.")
        except imaplib.IMAP4.error as exc:
            raise EmailBotError(f"Falha ao mover mensagens: {exc}") from exc
        finally:
            self._logout(client)
