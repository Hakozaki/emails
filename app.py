"""Aplicação web para triagem e confirmação de mensagens."""

from __future__ import annotations

import hmac
import os
import secrets
from collections import defaultdict

from dotenv import load_dotenv
from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

import database
from email_bot import EmailBot, EmailBotError

load_dotenv()


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
        DATABASE_PATH=os.getenv("DATABASE_PATH", "instance/emails.db"),
    )
    if test_config:
        app.config.update(test_config)

    database.init_app(app)

    def csrf_token() -> str:
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_urlsafe(32)
        return session["_csrf_token"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def validate_csrf() -> None:
        if request.method != "POST":
            return
        expected = session.get("_csrf_token", "")
        received = request.form.get("_csrf_token", "")
        if not expected or not hmac.compare_digest(expected, received):
            abort(400, "Token CSRF inválido.")

    @app.get("/")
    def index():
        connection = database.get_db()
        categories = connection.execute(
            """
            SELECT c.id, c.name,
                   COUNT(CASE WHEN e.status = 'pendente' THEN 1 END) AS pending,
                   COUNT(e.id) AS total
            FROM categories c
            LEFT JOIN emails e ON e.category_id = c.id
            GROUP BY c.id, c.name
            ORDER BY c.name
            """
        ).fetchall()
        selected_category = request.args.get("category", type=int)
        status = request.args.get("status", "pendente")
        if status not in {"pendente", "deletado", "todos"}:
            status = "pendente"

        conditions: list[str] = []
        parameters: list[object] = []
        if selected_category:
            conditions.append("e.category_id = ?")
            parameters.append(selected_category)
        if status != "todos":
            conditions.append("e.status = ?")
            parameters.append(status)
        where = "WHERE " + " AND ".join(conditions) if conditions else ""
        emails = connection.execute(
            f"""
            SELECT e.*, c.name AS category_name
            FROM emails e
            JOIN categories c ON c.id = e.category_id
            {where}
            ORDER BY COALESCE(e.received_at, e.scanned_at) DESC
            """,
            parameters,
        ).fetchall()
        totals = connection.execute(
            """
            SELECT COUNT(*) AS total,
                   COUNT(CASE WHEN status = 'pendente' THEN 1 END) AS pending,
                   COUNT(CASE WHEN status = 'deletado' THEN 1 END) AS deleted
            FROM emails
            """
        ).fetchone()
        return render_template(
            "index.html",
            categories=categories,
            emails=emails,
            totals=totals,
            selected_category=selected_category,
            selected_status=status,
        )

    @app.post("/scan")
    def scan():
        try:
            found, inserted = EmailBot().scan(app.config["DATABASE_PATH"])
            flash(
                f"Varredura concluída: {found} encontrada(s), "
                f"{inserted} nova(s).",
                "success",
            )
        except (EmailBotError, ValueError) as exc:
            flash(str(exc), "error")
        return redirect(url_for("index"))

    @app.post("/delete")
    def delete():
        raw_ids = request.form.getlist("email_ids")
        try:
            email_ids = tuple({int(value) for value in raw_ids})
        except ValueError:
            abort(400, "Identificador de e-mail inválido.")
        if not email_ids:
            flash("Selecione ao menos um e-mail.", "warning")
            return redirect(url_for("index"))

        connection = database.get_db()
        placeholders = ",".join("?" for _ in email_ids)
        rows = connection.execute(
            f"""
            SELECT id, imap_uid, mailbox, email_account
            FROM emails
            WHERE id IN ({placeholders}) AND status = 'pendente'
            """,
            email_ids,
        ).fetchall()
        if not rows:
            flash("Nenhum e-mail pendente foi selecionado.", "warning")
            return redirect(url_for("index"))

        by_mailbox: dict[tuple[str, str], list] = defaultdict(list)
        for row in rows:
            key = (row["email_account"], row["mailbox"])
            by_mailbox[key].append(row)

        moved_ids: list[int] = []
        try:
            bot = EmailBot()
            for (email_account, mailbox), mailbox_rows in by_mailbox.items():
                bot.move_to_trash(
                    tuple(row["imap_uid"] for row in mailbox_rows),
                    mailbox,
                    email_account,
                )
                moved_ids.extend(row["id"] for row in mailbox_rows)
            database.mark_deleted(connection, moved_ids)
            connection.commit()
            flash(
                f"{len(moved_ids)} e-mail(s) movido(s) para a Lixeira.",
                "success",
            )
        except (EmailBotError, ValueError) as exc:
            connection.rollback()
            flash(str(exc), "error")
        return redirect(url_for("index"))

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=os.getenv("FLASK_ENV") == "development")
