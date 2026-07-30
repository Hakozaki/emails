# Triagem de e-mails

MVP em Flask que lê mensagens por IMAP, classifica-as em um banco SQLite e
permite movê-las para a Lixeira somente após confirmação na interface.

## Segurança e comportamento

- A varredura usa `BODY.PEEK[]`, portanto não marca as mensagens como lidas.
- Nenhuma mensagem é movida durante a varredura.
- A ação “Confirmar deleção” move as mensagens selecionadas para a pasta
  identificada pela flag IMAP `\Trash`.
- Caso o provedor não anuncie essa pasta, defina `IMAP_TRASH_FOLDER` no `.env`
  (por exemplo, `[Gmail]/Trash` ou `Lixeira`).
- Para contas com autenticação em dois fatores, normalmente é necessário usar
  uma senha de aplicativo. Não versionar o arquivo `.env`.

## Execução local

Requer Python 3.11 ou superior.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edite o `.env` com as credenciais e configurações do seu provedor. Gere uma
chave para `SECRET_KEY`, por exemplo:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Inicie a aplicação:

```bash
flask --app app run --debug
```

Acesse `http://localhost:5000`.

## Docker Compose

Depois de criar e preencher o `.env`:

```bash
docker compose up --build
```

O banco fica no volume nomeado `email-data`, persistindo entre recriações do
container.

## Variáveis

| Variável | Uso | Padrão |
| --- | --- | --- |
| `EMAIL_USER` | Usuário/conta IMAP | obrigatório |
| `EMAIL_PASS` | Senha ou senha de aplicativo | obrigatório |
| `IMAP_SERVER` | Host IMAP | obrigatório |
| `IMAP_PORT` | Porta do servidor | `993` |
| `IMAP_USE_SSL` | TLS desde o início da conexão | `true` |
| `IMAP_MAILBOX` | Pasta varrida | `INBOX` |
| `IMAP_TRASH_FOLDER` | Pasta de destino; autodetectada se vazia | vazio |
| `IMAP_SEARCH_CRITERIA` | Critério passado ao `UID SEARCH` | `UNSEEN` |
| `SECRET_KEY` | Assinatura da sessão e proteção CSRF | gerada a cada processo |
| `DATABASE_PATH` | Caminho do SQLite | `instance/emails.db` |

Em produção, `SECRET_KEY` deve ser fixa, longa e aleatória.

## Testes

Os testes não acessam uma conta real:

```bash
python3 -m unittest discover -s tests -v
```
