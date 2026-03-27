import os
import sqlite3
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from flask import Flask, flash, g, jsonify, redirect, render_template, request, url_for
from flask_bcrypt import Bcrypt
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_required,
    login_user,
    logout_user,
)

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
USER_DBS_DIR = INSTANCE_DIR / "user_dbs"
AUTH_DB_PATH = INSTANCE_DIR / "auth.sqlite3"

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "fincontrol-dev-secret")

bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Faça login para continuar."
login_manager.login_message_category = "warning"


class User(UserMixin):
    def __init__(self, user_id: int, nome: str, email: str):
        self.id = str(user_id)
        self.nome = nome
        self.email = email


def get_connection(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_auth_db() -> None:
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    USER_DBS_DIR.mkdir(parents=True, exist_ok=True)

    conn = get_connection(AUTH_DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            senha_hash TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    conn.close()


def init_user_db(db_path: Path) -> None:
    conn = get_connection(db_path)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS categorias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            tipo TEXT CHECK(tipo IN ('RECEITA', 'DESPESA')) NOT NULL,
            cor TEXT DEFAULT '#808080',
            ordem INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS transacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            categoria_id INTEGER,
            descricao TEXT NOT NULL,
            valor DECIMAL(10,2) NOT NULL,
            tipo TEXT CHECK(tipo IN ('RECEITA', 'DESPESA')) NOT NULL,
            data DATE NOT NULL,
            is_fixa BOOLEAN DEFAULT 0,
            ativo BOOLEAN DEFAULT 1,
            observacao TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (categoria_id) REFERENCES categorias(id)
        );

        CREATE INDEX IF NOT EXISTS idx_transacoes_data ON transacoes(data);
        CREATE INDEX IF NOT EXISTS idx_transacoes_tipo ON transacoes(tipo);
        """
    )

    count = conn.execute("SELECT COUNT(*) AS total FROM categorias").fetchone()["total"]
    if count == 0:
        categorias_padrao = [
            ("Salário", "RECEITA", "#2E8B57", 1),
            ("Freelance", "RECEITA", "#3CB371", 2),
            ("Investimentos", "RECEITA", "#20B2AA", 3),
            ("Moradia", "DESPESA", "#B22222", 1),
            ("Alimentação", "DESPESA", "#CD5C5C", 2),
            ("Transporte", "DESPESA", "#8B0000", 3),
            ("Saúde", "DESPESA", "#DC143C", 4),
            ("Lazer", "DESPESA", "#A52A2A", 5),
        ]
        conn.executemany(
            "INSERT INTO categorias (nome, tipo, cor, ordem) VALUES (?, ?, ?, ?)",
            categorias_padrao,
        )

    conn.commit()
    conn.close()


def get_auth_db() -> sqlite3.Connection:
    if "auth_db" not in g:
        g.auth_db = get_connection(AUTH_DB_PATH)
    return g.auth_db


def get_user_db_path(user_id: int) -> Path:
    return USER_DBS_DIR / f"usuario_{user_id}.sqlite3"


def get_user_db() -> sqlite3.Connection:
    if not current_user.is_authenticated:
        raise RuntimeError("Usuário não autenticado")

    if "user_db" not in g:
        db_path = get_user_db_path(int(current_user.id))
        init_user_db(db_path)
        g.user_db = get_connection(db_path)
    return g.user_db


@app.teardown_appcontext
def close_db(error=None):
    _ = error
    auth_db = g.pop("auth_db", None)
    if auth_db is not None:
        auth_db.close()

    user_db = g.pop("user_db", None)
    if user_db is not None:
        user_db.close()


@login_manager.user_loader
def load_user(user_id: str):
    conn = get_connection(AUTH_DB_PATH)
    row = conn.execute(
        "SELECT id, nome, email FROM usuarios WHERE id = ?", (user_id,)
    ).fetchone()
    conn.close()

    if row is None:
        return None
    return User(row["id"], row["nome"], row["email"])


def parse_decimal(value_raw: str) -> Decimal:
    normalized = value_raw.replace(".", "").replace(",", ".").strip()
    return Decimal(normalized)


def month_bounds(month_text: str | None):
    if month_text:
        month_date = datetime.strptime(month_text, "%Y-%m")
    else:
        today = date.today()
        month_date = datetime(today.year, today.month, 1)
    return month_date.strftime("%Y-%m")


@app.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/registro", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        confirmar = request.form.get("confirmar_senha", "")

        if not nome or not email or not senha:
            flash("Preencha todos os campos obrigatórios.", "danger")
            return render_template("register.html")

        if senha != confirmar:
            flash("As senhas não coincidem.", "danger")
            return render_template("register.html")

        conn = get_auth_db()
        exists = conn.execute("SELECT id FROM usuarios WHERE email = ?", (email,)).fetchone()
        if exists:
            flash("Este e-mail já está em uso.", "warning")
            return render_template("register.html")

        senha_hash = bcrypt.generate_password_hash(senha).decode("utf-8")
        cursor = conn.execute(
            "INSERT INTO usuarios (nome, email, senha_hash) VALUES (?, ?, ?)",
            (nome, email, senha_hash),
        )
        conn.commit()

        user_id = cursor.lastrowid
        init_user_db(get_user_db_path(user_id))

        user = User(user_id, nome, email)
        login_user(user)
        flash("Conta criada com sucesso.", "success")
        return redirect(url_for("dashboard"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")

        conn = get_auth_db()
        row = conn.execute(
            "SELECT id, nome, email, senha_hash FROM usuarios WHERE email = ?", (email,)
        ).fetchone()

        if row and bcrypt.check_password_hash(row["senha_hash"], senha):
            user = User(row["id"], row["nome"], row["email"])
            login_user(user, remember=True)
            return redirect(url_for("dashboard"))

        flash("Credenciais inválidas.", "danger")

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Sessão encerrada.", "info")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    mes = month_bounds(request.args.get("mes"))
    db = get_user_db()

    totals = db.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN tipo = 'RECEITA' THEN valor END), 0) AS receitas,
            COALESCE(SUM(CASE WHEN tipo = 'DESPESA' THEN valor END), 0) AS despesas
        FROM transacoes
        WHERE ativo = 1 AND strftime('%Y-%m', data) = ?
        """,
        (mes,),
    ).fetchone()

    recentes = db.execute(
        """
        SELECT t.id, t.descricao, t.valor, t.tipo, t.data, c.nome AS categoria_nome, c.cor
        FROM transacoes t
        LEFT JOIN categorias c ON c.id = t.categoria_id
        WHERE t.ativo = 1
        ORDER BY t.data DESC, t.id DESC
        LIMIT 8
        """
    ).fetchall()

    por_categoria = db.execute(
        """
        SELECT c.nome, c.cor, SUM(t.valor) AS total
        FROM transacoes t
        JOIN categorias c ON c.id = t.categoria_id
        WHERE t.ativo = 1
          AND t.tipo = 'DESPESA'
          AND strftime('%Y-%m', t.data) = ?
        GROUP BY c.id, c.nome, c.cor
        ORDER BY total DESC
        """,
        (mes,),
    ).fetchall()

    receitas = Decimal(str(totals["receitas"]))
    despesas = Decimal(str(totals["despesas"]))
    saldo = receitas - despesas

    return render_template(
        "dashboard.html",
        mes=mes,
        receitas=receitas,
        despesas=despesas,
        saldo=saldo,
        recentes=recentes,
        por_categoria=por_categoria,
    )


