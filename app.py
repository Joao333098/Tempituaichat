from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from flask_cors import CORS
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from argon2 import PasswordHasher
from models import db, User, Conversation, Message, Template
import os
import secrets
import json
from datetime import datetime, timedelta
from transformers import pipeline
import threading

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', secrets.token_hex(32))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///chat_ai.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

CORS(app)
db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

ph = PasswordHasher()

ai_pipe = None
ai_lock = threading.Lock()

def init_ai_model():
    global ai_pipe
    try:
        ai_pipe = pipeline(
            "text-generation",
            model="MiniMaxAI/MiniMax-M2",
            trust_remote_code=True,
            device_map="auto"
        )
        print("✅ Modelo AI carregado com sucesso!")
    except Exception as e:
        print(f"⚠️ Erro ao carregar modelo AI: {e}")
        print("Usando modo de demonstração...")

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/')
def index():
    if current_user.is_authenticated:
        return render_template('chat.html')
    return redirect(url_for('login'))

@app.route('/login')
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    return render_template('login.html')

@app.route('/signup')
def signup():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    return render_template('signup.html')

@app.route('/api/signup', methods=['POST'])
def api_signup():
    data = request.json
    name = data.get('name', '').strip()
    password = data.get('password', '')
    
    if not name or not password:
        return jsonify({'error': 'Nome e senha são obrigatórios'}), 400
    
    if len(password) < 6:
        return jsonify({'error': 'Senha deve ter pelo menos 6 caracteres'}), 400
    
    if User.query.filter_by(name=name).first():
        return jsonify({'error': 'Nome já está em uso'}), 400
    
    try:
        password_hash = ph.hash(password)
        recovery_code = secrets.token_urlsafe(32)
        recovery_hash = ph.hash(recovery_code)
        
        user = User(
            name=name,
            password_hash=password_hash,
            recovery_code_hash=recovery_hash
        )
        db.session.add(user)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'recovery_code': recovery_code,
            'message': 'Conta criada com sucesso! Guarde seu código de recuperação em local seguro.'
        }), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.json
    name = data.get('name', '').strip()
    password = data.get('password', '')
    
    user = User.query.filter_by(name=name).first()
    
    if not user:
        return jsonify({'error': 'Usuário ou senha incorretos'}), 401
    
    try:
        ph.verify(user.password_hash, password)
        login_user(user, remember=True)
        return jsonify({'success': True, 'message': 'Login realizado com sucesso!'}), 200
    except:
        return jsonify({'error': 'Usuário ou senha incorretos'}), 401

@app.route('/api/logout', methods=['POST'])
@login_required
def api_logout():
    logout_user()
    return jsonify({'success': True}), 200

@app.route('/api/conversations', methods=['GET', 'POST'])
@login_required
def conversations():
    if request.method == 'GET':
        convs = Conversation.query.filter_by(user_id=current_user.id).order_by(Conversation.updated_at.desc()).all()
        return jsonify([{
            'id': c.id,
            'title': c.title,
            'tags': c.tags,
            'created_at': c.created_at.isoformat(),
            'updated_at': c.updated_at.isoformat(),
            'summary': c.summary,
            'is_favorite': c.is_favorite,
            'message_count': len(c.messages)
        } for c in convs])
    
    elif request.method == 'POST':
        data = request.json
        conv = Conversation(
            user_id=current_user.id,
            title=data.get('title', 'Nova Conversa'),
            tags=data.get('tags', '')
        )
        db.session.add(conv)
        db.session.commit()
        return jsonify({
            'id': conv.id,
            'title': conv.title,
            'created_at': conv.created_at.isoformat()
        }), 201

@app.route('/api/conversations/<int:conv_id>', methods=['GET', 'PUT', 'DELETE'])
@login_required
def conversation_detail(conv_id):
    conv = Conversation.query.filter_by(id=conv_id, user_id=current_user.id).first()
    if not conv:
        return jsonify({'error': 'Conversa não encontrada'}), 404
    
    if request.method == 'GET':
        return jsonify({
            'id': conv.id,
            'title': conv.title,
            'tags': conv.tags,
            'created_at': conv.created_at.isoformat(),
            'is_favorite': conv.is_favorite
        })
    
    elif request.method == 'PUT':
        data = request.json
        if 'title' in data:
            conv.title = data['title']
        if 'tags' in data:
            conv.tags = data['tags']
        if 'is_favorite' in data:
            conv.is_favorite = data['is_favorite']
        conv.updated_at = datetime.utcnow()
        db.session.commit()
        return jsonify({'success': True})
    
    elif request.method == 'DELETE':
        db.session.delete(conv)
        db.session.commit()
        return jsonify({'success': True})

