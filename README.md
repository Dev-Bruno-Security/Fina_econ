# FinControl

Sistema de controle financeiro doméstico multi-usuário com Flask, SQLite e Chart.js.

## Requisitos

- Python 3.10+
- Pip

## Instalação

1. Criar ambiente virtual:

	python3 -m venv .venv

2. Ativar ambiente:

	source .venv/bin/activate

3. Instalar dependências:

	pip install -r requirements.txt

## Execução

python app.py

Aplicação disponível em:

http://127.0.0.1:5000

## Arquitetura

- Backend: Flask
- Autenticação: Flask-Login + Flask-Bcrypt
- Banco de autenticação: instance/auth.sqlite3
- Banco financeiro por usuário: instance/user_dbs/usuario_<id>.sqlite3
- Frontend: HTML5 + CSS3 + JavaScript + Chart.js

## Tabelas em cada banco de usuário

1. categorias
2. transacoes

Com índices:

- idx_transacoes_data
- idx_transacoes_tipo

## Funcionalidades

- Cadastro e login de usuários
- Isolamento de dados por usuário com SQLite dedicado
- Dashboard com totais e gráficos
- CRUD de categorias
- CRUD de transações
- Arquivamento lógico de transações