@app.route("/api/dashboard/serie-mensal")
@login_required
def dashboard_series():
    db = get_user_db()

    rows = db.execute(
        """
        SELECT
            strftime('%Y-%m', data) AS mes,
            COALESCE(SUM(CASE WHEN tipo = 'RECEITA' THEN valor END), 0) AS receitas,
            COALESCE(SUM(CASE WHEN tipo = 'DESPESA' THEN valor END), 0) AS despesas
        FROM transacoes
        WHERE ativo = 1
        GROUP BY strftime('%Y-%m', data)
        ORDER BY mes DESC
        LIMIT 12
        """
    ).fetchall()

    series = list(reversed(rows))
    return jsonify(
        {
            "labels": [row["mes"] for row in series],
            "receitas": [float(row["receitas"]) for row in series],
            "despesas": [float(row["despesas"]) for row in series],
        }
    )


@app.route("/categorias", methods=["GET", "POST"])
@login_required
def categorias():
    db = get_user_db()

    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        tipo = request.form.get("tipo", "").strip().upper()
        cor = request.form.get("cor", "#808080").strip()
        ordem = request.form.get("ordem", "0").strip()

        if not nome or tipo not in {"RECEITA", "DESPESA"}:
            flash("Dados da categoria inválidos.", "danger")
            return redirect(url_for("categorias"))

        db.execute(
            "INSERT INTO categorias (nome, tipo, cor, ordem) VALUES (?, ?, ?, ?)",
            (nome, tipo, cor, int(ordem or 0)),
        )
        db.commit()
        flash("Categoria criada.", "success")
        return redirect(url_for("categorias"))

    lista = db.execute(
        "SELECT id, nome, tipo, cor, ordem FROM categorias ORDER BY tipo, ordem, nome"
    ).fetchall()

    return render_template("categorias.html", categorias=lista)


