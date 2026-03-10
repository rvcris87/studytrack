from flask import Flask, render_template, request, redirect, session, url_for
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "studytrack_ads_dev_key")

BANCO = "studytrack.db"


def conectar():
    conn = sqlite3.connect(BANCO)
    conn.row_factory = sqlite3.Row
    return conn


def criar_banco():
    conn = conectar()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS usuarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        senha TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS tarefas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        nome TEXT NOT NULL,
        materia TEXT,
        prazo TEXT,
        status TEXT DEFAULT 'pendente',
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS termos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        palavra TEXT NOT NULL,
        significado TEXT,
        status TEXT DEFAULT 'pendente',
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS exercicios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        pergunta TEXT NOT NULL,
        resposta TEXT,
        status TEXT DEFAULT 'pendente',
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    )
    """)

    conn.commit()
    conn.close()


def usuario_logado():
    return "usuario_id" in session


@app.route("/")
def index():
    if not usuario_logado():
        return redirect(url_for("login"))

    busca = request.args.get("busca", "").strip().lower()
    filtro = request.args.get("filtro", "todos")

    usuario_id = session["usuario_id"]
    conn = conectar()
    cur = conn.cursor()

    cur.execute("SELECT * FROM tarefas WHERE usuario_id = ?", (usuario_id,))
    tarefas = cur.fetchall()

    cur.execute("SELECT * FROM termos WHERE usuario_id = ?", (usuario_id,))
    termos = cur.fetchall()

    cur.execute("SELECT * FROM exercicios WHERE usuario_id = ?", (usuario_id,))
    exercicios = cur.fetchall()

    conn.close()

    def aplicar_filtro(lista, campos):
        resultado = []
        for item in lista:
            texto = " ".join(str(item[campo] or "") for campo in campos).lower()
            passou_busca = busca in texto if busca else True
            passou_filtro = filtro == "todos" or item["status"] == filtro
            if passou_busca and passou_filtro:
                resultado.append(item)
        return resultado

    tarefas_filtradas = aplicar_filtro(tarefas, ["nome", "materia", "prazo"])
    termos_filtrados = aplicar_filtro(termos, ["palavra", "significado"])
    exercicios_filtrados = aplicar_filtro(exercicios, ["pergunta", "resposta"])

    progresso = {
        "tarefas": sum(1 for t in tarefas if t["status"] == "concluida"),
        "termos": sum(1 for t in termos if t["status"] == "aprendido"),
        "exercicios": sum(1 for e in exercicios if e["status"] == "resolvido"),
    }

    resumo_status = {
        "tarefas_pendentes": sum(1 for t in tarefas if t["status"] == "pendente"),
        "tarefas_concluidas": sum(1 for t in tarefas if t["status"] == "concluida"),
        "termos_pendentes": sum(1 for t in termos if t["status"] == "pendente"),
        "termos_aprendidos": sum(1 for t in termos if t["status"] == "aprendido"),
        "exercicios_pendentes": sum(1 for e in exercicios if e["status"] == "pendente"),
        "exercicios_resolvidos": sum(1 for e in exercicios if e["status"] == "resolvido"),
    }

    return render_template(
        "index.html",
        nome_usuario=session["usuario_nome"],
        tarefas=tarefas_filtradas,
        termos=termos_filtrados,
        exercicios=exercicios_filtrados,
        total_tarefas=len(tarefas),
        total_termos=len(termos),
        total_exercicios=len(exercicios),
        progresso=progresso,
        resumo_status=resumo_status,
        busca=busca,
        filtro=filtro
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip()
        senha = request.form["senha"].strip()

        conn = conectar()
        cur = conn.cursor()
        cur.execute("SELECT * FROM usuarios WHERE email = ?", (email,))
        usuario = cur.fetchone()
        conn.close()

        if usuario and check_password_hash(usuario["senha"], senha):
            session["usuario_id"] = usuario["id"]
            session["usuario_nome"] = usuario["nome"]
            return redirect(url_for("index"))

        return render_template("login.html", erro="E-mail ou senha inválidos.")

    return render_template("login.html", erro=None)


@app.route("/cadastro", methods=["POST"])
def cadastro():
    nome = request.form["nome"].strip()
    email = request.form["email"].strip()
    senha = request.form["senha"].strip()

    senha_hash = generate_password_hash(senha)

    try:
        conn = conectar()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO usuarios (nome, email, senha) VALUES (?, ?, ?)",
            (nome, email, senha_hash)
        )
        conn.commit()
        conn.close()
        return redirect(url_for("login"))
    except sqlite3.IntegrityError:
        return render_template("login.html", erro="Esse e-mail já está cadastrado.")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/add/tarefa", methods=["POST"])
def add_tarefa():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO tarefas (usuario_id, nome, materia, prazo, status) VALUES (?, ?, ?, ?, ?)",
        (
            session["usuario_id"],
            request.form["nome"],
            request.form["materia"],
            request.form["prazo"],
            "pendente",
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/toggle/tarefa/<int:item_id>")
def toggle_tarefa(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "SELECT status FROM tarefas WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    tarefa = cur.fetchone()

    if tarefa:
        novo_status = "concluida" if tarefa["status"] == "pendente" else "pendente"
        cur.execute(
            "UPDATE tarefas SET status = ? WHERE id = ? AND usuario_id = ?",
            (novo_status, item_id, session["usuario_id"])
        )
        conn.commit()

    conn.close()
    return redirect(url_for("index"))


@app.route("/edit/tarefa/<int:item_id>", methods=["POST"])
def edit_tarefa(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE tarefas
        SET nome = ?, materia = ?, prazo = ?
        WHERE id = ? AND usuario_id = ?
        """,
        (
            request.form["nome"],
            request.form["materia"],
            request.form["prazo"],
            item_id,
            session["usuario_id"]
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/delete/tarefa/<int:item_id>")
def delete_tarefa(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM tarefas WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/add/termo", methods=["POST"])
def add_termo():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO termos (usuario_id, palavra, significado, status) VALUES (?, ?, ?, ?)",
        (
            session["usuario_id"],
            request.form["palavra"],
            request.form["significado"],
            "pendente",
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/toggle/termo/<int:item_id>")
def toggle_termo(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "SELECT status FROM termos WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    termo = cur.fetchone()

    if termo:
        novo_status = "aprendido" if termo["status"] == "pendente" else "pendente"
        cur.execute(
            "UPDATE termos SET status = ? WHERE id = ? AND usuario_id = ?",
            (novo_status, item_id, session["usuario_id"])
        )
        conn.commit()

    conn.close()
    return redirect(url_for("index"))


@app.route("/edit/termo/<int:item_id>", methods=["POST"])
def edit_termo(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE termos
        SET palavra = ?, significado = ?
        WHERE id = ? AND usuario_id = ?
        """,
        (
            request.form["palavra"],
            request.form["significado"],
            item_id,
            session["usuario_id"]
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/delete/termo/<int:item_id>")
def delete_termo(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM termos WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/add/exercicio", methods=["POST"])
def add_exercicio():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO exercicios (usuario_id, pergunta, resposta, status) VALUES (?, ?, ?, ?)",
        (
            session["usuario_id"],
            request.form["pergunta"],
            request.form["resposta"],
            "pendente",
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/toggle/exercicio/<int:item_id>")
def toggle_exercicio(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "SELECT status FROM exercicios WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    exercicio = cur.fetchone()

    if exercicio:
        novo_status = "resolvido" if exercicio["status"] == "pendente" else "pendente"
        cur.execute(
            "UPDATE exercicios SET status = ? WHERE id = ? AND usuario_id = ?",
            (novo_status, item_id, session["usuario_id"])
        )
        conn.commit()

    conn.close()
    return redirect(url_for("index"))


@app.route("/edit/exercicio/<int:item_id>", methods=["POST"])
def edit_exercicio(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE exercicios
        SET pergunta = ?, resposta = ?
        WHERE id = ? AND usuario_id = ?
        """,
        (
            request.form["pergunta"],
            request.form["resposta"],
            item_id,
            session["usuario_id"]
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/delete/exercicio/<int:item_id>")
def delete_exercicio(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM exercicios WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


if __name__ == "__main__":
    criar_banco()
    app.run(debug=True)
    