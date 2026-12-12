from werkzeug.security import generate_password_hash, check_password_hash
import os
import psycopg2
import psycopg2.extras
from flask import Flask, render_template, request, redirect, session, url_for
from datetime import datetime, timedelta, date

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "studytrack_secret_key")

DATABASE_URL = os.environ.get("DATABASE_URL")

MATERIAS_PADRAO = [
    "Matemática", "Física", "Química", "Biologia", "Português", "Redação",
    "História", "Geografia", "Filosofia", "Sociologia", "Inglês",
    "Programação", "Anatomia", "Fisiologia", "Bioquímica", "Outro"
]


class CursorCompat:
    def __init__(self, cursor):
        self.cursor = cursor

    def execute(self, query, params=None):
        query = query.replace("?", "%s")
        self.cursor.execute(query, params or ())
        return self

    def fetchone(self):
        return self.cursor.fetchone()

    def fetchall(self):
        return self.cursor.fetchall()

    def __getattr__(self, item):
        return getattr(self.cursor, item)


class ConnectionCompat:
    def __init__(self, conn):
        self.conn = conn

    def cursor(self):
        return CursorCompat(
            self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        )

    def commit(self):
        self.conn.commit()

    def close(self):
        self.conn.close()

    def rollback(self):
        self.conn.rollback()

    def __getattr__(self, item):
        return getattr(self.conn, item)


def conectar():
    if not DATABASE_URL:
        raise ValueError("DATABASE_URL não foi definida.")
    conn = psycopg2.connect(DATABASE_URL, sslmode="require")
    return ConnectionCompat(conn)


def criar_tabelas():
    # As tabelas já foram criadas no Supabase.
    pass


criar_tabelas()


def agora_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hoje_str():
    return date.today().strftime("%Y-%m-%d")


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


def texto_item(item, campos):
    partes = []
    for campo in campos:
        valor = item.get(campo, "")
        partes.append(str(valor or ""))
    return " ".join(partes).lower()


def filtrar_lista(lista, busca="", materia="", status="", prioridade="", campos=None, usa_prioridade=False):
    campos = campos or []
    busca = (busca or "").strip().lower()
    materia = (materia or "").strip().lower()
    status = (status or "").strip().lower()
    prioridade = (prioridade or "").strip().lower()

    resultado = []
    for item in lista:
        if busca and busca not in texto_item(item, campos):
            continue

        if materia and materia != "todas":
            if ((item.get("materia") or "").lower()) != materia:
                continue

        if status and status != "todos":
            if ((item.get("status") or "").lower()) != status:
                continue

        if usa_prioridade and prioridade and prioridade != "todas":
            if ((item.get("prioridade") or "").lower()) != prioridade:
                continue

        resultado.append(item)

    return resultado


def contar_por_materia(grupos):
    dados = {}
    for grupo in grupos:
        for item in grupo:
            materia = item.get("materia") or "Sem matéria"
            dados[materia] = dados.get(materia, 0) + 1
    return dados


def contar_por_dia(linhas, dias=7):
    hoje = datetime.now().date()
    labels = []
    valores = []
    mapa = {}

    for item in linhas:
        created_at = item.get("created_at")
        if created_at:
            if isinstance(created_at, datetime):
                data = created_at.date().strftime("%Y-%m-%d")
            elif isinstance(created_at, date):
                data = created_at.strftime("%Y-%m-%d")
            else:
                data = str(created_at).split(" ")[0]
            mapa[data] = mapa.get(data, 0) + 1

    for i in range(dias - 1, -1, -1):
        dia = hoje - timedelta(days=i)
        chave = dia.strftime("%Y-%m-%d")
        labels.append(dia.strftime("%d/%m"))
        valores.append(mapa.get(chave, 0))

    return labels, valores


