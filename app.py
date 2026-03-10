from flask import Flask, render_template, request, redirect, session, url_for
import sqlite3
import os
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "studytrack_universal_dev_key")

BANCO = "studytrack.db"


def conectar():
    conn = sqlite3.connect(BANCO)
    conn.row_factory = sqlite3.Row
    return conn


def coluna_existe(cur, tabela, coluna):
    cur.execute(f"PRAGMA table_info({tabela})")
    colunas = [linha[1] for linha in cur.fetchall()]
    return coluna in colunas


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

    if not coluna_existe(cur, "usuarios", "perfil_estudo"):
        cur.execute("ALTER TABLE usuarios ADD COLUMN perfil_estudo TEXT DEFAULT 'Personalizado'")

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

    cur.execute("""
    CREATE TABLE IF NOT EXISTS metas_semanais (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        titulo TEXT NOT NULL,
        materia TEXT,
        status TEXT DEFAULT 'pendente',
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS flashcards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        frente TEXT NOT NULL,
        verso TEXT NOT NULL,
        materia TEXT,
        status TEXT DEFAULT 'novo',
        proxima_revisao TEXT,
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    )
    """)

    if not coluna_existe(cur, "flashcards", "proxima_revisao"):
        cur.execute("ALTER TABLE flashcards ADD COLUMN proxima_revisao TEXT")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS estudos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        data TEXT NOT NULL,
        UNIQUE(usuario_id, data),
        FOREIGN KEY (usuario_id) REFERENCES usuarios (id)
    )
    """)

    conn.commit()
    conn.close()


criar_banco()


def usuario_logado():
    return "usuario_id" in session


def registrar_estudo(usuario_id):
    hoje = datetime.today().strftime("%Y-%m-%d")
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "INSERT OR IGNORE INTO estudos (usuario_id, data) VALUES (?, ?)",
        (usuario_id, hoje)
    )
    conn.commit()
    conn.close()


def calcular_streak(usuario_id):
    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "SELECT data FROM estudos WHERE usuario_id = ? ORDER BY data DESC",
        (usuario_id,)
    )
    linhas = cur.fetchall()
    conn.close()

    if not linhas:
        return 0

    datas = [datetime.strptime(linha["data"], "%Y-%m-%d").date() for linha in linhas]
    datas_set = set(datas)

    hoje = datetime.today().date()
    streak = 0
    dia = hoje

    while dia in datas_set:
        streak += 1
        dia -= timedelta(days=1)

    return streak


def data_hoje_str():
    return datetime.today().strftime("%Y-%m-%d")


def calcular_proxima_revisao(status_atual):
    hoje = datetime.today().date()

    if status_atual == "novo":
        return hoje.strftime("%Y-%m-%d"), "revisando"

    if status_atual == "revisando":
        return (hoje + timedelta(days=2)).strftime("%Y-%m-%d"), "aprender_hoje"

    if status_atual == "aprender_hoje":
        return (hoje + timedelta(days=7)).strftime("%Y-%m-%d"), "aprendido"

    return hoje.strftime("%Y-%m-%d"), "novo"


@app.route("/")
def index():
    if not usuario_logado():
        return redirect(url_for("login"))

    usuario_id = session["usuario_id"]
    registrar_estudo(usuario_id)

    busca = request.args.get("busca", "").strip().lower()
    filtro = request.args.get("filtro", "todos")
    materia_filtro = request.args.get("materia", "todas")
    prioridade_filtro = request.args.get("prioridade", "todas")

    conn = conectar()
    cur = conn.cursor()

    cur.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,))
    usuario = cur.fetchone()

    cur.execute("SELECT * FROM planejamentos WHERE usuario_id = ? ORDER BY prazo ASC", (usuario_id,))
    planejamentos = cur.fetchall()

    cur.execute("SELECT * FROM conteudos WHERE usuario_id = ?", (usuario_id,))
    conteudos = cur.fetchall()

    cur.execute("SELECT * FROM questoes WHERE usuario_id = ?", (usuario_id,))
    questoes = cur.fetchall()

    cur.execute("SELECT * FROM metas_diarias WHERE usuario_id = ?", (usuario_id,))
    metas_diarias = cur.fetchall()

    cur.execute("SELECT * FROM metas_semanais WHERE usuario_id = ?", (usuario_id,))
    metas_semanais = cur.fetchall()

    cur.execute("SELECT * FROM flashcards WHERE usuario_id = ?", (usuario_id,))
    flashcards = cur.fetchall()

    conn.close()

    hoje_str = data_hoje_str()

    def aplicar_filtro(lista, campos_texto, usa_prioridade=False):
        resultado = []
        for item in lista:
            texto = " ".join(str(item[campo] or "") for campo in campos_texto if campo in item.keys()).lower()
            passou_busca = busca in texto if busca else True
            passou_status = filtro == "todos" or item["status"] == filtro
            passou_materia = materia_filtro == "todas" or (item["materia"] or "") == materia_filtro
            passou_prioridade = True

            if usa_prioridade:
                passou_prioridade = prioridade_filtro == "todas" or item["prioridade"] == prioridade_filtro

            if passou_busca and passou_status and passou_materia and passou_prioridade:
                resultado.append(item)

        return resultado

    planejamentos_filtrados = aplicar_filtro(
        planejamentos, ["titulo", "materia", "prazo", "prioridade"], usa_prioridade=True
    )
    conteudos_filtrados = aplicar_filtro(conteudos, ["titulo", "materia", "descricao"])
    questoes_filtradas = aplicar_filtro(questoes, ["pergunta", "resposta", "materia", "tema", "nivel"])
    metas_diarias_filtradas = aplicar_filtro(metas_diarias, ["titulo", "materia"])
    metas_semanais_filtradas = aplicar_filtro(metas_semanais, ["titulo", "materia"])
    flashcards_filtrados = aplicar_filtro(flashcards, ["frente", "verso", "materia"])

    flashcards_revisar_hoje = [
        f for f in flashcards
        if (f["proxima_revisao"] == hoje_str or f["status"] in ["novo", "aprender_hoje"])
    ]

    progresso = {
        "planejamento": sum(1 for p in planejamentos if p["status"] == "concluido"),
        "conteudos": sum(1 for c in conteudos if c["status"] == "aprendido"),
        "questoes": sum(1 for q in questoes if q["status"] == "resolvido"),
        "metas_diarias": sum(1 for m in metas_diarias if m["status"] == "concluido"),
        "metas_semanais": sum(1 for m in metas_semanais if m["status"] == "concluido"),
        "flashcards": sum(1 for f in flashcards if f["status"] == "aprendido"),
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
        for item in list(planejamentos) + list(conteudos) + list(questoes) + list(metas_diarias) + list(metas_semanais) + list(flashcards)
        if item["materia"]
    })

    estatisticas_materia = {}
    for grupo in [planejamentos, conteudos, questoes, metas_diarias, metas_semanais, flashcards]:
        for item in grupo:
            materia = item["materia"] if item["materia"] else "Sem matéria"
            estatisticas_materia[materia] = estatisticas_materia.get(materia, 0) + 1

    hoje_lista = [p for p in planejamentos if p["status"] == "pendente"][:5]

    semana = []
    hoje = datetime.today().date()
    for i in range(7):
        dia = hoje + timedelta(days=i)
        itens_dia = [
            p for p in planejamentos
            if p["prazo"] == dia.strftime("%Y-%m-%d")
        ]
        semana.append({
            "data": dia.strftime("%Y-%m-%d"),
            "rotulo": dia.strftime("%d/%m"),
            "itens": itens_dia
        })

    streak = calcular_streak(usuario_id)

    return render_template(
        "index.html",
        nome_usuario=session["usuario_nome"],
        perfil_estudo=usuario["perfil_estudo"] if usuario and usuario["perfil_estudo"] else "Personalizado",
        planejamentos=planejamentos_filtrados,
        conteudos=conteudos_filtrados,
        questoes=questoes_filtradas,
        metas_diarias=metas_diarias_filtradas,
        metas_semanais=metas_semanais_filtradas,
        flashcards=flashcards_filtrados,
        flashcards_revisar_hoje=flashcards_revisar_hoje,
        total_planejamentos=len(planejamentos),
        total_conteudos=len(conteudos),
        total_questoes=len(questoes),
        total_metas_diarias=len(metas_diarias),
        total_metas_semanais=len(metas_semanais),
        total_flashcards=len(flashcards),
        progresso=progresso,
        resumo_status=resumo_status,
        busca=busca,
        filtro=filtro,
        materia_filtro=materia_filtro,
        prioridade_filtro=prioridade_filtro,
        materias=materias,
        estatisticas_materia=estatisticas_materia,
        hoje_lista=hoje_lista,
        semana=semana,
        streak=streak,
        hoje_str=hoje_str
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
    perfil_estudo = request.form["perfil_estudo"].strip()

    senha_hash = generate_password_hash(senha)

    try:
        conn = conectar()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO usuarios (nome, email, senha, perfil_estudo) VALUES (?, ?, ?, ?)",
            (nome, email, senha_hash, perfil_estudo)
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


# PLANEJAMENTO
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
    cur.execute("SELECT status FROM planejamentos WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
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
    cur.execute("DELETE FROM planejamentos WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


# CONTEÚDOS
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
    cur.execute("SELECT status FROM conteudos WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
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
    cur.execute("DELETE FROM conteudos WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


# QUESTÕES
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
    cur.execute("SELECT status FROM questoes WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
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
    cur.execute("DELETE FROM questoes WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


# METAS DIÁRIAS
@app.route("/add/meta", methods=["POST"])
def add_meta():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO metas_diarias (usuario_id, titulo, materia, status) VALUES (?, ?, ?, ?)",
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
    cur.execute("SELECT status FROM metas_diarias WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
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
    cur.execute("DELETE FROM metas_diarias WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


# METAS SEMANAIS
@app.route("/add/meta-semanal", methods=["POST"])
def add_meta_semanal():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO metas_semanais (usuario_id, titulo, materia, status) VALUES (?, ?, ?, ?)",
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


@app.route("/toggle/meta-semanal/<int:item_id>")
def toggle_meta_semanal(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT status FROM metas_semanais WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    item = cur.fetchone()

    if item:
        novo_status = "concluido" if item["status"] == "pendente" else "pendente"
        cur.execute(
            "UPDATE metas_semanais SET status = ? WHERE id = ? AND usuario_id = ?",
            (novo_status, item_id, session["usuario_id"])
        )
        conn.commit()

    conn.close()
    return redirect(url_for("index"))


@app.route("/delete/meta-semanal/<int:item_id>")
def delete_meta_semanal(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("DELETE FROM metas_semanais WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


# FLASHCARDS
@app.route("/add/flashcard", methods=["POST"])
def add_flashcard():
    if not usuario_logado():
        return redirect(url_for("login"))

    hoje = datetime.today().strftime("%Y-%m-%d")

    conn = conectar()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO flashcards (usuario_id, frente, verso, materia, status, proxima_revisao)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            session["usuario_id"],
            request.form["frente"],
            request.form["verso"],
            request.form["materia"],
            "novo",
            hoje
        )
    )
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/toggle/flashcard/<int:item_id>")
def toggle_flashcard(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT status FROM flashcards WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    item = cur.fetchone()

    if item:
        proxima_data, novo_status = calcular_proxima_revisao(item["status"])
        cur.execute(
            "UPDATE flashcards SET status = ?, proxima_revisao = ? WHERE id = ? AND usuario_id = ?",
            (novo_status, proxima_data, item_id, session["usuario_id"])
        )
        conn.commit()

    conn.close()
    return redirect(url_for("index"))


@app.route("/delete/flashcard/<int:item_id>")
def delete_flashcard(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("DELETE FROM flashcards WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)