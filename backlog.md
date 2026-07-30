Aqui está um prompt estruturado e altamente detalhado para você alimentar uma IA (ou guiar o seu próprio desenvolvimento). Ele foi desenhado especificamente para arquitetar a aplicação com a pilha tecnológica e as boas práticas que você definiu.

Como você solicitou nas suas preferências que saídas em `.MD` (Markdown) fossem enviadas em formato de código para facilitar a cópia, o prompt completo está no bloco abaixo:

```markdown
# Contexto do Projeto
Preciso de ajuda para criar um robô/aplicação web em Python que se conecte à minha caixa de entrada (via IMAP ou API), faça a varredura, classifique os e-mails por categorias em um banco de dados local e me permita visualizar e confirmar a deleção desses e-mails através de uma interface web básica.

## Pilha Tecnológica Obrigatória
- **Backend:** Python com Flask
- **Banco de Dados:** SQLite (local)
- **Containerização:** Docker e Docker Compose
- **Isolamento:** `.venv` para desenvolvimento local
- **Configurações:** Variáveis de ambiente gerenciadas via arquivo `.env`

---

## Requisitos Detalhados da Aplicação

### 1. Estrutura de Arquivos Recomendada
Gere a estrutura inicial do projeto seguindo este padrão:
```text
meu-bot-email/
├── .env
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── app.py
├── database.py
├── email_bot.py
└── templates/
    └── index.html

```

### 2. Configurações e Ambiente (.env e Docker)

* **`.env`:** Deve conter as variáveis para `EMAIL_USER`, `EMAIL_PASS`, `IMAP_SERVER`, `IMAP_PORT`, `FLASK_ENV` e `SECRET_KEY`.
* **`Dockerfile`:** Configurar uma imagem base do Python (`python:3.11-slim` ou similar), expor a porta do Flask, instalar as dependências do `requirements.txt` e garantir o mapeamento correto do volume para que o banco SQLite não seja perdido ao reiniciar o container.
* **`docker-compose.yml`:** Mapear as portas, passar as variáveis do `.env` e configurar o volume para o banco de dados.

### 3. Banco de Dados (SQLite)

Criar uma estrutura simples utilizando SQLite ou SQLAlchemy contendo duas tabelas principais:

* **`emails`:** Armazenar `id`, `message_id`, `sender`, `subject`, `received_at`, `category_id`, `status` (ex: 'pendente', 'deletado').
* **`categories`:** Armazenar `id` e `name` (ex: 'Newsletters', 'Spam Recorrente', 'Confirmações de Pedidos'). A classificação inicial pode ser baseada em regras simples de palavras-chave no assunto ou remetente.

### 4. O Bot de Varredura (`email_bot.py`)

* Um módulo script contendo a lógica de conexão IMAP (usando `imaplib` ou similar).
* Deve ler os e-mails não lidos ou recentes, categorizá-los com base em filtros pré-definidos (ex: e-mails com "unsubscribe" vão para 'Newsletters') e salvá-los no SQLite com o status 'pendente'.
* **Nota Importante:** O bot *não deve deletar nada diretamente no servidor de e-mail nesta etapa*. Ele apenas registra no banco local.

### 5. Interface Web (Flask + HTML)

* **Rota Principal (`/`):** Exibir um painel contendo o total de e-mails capturados, separados e contabilizados por suas respectivas categorias (ex: Newsletters: 45, Compras: 12).
* **Visualização de E-mails:** Listar os e-mails da categoria selecionada em formato de tabela ou cards simples, exibindo Remetente, Assunto e Data.
* **Ação de Confirmação:** Cada e-mail (ou grupo de e-mails selecionados por checkbox) deve ter um botão "Confirmar Deleção". Ao clicar, o Flask deve disparar o comando IMAP para mover permanentemente o e-mail real da caixa de entrada para a Lixeira/Trash e atualizar o status no SQLite para 'deletado'.

---

## O que você deve entregar agora:

1. O código do `Dockerfile` e do `docker-compose.yml`.
2. O código de inicialização do banco de dados em `database.py`.
3. A estrutura principal do `app.py` (Flask) contendo as rotas de listagem e de deleção.
4. O script básico de conexão e leitura IMAP em `email_bot.py`.

```

---

### Próximos Passos
Basta copiar o conteúdo do bloco de código acima e utilizá-lo para gerar a estrutura inicial da sua aplicação. Se precisar que eu mesmo comece a desenvolver partes desse prompt por aqui, é só me dizer por qual arquivo quer começar (ex: a configuração do Docker ou a lógica de conexão com o banco e IMAP)!

```