def montar_calendario_semana(tarefas):
    hoje = datetime.now().date()
    semana = []

    for i in range(7):
        dia = hoje + timedelta(days=i)
        dia_str = dia.strftime("%Y-%m-%d")
        itens = []
        for t in tarefas:
            prazo = t.get("prazo")
            if prazo:
                prazo_str = str(prazo).split(" ")[0]
                if prazo_str == dia_str:
                    itens.append(t)

        semana.append({
            "rotulo": dia.strftime("%d/%m"),
            "nome": dia.strftime("%a"),
            "itens": itens
        })

    return semana


def peso_prioridade(valor):
    mapa = {"alta": 0, "média": 1, "baixa": 2}
    return mapa.get((valor or "média").lower(), 1)


def montar_sequencia_estudos(tarefas, conteudos, questoes):
    pendentes_tarefas = [t for t in tarefas if t.get("status") != "concluido"]
    pendentes_conteudos = [c for c in conteudos if c.get("status") != "aprendido"]
    pendentes_questoes = [q for q in questoes if q.get("status") != "resolvido"]

    pendentes_tarefas.sort(
        key=lambda x: (peso_prioridade(x.get("prioridade")), str(x.get("prazo") or "9999-12-31"))
    )
    pendentes_questoes.sort(
        key=lambda x: (0 if x.get("nivel") == "difícil" else 1 if x.get("nivel") == "médio" else 2)
    )

    sequencia = []

    for t in pendentes_tarefas[:2]:
        sequencia.append({
            "tipo": "Tarefa",
            "titulo": t.get("titulo"),
            "materia": t.get("materia") or "Sem matéria",
            "extra": f"Prioridade {t.get('prioridade')}"
        })

    for c in pendentes_conteudos[:2]:
        sequencia.append({
            "tipo": "Conteúdo",
            "titulo": c.get("titulo"),
            "materia": c.get("materia") or "Sem matéria",
            "extra": "Revisar resumo"
        })

    for q in pendentes_questoes[:2]:
        sequencia.append({
            "tipo": "Questão",
            "titulo": q.get("pergunta"),
            "materia": q.get("materia") or "Sem matéria",
            "extra": q.get("nivel") or "médio"
        })

    return sequencia[:6]


def data_valida_ou_hoje(valor):
    try:
        if valor:
            if isinstance(valor, datetime):
                return valor.date()
            if isinstance(valor, date):
                return valor
            return datetime.strptime(str(valor), "%Y-%m-%d").date()
    except Exception:
        pass
    return date.today()


def flashcard_em_revisao(item):
    return data_valida_ou_hoje(item.get("proxima_revisao")) <= date.today()


def revisar_flashcard_db(cur, item, acertou):
    revisoes = int(item.get("revisoes") or 0)
    intervalo = int(item.get("intervalo") or 1)
    facilidade = float(item.get("facilidade") or 2.5)

    if acertou:
        revisoes += 1
        if revisoes == 1:
            intervalo = 1
        elif revisoes == 2:
            intervalo = 3
        else:
            intervalo = max(1, round(intervalo * facilidade))
        facilidade = min(3.0, facilidade + 0.1)
        status = "aprendido"
    else:
        revisoes = 0
        intervalo = 1
        facilidade = max(1.3, facilidade - 0.2)
        status = "novo"

    proxima = (date.today() + timedelta(days=intervalo)).strftime("%Y-%m-%d")
    ultima = hoje_str()

    cur.execute("""
        UPDATE flashcards
        SET status = ?, revisoes = ?, intervalo = ?, facilidade = ?, proxima_revisao = ?, ultima_revisao = ?
        WHERE id = ?
    """, (status, revisoes, intervalo, facilidade, proxima, ultima, item["id"]))


@app.route("/")
def home():
    if usuario_logado():
        return redirect(url_for("dashboard"))
    return render_template("landing.html")


