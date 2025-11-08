let currentConversationId = null;
let conversations = [];
let templates = [];

async function fetchConversations() {
    try {
        const response = await fetch('/api/conversations');
        conversations = await response.json();
        renderConversations();
    } catch (error) {
        console.error('Erro ao carregar conversas:', error);
    }
}

async function fetchTemplates() {
    try {
        const response = await fetch('/api/templates');
        const data = await response.json();
        templates = [...data.default, ...data.user];
        renderTemplates();
    } catch (error) {
        console.error('Erro ao carregar templates:', error);
    }
}

function renderConversations() {
    const list = document.getElementById('conversationList');
    
    if (conversations.length === 0) {
        list.innerHTML = '<div style="padding: 16px; text-align: center; color: #6B6B6B;">Nenhuma conversa ainda</div>';
        return;
    }
    
    list.innerHTML = conversations.map(conv => `
        <div class="conversation-item ${conv.id === currentConversationId ? 'active' : ''}" 
             data-id="${conv.id}">
            <div class="conversation-title">${escapeHtml(conv.title)} ${conv.is_favorite ? '⭐' : ''}</div>
            <div class="conversation-meta">
                ${conv.message_count} mensagens • ${formatDate(conv.updated_at)}
            </div>
        </div>
    `).join('');
    
    document.querySelectorAll('.conversation-item').forEach(item => {
        item.addEventListener('click', () => {
            const id = parseInt(item.dataset.id);
            loadConversation(id);
        });
    });
}

function renderTemplates() {
    const list = document.getElementById('templateList');
    
    list.innerHTML = templates.map(tmpl => `
        <div class="template-item" data-content="${escapeHtml(tmpl.content)}">
            <div class="template-name">${escapeHtml(tmpl.name)}</div>
            <div class="template-category">${escapeHtml(tmpl.category)}</div>
        </div>
    `).join('');
    
    document.querySelectorAll('.template-item').forEach(item => {
        item.addEventListener('click', () => {
            document.getElementById('messageInput').value = item.dataset.content;
            document.getElementById('messageInput').focus();
        });
    });
}

async function loadConversation(id) {
    currentConversationId = id;
    
    const conv = conversations.find(c => c.id === id);
    if (conv) {
        document.getElementById('chatTitle').textContent = conv.title;
    }
    
    document.getElementById('welcomeScreen').style.display = 'none';
    document.getElementById('chatWindow').style.display = 'flex';
    
    renderConversations();
    
    try {
        const response = await fetch(`/api/conversations/${id}/messages`);
        const messages = await response.json();
        renderMessages(messages);
    } catch (error) {
        console.error('Erro ao carregar mensagens:', error);
    }
}

function renderMessages(messages) {
    const container = document.getElementById('messages');
    
    container.innerHTML = messages.map(msg => `
        <div class="message ${msg.role}">
            <div class="message-avatar">
                ${msg.role === 'user' ? '👤' : '✨'}
            </div>
            <div>
                <div class="message-content">${escapeHtml(msg.content).replace(/\n/g, '<br>')}</div>
                <div class="message-time">${formatTime(msg.created_at)}</div>
            </div>
        </div>
    `).join('');
    
    container.scrollTop = container.scrollHeight;
}

async function sendMessage() {
    const input = document.getElementById('messageInput');
    const content = input.value.trim();
    
    if (!content) return;
    
    if (!currentConversationId) {
        await createNewConversation();
    }
    
    input.value = '';
    input.style.height = 'auto';
    
    const messagesContainer = document.getElementById('messages');
    const loadingMsg = document.createElement('div');
    loadingMsg.className = 'message assistant';
    loadingMsg.innerHTML = `
        <div class="message-avatar">✨</div>
        <div>
            <div class="message-content loading">Pensando</div>
        </div>
    `;
    messagesContainer.appendChild(loadingMsg);
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
    
    try {
        const response = await fetch(`/api/conversations/${currentConversationId}/messages`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ content })
        });
        
        const data = await response.json();
        
        loadingMsg.remove();
        
        const messages = [data.user_message, data.ai_message];
        
        messages.forEach(msg => {
            const msgEl = document.createElement('div');
            msgEl.className = `message ${msg.role}`;
            msgEl.innerHTML = `
                <div class="message-avatar">
                    ${msg.role === 'user' ? '👤' : '✨'}
                </div>
                <div>
                    <div class="message-content">${escapeHtml(msg.content).replace(/\n/g, '<br>')}</div>
                    <div class="message-time">${formatTime(msg.created_at)}</div>
                </div>
            `;
            messagesContainer.appendChild(msgEl);
        });
        
        messagesContainer.scrollTop = messagesContainer.scrollHeight;
        
        await fetchConversations();
        
    } catch (error) {
        loadingMsg.remove();
        console.error('Erro ao enviar mensagem:', error);
        alert('Erro ao enviar mensagem. Tente novamente.');
    }
}