@app.route('/api/conversations/<int:conv_id>/messages', methods=['GET', 'POST'])
@login_required
def messages(conv_id):
    conv = Conversation.query.filter_by(id=conv_id, user_id=current_user.id).first()
    if not conv:
        return jsonify({'error': 'Conversa não encontrada'}), 404
    
    if request.method == 'GET':
        msgs = Message.query.filter_by(conversation_id=conv_id).order_by(Message.created_at).all()
        return jsonify([{
            'id': m.id,
            'role': m.role,
            'content': m.content,
            'created_at': m.created_at.isoformat()
        } for m in msgs])
    
    elif request.method == 'POST':
        data = request.json
        user_message = data.get('content', '').strip()
        
        if not user_message:
            return jsonify({'error': 'Mensagem vazia'}), 400
        
        msg = Message(
            conversation_id=conv_id,
            role='user',
            content=user_message
        )
        db.session.add(msg)
        db.session.commit()
        
        ai_response = generate_ai_response(conv_id, user_message)
        
        ai_msg = Message(
            conversation_id=conv_id,
            role='assistant',
            content=ai_response
        )
        db.session.add(ai_msg)
        conv.updated_at = datetime.utcnow()
        
        if conv.title == 'Nova Conversa' and len(user_message) > 3:
            conv.title = user_message[:50] + ('...' if len(user_message) > 50 else '')
        
        db.session.commit()
        
        return jsonify({
            'user_message': {
                'id': msg.id,
                'role': 'user',
                'content': user_message,
                'created_at': msg.created_at.isoformat()
            },
            'ai_message': {
                'id': ai_msg.id,
                'role': 'assistant',
                'content': ai_response,
                'created_at': ai_msg.created_at.isoformat()
            }
        }), 201

def generate_ai_response(conv_id, user_message):
    try:
        recent_messages = Message.query.filter_by(conversation_id=conv_id).order_by(Message.created_at.desc()).limit(6).all()
        recent_messages.reverse()
        
        messages = []
        for m in recent_messages:
            messages.append({"role": m.role, "content": m.content})
        
        if ai_pipe:
            with ai_lock:
                result = ai_pipe(messages, max_new_tokens=512, temperature=0.7)
                return result[0]['generated_text'][-1]['content']
        else:
            return f"[Modo demonstração] Recebi sua mensagem: '{user_message}'. O modelo AI será carregado em breve!"
    except Exception as e:
        print(f"Erro ao gerar resposta: {e}")
        return f"Desculpe, houve um erro ao processar sua mensagem. Tente novamente!"

@app.route('/api/templates', methods=['GET', 'POST'])
@login_required
def templates():
    if request.method == 'GET':
        user_templates = Template.query.filter_by(user_id=current_user.id).all()
        default_templates = get_default_templates()
        return jsonify({
            'user': [{
                'id': t.id,
                'name': t.name,
                'content': t.content,
                'category': t.category
            } for t in user_templates],
            'default': default_templates
        })
    
    elif request.method == 'POST':
        data = request.json
        template = Template(
            user_id=current_user.id,
            name=data.get('name', 'Novo Template'),
            content=data.get('content', ''),
            category=data.get('category', 'Geral')
        )
        db.session.add(template)
        db.session.commit()
        return jsonify({'success': True, 'id': template.id}), 201

def get_default_templates():
    return [
        {
            'id': 'default_1',
            'name': 'Resumão executivo',
            'content': 'Leia a conversa acima e gere um resumo executivo com título, 5 bullets e 3 próximos passos.',
            'category': 'Produtividade'
        },
        {
            'id': 'default_2',
            'name': 'Melhora de texto',
            'content': 'Polir o texto a seguir para tom profissional e conciso (máx. 120 palavras):\n\n',
            'category': 'Escrita'
        },
        {
            'id': 'default_3',
            'name': 'Gerador de prompt',
            'content': 'Transforme esta ideia (uma frase) em um prompt detalhado para um assistente de marketing:\n\n',
            'category': 'Criatividade'
        },
        {
            'id': 'default_4',
            'name': 'Debugar código',
            'content': 'Explique o bug neste trecho e sugira correção com patch. Código:\n\n',
            'category': 'Código'
        },
        {
            'id': 'default_5',
            'name': 'Brainstorming de nomes',
            'content': 'Gere 20 nomes curtos para um produto/projeto, estilo jovem e sofisticado. Tema:\n\n',
            'category': 'Criatividade'
        }
    ]

@app.route('/api/search', methods=['GET'])
@login_required
def search():
    query = request.args.get('q', '').lower()
    if not query:
        return jsonify([])
    
    convs = Conversation.query.filter_by(user_id=current_user.id).all()
    results = []
    
    for conv in convs:
        if query in conv.title.lower() or query in conv.tags.lower():
            results.append({
                'id': conv.id,
                'title': conv.title,
                'type': 'conversation',
                'updated_at': conv.updated_at.isoformat()
            })
        else:
            for msg in conv.messages:
                if query in msg.content.lower():
                    results.append({
                        'id': conv.id,
                        'title': conv.title,
                        'type': 'message',
                        'snippet': msg.content[:100],
                        'updated_at': msg.created_at.isoformat()
                    })
                    break
    
    return jsonify(results[:20])

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    
    threading.Thread(target=init_ai_model, daemon=True).start()
    
    app.run(host='0.0.0.0', port=5000, debug=True)