@app.route("/health")
def health():
    # Usada pelo monitor: so responde 200 se o banco responder.
    try:
        conn = conectar()
        cur = conn.cursor()
        cur.execute("SELECT 1 AS ok")
        cur.fetchone()
        conn.close()
        return {"status": "ok"}, 200
    except Exception:
        return {"status": "erro_banco"}, 503


@app.route("/login", methods=["GET", "POST"])
def login():
    erro = None

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        senha = request.form.get("senha", "").strip()

        conn = conectar()
        cur = conn.cursor()
        cur.execute("SELECT * FROM usuarios WHERE email = %s ORDER BY id DESC LIMIT 1", (email,))
        usuario = cur.fetchone()
        conn.close()

        if usuario and check_password_hash(usuario.get("senha_hash") or "", senha):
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
    senha_hash = generate_password_hash(senha)
    perfil_estudo = request.form.get("perfil_estudo", "Personalizado").strip()

    if not nome or not email or not senha:
        return render_template("login.html", erro="Preencha todos os campos.")

    conn = conectar()
    cur = conn.cursor()

    cur.execute("SELECT * FROM usuarios WHERE email = ? ORDER BY id DESC LIMIT 1", (email,))
    existente = cur.fetchone()

    if existente:
        conn.close()
        return render_template("login.html", erro="Esse e-mail já está cadastrado.")

    cur.execute(
    "INSERT INTO usuarios (nome, email, senha_hash, perfil_estudo) VALUES (?, ?, ?, ?)",
    (nome, email, senha_hash, perfil_estudo)
    )
    conn.commit()

    cur.execute("SELECT * FROM usuarios WHERE email = ? ORDER BY id DESC LIMIT 1", (email,))
    usuario = cur.fetchone()
    conn.close()

    if not usuario:
        return render_template("login.html", erro="Não foi possível concluir o cadastro.")

    session.clear()
    session["usuario_id"] = usuario["id"]
    session["nome"] = usuario["nome"]

    return redirect("/app")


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
    busca = request.args.get("busca", "").strip().lower()
    materia_filtro = request.args.get("materia", "todas")
    prioridade_filtro = request.args.get("prioridade", "todas")
    status_filtro = request.args.get("status", "todos")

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

    tarefas_filtradas = filtrar_lista(
        tarefas,
        busca=busca,
        materia=materia_filtro,
        status=status_filtro,
        prioridade=prioridade_filtro,
        campos=["titulo", "materia", "prazo", "prioridade"],
        usa_prioridade=True
    )

    conteudos_filtrados = filtrar_lista(
        conteudos,
        busca=busca,
        materia=materia_filtro,
        status=status_filtro,
        campos=["titulo", "materia", "descricao"]
    )

    questoes_filtradas = filtrar_lista(
        questoes,
        busca=busca,
        materia=materia_filtro,
        status=status_filtro,
        campos=["pergunta", "materia", "tema", "nivel", "resposta"]
    )

    flashcards_filtrados = filtrar_lista(
        flashcards,
        busca=busca,
        materia=materia_filtro,
        status=status_filtro,
        campos=["frente", "verso", "materia"]
    )

    metas_diarias_filtradas = filtrar_lista(
        metas_diarias,
        busca=busca,
        materia=materia_filtro,
        status=status_filtro,
        campos=["titulo", "materia"]
    )

    metas_semanais_filtradas = filtrar_lista(
        metas_semanais,
        busca=busca,
        materia=materia_filtro,
        status=status_filtro,
        campos=["titulo", "materia"]
    )

    progresso = {
        "tarefas": len([t for t in tarefas if t.get("status") == "concluido"]),
        "conteudos": len([c for c in conteudos if c.get("status") == "aprendido"]),
        "questoes": len([q for q in questoes if q.get("status") == "resolvido"]),
        "flashcards": len([f for f in flashcards if f.get("status") == "aprendido"]),
    }

    resumo_status = {
        "tarefas_concluidas": progresso["tarefas"],
        "tarefas_pendentes": len(tarefas) - progresso["tarefas"],
        "conteudos_aprendidos": progresso["conteudos"],
        "conteudos_pendentes": len(conteudos) - progresso["conteudos"],
        "questoes_resolvidas": progresso["questoes"],
        "questoes_pendentes": len(questoes) - progresso["questoes"],
    }

    estatisticas_materia = contar_por_materia(
        [tarefas, conteudos, questoes, metas_diarias, metas_semanais, flashcards]
    )

    linhas_atividade = list(tarefas) + list(conteudos) + list(questoes) + list(metas_diarias) + list(metas_semanais) + list(flashcards)
    labels_semana, dados_semana = contar_por_dia(linhas_atividade, 7)
    labels_mes, dados_mes = contar_por_dia(linhas_atividade, 30)

    sequencia_estudos = montar_sequencia_estudos(tarefas, conteudos, questoes)
    calendario_semana = montar_calendario_semana(tarefas)

    revisoes_hoje = [f for f in flashcards if flashcard_em_revisao(f)]
    metas_semanais_total = len(metas_semanais)
    metas_semanais_concluidas = len([m for m in metas_semanais if m.get("status") == "concluido"])
    percentual_metas_semanais = int((metas_semanais_concluidas / metas_semanais_total) * 100) if metas_semanais_total else 0

    materias_disponiveis = sorted(set(MATERIAS_PADRAO + [m for m in estatisticas_materia.keys() if m != "Sem matéria"]))

    return render_template(
        "index.html",
        nome_usuario=session.get("nome", "Usuário"),
        secao=secao,
        perfil_estudo=usuario["perfil_estudo"],
        perfil_descricao=perfil_descricao(usuario["perfil_estudo"]),
        tarefas=tarefas_filtradas,
        conteudos=conteudos_filtrados,
        questoes=questoes_filtradas,
        flashcards=flashcards_filtrados,
        metas_diarias=metas_diarias_filtradas,
        metas_semanais=metas_semanais_filtradas,
        progresso=progresso,
        resumo_status=resumo_status,
        total_tarefas=len(tarefas),
        total_conteudos=len(conteudos),
        total_questoes=len(questoes),
        total_flashcards=len(flashcards),
        materias=materias_disponiveis,
        estatisticas_materia=estatisticas_materia,
        streak=0,
        revisoes_hoje=revisoes_hoje,
        busca=busca,
        materia_filtro=materia_filtro,
        prioridade_filtro=prioridade_filtro,
        status_filtro=status_filtro,
        labels_semana=labels_semana,
        dados_semana=dados_semana,
        labels_mes=labels_mes,
        dados_mes=dados_mes,
        sequencia_estudos=sequencia_estudos,
        calendario_semana=calendario_semana,
        metas_semanais_total=metas_semanais_total,
        metas_semanais_concluidas=metas_semanais_concluidas,
        percentual_metas_semanais=percentual_metas_semanais
    )