async function createNewConversation() {
    try {
        const response = await fetch('/api/conversations', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ title: 'Nova Conversa' })
        });
        
        const data = await response.json();
        currentConversationId = data.id;
        
        await fetchConversations();
        loadConversation(currentConversationId);
        
    } catch (error) {
        console.error('Erro ao criar conversa:', error);
    }
}

async function deleteCurrentConversation() {
    if (!currentConversationId) return;
    
    if (!confirm('Tem certeza que deseja excluir esta conversa?')) return;
    
    try {
        await fetch(`/api/conversations/${currentConversationId}`, {
            method: 'DELETE'
        });
        
        currentConversationId = null;
        document.getElementById('welcomeScreen').style.display = 'flex';
        document.getElementById('chatWindow').style.display = 'none';
        
        await fetchConversations();
        
    } catch (error) {
        console.error('Erro ao excluir conversa:', error);
    }
}

async function toggleFavorite() {
    if (!currentConversationId) return;
    
    const conv = conversations.find(c => c.id === currentConversationId);
    if (!conv) return;
    
    try {
        await fetch(`/api/conversations/${currentConversationId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ is_favorite: !conv.is_favorite })
        });
        
        await fetchConversations();
        
    } catch (error) {
        console.error('Erro ao favoritar:', error);
    }
}

async function searchConversations() {
    const query = document.getElementById('searchInput').value.trim();
    
    if (!query) {
        fetchConversations();
        return;
    }
    
    try {
        const response = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
        const results = await response.json();
        
        conversations = results.map(r => ({
            id: r.id,
            title: r.title,
            updated_at: r.updated_at,
            message_count: 0,
            is_favorite: false
        }));
        
        renderConversations();
        
    } catch (error) {
        console.error('Erro na busca:', error);
    }
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function formatDate(isoString) {
    const date = new Date(isoString);
    const now = new Date();
    const diff = now - date;
    
    if (diff < 86400000) {
        return 'Hoje';
    } else if (diff < 172800000) {
        return 'Ontem';
    } else {
        return date.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' });
    }
}

function formatTime(isoString) {
    const date = new Date(isoString);
    return date.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
}

document.getElementById('newChatBtn').addEventListener('click', createNewConversation);
document.getElementById('sendBtn').addEventListener('click', sendMessage);
document.getElementById('deleteBtn').addEventListener('click', deleteCurrentConversation);
document.getElementById('favBtn').addEventListener('click', toggleFavorite);

document.getElementById('messageInput').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
});

document.getElementById('messageInput').addEventListener('input', function() {
    this.style.height = 'auto';
    this.style.height = Math.min(this.scrollHeight, 200) + 'px';
});

document.getElementById('searchInput').addEventListener('input', () => {
    clearTimeout(window.searchTimeout);
    window.searchTimeout = setTimeout(searchConversations, 300);
});

document.getElementById('toggleSidebar').addEventListener('click', () => {
    document.getElementById('sidebar').classList.toggle('open');
});

document.getElementById('logoutBtn').addEventListener('click', async () => {
    if (confirm('Tem certeza que deseja sair?')) {
        await fetch('/api/logout', { method: 'POST' });
        window.location.href = '/login';
    }
});

fetchConversations();
fetchTemplates();