@app.route("/categorias/<int:categoria_id>/editar", methods=["POST"])
@login_required
def editar_categoria(categoria_id: int):
    db = get_user_db()
    nome = request.form.get("nome", "").strip()
    tipo = request.form.get("tipo", "").strip().upper()
    cor = request.form.get("cor", "#808080").strip()
    ordem = int(request.form.get("ordem", "0") or 0)

    if not nome or tipo not in {"RECEITA", "DESPESA"}:
        flash("Dados inválidos para atualização.", "danger")
        return redirect(url_for("categorias"))

    db.execute(
        "UPDATE categorias SET nome = ?, tipo = ?, cor = ?, ordem = ? WHERE id = ?",
        (nome, tipo, cor, ordem, categoria_id),
    )
    db.commit()
    flash("Categoria atualizada.", "success")
    return redirect(url_for("categorias"))


@app.route("/categorias/<int:categoria_id>/excluir", methods=["POST"])
@login_required
def excluir_categoria(categoria_id: int):
    db = get_user_db()

    usage = db.execute(
        "SELECT COUNT(*) AS total FROM transacoes WHERE categoria_id = ?", (categoria_id,)
    ).fetchone()["total"]

    if usage > 0:
        flash("Categoria não pode ser excluída, existem transações vinculadas.", "warning")
        return redirect(url_for("categorias"))

    db.execute("DELETE FROM categorias WHERE id = ?", (categoria_id,))
    db.commit()
    flash("Categoria excluída.", "info")
    return redirect(url_for("categorias"))


