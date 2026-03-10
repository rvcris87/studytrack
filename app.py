from flask import Flask, render_template, request, redirect, session, url_for
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "studytrack_universal_dev_key")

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
    CREATE TABLE IF NOT EXISTS planejamentos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        titulo TEXT NOT NULL,
        materia TEXT,
        prazo TEXT,
        prioridade TEXT DEFAULT 'média',
        status TEXT DEFAULT 'pendente',
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS conteudos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        titulo TEXT NOT NULL,
        materia TEXT,
        descricao TEXT,
        status TEXT DEFAULT 'pendente',
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS questoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        pergunta TEXT NOT NULL,
        resposta TEXT,
        materia TEXT,
        tema TEXT,
        nivel TEXT DEFAULT 'médio',
        status TEXT DEFAULT 'pendente',
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS metas_diarias (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        titulo TEXT NOT NULL,
        materia TEXT,
        status TEXT DEFAULT 'pendente',
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    )
    """)

    conn.commit()
    conn.close()


criar_banco()


def usuario_logado():
    return "usuario_id" in session


@app.route("/")
def index():
    if not usuario_logado():
        return redirect(url_for("login"))

    busca = request.args.get("busca", "").strip().lower()
    filtro = request.args.get("filtro", "todos")
    materia_filtro = request.args.get("materia", "todas")

    usuario_id = session["usuario_id"]
    conn = conectar()
    cur = conn.cursor()

    cur.execute("SELECT * FROM planejamentos WHERE usuario_id = ? ORDER BY prazo ASC", (usuario_id,))
    planejamentos = cur.fetchall()

    cur.execute("SELECT * FROM conteudos WHERE usuario_id = ?", (usuario_id,))
    conteudos = cur.fetchall()

    cur.execute("SELECT * FROM questoes WHERE usuario_id = ?", (usuario_id,))
    questoes = cur.fetchall()

    cur.execute("SELECT * FROM metas_diarias WHERE usuario_id = ?", (usuario_id,))
    metas = cur.fetchall()

    conn.close()

    def aplicar_filtro(lista, campos):
        resultado = []

        for item in lista:
            texto = " ".join(str(item[campo] or "") for campo in campos if campo in item.keys()).lower()
            passou_busca = busca in texto if busca else True
            passou_status = filtro == "todos" or item["status"] == filtro
            passou_materia = materia_filtro == "todas" or (item["materia"] or "") == materia_filtro

            if passou_busca and passou_status and passou_materia:
                resultado.append(item)

        return resultado

    planejamentos_filtrados = aplicar_filtro(planejamentos, ["titulo", "materia", "prazo", "prioridade"])
    conteudos_filtrados = aplicar_filtro(conteudos, ["titulo", "materia", "descricao"])
    questoes_filtradas = aplicar_filtro(questoes, ["pergunta", "resposta", "materia", "tema", "nivel"])
    metas_filtradas = aplicar_filtro(metas, ["titulo", "materia"])

    progresso = {
        "planejamento": sum(1 for p in planejamentos if p["status"] == "concluido"),
        "conteudos": sum(1 for c in conteudos if c["status"] == "aprendido"),
        "questoes": sum(1 for q in questoes if q["status"] == "resolvido"),
        "metas": sum(1 for m in metas if m["status"] == "concluido"),
    }

    resumo_status = {
        "planejamento_pendentes": sum(1 for p in planejamentos if p["status"] == "pendente"),
        "planejamento_concluidos": sum(1 for p in planejamentos if p["status"] == "concluido"),
        "conteudos_pendentes": sum(1 for c in conteudos if c["status"] == "pendente"),
        "conteudos_aprendidos": sum(1 for c in conteudos if c["status"] == "aprendido"),
        "questoes_pendentes": sum(1 for q in questoes if q["status"] == "pendente"),
        "questoes_resolvidas": sum(1 for q in questoes if q["status"] == "resolvido"),
    }

    materias = sorted({
        item["materia"]
        for item in list(planejamentos) + list(conteudos) + list(questoes) + list(metas)
        if item["materia"]
    })

    estatisticas_materia = {}
    for grupo in [planejamentos, conteudos, questoes, metas]:
        for item in grupo:
            materia = item["materia"] if item["materia"] else "Sem matéria"
            estatisticas_materia[materia] = estatisticas_materia.get(materia, 0) + 1

    hoje = [p for p in planejamentos if p["status"] == "pendente"][:5]

    return render_template(
        "index.html",
        nome_usuario=session["usuario_nome"],
        planejamentos=planejamentos_filtrados,
        conteudos=conteudos_filtrados,
        questoes=questoes_filtradas,
        metas=metas_filtradas,
        total_planejamentos=len(planejamentos),
        total_conteudos=len(conteudos),
        total_questoes=len(questoes),
        total_metas=len(metas),
        progresso=progresso,
        resumo_status=resumo_status,
        busca=busca,
        filtro=filtro,
        materia_filtro=materia_filtro,
        materias=materias,
        estatisticas_materia=estatisticas_materia,
        hoje=hoje
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    criar_banco()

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
    criar_banco()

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


@app.route("/add/planejamento", methods=["POST"])
def add_planejamento():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO planejamentos (usuario_id, titulo, materia, prazo, prioridade, status)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            session["usuario_id"],
            request.form["titulo"],
            request.form["materia"],
            request.form["prazo"],
            request.form["prioridade"],
            "pendente",
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/toggle/planejamento/<int:item_id>")
def toggle_planejamento(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "SELECT status FROM planejamentos WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    item = cur.fetchone()

    if item:
        novo_status = "concluido" if item["status"] == "pendente" else "pendente"
        cur.execute(
            "UPDATE planejamentos SET status = ? WHERE id = ? AND usuario_id = ?",
            (novo_status, item_id, session["usuario_id"])
        )
        conn.commit()

    conn.close()
    return redirect(url_for("index"))


@app.route("/edit/planejamento/<int:item_id>", methods=["POST"])
def edit_planejamento(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE planejamentos
        SET titulo = ?, materia = ?, prazo = ?, prioridade = ?
        WHERE id = ? AND usuario_id = ?
        """,
        (
            request.form["titulo"],
            request.form["materia"],
            request.form["prazo"],
            request.form["prioridade"],
            item_id,
            session["usuario_id"]
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/delete/planejamento/<int:item_id>")
def delete_planejamento(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM planejamentos WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/add/conteudo", methods=["POST"])
def add_conteudo():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO conteudos (usuario_id, titulo, materia, descricao, status)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            session["usuario_id"],
            request.form["titulo"],
            request.form["materia"],
            request.form["descricao"],
            "pendente",
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/toggle/conteudo/<int:item_id>")
def toggle_conteudo(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "SELECT status FROM conteudos WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    item = cur.fetchone()

    if item:
        novo_status = "aprendido" if item["status"] == "pendente" else "pendente"
        cur.execute(
            "UPDATE conteudos SET status = ? WHERE id = ? AND usuario_id = ?",
            (novo_status, item_id, session["usuario_id"])
        )
        conn.commit()

    conn.close()
    return redirect(url_for("index"))


@app.route("/edit/conteudo/<int:item_id>", methods=["POST"])
def edit_conteudo(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE conteudos
        SET titulo = ?, materia = ?, descricao = ?
        WHERE id = ? AND usuario_id = ?
        """,
        (
            request.form["titulo"],
            request.form["materia"],
            request.form["descricao"],
            item_id,
            session["usuario_id"]
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/delete/conteudo/<int:item_id>")
def delete_conteudo(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM conteudos WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/add/questao", methods=["POST"])
def add_questao():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO questoes (usuario_id, pergunta, resposta, materia, tema, nivel, status)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session["usuario_id"],
            request.form["pergunta"],
            request.form["resposta"],
            request.form["materia"],
            request.form["tema"],
            request.form["nivel"],
            "pendente",
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/toggle/questao/<int:item_id>")
def toggle_questao(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "SELECT status FROM questoes WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    item = cur.fetchone()

    if item:
        novo_status = "resolvido" if item["status"] == "pendente" else "pendente"
        cur.execute(
            "UPDATE questoes SET status = ? WHERE id = ? AND usuario_id = ?",
            (novo_status, item_id, session["usuario_id"])
        )
        conn.commit()

    conn.close()
    return redirect(url_for("index"))


@app.route("/edit/questao/<int:item_id>", methods=["POST"])
def edit_questao(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE questoes
        SET pergunta = ?, resposta = ?, materia = ?, tema = ?, nivel = ?
        WHERE id = ? AND usuario_id = ?
        """,
        (
            request.form["pergunta"],
            request.form["resposta"],
            request.form["materia"],
            request.form["tema"],
            request.form["nivel"],
            item_id,
            session["usuario_id"]
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/delete/questao/<int:item_id>")
def delete_questao(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM questoes WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/add/meta", methods=["POST"])
def add_meta():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO metas_diarias (usuario_id, titulo, materia, status)
        VALUES (?, ?, ?, ?)
        """,
        (
            session["usuario_id"],
            request.form["titulo"],
            request.form["materia"],
            "pendente",
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/toggle/meta/<int:item_id>")
def toggle_meta(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "SELECT status FROM metas_diarias WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    item = cur.fetchone()

    if item:
        novo_status = "concluido" if item["status"] == "pendente" else "pendente"
        cur.execute(
            "UPDATE metas_diarias SET status = ? WHERE id = ? AND usuario_id = ?",
            (novo_status, item_id, session["usuario_id"])
        )
        conn.commit()

    conn.close()
    return redirect(url_for("index"))


@app.route("/delete/meta/<int:item_id>")
def delete_meta(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM metas_diarias WHERE id = ? AND usuario_id = ?",
        (item_id, session["usuario_id"])
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)