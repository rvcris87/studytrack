from flask import Flask, render_template, request, redirect, session, url_for
import sqlite3
import os

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "studytrack_secret_key")

DATABASE = "studytrack.db"

MATERIAS_PADRAO = [
    "Matemática",
    "Física",
    "Química",
    "Biologia",
    "Português",
    "Redação",
    "História",
    "Geografia",
    "Filosofia",
    "Sociologia",
    "Inglês",
    "Programação",
    "Anatomia",
    "Fisiologia",
    "Bioquímica",
    "Outro"
]


def conectar():
    conn = sqlite3.connect(DATABASE, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn


def criar_tabelas():
    conn = conectar()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS usuarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        senha TEXT NOT NULL,
        perfil_estudo TEXT DEFAULT 'Personalizado'
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS tarefas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        titulo TEXT NOT NULL,
        materia TEXT,
        prazo TEXT,
        prioridade TEXT DEFAULT 'média',
        status TEXT DEFAULT 'pendente'
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS conteudos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        titulo TEXT NOT NULL,
        materia TEXT,
        descricao TEXT,
        status TEXT DEFAULT 'pendente'
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS questoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        pergunta TEXT NOT NULL,
        materia TEXT,
        tema TEXT,
        nivel TEXT DEFAULT 'médio',
        resposta TEXT,
        status TEXT DEFAULT 'pendente'
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS metas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        titulo TEXT NOT NULL,
        materia TEXT,
        tipo TEXT NOT NULL,
        status TEXT DEFAULT 'pendente'
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS flashcards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id INTEGER NOT NULL,
        frente TEXT NOT NULL,
        verso TEXT NOT NULL,
        materia TEXT,
        status TEXT DEFAULT 'novo'
    )
    """)

    conn.commit()
    conn.close()


criar_tabelas()


def usuario_logado():
    return "usuario_id" in session


def perfil_descricao(perfil):
    descricoes = {
        "ENEM": "Organize matérias, revisão e constância para o ENEM.",
        "Faculdade": "Gerencie disciplinas, tarefas, prazos e resumos da graduação.",
        "Medicina": "Acompanhe conteúdos densos, revisão recorrente e metas consistentes.",
        "Programação": "Planeje estudos, exercícios e evolução técnica.",
        "Personalizado": "Monte sua rotina de estudos do seu jeito."
    }
    return descricoes.get(perfil, "Monte sua rotina de estudos do seu jeito.")


@app.route("/")
def home():
    if usuario_logado():
        return redirect(url_for("dashboard"))
    return render_template("landing.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    erro = None

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        senha = request.form.get("senha", "").strip()

        conn = conectar()
        cur = conn.cursor()
        cur.execute("SELECT * FROM usuarios WHERE email = ?", (email,))
        usuario = cur.fetchone()
        conn.close()

        if usuario and usuario["senha"] == senha:
            session["usuario_id"] = usuario["id"]
            session["nome"] = usuario["nome"]
            return redirect(url_for("dashboard"))

        erro = "E-mail ou senha inválidos."

    return render_template("login.html", erro=erro)


@app.route("/cadastro", methods=["POST"])
def cadastro():
    nome = request.form.get("nome", "").strip()
    email = request.form.get("email", "").strip()
    senha = request.form.get("senha", "").strip()
    perfil_estudo = request.form.get("perfil_estudo", "Personalizado").strip()

    if not nome or not email or not senha:
        return render_template("login.html", erro="Preencha todos os campos.")

    conn = conectar()
    cur = conn.cursor()

    try:
        cur.execute(
            "INSERT INTO usuarios (nome, email, senha, perfil_estudo) VALUES (?, ?, ?, ?)",
            (nome, email, senha, perfil_estudo)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return render_template("login.html", erro="Esse e-mail já está cadastrado.")

    conn.close()
    return redirect(url_for("login"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/app")
def dashboard():
    if not usuario_logado():
        return redirect(url_for("login"))

    usuario_id = session["usuario_id"]
    secao = request.args.get("secao", "dashboard")

    conn = conectar()
    cur = conn.cursor()

    cur.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,))
    usuario = cur.fetchone()

    if not usuario:
        session.clear()
        conn.close()
        return redirect(url_for("login"))

    if "nome" not in session:
        session["nome"] = usuario["nome"]

    cur.execute("SELECT * FROM tarefas WHERE usuario_id = ? ORDER BY id DESC", (usuario_id,))
    tarefas = cur.fetchall()

    cur.execute("SELECT * FROM conteudos WHERE usuario_id = ? ORDER BY id DESC", (usuario_id,))
    conteudos = cur.fetchall()

    cur.execute("SELECT * FROM questoes WHERE usuario_id = ? ORDER BY id DESC", (usuario_id,))
    questoes = cur.fetchall()

    cur.execute("SELECT * FROM flashcards WHERE usuario_id = ? ORDER BY id DESC", (usuario_id,))
    flashcards = cur.fetchall()

    cur.execute("SELECT * FROM metas WHERE usuario_id = ? AND tipo = 'diaria' ORDER BY id DESC", (usuario_id,))
    metas_diarias = cur.fetchall()

    cur.execute("SELECT * FROM metas WHERE usuario_id = ? AND tipo = 'semanal' ORDER BY id DESC", (usuario_id,))
    metas_semanais = cur.fetchall()

    conn.close()

    progresso = {
        "tarefas": len([t for t in tarefas if t["status"] == "concluido"]),
        "conteudos": len([c for c in conteudos if c["status"] == "aprendido"]),
        "questoes": len([q for q in questoes if q["status"] == "resolvido"]),
        "flashcards": len([f for f in flashcards if f["status"] == "aprendido"]),
    }

    resumo_status = {
        "tarefas_concluidas": progresso["tarefas"],
        "tarefas_pendentes": len(tarefas) - progresso["tarefas"],
        "conteudos_aprendidos": progresso["conteudos"],
        "conteudos_pendentes": len(conteudos) - progresso["conteudos"],
        "questoes_resolvidas": progresso["questoes"],
        "questoes_pendentes": len(questoes) - progresso["questoes"],
    }

    estatisticas_materia = {}
    for grupo in [tarefas, conteudos, questoes, metas_diarias, metas_semanais, flashcards]:
        for item in grupo:
            materia = item["materia"] if item["materia"] else "Sem matéria"
            estatisticas_materia[materia] = estatisticas_materia.get(materia, 0) + 1

    return render_template(
        "index.html",
        nome_usuario=session.get("nome", "Usuário"),
        secao=secao,
        perfil_estudo=usuario["perfil_estudo"] if usuario else "Personalizado",
        perfil_descricao=perfil_descricao(usuario["perfil_estudo"] if usuario else "Personalizado"),
        tarefas=tarefas,
        conteudos=conteudos,
        questoes=questoes,
        flashcards=flashcards,
        metas_diarias=metas_diarias,
        metas_semanais=metas_semanais,
        progresso=progresso,
        resumo_status=resumo_status,
        total_tarefas=len(tarefas),
        total_conteudos=len(conteudos),
        total_questoes=len(questoes),
        total_flashcards=len(flashcards),
        materias=MATERIAS_PADRAO,
        estatisticas_materia=estatisticas_materia,
        streak=0,
        revisoes_hoje=flashcards[:5]
    )


@app.route("/add_tarefa", methods=["POST"])
def add_tarefa():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO tarefas (usuario_id, titulo, materia, prazo, prioridade, status)
        VALUES (?, ?, ?, ?, ?, 'pendente')
    """, (
        session["usuario_id"],
        request.form.get("titulo", "").strip(),
        request.form.get("materia", "").strip(),
        request.form.get("prazo", "").strip(),
        request.form.get("prioridade", "média").strip()
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=tarefas")


@app.route("/add_conteudo", methods=["POST"])
def add_conteudo():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO conteudos (usuario_id, titulo, materia, descricao, status)
        VALUES (?, ?, ?, ?, 'pendente')
    """, (
        session["usuario_id"],
        request.form.get("titulo", "").strip(),
        request.form.get("materia", "").strip(),
        request.form.get("descricao", "").strip()
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=conteudos")


@app.route("/add_questao", methods=["POST"])
def add_questao():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO questoes (usuario_id, pergunta, materia, tema, nivel, resposta, status)
        VALUES (?, ?, ?, ?, ?, ?, 'pendente')
    """, (
        session["usuario_id"],
        request.form.get("pergunta", "").strip(),
        request.form.get("materia", "").strip(),
        request.form.get("tema", "").strip(),
        request.form.get("nivel", "").strip(),
        request.form.get("resposta", "").strip()
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=questoes")


@app.route("/add_flashcard", methods=["POST"])
def add_flashcard():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO flashcards (usuario_id, frente, verso, materia, status)
        VALUES (?, ?, ?, ?, 'novo')
    """, (
        session["usuario_id"],
        request.form.get("frente", "").strip(),
        request.form.get("verso", "").strip(),
        request.form.get("materia", "").strip()
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=flashcards")


@app.route("/add_meta_diaria", methods=["POST"])
def add_meta_diaria():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO metas (usuario_id, titulo, materia, tipo, status)
        VALUES (?, ?, ?, 'diaria', 'pendente')
    """, (
        session["usuario_id"],
        request.form.get("titulo", "").strip(),
        request.form.get("materia", "").strip()
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=metas")


@app.route("/add_meta_semanal", methods=["POST"])
def add_meta_semanal():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO metas (usuario_id, titulo, materia, tipo, status)
        VALUES (?, ?, ?, 'semanal', 'pendente')
    """, (
        session["usuario_id"],
        request.form.get("titulo", "").strip(),
        request.form.get("materia", "").strip()
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=metas")


if __name__ == "__main__":
    app.run(debug=True)