@app.route("/transacoes", methods=["GET", "POST"])
@login_required
def transacoes():
    db = get_user_db()

    if request.method == "POST":
        descricao = request.form.get("descricao", "").strip()
        valor_raw = request.form.get("valor", "0")
        tipo = request.form.get("tipo", "").strip().upper()
        data_ref = request.form.get("data", "")
        categoria_id = request.form.get("categoria_id")
        is_fixa = 1 if request.form.get("is_fixa") == "on" else 0
        observacao = request.form.get("observacao", "").strip() or None

        try:
            valor = parse_decimal(valor_raw)
        except (InvalidOperation, AttributeError):
            flash("Valor inválido.", "danger")
            return redirect(url_for("transacoes"))

        if not descricao or tipo not in {"RECEITA", "DESPESA"} or not data_ref:
            flash("Preencha os campos obrigatórios da transação.", "danger")
            return redirect(url_for("transacoes"))

        db.execute(
            """
            INSERT INTO transacoes
            (categoria_id, descricao, valor, tipo, data, is_fixa, ativo, observacao)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                int(categoria_id) if categoria_id else None,
                descricao,
                float(valor),
                tipo,
                data_ref,
                is_fixa,
                observacao,
            ),
        )
        db.commit()
        flash("Transação registrada.", "success")
        return redirect(url_for("transacoes"))

    mes = month_bounds(request.args.get("mes"))
    tipo_filter = request.args.get("tipo", "")

    query = (
        """
        SELECT t.id, t.descricao, t.valor, t.tipo, t.data, t.is_fixa, t.observacao,
               c.nome AS categoria_nome, c.cor, c.id AS categoria_id
        FROM transacoes t
        LEFT JOIN categorias c ON c.id = t.categoria_id
        WHERE t.ativo = 1
          AND strftime('%Y-%m', t.data) = ?
        """
    )
    params = [mes]

    if tipo_filter in {"RECEITA", "DESPESA"}:
        query += " AND t.tipo = ?"
        params.append(tipo_filter)

    query += " ORDER BY t.data DESC, t.id DESC"

    linhas = db.execute(query, tuple(params)).fetchall()
    categorias_lista = db.execute(
        "SELECT id, nome, tipo, cor FROM categorias ORDER BY tipo, ordem, nome"
    ).fetchall()

    return render_template(
        "transacoes.html",
        transacoes=linhas,
        categorias=categorias_lista,
        mes=mes,
        tipo_filter=tipo_filter,
    )


@app.route("/transacoes/<int:transacao_id>/editar", methods=["POST"])
@login_required
def editar_transacao(transacao_id: int):
    db = get_user_db()

    descricao = request.form.get("descricao", "").strip()
    valor_raw = request.form.get("valor", "0")
    tipo = request.form.get("tipo", "").strip().upper()
    data_ref = request.form.get("data", "")
    categoria_id = request.form.get("categoria_id")
    is_fixa = 1 if request.form.get("is_fixa") == "on" else 0
    observacao = request.form.get("observacao", "").strip() or None

    try:
        valor = parse_decimal(valor_raw)
    except (InvalidOperation, AttributeError):
        flash("Valor inválido.", "danger")
        return redirect(url_for("transacoes"))

    if not descricao or tipo not in {"RECEITA", "DESPESA"} or not data_ref:
        flash("Dados inválidos para atualização da transação.", "danger")
        return redirect(url_for("transacoes"))

    db.execute(
        """
        UPDATE transacoes
        SET categoria_id = ?, descricao = ?, valor = ?, tipo = ?, data = ?,
            is_fixa = ?, observacao = ?
        WHERE id = ?
        """,
        (
            int(categoria_id) if categoria_id else None,
            descricao,
            float(valor),
            tipo,
            data_ref,
            is_fixa,
            observacao,
            transacao_id,
        ),
    )
    db.commit()
    flash("Transação atualizada.", "success")
    return redirect(url_for("transacoes"))


@app.route("/transacoes/<int:transacao_id>/excluir", methods=["POST"])
@login_required
def excluir_transacao(transacao_id: int):
    db = get_user_db()
    db.execute("UPDATE transacoes SET ativo = 0 WHERE id = ?", (transacao_id,))
    db.commit()
    flash("Transação arquivada.", "info")
    return redirect(url_for("transacoes"))


@app.template_filter("moeda")
def formatar_moeda(valor):
    amount = Decimal(str(valor or 0))
    sinal = "-" if amount < 0 else ""
    abs_value = abs(amount)
    inteiro, decimal = f"{abs_value:.2f}".split(".")
    inteiro_com_ponto = ""
    for i, char in enumerate(reversed(inteiro)):
        if i and i % 3 == 0:
            inteiro_com_ponto = "." + inteiro_com_ponto
        inteiro_com_ponto = char + inteiro_com_ponto
    return f"{sinal}R$ {inteiro_com_ponto},{decimal}"


if __name__ == "__main__":
    init_auth_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
else:
    init_auth_db()