@app.route("/add_tarefa", methods=["POST"])
def add_tarefa():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO tarefas (usuario_id, titulo, materia, prazo, prioridade, status, created_at)
        VALUES (?, ?, ?, ?, ?, 'pendente', ?)
    """, (
        session["usuario_id"],
        request.form.get("titulo", "").strip(),
        request.form.get("materia", "").strip(),
        request.form.get("prazo", "").strip(),
        request.form.get("prioridade", "média").strip(),
        agora_str()
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=tarefas")


@app.route("/editar_tarefa/<int:item_id>", methods=["POST"])
def editar_tarefa(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        UPDATE tarefas
        SET titulo = ?, materia = ?, prazo = ?, prioridade = ?
        WHERE id = ? AND usuario_id = ?
    """, (
        request.form.get("titulo", "").strip(),
        request.form.get("materia", "").strip(),
        request.form.get("prazo", "").strip(),
        request.form.get("prioridade", "média").strip(),
        item_id,
        session["usuario_id"]
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=tarefas")


@app.route("/toggle_tarefa/<int:item_id>")
def toggle_tarefa(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT * FROM tarefas WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    item = cur.fetchone()

    if item:
        novo_status = "pendente" if item.get("status") == "concluido" else "concluido"
        cur.execute("UPDATE tarefas SET status = ? WHERE id = ? AND usuario_id = ?", (novo_status, item_id, session["usuario_id"]))
        conn.commit()

    conn.close()
    return redirect("/app?secao=tarefas")


@app.route("/excluir_tarefa/<int:item_id>")
def excluir_tarefa(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("DELETE FROM tarefas WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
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
        INSERT INTO conteudos (usuario_id, titulo, materia, descricao, status, created_at)
        VALUES (?, ?, ?, ?, 'pendente', ?)
    """, (
        session["usuario_id"],
        request.form.get("titulo", "").strip(),
        request.form.get("materia", "").strip(),
        request.form.get("descricao", "").strip(),
        agora_str()
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=conteudos")


@app.route("/editar_conteudo/<int:item_id>", methods=["POST"])
def editar_conteudo(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        UPDATE conteudos
        SET titulo = ?, materia = ?, descricao = ?
        WHERE id = ? AND usuario_id = ?
    """, (
        request.form.get("titulo", "").strip(),
        request.form.get("materia", "").strip(),
        request.form.get("descricao", "").strip(),
        item_id,
        session["usuario_id"]
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=conteudos")


@app.route("/toggle_conteudo/<int:item_id>")
def toggle_conteudo(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT * FROM conteudos WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    item = cur.fetchone()

    if item:
        novo_status = "pendente" if item.get("status") == "aprendido" else "aprendido"
        cur.execute("UPDATE conteudos SET status = ? WHERE id = ? AND usuario_id = ?", (novo_status, item_id, session["usuario_id"]))
        conn.commit()

    conn.close()
    return redirect("/app?secao=conteudos")


@app.route("/excluir_conteudo/<int:item_id>")
def excluir_conteudo(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("DELETE FROM conteudos WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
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
        INSERT INTO questoes (usuario_id, pergunta, materia, tema, nivel, resposta, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, 'pendente', ?)
    """, (
        session["usuario_id"],
        request.form.get("pergunta", "").strip(),
        request.form.get("materia", "").strip(),
        request.form.get("tema", "").strip(),
        request.form.get("nivel", "").strip(),
        request.form.get("resposta", "").strip(),
        agora_str()
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=questoes")


@app.route("/editar_questao/<int:item_id>", methods=["POST"])
def editar_questao(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        UPDATE questoes
        SET pergunta = ?, materia = ?, tema = ?, nivel = ?, resposta = ?
        WHERE id = ? AND usuario_id = ?
    """, (
        request.form.get("pergunta", "").strip(),
        request.form.get("materia", "").strip(),
        request.form.get("tema", "").strip(),
        request.form.get("nivel", "").strip(),
        request.form.get("resposta", "").strip(),
        item_id,
        session["usuario_id"]
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=questoes")


@app.route("/toggle_questao/<int:item_id>")
def toggle_questao(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT * FROM questoes WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    item = cur.fetchone()

    if item:
        novo_status = "pendente" if item.get("status") == "resolvido" else "resolvido"
        cur.execute("UPDATE questoes SET status = ? WHERE id = ? AND usuario_id = ?", (novo_status, item_id, session["usuario_id"]))
        conn.commit()

    conn.close()
    return redirect("/app?secao=questoes")


@app.route("/excluir_questao/<int:item_id>")
def excluir_questao(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("DELETE FROM questoes WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    conn.commit()
    conn.close()
    return redirect("/app?secao=questoes")


@app.route("/add_meta_diaria", methods=["POST"])
def add_meta_diaria():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO metas (usuario_id, titulo, materia, tipo, status, created_at)
        VALUES (?, ?, ?, 'diaria', 'pendente', ?)
    """, (
        session["usuario_id"],
        request.form.get("titulo", "").strip(),
        request.form.get("materia", "").strip(),
        agora_str()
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
        INSERT INTO metas (usuario_id, titulo, materia, tipo, status, created_at)
        VALUES (?, ?, ?, 'semanal', 'pendente', ?)
    """, (
        session["usuario_id"],
        request.form.get("titulo", "").strip(),
        request.form.get("materia", "").strip(),
        agora_str()
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=metas")


@app.route("/editar_meta/<int:item_id>", methods=["POST"])
def editar_meta(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        UPDATE metas
        SET titulo = ?, materia = ?
        WHERE id = ? AND usuario_id = ?
    """, (
        request.form.get("titulo", "").strip(),
        request.form.get("materia", "").strip(),
        item_id,
        session["usuario_id"]
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=metas")


@app.route("/toggle_meta/<int:item_id>")
def toggle_meta(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT * FROM metas WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    item = cur.fetchone()

    if item:
        novo_status = "pendente" if item.get("status") == "concluido" else "concluido"
        cur.execute("UPDATE metas SET status = ? WHERE id = ? AND usuario_id = ?", (novo_status, item_id, session["usuario_id"]))
        conn.commit()

    conn.close()
    return redirect("/app?secao=metas")


@app.route("/excluir_meta/<int:item_id>")
def excluir_meta(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("DELETE FROM metas WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    conn.commit()
    conn.close()
    return redirect("/app?secao=metas")


@app.route("/add_flashcard", methods=["POST"])
def add_flashcard():
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO flashcards (
            usuario_id, frente, verso, materia, status, created_at,
            proxima_revisao, intervalo, facilidade, revisoes, ultima_revisao
        )
        VALUES (?, ?, ?, ?, 'novo', ?, ?, 1, 2.5, 0, '')
    """, (
        session["usuario_id"],
        request.form.get("frente", "").strip(),
        request.form.get("verso", "").strip(),
        request.form.get("materia", "").strip(),
        agora_str(),
        hoje_str()
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=flashcards")


@app.route("/editar_flashcard/<int:item_id>", methods=["POST"])
def editar_flashcard(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("""
        UPDATE flashcards
        SET frente = ?, verso = ?, materia = ?
        WHERE id = ? AND usuario_id = ?
    """, (
        request.form.get("frente", "").strip(),
        request.form.get("verso", "").strip(),
        request.form.get("materia", "").strip(),
        item_id,
        session["usuario_id"]
    ))
    conn.commit()
    conn.close()
    return redirect("/app?secao=flashcards")


@app.route("/revisar_flashcard/<int:item_id>/<resultado>")
def revisar_flashcard(item_id, resultado):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT * FROM flashcards WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    item = cur.fetchone()

    if item:
        revisar_flashcard_db(cur, item, acertou=(resultado == "acertei"))
        conn.commit()

    conn.close()
    return redirect("/app?secao=flashcards")


@app.route("/toggle_flashcard/<int:item_id>")
def toggle_flashcard(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("SELECT * FROM flashcards WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    item = cur.fetchone()

    if item:
        novo_status = "novo" if item.get("status") == "aprendido" else "aprendido"
        cur.execute("UPDATE flashcards SET status = ? WHERE id = ? AND usuario_id = ?", (novo_status, item_id, session["usuario_id"]))
        conn.commit()

    conn.close()
    return redirect("/app?secao=flashcards")


@app.route("/excluir_flashcard/<int:item_id>")
def excluir_flashcard(item_id):
    if not usuario_logado():
        return redirect(url_for("login"))

    conn = conectar()
    cur = conn.cursor()
    cur.execute("DELETE FROM flashcards WHERE id = ? AND usuario_id = ?", (item_id, session["usuario_id"]))
    conn.commit()
    conn.close()
    return redirect("/app?secao=flashcards")


if __name__ == "__main__":
    app.run(debug=True)